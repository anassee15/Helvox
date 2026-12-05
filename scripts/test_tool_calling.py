"""Check that Apertus handles native OpenAI tool calling on our provider.

Fake tools, no real API call. Decides between the agent loop (agent/loop.py)
and the deterministic fallback (AGENT_MODE=pipeline).

    PYTHONPATH=src uv run python scripts/test_tool_calling.py [runs]
"""

import json
import os
import re
import sys
import time

from dotenv import load_dotenv
from openai import OpenAI

from backend.llm import DEFAULT_BASE_URL, model_name

MAX_STEPS = 6
EGRID = "CH123456789012"
ZONE = "ZM-B"
SOURCE_URL = "https://www.rdppf.vd.ch/extract?EGRID=" + EGRID

SYSTEM = (
    "Tu es Helvox. Utilise les outils pour répondre, n'invente aucune valeur. "
    "Cite les sources (champ `source`) des résultats d'outils. "
    "Réponds dans la langue de l'utilisateur. "
    # Without these two sentences Apertus often narrates and fakes the tool result
    # in text (~2/3 of runs at temperature 0); with them it emits native tool_calls.
    "Quand tu as besoin d'une donnée, appelle l'outil immédiatement via un tool call, "
    "sans écrire de texte avant. N'écris jamais toi-même le résultat d'un outil."
)


def _fn(name: str, description: str, prop: str, prop_desc: str) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {
                "type": "object",
                "properties": {prop: {"type": "string", "description": prop_desc}},
                "required": [prop],
            },
        },
    }


TOOLS = [
    _fn("lookup_parcel", "Trouve la parcelle (EGRID, coordonnées) d'une adresse en Suisse.",
        "address", "Adresse complète, ex. 'Chemin des Fleurettes 12, 1007 Lausanne'"),
    _fn("get_restrictions", "Extrait RDPPF d'une parcelle : zone d'affectation et restrictions.",
        "egrid", "Identifiant EGRID de la parcelle, ex. CH123456789012"),
    _fn("get_zone_rules", "Règles de construction (PGA Lausanne) d'une zone d'affectation.",
        "zone", "Code de zone, ex. ZM-B"),
]

FAKE = {
    "lookup_parcel": lambda a: {"egrid": EGRID, "commune": "Lausanne", "e": 2537000, "n": 1152000,
                                "source": "https://api3.geo.admin.ch"},
    "get_restrictions": lambda a: {"zone": ZONE, "restrictions": ["Degré de sensibilité au bruit II"],
                                   "source": SOURCE_URL},
    "get_zone_rules": lambda a: {"zone": ZONE, "cos": 0.25, "max_height_m": 10.5,
                                 "source": "PGA Lausanne 2006, art. 45"},
}
EXPECTED_ARG = {"get_restrictions": ("egrid", EGRID), "get_zone_rules": ("zone", ZONE)}

QUESTION_FR = "Puis-je construire une maison au Chemin des Fleurettes 12, 1007 Lausanne ? Quelle zone et quelles règles ?"
QUESTION_DE = "Kann ich am Chemin des Fleurettes 12, 1007 Lausanne ein Haus bauen? Welche Zone und welche Regeln gelten?"

FAKE_CALL_TEXT = re.compile(r"<tool_call>|<\|tools_prefix\|>|\"name\"\s*:\s*\"(lookup_parcel|get_restrictions|get_zone_rules)\"")
GERMAN = re.compile(r"\b(die|der|das|und|ist|nicht|Sie|können|Zone|Gemeinde)\b")
FRENCH = re.compile(r"\b(le|la|les|et|est|vous|pouvez|commune|des)\b")


def client() -> OpenAI:
    return OpenAI(
        base_url=os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
        api_key=os.environ["LLM_API_KEY"],
        timeout=60,
        max_retries=0,
    )


def create(c: OpenAI, history: list[dict], stream: bool = False):
    return c.chat.completions.create(model=model_name(), messages=history, tools=TOOLS,
                                     tool_choice="auto", temperature=0, max_tokens=1200, stream=stream)


def calls_of(message) -> list[dict]:
    return [{"id": tc.id, "name": tc.function.name, "args": tc.function.arguments or ""}
            for tc in message.tool_calls or []]


def valid_args(call: dict) -> dict | None:
    try:
        args = json.loads(call["args"] or "{}")
        return args if isinstance(args, dict) else None
    except json.JSONDecodeError:
        return None


def case_single(c: OpenAI, stream: bool = False) -> tuple[bool, str]:
    history = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": QUESTION_FR}]
    if stream:
        calls, text = {}, ""
        for chunk in create(c, history, stream=True):
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            text += delta.content or ""
            for tc in delta.tool_calls or []:
                cur = calls.setdefault(tc.index, {"id": "", "name": "", "args": ""})
                cur["id"] = tc.id or cur["id"]
                if tc.function:
                    cur["name"] += tc.function.name or ""
                    cur["args"] += tc.function.arguments or ""
        calls = list(calls.values())
    else:
        msg = create(c, history).choices[0].message
        calls, text = calls_of(msg), msg.content or ""
    if not calls:
        hint = " (pseudo-appel en texte)" if FAKE_CALL_TEXT.search(text) else ""
        return False, f"aucun tool_call{hint}: {text[:80]!r}"
    first = calls[0]
    args = valid_args(first)
    if first["name"] != "lookup_parcel" or args is None or "Fleurettes" not in str(args.get("address", "")):
        return False, f"appel inattendu: {first['name']}({first['args'][:80]})"
    return True, f"{first['name']}({first['args']})"


def case_chain(c: OpenAI, question: str, expect_german: bool = False) -> tuple[bool, str]:
    history = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    called: list[str] = []
    for _ in range(MAX_STEPS):
        msg = create(c, history).choices[0].message
        calls = calls_of(msg)
        if not calls:
            break
        history.append({"role": "assistant", "content": msg.content,
                        "tool_calls": [{"id": x["id"], "type": "function",
                                        "function": {"name": x["name"], "arguments": x["args"]}}
                                       for x in calls]})
        for call in calls:
            args = valid_args(call)
            if call["name"] not in FAKE or args is None:
                return False, f"outil/args invalides: {call['name']}({call['args'][:80]})"
            if call["name"] in EXPECTED_ARG:
                key, want = EXPECTED_ARG[call["name"]]
                if str(args.get(key, "")).strip() != want:
                    return False, f"{call['name']} a reçu {key}={args.get(key)!r}, attendu {want!r}"
            called.append(call["name"])
            history.append({"role": "tool", "tool_call_id": call["id"],
                            "content": json.dumps(FAKE[call["name"]](args), ensure_ascii=False)})
    else:
        return False, f"MAX_STEPS atteint: {called}"

    final = msg.content or ""
    missing = [t for t in ("lookup_parcel", "get_restrictions", "get_zone_rules") if t not in called]
    if missing:
        return False, f"outils non appelés {missing}, appelés {called}"
    if not final.strip() or FAKE_CALL_TEXT.search(final):
        return False, f"réponse finale vide ou pseudo-appel: {final[:80]!r}"
    if not any(s in final for s in ("rdppf", "RDPPF", "PGA", "art. 45", "geo.admin")):
        return False, "réponse sans source citée"
    if expect_german and len(GERMAN.findall(final)) <= len(FRENCH.findall(final)):
        return False, f"réponse pas en allemand: {final[:80]!r}"
    return True, " → ".join(called)


CASES = {
    "single": lambda c: case_single(c),
    "chain": lambda c: case_chain(c, QUESTION_FR),
    "stream": lambda c: case_single(c, stream=True),
    "german": lambda c: case_chain(c, QUESTION_DE, expect_german=True),
}


def main() -> None:
    load_dotenv()
    runs = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    c = client()
    print(f"Modèle {model_name()} @ {os.getenv('LLM_BASE_URL') or DEFAULT_BASE_URL}, {runs} runs/cas\n")
    score = {}
    for name, case in CASES.items():
        ok = 0
        for i in range(runs):
            t0 = time.perf_counter()
            try:
                passed, detail = case(c)
            except Exception as e:  # e.g. 400 if the provider rejects `tools`
                passed, detail = False, f"{type(e).__name__}: {str(e)[:120]}"
            ok += passed
            print(f"[{name:6}] run {i + 1}: {'PASS' if passed else 'FAIL'} ({time.perf_counter() - t0:.1f}s) {detail}")
        score[name] = ok
        print()
    print("Résumé:", ", ".join(f"{k} {v}/{runs}" for k, v in score.items()))
    loop_ok = all(score[k] >= 0.8 * runs for k in ("single", "chain"))
    print("Verdict:", "boucle agentique (agent/loop.py)" if loop_ok else "AGENT_MODE=pipeline")
    if score["stream"] < 0.8 * runs:
        print("Note: streaming des tool_calls peu fiable → stream=False pendant les étapes d'outils.")


if __name__ == "__main__":
    main()
