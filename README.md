<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="src/frontend/src/assets/logo-dark.png">
    <img src="src/frontend/src/assets/logo-light.png" alt="Helvox" width="280">
  </picture>
</p>

<p align="center">
  <strong>The agentic public counter. Sovereign, Swiss-hosted, built on Swiss technology.</strong><br>
  One voice and text interlocutor between residents and their authorities, which every administrative department keeps up to date itself.
</p>

<p align="center">
  <img alt="Apertus 1.5" src="https://img.shields.io/badge/LLM-Apertus%201.5-d52b1e">
  <img alt="Public AI" src="https://img.shields.io/badge/infra-Public%20AI-222">
  <img alt="Python 3.11+" src="https://img.shields.io/badge/python-3.11%2B-3776ab">
  <img alt="React + Vite" src="https://img.shields.io/badge/frontend-React%20%2B%20Vite-646cff">
  <img alt="License: Apache 2.0" src="https://img.shields.io/badge/license-Apache%202.0-blue">
  <img alt="Status: hackathon prototype" src="https://img.shields.io/badge/status-hackathon%20prototype-orange">
</p>

---

> *"I'm moving to Lausanne, what do I need to do?"* · *"Can I build on this plot?"* · *"Which office handles my request?"*
>
> Today, each question means finding the right portal, the right document and the right office, across the commune, the canton and the Confederation.
> **With Helvox, residents talk to one counter. It understands the request, routes it to the competent service, does the lookups itself, answers with sources, and walks them through the procedure.**

Helvox is not a chatbot on top of a FAQ. It is an **agentic counter (guichet agentique)**:

- **For residents**, it is one front door to every public service of the commune, the canton and the Confederation. It acts on their behalf: it queries the official registers, reads the regulations, and tells them exactly what to do next and who handles it.
- **For authorities**, it is a counter that never closes, speaks every national language, and answers with *their* rules and *their* processes.
- **For each administrative department**, it is a place to publish and maintain its own content, procedures and tools, without writing code or waiting for an IT project.
- **For everyone**, it is **100% sovereign**: Swiss open model, Swiss hosting, Swiss federal identity, official Swiss data.

Built at the **Lausanne Hackathon 2026 (Swiss {ai} Weeks)** for the **Public AI** challenge:
*"What can you build on public AI infrastructure that you could never build on a private API?"*

## Table of contents

- [Why Helvox](#why-helvox)
- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [For administrations: run your own counter](#for-administrations-run-your-own-counter)
- [Sovereign by design](#sovereign-by-design)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [API](#api)
- [Project structure](#project-structure)
- [Roadmap](#roadmap)
- [Contributors](#contributors)
- [Disclaimer](#disclaimer) · [License](#license)

## Why Helvox

In Switzerland, a single procedure is spread across **three levels**: the Confederation (registers, federal maps), the canton (law, procedures) and the commune (local regulations, offices). The information is public, but residents have to know which portal, which document and which office. Administrations, in turn, answer the same questions again and again at the counter and on the phone.

| Stakeholder | What Helvox changes |
|---|---|
| **Residents** | One interlocutor instead of a dozen portals. Ask in your own words and language, by voice or text. Helvox does the lookups, gives the figures that matter with their source, and guides you step by step through the procedure, up to the right office. |
| **Professionals** (fiduciaries, architects, notaries, social workers…) | An **Expert** mode: every fact with its reference (register, law, regulation article), an analysis and the open points to check. |
| **Administrative departments** | They plug their service into the counter with a **plugin** (knowledge and processes, connectors to their systems, permissions) and maintain it themselves. Their rules are applied the same way for everyone, in every national language, at any hour. |
| **Authorities** | Fewer repetitive requests, better-prepared files, and a public service that stays under their control: open model, Swiss hosting, no foreign vendor lock-in. |

Helvox is meant to sit **in front of every public service**: one counter that takes any request and relays it to the department in charge. Each new service is a plugin that department publishes, not a new app.

> **Hackathon demo:** we showcase the counter on one service, building feasibility in Lausanne (plot, zone, communal rules, next steps for the permit). It is an example of a department's plugin, not the scope of the product.

## What it does

- 🎙️ **Voice or text.** Talk in a full-screen voice mode, dictate, or just type. Text always works, so voice is never a single point of failure.
- 🧭 **Routes to the right service.** The agent works out which department and which procedure the request concerns, and loads that department's plugin on the fly.
- 🔎 **Does the lookups itself.** It queries official registers and sources through the department's tools, and never asks residents for data it can find (in the demo: it turns an address into a plot and its zone, without asking for a parcel number).
- 📜 **Applies the department's own rules.** It searches the regulations and procedures each department publishes (in the demo: Lausanne's zoning regulation, RPGA) and quotes the applicable articles.
- 🔗 **Cites every fact.** Each figure comes from a tool result, with its URL or its regulation and article number. The model never invents a value.
- 👀 **Shows its work.** Each tool call appears live in plain words ("Looking up the address", "Searching the municipal regulations") while the agent thinks.
- 🧩 **Interactive views.** A plugin can ship its own interactive view (MCP Apps), shown under the answer: a map of the address, a financing simulator…
- 👥 **Two audiences.** *Particulier* (short, everyday words, next steps) or *Expert* (full references and open points).
- 🌍 **Multilingual by default.** Ask in French, German, Italian or English, get the answer in the same language.
- 🔐 **Sign in with AGOV**, the Confederation's login service (with a demo mode for the hackathon).
- ⚖️ **Always ends with the competent authority**: the information is indicative, and the office in charge decides.

## How it works

### User flow

```mermaid
flowchart LR
    A["🗣️ Resident asks<br/>by voice or text,<br/>in any national language"] --> B["🧭 Apertus agent<br/>identifies the service<br/>and the procedure"]
    B --> C["🏛️ Loads that<br/>department's plugin"]
    C --> D["🔎 Queries its systems,<br/>registers & rules"]
    D --> E["✅ Answer<br/>sources + next steps<br/>+ office in charge"]
    E --> F["🔊 Read aloud<br/>or on screen"]
```

### Key components

```mermaid
flowchart TB
    subgraph Client["Web app (React + Vite)"]
        UI["Chat · Voice mode · Particulier / Expert switch<br/>live tool trace · local history"]
    end

    subgraph Backend["Backend (FastAPI)"]
        API["/chat/stream · /stt · /tts · /auth"]
        AGENT["Agent loop<br/>system prompts · tool calls · streaming"]
        SPEECH["Speech interface<br/>STT / TTS (swappable)"]
        AUTH["AGOV sign-in<br/>(OIDC + PKCE)"]
    end

    subgraph Public["Swiss sovereign infrastructure"]
        LLM["Apertus 1.5<br/>Swiss open LLM<br/>hosted in Switzerland"]
        SKILDER["Skilder orchestrator (MCP)<br/>one plugin per department:<br/>skills · connectors · permissions"]
        GEO["Department systems<br/>registers · open data · regulations"]
    end

    UI <--> API
    API --> AGENT
    API --> SPEECH
    API --> AUTH
    AGENT <--> LLM
    AGENT <--> SKILDER
    SKILDER --> GEO
    SPEECH -. "demo only" .-> EL["ElevenLabs"]
```

| Component | Role |
|---|---|
| **Apertus 1.5** | The Swiss open-weight LLM. It reasons, picks the tools and writes the answer. Reached through any OpenAI-compatible host (Infomaniak by default, Public AI or self-hosted) with no code change. |
| **Skilder orchestrator (MCP)** | Hosts **one plugin per department**: skills (knowledge, processes), connectors (integration with its systems and registers) and permissions (who may read or do what). The agent loads a plugin only when the request needs it. A new service joins by publishing its plugin: no Helvox code change. In the demo: a federal parcel lookup (swisstopo) and Lausanne's zoning regulation (`Lausanne RPGA`). |
| **Agent loop** | Runs the tool calls, enforces the rules (cite sources, no number that is not in a tool result, answer in the user's language, end with the disclaimer) and streams each step to the UI. |
| **Speech layer** | `STT.transcribe(audio) → text` and `TTS.speak(text) → audio`. ElevenLabs for the demo, replaceable by an open speech stack. Only audio goes there. |
| **AGOV sign-in** | Swiss federal login. The user's identity stays on the backend: it is never sent to the LLM, the speech provider or the tracing. |
| **Langfuse tracing** (optional) | One trace per question: tool calls, tokens, audio length and cost. |

## For administrations: run your own counter

Helvox separates **the counter** (the agent, the interface, the voice) from **the services** (what each department knows, does and gives access to). Each department plugs into the counter with a **plugin**, orchestrated by [Skilder](https://docs.skilder.ai):

| A plugin bundles | What it is | Example (demo) |
|---|---|---|
| **Skills** | The department's knowledge and processes: instructions, reference documents, procedures, scripts | Lausanne's zoning regulation (RPGA) and how to apply it |
| **Connectors** | Integration with the department's systems and registers: read data, and later act in them | Federal parcel and zoning lookup (swisstopo, cadastre) |
| **Permissions** | Who may use what: which roles see which plugins, which tools are read-only, which actions are allowed | Read-only access, write tools disabled |

**Skilder is the orchestrator.** It hosts the plugins, exposes them to the agent over MCP, scopes them by role and permission, and lets Helvox load only the plugins a request needs.

```mermaid
flowchart LR
    subgraph Departments["Administrative departments maintain their plugin"]
        D1["🏗️ Urban planning<br/>rules · permit process<br/>· cadastre connector<br/>(hackathon demo)"]
        D2["👥 Residents' office<br/>procedures · register<br/>connector"]
        D3["🧾 Taxes, social services,<br/>schools, waste…"]
    end
    subgraph Orchestrator["Skilder orchestrator"]
        W["skills + connectors<br/>+ permissions<br/>scoped by role"]
    end
    Departments --> W
    W <-->|MCP| H["Helvox agentic counter"]
    H <--> R["Residents & professionals"]
    W <--> S[("Department systems<br/>& registers")]
```

- **No code change to add a service, a procedure or a commune.** A department publishes its plugin and Helvox loads it as soon as a request concerns it. In the demo, a commune joins the building service by publishing a skill named `<Commune> <REGULATION>` (e.g. `Lausanne RPGA`).
- **Departments stay the owners.** When a regulation, a process or a system changes, the department updates its plugin and the counter follows from the next question on.
- **Integrated, not just informative.** Connectors let the counter read from the department's own systems, and, where the department allows it, act in them.
- **Permissions under the department's control.** Each plugin decides what the agent may read and do. Write actions are off unless explicitly enabled (`SKILDER_ALLOW_WRITE`).
- **Rules apply to everyone the same way.** The agent may only state figures returned by a department's tool, and must cite them.

## Sovereign by design

An administration cannot send its residents' identity, address, family situation and finances to a foreign private AI API. Helvox is built so that it never has to.

| Layer | Swiss technology | Why it matters |
|---|---|---|
| **Language model** | [Apertus](https://www.swiss-ai.org/apertus), the open-weight LLM of the Swiss AI Initiative (EPFL, ETH Zurich, CSCS) | Open weights, open training data, auditable. An administration can host it itself. |
| **Inference** | [Infomaniak](https://www.infomaniak.com) (Swiss cloud, data centres in Switzerland) or [Public AI](https://publicai.co); any OpenAI-compatible host, including self-hosted | Public-interest infrastructure, no vendor lock-in: switching host is one environment variable. |
| **Capability orchestration** | [Skilder](https://skilder.ai): installable on-premise, or in its cloud version hosted at Infomaniak in Switzerland | The departments' plugins (skills, connectors to their systems, permissions) stay on infrastructure the administration chooses: its own servers or a Swiss cloud. |
| **Identity** | [AGOV](https://www.agov.admin.ch), the Confederation's login service | Residents sign in with their federal account. Their identity stays on the backend and is never sent to the model, speech or tracing. |
| **Data** | swisstopo / geo.admin.ch, cadastre, communal regulations | Official open data only, and every answer cites it. |
| **Languages** | Apertus is trained on 1,000+ languages, including Swiss German and Romansh | French, German, Italian and Romansh by default, for every resident. |
| **Observability** | Langfuse, self-hostable | Tracing can run on the administration's own servers. |

> **Honest note on speech.** For the hackathon demo, speech-to-text and text-to-speech use ElevenLabs. It sits behind a pluggable interface (`STT.transcribe`, `TTS.speak`), receives only audio, and is the one component to replace by an open, Swiss-hosted speech stack. Text mode works without it.

## Quick start

**Requirements:** [uv](https://docs.astral.sh/uv/) and Node.js 22.12 or later.

```bash
git clone <this repo> && cd Helvox
cp .env.template .env   # then fill in LLM_API_KEY (and SKILDER_* for the tools)
make install            # Python and npm dependencies
make dev                # API on :8000, web app on http://localhost:5173
```

Open http://localhost:5173, choose **Continue in demo mode**, and try:

> *Est-ce que je peux construire une maison au Chemin des Fleurettes 1 à Lausanne ?*
>
> *Kann ich auf dieser Parzelle in Lausanne ein Haus bauen?*

Without `SKILDER_*` the agent still answers, but without tools. Without `ELEVENLABS_*` the voice buttons are hidden and text chat works as usual.

Check each external service on its own:

```bash
PYTHONPATH=src uv run python scripts/test_infomaniak.py   # Apertus
PYTHONPATH=src uv run python scripts/test_skilder.py      # Skilder tools
PYTHONPATH=src uv run python scripts/test_elevenlabs.py   # speech
```

## Configuration

All variables are listed with empty values in [`.env.template`](.env.template). Only `LLM_API_KEY` is required.

| Variable | Purpose |
|---|---|
| `LLM_API_KEY` | API key of the Apertus provider (Infomaniak by default). |
| `LLM_BASE_URL`, `LLM_MODEL` | Optional: another OpenAI-compatible provider (Public AI, self-hosted). |
| `LLM_MODELS` | Optional: other models of the same provider, comma-separated, offered in the web app's model picker. |
| `SKILDER_MCP_URL`, `SKILDER_API_KEY` | Optional: the tools of our [Skilder](https://docs.skilder.ai) workspace over MCP. If Skilder can't be reached, the agent answers without tools. |
| `SKILDER_ROLE`, `SKILDER_SKILLS` | Optional: role and skills (separated by `;`) learned for each request. Default: `Land Development Feasibility` with `Swiss parcel and cadastre lookup`. Communal skills (`<Commune> <REGULATION>`) are learned automatically once the plot's commune is known. |
| `SKILDER_ALLOW_WRITE` | `true` also gives the agent the skills' write tools. Off by default. |
| `ELEVENLABS_API_KEY`, `ELEVENLABS_VOICE_ID` | Optional: dictation, voice mode and "read aloud". |
| `LANGFUSE_PUBLIC_KEY`, `LANGFUSE_SECRET_KEY`, `LANGFUSE_BASE_URL` | Optional: tracing with Langfuse. Each message is one trace with tokens, audio length and cost in USD (prices in `src/backend/pricing.py`). Audio is not sent. |
| `LANGFUSE_CAPTURE_CONTENT` | Message text is included in traces, so use test data. `false` masks it. |
| `AGOV_ISSUER`, `AGOV_CLIENT_ID`, `AGOV_CLIENT_SECRET`, `AGOV_REDIRECT_URI`, `SESSION_SECRET` | Optional: sign-in with [AGOV](https://www.agov.admin.ch) (OpenID Connect, code flow with PKCE). In dev the redirect URI is `http://localhost:5173/api/auth/callback`. `AGOV_REQUIRE_LOGIN=true` restricts chat and voice to signed-in users. |

Secrets live only in `.env`, which is gitignored.

## API

Interactive docs at http://localhost:8000/docs.

| Endpoint | Description |
|---|---|
| `GET /health` | Status, default model (`llm_model`) and the models a chat may choose (`llm_models`). |
| `POST /chat` | `{"messages": [{"role": "user", "content": "..."}], "model": "...", "audience": "citizen"}` returns `{"reply", "sources", "mode", "tool_calls"}`. `audience` is `citizen` (default) or `expert`. `mode` is `fallback` when the model can't be reached. |
| `POST /chat/stream` | Same body, answered as Server-Sent Events: `tool_start` / `tool_end` for each tool call, `delta` for answer text, `reset` to drop text that turned out to be reasoning, then `done` with the same JSON as `/chat`. |
| `GET /apps/resource?uri=ui://…`, `POST /apps/call` | **MCP Apps** (`io.modelcontextprotocol/ui`): serve a plugin's interactive view and relay its tool calls (only `app_action` and `learn`) to Skilder. The web app renders each view in a sandboxed iframe (`McpAppView.jsx`). `tool_end` events and `tool_calls` carry the view. Apps published in the Skilder workspace are offered to the agent within 10 minutes, with no code change. |
| `POST /stt` | Raw audio body (`audio/webm`, `audio/mp4`…) returns `{"text", "language"}`. |
| `POST /tts` | `{"text": "..."}` returns MP3 audio. If it fails, the web app falls back to the browser's own voice. |

<details>
<summary>Implementation note: tool calls while streaming</summary>

Infomaniak does not parse tool calls when streaming, so the agent reads Apertus' raw `<|tools_prefix|>` syntax itself. A step's text is held back for its first 1000 characters, so the reasoning Apertus writes before a tool call is not shown to the user.
</details>

## Project structure

```
src/backend/            FastAPI backend (imported as `backend`)
  api.py                routes: /health, /chat, /chat/stream, /stt, /tts
  agent/                agent loop and system prompts (citizen, expert, tools…)
  llm.py                Apertus client (OpenAI-compatible)
  skilder.py            Skilder MCP client: turns skills into native tools
  speech/               STT/TTS interface + ElevenLabs implementation
  auth.py               AGOV sign-in (OIDC)
  tracing.py, pricing.py  Langfuse traces and token prices
src/frontend/           React + Vite web app: chat, voice mode, tool trace, MCP App views, history
skills/                 source of the plugins published in Skilder (demo services):
  swiss-parcel-and-cadastre-lookup/    address → plot → zone (swisstopo connector)
  lausanne-rpga/                       Lausanne's zoning regulation and search script
  plot-development-feasibility-ch/     feasibility workflow and note template
  financing-potential-swiss-criteria/  financing calculators + simulator view
  swiss-solar-potential/               roof solar suitability (BFE Sonnendach)
scripts/                connectivity checks for each external service, demo evaluation
docs/architecture.html  architecture overview
```

## Roadmap

- [x] Voice loop (STT → agent → TTS) with a text fallback
- [x] Plugins loaded on demand, per department and per commune, orchestrated by Skilder over MCP
- [x] Demo service: parcel lookup from an address (swisstopo, cadastre, zone)
- [x] Demo service: Lausanne's zoning regulation (RPGA) as a skill
- [x] Live tool trace and Particulier / Expert modes
- [x] AGOV sign-in with a demo mode
- [x] Demo service: financing potential under Swiss criteria, with an interactive simulator
- [x] Demo service: roof solar potential
- [x] Interactive plugin views (MCP Apps)
- [ ] Demo service: buildable-area calculator
- [ ] Public-law restrictions (RDPPF) for canton Vaud
- [ ] Summary card with map, figures and sources

**Towards a full agentic counter:**

- [ ] Open, Swiss-hosted speech stack instead of ElevenLabs (100% sovereign end to end)
- [ ] Self-hosted Apertus deployment recipe for a commune or a canton
- [ ] Agent actions with the resident's consent: fill in a form, book an appointment, hand over a complete request to the right office
- [ ] Hand-off to a civil servant with the full conversation and sources
- [ ] More departments (residents' office, taxes, social services, schools…), each publishing its own plugin with connectors to its systems
- [ ] More communes and cantons, and federal services
- [ ] A simple editor for departments to maintain their content and processes

## Contributors

Built during the Lausanne Hackathon 2026 by:

- **Anasse El Boudiri**
- **Jihad Saidi**
- **Nicolas Corod**
- **Jonas Canton**

Thanks to the organisers of the Lausanne Hackathon 2026, the [Swiss AI Initiative](https://www.swiss-ai.org) for Apertus, and [Public AI](https://publicai.co).

## Disclaimer

Helvox gives **informative guidance only**. It does not replace official advice from the competent authorities and creates no rights or obligations. Always check with the office in charge before taking a decision.

## License

[Apache 2.0](LICENSE)
