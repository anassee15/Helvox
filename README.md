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

## Data sources

| Domain | Source | Access |
|---|---|---|
| Geocoding, parcel lookup | [geo.admin.ch API](https://api3.geo.admin.ch) (swisstopo) | REST |
| Public-law restrictions on land | [Cadastre RDPPF Vaud](https://www.rdppf.vd.ch) | Web service (PDF/XML/JSON) |
| Cantonal geodata | [Guichet cartographique VD](https://www.vd.ch/territoire-et-construction/cadastre-et-geoinformation) | WMS |
| Lausanne zoning | Plan général d'affectation (PGA 2006) + modification (MPGA), [lausanne.ch](https://www.lausanne.ch) | PDF → RAG |
| Special land-use plans | Lausanne city map portal | Download |
| Building law | LATC / RLATC (Vaud), LAT / OAT ([Fedlex](https://www.fedlex.admin.ch)) | Text → RAG |
| Existing buildings | RegBL/GWR (FSO), RCBat VD | REST / download |
| Solar potential | Sonnendach (SFOE, via geo.admin) | REST |
| Building permits in progress | VD permit layer (public inquiries) | WMS |
| Permit procedure | [vd.ch permits](https://www.vd.ch/territoire-et-construction/permis-de-construire), ACTIS-CAMAC guides | Text → RAG |
| Mortgage rates | SNB data portal, FOH reference rate | Download |
| Construction price index | FSO | Download |
| Energy subsidies | Programme Bâtiments, Canton of Vaud | Text → RAG |
| Open data catalog | [opendata.swiss](https://opendata.swiss) | CKAN API |

## Tech stack

- **LLM:** Apertus 1.5 (via Public AI inference)
- **Voice:** ElevenLabs (STT + TTS), behind a swappable interface
- **Backend:** Python
- **Retrieval:** vector store over regulations and procedure guides
- **Frontend:** lightweight web app (voice + summary card + map)

## Roadmap

- [ ] Parcel lookup: address → EGRID → RDPPF extract
- [ ] Zone rules for 2–3 demo parcels in Lausanne
- [ ] Buildable-area and financing calculators
- [ ] RAG over the PGA/MPGA regulations and procedure guides
- [ ] Voice loop (STT → agent → TTS)
- [ ] Summary card UI with sources
- [ ] Demo script

**Beyond the hackathon:** more communes and cantons, more use cases (extensions, solar panels, heat pumps), an admin console for administrations to plug in their own data, and DE/IT/RM support.

## Disclaimer

Helvox gives **informative guidance only**. It doesn't replace official advice from the competent authorities, and it creates no rights or obligations. Always check with your commune before starting a project.

## Team

- Anasse El Boudiri
- Jihad Saidi
- Nicolas Corod
- Jonas Canton