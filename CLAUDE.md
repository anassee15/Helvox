# CLAUDE.md — Helvox

Voice-first agent that answers Swiss residents' administrative questions, grounded in official public data.
Hackathon use case: **"Can I build on this plot in Lausanne?"** (feasibility → permit → financing → next steps).
See `README.md` for the product pitch. The list of data sources is not settled yet: the team is still choosing them. Use only the sources named in "Domain notes" below, and ask before adding a new one.

## Hackathon context (read this first)

- **Event:** Lausanne Hackathon 2026 (Swiss {ai} Weeks). Track: **Public AI** challenge, also eligible for **Best Use of Apertus**. CHF 1,000 per category.
- **Challenge question:** *"What can you build on public AI infrastructure that you could (or would) never build on a private API?"* Every design choice must help answer it.
- **Hard deadline: Saturday 5 Dec 2026, 14:00 code freeze** (repo submitted). 15:00 science-fair demo at our table. 16:15 pitch: **3 min + 2 min Q&A**.
- Campus is closed 22:00–07:00. Plan for about 15 hours of real work in total.
- **Judging (qualitative, no weights):** technical functionality & reproducibility · UX · **agentic depth** · originality/fun · impact & fit with the challenge objectives. Clean, reproducible code is preferred.

### Priority rule
A working, reliable demo on **2–3 pre-selected Lausanne parcels** beats broad coverage. Before you start any task, ask: *does this show up in the 3-minute demo?* If not, it waits.

## The answer to the challenge (use it consistently in code, UI and pitch)

A commune cannot send citizens' addresses, incomes and mortgage situations to a foreign private LLM API. Helvox works because:
1. **Apertus** is open-weight, Swiss and transparent, so an administration can audit it and self-host it.
2. **Public AI inference** is public-interest infrastructure with no vendor lock-in for a public service.
3. The data is **official open data** (geo.admin, RDPPF, Fedlex, commune regulations), and every answer cites it.
4. It is **multilingual by default** (FR/DE/IT, even Romansh), which is a natural Apertus showcase.

**ElevenLabs is a hackathon convenience, not part of the target architecture.** It will be replaced by an open/sovereign speech stack after the event. So:
- Keep it strictly behind the `speech/` interface (`STT.transcribe(audio) -> text`, `TTS.speak(text) -> audio`). The ElevenLabs Python SDK (`elevenlabs`) may be used.
- Always keep **text input** working: voice must never be a single point of failure.
- Only audio goes to ElevenLabs. Structured personal data (income, address) goes only to Public AI and the official APIs.
- Pitch/Q&A line: "ElevenLabs is only for the demo. The speech layer is pluggable and the reasoning stays on public infrastructure."

## Architecture

```
frontend/  ── voice + text chat, summary card (map, figures, sources)
src/helvox/
  api.py            FastAPI app: /chat (text), /voice (audio in/out), /health
  agent/            Apertus tool-use loop, system prompt, tool schemas
  tools/
    geo.py          address → coordinates → EGRID (geo.admin.ch)
    rdppf.py        EGRID → RDPPF extract (JSON) → zone + restrictions
    regulations.py  retrieval over PGA/MPGA + LATC/RLATC chunks (with article refs)
    procedures.py   retrieval over permit procedure guides (vd.ch, CAMAC)
  calculators/      PURE deterministic Python: buildable area, cost, mortgage
  speech/           STT/TTS interface + ElevenLabs implementation (swappable)
  llm.py            Public AI client (OpenAI-compatible style; check platform.publicai.co/docs)
data/
  raw/              downloaded PDFs/texts (gitignored if large, keep source URLs in a manifest)
  cache/            cached API responses for demo parcels (committed: demo must work offline)
  demo_parcels.json the 2–3 demo parcels with address, EGRID, expected zone
tests/              calculators + tool parsers on cached fixtures
```

This layout is the target; the repo is empty right now. Adjust it, but keep the separation **agent / tools / calculators / speech**.

## Non-negotiable rules

- **The LLM never produces numbers.** Areas, costs, ratios and mortgage checks come from `calculators/`. The LLM only calls them and phrases the result. Every calculator takes explicit inputs and returns `{value, inputs, formula, source}`.
- **Every factual claim carries a source**: RDPPF extract URL, regulation + article number, or cantonal page URL. Tool outputs must include `source` fields so the agent can cite them, and the summary card shows them.
- **Never invent regulation values.** If a zone's coefficient or height limit is not in our data, the agent says it doesn't know and refers the user to the commune.
- **Always end with the disclaimer and the competent authority** (Commune de Lausanne, building permits office). The tool is informative, not binding.
- **Demo resilience:** every external call (geo.admin, RDPPF, Public AI, ElevenLabs) has a timeout and a **cache/fallback for the demo parcels**. The science-fair Wi-Fi will be bad.
- **Secrets** live only in `.env` (gitignored). `.env.template` lists every variable name with an empty value. Never commit keys: the organizers deactivate them after the event, but a leak still has to be reported.

## Domain notes (verify before relying on them)

- **Geocoding:** `api3.geo.admin.ch/rest/services/api/SearchServer` (type=locations). **EGRID:** `identify` on layer `ch.kantone.cadastralwebmap-farbe`. Coordinates are in LV95 (EPSG:2056).
- **RDPPF/ÖREB:** the federal standard web service exposes `/getegrid/json/` and `/extract/json/?EGRID=...`. Confirm the exact Vaud base URL on rdppf.vd.ch first, then cache the extracts.
- **Lausanne zoning:** PGA 2006 + MPGA. Store the rules for the demo zones as **structured JSON with an article reference** (what the calculators use), and also keep the text chunks for retrieval and citation.
- **Mortgage rules of thumb (CH):** at least 20% equity, of which at least 10% "hard" equity (not 2nd pillar). Affordability uses a theoretical rate of about 5% + 1% amortisation + about 1% maintenance, all ≤ 33% of gross income. Keep these as named constants with a source comment.
- **Construction cost:** a ballpark CHF/m³ or CHF/m² range, shown as a range and not a point value. Keep it in one constants file with its source.

## Apertus / agent notes

- **First thing to de-risk:** check that Apertus 1.5 on Public AI handles **tool/function calling** reliably. If it doesn't, fall back to a deterministic pipeline (address → EGRID → RDPPF → rules → calculators) and use Apertus for intent/slot extraction plus the final grounded answer. Keep real multi-step tool use if it works, because it scores on "agentic depth".
- Keep the system prompt in a file (`agent/prompt.md`), not inline. It must enforce: cite sources, no numbers without a calculator, answer in the user's language, add the disclaimer.
- Retrieval: the corpus is small. Prefer local embeddings (multilingual sentence-transformers) or BM25 over a hosted embedding API (sovereignty again). No heavy vector DB needed.
- Use temperature ≈ 0 for tool steps. Log every tool call and its result. This trace makes a great on-screen element for the demo ("watch the agent think").

## Conventions

- Python 3.11+, `uv` for env/deps, FastAPI, httpx, pydantic models for every tool I/O.
- Code, comments and identifiers in English. User-facing text in **French** by default (Lausanne), but the agent answers in the user's language.
- Small commits on `main` with short imperative messages. The team has 4 people, so pull before you push and avoid broad reformatting.
- Tests are worth writing only for `calculators/` and the RDPPF/geo parsers (run on cached fixtures). Don't test the LLM.
- Keep `README.md` runnable: setup, `.env` variables, a one-command start, and the demo script. Reproducibility is judged.

## Commands

- `make install`: Python (`uv sync`) and npm dependencies.
- `make dev`: backend on :8000 and frontend on :5173. `make backend` / `make frontend` start one of them.
- The backend lives in `src/backend/` (imported as `backend`), the frontend in `src/frontend/`.

## Demo checklist (before 14:00 Saturday)

- [ ] 2–3 demo parcels work end-to-end from cache with the network off
- [ ] Text-only mode works (voice is a bonus, not a single point of failure)
- [ ] Summary card: map, zone, restrictions, buildable area, budget range, financing verdict, next step, sources
- [ ] One multilingual moment (e.g. ask in German, get the answer in German)
- [ ] Backup screen recording of the full demo
- [ ] README up to date, `.env.template` complete, no secrets in git history
- [ ] 3-minute pitch: problem → live demo → why public AI (the 4 points above) → what's next for communes
