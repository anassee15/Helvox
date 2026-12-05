"""Run the 3 demo cases of data/eval/demo_cases.md through the agent, twice each.

Logs every Skilder tool call with its full result, and writes one JSON per run
to data/eval/runs/ (question, seconds, tool calls, reply). Compare the replies
with the checklists in data/eval/demo_cases.md.

    PYTHONPATH=src uv run python scripts/eval_demo.py [M1 C3 C4]
"""

import asyncio, json, logging, sys, time
from pathlib import Path
from dotenv import load_dotenv
load_dotenv()
from backend import agent, skilder
from backend.schemas import Message

OUT = Path(__file__).resolve().parent.parent / "data" / "eval" / "runs"
LOG = []
CHECKS = []  # warnings of the agent's answer check (agent._grounding_check)


class _CheckLog(logging.Handler):
    def emit(self, record):
        if record.getMessage().startswith("answer check"):
            CHECKS.append(record.getMessage())


logging.getLogger("uvicorn.error").addHandler(_CheckLog())
_orig = skilder.Toolbox.call
async def logged(self, name, arguments):
    t = time.perf_counter()
    res = await _orig(self, name, arguments)
    text = res[0] if isinstance(res, tuple) else res  # (text, view) since MCP Apps
    LOG.append({"tool": name, "args": arguments, "result": text[:4000], "s": round(time.perf_counter()-t, 1)})
    return res
skilder.Toolbox.call = logged

CASES = {
 "M1": ("citizen", [
   "J'habite chemin de la Fauvette 30c à Lausanne. Je voudrais agrandir ma maison (environ 250 000 CHF) et mettre des panneaux solaires (environ 30 000 CHF).",
   "La maison fait environ 220 m². Elle vaut 1 600 000 CHF, j'ai encore 700 000 CHF d'hypothèque et je gagne 210 000 CHF brut. La banque va suivre ?"]),
 "C3": ("citizen", ["Guten Tag, ich wohne an der Avenue de Béthusy 40 in Lausanne. Kann ich den Dachstock ausbauen und Dachfenster einbauen?"]),
 "C4": ("expert", ["Pour un acte de vente, j'ai besoin de la hauteur maximale et de l'IUS selon le RPGA pour l'avenue de Montchoisi 15 à Lausanne."]),
}

async def run(case, rep):
    audience, turns = CASES[case]
    msgs, out = [], []
    for q in turns:
        LOG.clear()
        CHECKS.clear()
        msgs.append(Message(role="user", content=q))
        t = time.perf_counter()
        try:
            r = await agent.answer(msgs, audience=audience)
            reply, steps, err = r.reply, r.tool_steps, None
        except Exception as e:
            reply, steps, err = "", [], repr(e)
        out.append({"question": q, "seconds": round(time.perf_counter()-t, 1), "error": err,
                    "tools": list(LOG), "checks": list(CHECKS), "reply": reply})
        if reply:
            msgs.append(Message(role="assistant", content=reply[:4000], tool_steps=steps))
    path = OUT / f"{case}_{rep}.json"
    json.dump(out, open(path, "w"), ensure_ascii=False, indent=1)
    print(case, rep, [(o["seconds"], len(o["tools"]), o["error"], o["checks"]) for o in out], flush=True)

async def main():
    for rep in (1, 2):
        for case in sys.argv[1:] or CASES:
            await run(case, rep)
asyncio.run(main())
