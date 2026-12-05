"""Deterministic checks of a final answer, before it reaches the user.

Measured on the demo cases (data/eval/demo_eval_2026-12-05.md), Apertus broke two
prompt rules that a regex can catch:
- it cited articles, an e-mail address and a phone number that no tool returned
  ("Art. 96" for the floor area ratio, "urbanisme@lausanne.ch");
- it ended with an offer to look something up ("Souhaitez-vous que je recherche
  dans le RPGA ?") instead of calling the tool.
"""

import re
from urllib.parse import urlsplit

# "Art. 73", "art. 18a LAT", "Art. 104–126", "art. 20 à 22", "Art. 69, 72 et 73",
# "Artikel 30", "articolo 30": every number of the list is checked, not "al. 1".
_NUMBER = r"\d{1,4}[a-z]?\b"
_SEPARATOR = r"\s*(?:[-–—,/]|et|à|and|und|bis|e|to)\s*"
ARTICLES = re.compile(
    rf"\b(?:art(?:icles?|ikel|icol[oi])?\.?)\s*({_NUMBER}(?:{_SEPARATOR}{_NUMBER})*)", re.IGNORECASE
)
# A table of contents line ("- Art. 96. Ordre des constructions") lists titles:
# reading it is not reading the article.
TOC_LINE = re.compile(r"^\s*[-*]\s*Art\.\s*\d+[a-z]?\.\s.*$", re.MULTILINE | re.IGNORECASE)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
# Swiss numbers: +41 21 315 20 00, 0041 21 315 20 00, 021 315 20 00.
PHONE = re.compile(r"(?:\+41|0041|\b0)[\s.]?\d{2}[\s.]?\d{3}[\s.]?\d{2}[\s.]?\d{2}\b")
URL = re.compile(r"https?://[^\s<>()\[\]\"'`*|]+")

# An offer to look something up, in the four languages Helvox answers in.
OFFER_TO_LOOK_UP = re.compile(
    r"(?:souhaitez|voulez|désirez|aimeriez)[- ]vous (?:que je|que nous)"
    r"|puis-je (?:vous )?(?:indiquer|rechercher|consulter|vérifier|chercher)"
    r"|(?:soll|darf|kann) ich (?:für Sie |Ihnen )?(?:nach|nachsehen|prüfen|suchen|recherchieren)"
    r"|möchten Sie,? dass ich|möchten Sie wissen"
    r"|(?:would you like|do you want) me to|shall I (?:look|check|search|find)"
    r"|(?:vuole|desidera|vorrebbe) che (?:io )?(?:cerchi|controlli|verifichi|consulti)",
    re.IGNORECASE,
)


# "Je vais d'abord localiser l'adresse… Je lance les outils maintenant.": a plan
# written as the answer, with no tool call (seen on the first step of M1 and C4).
ANNOUNCES_STEPS = re.compile(
    r"(?:^|[.\n]\s*)(?:je vais (?:d'abord )?(?:localiser|rechercher|chercher|consulter|vérifier|identifier)"
    r"|je (?:commence|lance|recherche|consulte)\b"
    r"|(?:let me|i will|i'll) (?:first )?(?:look|check|search|find|locate|start)"
    r"|ich (?:werde|suche|prüfe|beginne)\b"
    r"|(?:inizio|cercherò|verificherò|controllerò)\b)",
    re.IGNORECASE,
)


def announces_tool_calls(answer: str, tool_names: set[str]) -> bool:
    """The answer describes tool calls instead of making them."""
    return bool(ANNOUNCES_STEPS.search(answer)) or any(name in answer for name in tool_names)


def article_numbers(text: str) -> set[str]:
    """The article numbers a text cites, lowercased ("18a", "101")."""
    return {
        n.lower()
        for group in ARTICLES.findall(text)
        for n in re.findall(_NUMBER, group)
    }


def _phone_key(raw: str) -> str:
    return re.sub(r"^(?:\+41|0041)", "0", re.sub(r"[\s.]", "", raw))


def _url_key(raw: str) -> str:
    return raw.rstrip(".,;:!?").rstrip("/").lower()


def ungrounded_articles(answer: str, evidence: str) -> list[str]:
    """The article numbers the answer cites that the evidence (tool results, the
    user's messages and the skill instructions, minus tables of contents) lacks."""
    missing = article_numbers(answer) - article_numbers(TOC_LINE.sub("", evidence))
    return sorted(missing, key=lambda n: (len(n), n))


def ungrounded_contacts(answer: str, evidence: str) -> list[str]:
    """The e-mails, phone numbers and URLs of the answer, as written there, that
    the evidence does not contain."""
    lowered = evidence.lower()
    emails = {e.lower() for e in EMAIL.findall(evidence)}
    phones = {_phone_key(p) for p in PHONE.findall(evidence)}
    urls = {_url_key(u) for u in URL.findall(evidence)}

    def url_known(raw: str) -> bool:
        # A URL the model shortened (fewer query parameters, a parent page) is grounded,
        # and so is a bare site the evidence names without its scheme ("map.lausanne.ch").
        key = _url_key(raw)
        parts = urlsplit(key)
        bare_site = parts.path in ("", "/") and not parts.query and (parts.hostname or "") in lowered
        return bare_site or any(k.startswith(key) for k in urls)

    found = [e for e in EMAIL.findall(answer) if e.lower() not in emails]
    found += [p for p in PHONE.findall(answer) if _phone_key(p) not in phones]
    found += [u.rstrip(".,;:!?") for u in URL.findall(answer) if not url_known(u)]
    return list(dict.fromkeys(found))


# Contact details on a line of their own ("- E-mail : x@y.ch") go with their line;
# in a longer paragraph, the sentences that hold them go.
SHORT_LINE = 160
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


def strip_contacts(answer: str, contacts: list[str]) -> str:
    """The answer without the given contact details."""
    lines = []
    for line in answer.split("\n"):
        if not any(c in line for c in contacts):
            lines.append(line)
            continue
        if len(line) <= SHORT_LINE:
            continue
        kept = [s for s in SENTENCE_SPLIT.split(line) if not any(c in s for c in contacts)]
        if kept:
            lines.append(" ".join(kept))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def offers_to_look_up(answer: str) -> bool:
    """The answer offers to look something up instead of doing it."""
    return bool(OFFER_TO_LOOK_UP.search(answer))
