---
name: Plot development feasibility (CH)
description: 'Assess whether and how a Swiss plot can be developed (valorisation foncière): parcel lookup, then federal, cantonal and communal checks, buildable envelope, scenarios, risks and a go/no-go note.'
metadata:
  folders:
    - references
---

# Plot development feasibility (CH)

Use this skill when someone asks whether a plot in Switzerland can be developed or made more valuable: build on vacant land, add floors, extend, demolish and rebuild, change use, or seek a plan change. It runs the three legal levels in order and ends with a feasibility note.

**Quick read by default:** unless the user explicitly asks for a full study or feasibility note, ask no intake questions, state your assumptions, and cover only the key points: parcel and zone, the 2–3 main restrictions (with act and article), the development potential and a verdict (go / go with conditions / no-go). Run the full study (steps 0–7) only on request.

The skill orchestrates the others in the role:

| Step | Skill |
| --- | --- |
| Parcel identity | "Swiss parcel and cadastre lookup" |
| Federal layer | "Federal planning law (CH)" |
| Cantonal layer | "Vaud cantonal planning law (LATC, PDCn)" (Vaud only so far) |
| Communal layer | "Lausanne RPGA" (Lausanne only so far) |

## Step 0: intake (full study only; ask only what is missing)

1. The plot: address, parcel number or EGRID, commune.
2. What is on it today: vacant, built (year, use), **rented housing?** (decisive in Vaud).
3. The intended project or the question ("what can I build?", "can I add two floors?", "is it worth buying at X?").
4. Who would own or buy it (Swiss, EU resident, foreign-controlled company: Lex Koller).
5. Documents available: land register extract, RDPPF extract, plans, leases, prior permits.

## Step 1: identify the parcel

Use "Swiss parcel and cadastre lookup": parcel number, EGRID, commune, ARE zone (indicative only), altitude, map link, approximate area (state that it is approximate; use the surveyed area from the land register when available). Point to the official RDPPF extract (oereb.cadastre.ch or geo.vd.ch) for the binding restrictions.

## Step 2: federal layer

Learn "Federal planning law (CH)" and run its checklist F1–F19 (`references/10-checklist-federale.md`). Stop and report early if F1 is red (outside the building zone): only Art. 24 ff. LAT then applies.

## Step 3: cantonal layer

If the plot is in Vaud, learn "Vaud cantonal planning law (LATC, PDCn)" and run C1–C19 (`references/10-checklist-cantonale.md`). For another canton, say there is no cantonal skill yet, apply the same structure (plans in force and in preparation, permit route, added-value tax, housing protection, heritage, forest distance, energy, fire) from the canton's own law, and flag the gaps.

## Step 4: communal layer

If the plot is in Lausanne, learn "Lausanne RPGA" and run the communal checklist in this skill's `references/communal-layer-lausanne.md` (L1–L17, mapped to RPGA articles). Elsewhere, ask for the communal plan and regulation, or state that the communal level is not covered.

**Lausanne caution:** the "Lausanne RPGA" skill holds the 2006 text (amended to 2014). The **modification of the RPGA (MPGA, préavis 2025/31) was adopted by the communal council on 13.1.2026** and was awaiting cantonal approval at last check; once in force it changes rules on open soil, parking, trees, heritage and exemptions, and it may already weigh on permits (Art. 47–49 LATC). Always check its status and text with the Service de l'urbanisme before giving figures.

## Step 5: buildable envelope

1. **Theoretical capacity** from the communal rules. Two methods, depending on the zone: where the zone or special plan sets an **IUS**, floor area = IUS × plot area (as the regulation defines it); where the zone is governed by **gabarits** (most of Lausanne's urban zones), footprint after distances × number of levels allowed by the façade height and roof/attic profile. `references/communal-layer-lausanne.md` has both worksheets.
2. **Deduct** the areas the federal and cantonal layers take away: forest strip (10 m+), water space, building lines (communal, cantonal, rail, national road), trees to keep, noise-exposed façades, hazard areas.
3. **Compare** with what exists: remaining rights (droits à bâtir résiduels) = allowed − existing.
4. Show the computation with each figure's article. Round down and call it an estimate; a real envelope needs an architect's volume study (étude de capacité).

## Step 6: scenarios

Assess only the relevant ones:

| Scenario | Key questions |
| --- | --- |
| A. Keep and renovate | Art. 80 LATC (non-conforming buildings), LPPPL renovation, energy law |
| B. Raise (surélévation) or extend | Remaining rights, height, heritage note, structure, LPPPL if rented |
| C. Demolish and rebuild | Heritage note and ISOS, LPPPL demolition, tree rules, full envelope |
| D. Change of use | Zone purpose (Art. 22 LAT), LPPPL change of use, parking |
| E. Plan change (special plan) | PDCn/PDCom direction, Art. 35 LATC owner participation, added-value tax 20%, 3–6+ years |

For each: legally possible? (yes / conditional / no), authorisations needed, realistic timeline, value effects (taxes, LUP share, rent control, costs from studies).

## Step 7: the note (full study only)

Use the template `references/10-feasibility-note-template.md`: summary verdict (go / go with conditions / no-go), show-stoppers, the three layers, envelope, scenarios, studies to order, next steps, sources with dates.

## Rules

- **Hierarchy:** federal law prevails over cantonal, cantonal over communal; a special plan prevails over the general plan for what it covers; when two rules apply, the stricter one usually governs.
- **In force vs in preparation:** always distinguish them and say which you used.
- **Discretion:** many rules are "may" (exemptions, integration, derogations): never present them as rights.
- **Cite** every rule with act and article; give the date of every data source.
- **Not legal advice:** the result is a preliminary assessment; the commune (pre-application meeting, demande préalable), a lawyer or an architect should confirm before any commitment. Never guess values.