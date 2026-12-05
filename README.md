# Helvox

> A voice agent that walks Swiss residents through administrative procedures at the municipal, cantonal and federal levels. Built on [Apertus](https://huggingface.co/swiss-ai) and ElevenLabs.

**Status:** Hackathon prototype (Public AI / Hack Apertus, December 2026)

---

## The problem

Administrative procedures in Switzerland are split across three levels: **commune, canton and Confederation**. Each level has its own portals, regulations and documents. A resident with a simple question like *"Can I build on this plot?"* has to piece together the answer from cadastral maps, zoning regulations, cantonal law and procedural guides. The information is public, but in practice it's hard to reach.

## The idea

Helvox is a **voice-first AI agent** that answers residents' administrative questions in natural language. Every answer is grounded in official public data and cites its source.

Helvox is designed as a **platform**:
- **Administrations** provide and configure the data and procedures for their territory
- **Residents** use the agent through the [Public AI](https://publicai.co) infrastructure
- **Apertus**, the Swiss open LLM, keeps the reasoning layer open, transparent and sovereign

## Hackathon use case: building on a plot in Lausanne

A resident wants to build a home on a specific plot. Helvox guides them through the project lifecycle:

```
Feasibility study  →  Building permit  →  Financial study  →  Construction
```

**What the agent answers in the hackathon scope:**

- **Technical feasibility**
  - Which zone is my plot in, and what's allowed there?
  - Which public-law restrictions apply (noise, forest distance, natural hazards, building lines)?
  - Roughly how much floor area can I build?
- **Financial feasibility**
  - What's a ballpark construction budget?
  - How much equity do I need, and is the mortgage sustainable for my income?
- **Next steps**
  - Which authority do I contact first, and which procedure applies?

## How it works

```
 Voice in (STT)
      │
      ▼
 ┌─────────────────────────────────────────────────────┐
 │  Apertus agent (tool use)                           │
 │                                                     │
 │  1. Address → coordinates → EGRID (parcel ID)       │
 │  2. RDPPF extract (JSON) → zone + restrictions      │
 │  3. RAG over zoning regulations → applicable rules  │
 │  4. Deterministic calculators → buildable area,     │
 │     cost estimate, financing check                  │
 │  5. RAG over procedure guides → next steps          │
 └─────────────────────────────────────────────────────┘
      │                              │
      ▼                              ▼
 Voice out (TTS)              Summary card on screen
                              (map, figures, sources)
```

**Design principles**
- **Grounded:** every claim links to an official source (RDPPF extract, regulation article, cantonal page).
- **Deterministic numbers:** Python code does the calculations, never the LLM.
- **Voice + screen:** voice for the conversation, a visual card for maps and figures.
- **Modular speech layer:** STT and TTS can be swapped (ElevenLabs for the demo, open-source/sovereign options later).
- **Informative, not binding:** the agent always refers users to the competent authority (the commune) for official decisions.

## Tech stack

- **LLM:** Apertus 1.5 (via Public AI inference)
- **Voice:** ElevenLabs (STT + TTS), behind a swappable interface
- **Backend:** Python
- **Retrieval:** vector store over regulations and procedure guides
- **Frontend:** lightweight web app (voice + summary card + map)

## Getting started

Requirements: [uv](https://docs.astral.sh/uv/) and Node.js 22.12 or later.

```bash
cp .env.template .env   # only if you have no .env yet, then fill in LLM_API_KEY
make install            # Python and npm dependencies
make dev                # API on :8000, web app on http://localhost:5173
```

| Variable | Purpose |
|---|---|
| `LLM_API_KEY` | API key of the Apertus provider (Infomaniak by default) |
| `LLM_BASE_URL`, `LLM_MODEL` | Optional: use another OpenAI-compatible provider |
| `LLM_MODELS` | Optional: other models of the same provider, comma-separated, offered in the model picker of the web app |
| `SKILDER_MCP_URL`, `SKILDER_API_KEY` | Optional: tools from our [Skilder](https://docs.skilder.ai) workspace over MCP. Without them, or if Skilder can't be reached, the agent answers without tools. Check with `PYTHONPATH=src uv run python scripts/test_skilder.py` |
| `SKILDER_ROLE`, `SKILDER_SKILLS` | Optional: the role and skills (separated by `;`) learned for each request. Default: `Land Development Feasibility` with `Swiss parcel and cadastre lookup`. Communal skills are not listed here: a skill of the role named `<Commune> <REGULATION>` (e.g. `Lausanne RPGA`) is learned when the user names the commune or a tool finds the plot in it. A commune is added by publishing such a skill in the role |
| `SKILDER_ALLOW_WRITE` | `true` also gives the agent the skills' write tools. Off by default |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Optional: tracing with Langfuse (cloud or self-hosted). Each message is one trace: the agent, its Apertus calls and the ElevenLabs STT/TTS of that question and answer, with tokens, characters, audio length and cost in USD (prices in `src/backend/pricing.py`). The traces of one conversation share a session. The audio itself is not sent |
| `LANGFUSE_CAPTURE_CONTENT` | Message text is included in traces, so use test data. Set to `false` to mask it |
| `AGOV_ISSUER`, `AGOV_CLIENT_ID`, `AGOV_CLIENT_SECRET`, `AGOV_REDIRECT_URI`, `SESSION_SECRET` | Optional: sign-in with [AGOV](https://www.agov.admin.ch), the Confederation's authentication service (OpenID Connect, code flow with PKCE). `AGOV_ISSUER` is the issuer of the AGOV environment Helvox is registered with; its discovery document is read at the first sign-in. In dev the redirect URI is `http://localhost:5173/api/auth/callback`. `AGOV_REQUIRE_LOGIN=true` restricts chat and voice to signed-in users. The identity stays on the backend: it is never sent to the LLM, ElevenLabs or Langfuse |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | Optional: speech for dictation, voice mode and "read aloud" (`/stt`, `/tts`). Without it the voice buttons are hidden and text chat works as usual |

**API** (interactive docs on http://localhost:8000/docs)

- `GET /health`: status, default model (`llm_model`) and the models a chat may choose (`llm_models`)
- `POST /chat`: `{"messages": [{"role": "user", "content": "..."}], "model": "...", "audience": "citizen"}` (`model` and `audience` optional) returns `{"reply", "sources", "mode"}`. `audience` is `citizen` (default: plain words, short answer, next steps) or `expert` (facts with every reference, analysis, open points; see `agent/prompt_citizen.md` and `agent/prompt_expert.md`). The web app's Particulier / Expert switch sets it. `mode` is `fallback` when the model can't be reached. `tool_calls` lists the Skilder tools the agent called.
- `POST /chat/stream`: same body, answered as Server-Sent Events, which the web app uses. Events: `tool_start` / `tool_end` (each tool call, live), `delta` (a piece of the answer: a step's text is held back for its first 1000 characters, so the reasoning Apertus writes before a tool call is not shown), `reset` (drop the text so far: it was reasoning after all), then `done` with the same JSON as `/chat`. Infomaniak does not parse tool calls when streaming, so the agent reads Apertus' raw `<|tools_prefix|>` syntax itself.
- `GET /apps/resource?uri=ui://…` and `POST /apps/call` (`{"name", "arguments", "session_id"}`): **MCP Apps** (extension `io.modelcontextprotocol/ui`). The backend advertises it to Skilder, so a Skilder tool can come with an interactive view: an App the agent opens with `open_app` (e.g. *Zones de financement*), shown under the answer, or a learned skill's card, shown with its research step. The web app renders each view in a sandboxed iframe (`McpAppView.jsx`, host side of `@modelcontextprotocol/ext-apps`) and these two routes serve the view's page and relay its tool calls (only `app_action` and `learn`) to Skilder. `tool_end` events and `tool_calls` carry the view (`view`). Apps published in the Skilder workspace are offered to the agent within 10 minutes, with no code change
- `POST /stt`: raw audio body (`Content-Type: audio/webm`, `audio/mp4`…) returns `{"text", "language"}`
- `POST /tts`: `{"text": "..."}` returns MP3 audio. URLs and markup are removed before speaking. If it fails, the web app falls back to the browser's own voice

```
src/backend/    FastAPI app (api.py), Apertus client (llm.py), Skilder MCP client (skilder.py), tracing (tracing.py), token prices (pricing.py), agent and prompt (agent/), speech interface + ElevenLabs (speech/)
src/frontend/   React + Vite chat interface with dictation and a full-screen voice mode (VoiceMode.jsx, audio.js)
```

## Roadmap

- [ ] Parcel lookup: address → EGRID → RDPPF extract
- [ ] Zone rules for 2–3 demo parcels in Lausanne
- [ ] Buildable-area and financing calculators
- [ ] RAG over the PGA/MPGA regulations and procedure guides
- [x] Voice loop (STT → agent → TTS)
- [ ] Summary card UI with sources
- [ ] Demo script

**Beyond the hackathon:** more communes and cantons, more use cases (extensions, solar panels, heat pumps), an admin console for administrations to plug in their own data, and FR/DE/IT/RM support.

## Disclaimer

Helvox gives **informative guidance only**. It doesn't replace official advice from the competent authorities, and it creates no rights or obligations. Always check with your commune before starting a project.

## Team

- Anasse El Boudiri
- Jihad Saidi
- Nicolas Corod
- Jonas Canton