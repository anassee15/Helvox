---
name: Lausanne RPGA
description: 'Answer questions on the Lausanne building and zoning rules: the Règlement du plan général d''affectation (RPGA, 2006). Covers zones, heights, distances, densities, green spaces, trees, parking, permits and exemptions, with exact article citations. Pairs with the Swiss parcel and cadastre lookup skill.'
metadata:
  folders:
    - data
    - references
---

# Lausanne RPGA: Règlement du plan général d'affectation

Use this skill for any question about what may be built in the commune of Lausanne under the general land-use plan (PGA): zones, building heights, distances to the boundary, lengths, density (IUS), roofs, attics, green spaces, playgrounds, trees, parking, heritage, building-permit formalities, exemptions and special plans.

Source: the RPGA of the Ville de Lausanne, in force since 26 June 2006, with additions of 2010, 2013 and 2014 (Fauvette, Bellerive, La Tuilière). The text is a cleaned OCR extraction of the official PDF. The figures and the zone maps (plan des zones 1:10'000 and the other plans of Art. 3) are not in the text.

## Non-negotiable rules (read first)

1. **Search, do not offer to search.** If a question touches the RPGA, run `pga_lookup.ts` before answering. Never end with "Do you want me to look up…?" when this skill can answer.
2. **Never guess the RPGA zone.** The ARE harmonised zone (`swisstopo_zoning_at`, e.g. "Wohnzonen, code 11") is NOT an RPGA zone: one ARE code covers several RPGA zones (urbaine, forte, moyenne, faible) and special-plan sectors. Pass `--zone` only with an RPGA zone that the user stated or that a tool result names in RPGA terms. Never pass an ARE code or label to the script (it refuses them).
3. **Cite only what you read.** Cite an article ("Art. N al. x") only if its text appeared in a `pga_lookup.ts` result or a reference file read in this answer. No article number from memory, no article taken from a full-text hit without checking it really governs the question.
4. **No invented contacts.** Give an e-mail address, phone number or URL only if it appears in a tool result or in this skill. For the commune, point to the plan des zones (map.lausanne.ch, geo.vd.ch) and to the Service d'urbanisme without inventing details.
5. **Short when the zone is missing.** If the zone is unknown, say so in one sentence, give the hypotheses (below) and the next step. Do not list the whole regulation.

## How to answer

1. **Identify the zone.** If the user gives an address or parcel, use "Swiss parcel and cadastre lookup" for the parcel and EGRID. Then:
   - **RPGA zone known** (stated by the user, or named in RPGA terms by a tool result): use `--zone <zone>` or `zone <zone>`.
   - **RPGA zone unknown** (the usual case: only the ARE code is known): run `pga_lookup.ts hypotheses "<mots>"` (all building zones) or with `--zones moyenne,faible` if the context narrows it. Present each value as "if the parcel is in zone X: … (Art. N)", without picking one. Ask the user for the zone shown on the plan des zones to settle it.
2. **Read only what you need** (routing table below). The script returns full article texts; reference files give whole chapters.
3. **Add the common rules** (Titre III) that apply in every zone: distances, green spaces, trees, parking, safety.
4. **Special plans (Art. 155): always mention.** A sector covered by a plan spécial d'affectation (PPA, PQ, PEP, cantonal plan) follows that plan; the RPGA applies only to what it does not cover. This skill cannot tell whether a parcel is in such a sector: say so whenever the zone was not confirmed on the plan des zones, and never present RPGA figures as certain in that case.
5. **Heritage (Art. 69–73): check for any transformation.** For roof conversions (combles, attique), raising, extension, demolition or façade work, run `pga_lookup.ts article 69 72 73 --no-refs` and say: if the building is in the recensement architectural (or an inventory or classified object), the works need a préavis of the délégué communal à la protection du patrimoine bâti and the Municipalité may restrict them (Art. 73); classified or inventoried objects need cantonal authorisation (Art. 72). This skill does not hold the recensement list: tell the user to check the building's note on the cantonal recensement architectural (geo.vd.ch).
6. **Check the MPGA** (see Cautions) for any article you quote on green spaces, trees, parking, heritage or exemptions.
7. **Cite the article and alinéa** for every rule, e.g. "Art. 101 al. 1". Quote short passages in French; explain in the user's language.

For a full feasibility study of a plot, this skill is the communal layer of "Plot development feasibility (CH)", after "Federal planning law (CH)" and "Vaud cantonal planning law (LATC, PDCn)".

## Related skills in other roles

- **Solar panels on the roof:** skill "Swiss Solar Potential" (role "Solar Advisor") gives the roof suitability from BFE Sonnendach. The RPGA side is integration (Art. 69) and heritage (Art. 72–73); federal law (Art. 18a LAT, Art. 32a–32b OAT) usually makes solar on roofs a simple announcement outside protected objects.
- **Financing the project:** skill "Financing Potential (Swiss criteria)" (role "Financing Advisor").
Learn them with `learn(path="/<skill name>")` when the question covers those topics too, and answer every part of a multi-part question.

## Routing table: which reference to open

| Question about… | Open |
| --- | --- |
| Quick numbers for a zone (height, length, distance, IUS, roof gabarit) | `references/10-tableau-des-zones.md` (index only; confirm with the article text) |
| Purpose of the PGA, planning instruments, plans in the dossier, territory covered (Art. 1–4); permit application dossier, gabarits, enquête publique, fees, construction site rules (Art. 5–14) | `references/01-dispositions-generales-et-formalites.md` |
| How things are measured: ordre contigu or non contigu, IUS, length, natural ground, façade height, reference level, roof and attic gabarit, major trees, watercourses, oblique façades, distance between buildings, roof projections, dormers, mansard roofs, avant-corps (Art. 15–32) | `references/02-definitions-et-methodes-de-calcul.md` |
| Direct view, courtyards, salubrity, fire-brigade access, flues, district heating (Art. 33–39); building lines and public domain, encroachments (balconies, canopies, insulation, awnings), constructions à bien plaire, anchors, damage (Art. 40–49) | `references/03-securite-salubrite-et-domaine-public.md` |
| Green spaces, playgrounds, planting (Art. 50–55); tree protection, felling, replanting, compensation (Art. 56–60); parking places, parking sectors, two-wheelers (Art. 61–68); Annexe 1 parking ratios | `references/04-espaces-verts-arbres-stationnement.md` |
| Integration and aesthetics, heritage inventory, archaeology (Art. 69–73); noise sensitivity levels (Art. 74); ground-floor shops, cafés and bars, petrol stations and drive-ins (Art. 75–78); exemptions and underground constructions (Art. 79–81) | `references/05-esthetique-bruit-commerces-derogations.md` |
| List of zones (Art. 82); Centre historique (Art. 83–94); Zone urbaine (Art. 95–103) | `references/06-zones-centre-historique-et-urbaine.md` |
| Zones mixtes of high, medium and low density (Art. 104–126) | `references/07-zones-mixtes.md` |
| Zone d'utilité publique, ferroviaire, parks, sports, lake shore, forest, protected natural zone (Art. 127–154a) | `references/08-zones-speciales.md` |
| Special plans and their precedence, abrogations, deleted building lines, approvals and amendments, list of figures, correspondence of old RPE/RC articles to RPGA articles (Art. 155–160, Annexes 2–4) | `references/09-plans-speciaux-dispositions-finales-annexes.md` |
| Definitions (attique, avant-corps, comble, corniche, CUS/IUS, limite des constructions, terrain naturel…) | `references/11-glossaire.md` |
| A figure (Fig. 1–9), the original layout, or a passage the OCR may have garbled | the PDF asset `PGA_reglement.pdf` |

## Navigator script

`pga_lookup.ts` searches the full article index (`data/articles.json`) without loading the reference files. Run it with `execute_script`:

- `/Lausanne RPGA/pga_lookup.ts article 101` returns the full text of one or more articles (`article 15 16 28`) plus the articles they cite.
- `/Lausanne RPGA/pga_lookup.ts search "hauteur façades"` returns matching articles, best match first. Add `--zone <zone>` (`centre`, `urbaine`, `forte`, `moyenne`, `faible`, `utilite`, `ferroviaire`, `parcs`, `sport`, `rives`, `foret`, `naturelle`) only when the RPGA zone is known. A full-text hit is not necessarily applicable: check it before citing.
- `/Lausanne RPGA/pga_lookup.ts hypotheses "gabarit toitures attiques"` gives, when the zone is unknown, the best article for each building zone plus the common rules. Restrict with `--zones moyenne,faible`.
- `/Lausanne RPGA/pga_lookup.ts zone faible` lists the zone's articles in full.
- `/Lausanne RPGA/pga_lookup.ts toc` lists every article with its chapter and reference file.

If the script answers "REFUS" (an ARE code was passed as a zone), follow the steps it gives; do not retry with a zone you picked yourself.

## Cautions

- **MPGA (modification of the RPGA).** The communal council adopted the MPGA (préavis 2025/31) on 13 January 2026; at last check (December 2026) it was awaiting cantonal approval. It amends the 2006 text on open soil and green spaces, parking, tree protection, heritage, permit dossier contents and the exemption regime. **This skill holds the 2006 text without the MPGA.** Before quoting a figure in those areas, check on lausanne.ch ("Lausanne 2030 – MPGA") or with the Service d'urbanisme whether the MPGA is in force and what the amended article says; a plan adopted but not yet approved can already weigh on permits (Art. 47–49 LATC).
- **PACom.** The PGA (with the MPGA) will be replaced by the new plan d'affectation communal (PACom), starting with the territoires forains (complementary inquiry in spring 2026). Reserved zones apply meanwhile in some sectors (e.g. Les Râpes).
- **The Municipalité keeps wide discretion.** Many rules say "la Municipalité peut…": exemptions (Art. 79–81), reference levels, integration, heritage. Present these as possibilities, never as rights.
- **Hierarchy:** a special plan prevails over the RPGA (Art. 155). Cantonal and federal law (LATC, RLATC, forest, noise, heritage) are reserved (Art. 160).
- **Not legal advice.** Give the rule and its source; leave the decision on a specific permit to the authority or a professional.