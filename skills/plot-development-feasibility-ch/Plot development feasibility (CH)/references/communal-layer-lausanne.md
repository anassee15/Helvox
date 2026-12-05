# Communal layer: Lausanne

Run with the "Lausanne RPGA" skill (`pga_lookup.ts`, `10-tableau-des-zones.md`). Record status, finding, article and date for each line. Article numbers below were checked against the RPGA index (`pga_lookup.ts toc`).

## 0. Which rules are in force? (check first, every time)

| Instrument | Status at last check (Dec 2026) | What to do |
| --- | --- | --- |
| PGA / RPGA 2006 (amended 2010–2014) | In force | Basis of the Lausanne RPGA skill |
| **MPGA** (modification of the RPGA, préavis 2025/31) | Public inquiry spring 2024; **adopted by the communal council on 13.1.2026**; cantonal approval pending at last check | Ask the Service de l'urbanisme whether it is in force; read the modified articles (lausanne.ch, "Lausanne 2030 – MPGA"); it targets open soil, parking, trees, heritage, exemptions and the CCUA |
| PACom (new communal plan) | In preparation: "territoires forains" plan under complementary inquiry in spring 2026; urban territory later | Will replace the PGA and MPGA; check for anticipatory effects (Art. 47–49 LATC) |
| PDCom "Lausanne 2030" | Approved by the canton in December 2024 | Direction for the neighbourhood (binding on authorities only) |
| Reserved zones | E.g. Les Râpes (territoires forains, extended to 2028); block-level zones in the urban area (e.g. Ours–Bugnon–Mathurin-Cordier–Béthusy) | Check the RDPPF and the commune for the plot |
| Special plans (PPA, PQ, PEP, PA) | Many sectors | If the plot is in one, it prevails (RPGA Art. 155); read it instead of the zone rules |
| Tree regulation (LPrPNP) | Draft regulation, préavis 2025/56 | Check adoption status |

## 1. Checklist

| # | Check | RPGA | Reference file (Lausanne RPGA) |
| --- | --- | --- | --- |
| L1 | Binding zone on the plan des zones (not the ARE layer) | Art. 82 and the zone chapter (Art. 83–154a) | 06/07/08, `10-tableau-des-zones.md` |
| L2 | Special plan on the plot? | Art. 155–156 | 09 |
| L3 | Order (contigu / non contigu), IUS where the zone has one, building length | Art. 15–18 + zone articles | 02, 10 |
| L4 | Natural ground, façade height, reference level, roof and attic gabarit, stair and lift cores | Art. 19–24 + zone articles | 02, 10 |
| L5 | Distances to the boundary (zone articles) and between buildings, oblique façades | Art. 27–28 + zone articles | 02, 10 |
| L6 | Roof projections, roof openings, mansard roofs, avant-corps; encroachments on the public domain | Art. 29–32, 43–44 | 02, 03 |
| L7 | Major trees and watercourses (measurement rules) | Art. 25–26 | 02 |
| L8 | Direct view, courtyards, salubrity, rescue-vehicle access, district heating | Art. 33–39 | 03 |
| L9 | Building lines and public domain | Art. 40–49 | 03 |
| L10 | Green spaces, playgrounds, planting, roof-slab landscaping | Art. 50–55 (+ MPGA) | 04 |
| L11 | Tree protection: felling permit, bans, replanting, compensation | Art. 56–60 (+ MPGA, tree regulation) | 04 |
| L12 | Parking: number, location, residents, bikes | Art. 61–68, Annexe 1 (+ MPGA) | 04 |
| L13 | Integration, outdoor works, blind walls, archaeology, classed/inventoried and surveyed objects | Art. 69–73 | 05 |
| L14 | Noise sensitivity level (DS) | Art. 74 | 05 |
| L15 | Ground-floor uses, cafés, petrol stations | Art. 75–78 | 05 |
| L16 | Exemptions, minor exemptions, underground constructions | Art. 79–81 (+ MPGA exemption regime) | 05 |
| L17 | Permit dossier, gabarits (profiles), inquiry panel, fees | Art. 5–8 | 01 |

## 2. Envelope computation (show it)

In the RPGA, most urban zones are governed by **gabarits** (height, distances, length, roof/attic profile), not by an IUS. An IUS is set only in some zones (e.g. zone mixte de faible densité Art. 119, zone d'utilité publique Art. 129) and in special plans. Pick the method that fits the zone.

**Zones with an IUS:**
```
Plot area (land register)                      A   = ____ m2
IUS of the zone (RPGA art. __)                 IUS = ____
Theoretical floor area (as defined in Art. 17) SBP = A x IUS = ____ m2
Existing floor area                            E   = ____ m2
Remaining rights                               R   = SBP - E = ____ m2
```

**Zones governed by gabarits:**
```
Footprint = plot minus boundary distances (zone art.), building lines (Art. 40 ff.),
            forest/water strips, trees to keep, green-space share (Art. 50 ff.)   = ____ m2
Levels    = façade height (zone art., Art. 20-22) / storey height + attic/roof levels (Art. 23) = ____
Gross floor area ~ footprint x levels (minus cores, set-backs)                    = ____ m2
Check length (Art. 18 + zone art.) and distance between buildings (Art. 28)
```

In both cases: name the binding constraint, round down, and say that the MPGA may change parts of these rules.