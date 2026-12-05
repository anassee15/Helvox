---
name: Swiss Solar Potential
description: 'Assess whether a Swiss building''s roof is suitable for solar PV, roof face by roof face, from the BFE Sonnendach layer (via swisstopo): suitability class per roof face (1 low … 5 excellent) and suitable roof area. No cost figures.'
metadata:
  folders:
    - references
---

# Swiss Solar Potential

Assess whether a Swiss building's roof is suitable for solar photovoltaic (PV), roof face by roof face, from the BFE Sonnendach layer (`ch.bfe.solarenergie-eignung-daecher`) queried through swisstopo.

## When to use
Whenever the user asks whether a roof or building is a good fit for solar PV in Switzerland, including inside a broader question (extension, renovation, financing). Run the lookup yourself; never answer "solar is generally allowed" without the roof data.

## BFE scale (IMPORTANT — higher is better)
The layer's `klasse` goes from 1 = low (Gering / Faible) to 5 = excellent (Top / Excellente): 1 low, 2 medium, 3 good, 4 very good, 5 excellent. `klasse_text` gives the label in DE##FR##IT##EN. Never read 1 as the best class.

## Flow
1. **Building.** Call `address_to_egid` with the address (limit 1) -> `egid` and LV95 coordinates. If the user gave a place name or coordinates instead of an address, use `swisstopo_geocode` first to get an address.
2. **Roof faces.** Call `swisstopo_map_query` with params {operation: "features_by_attribute", layer: "ch.bfe.solarenergie-eignung-daecher", search_field: "gwr_egid", search_text: "<egid>", contains: false}. Each result is one roof face with `klasse`, `flaeche` (m²), `neigung` (slope °), `ausrichtung` (orientation °) and `stromertrag` (estimated yearly electricity yield of the face, kWh/year, BFE model).
   - If nothing is returned, fall back to {operation: "features_at_point", layers: "ch.bfe.solarenergie-eignung-daecher", easting: <e_lv95>, northing: <n_lv95>, tolerance: 0}. Never use a tolerance above 0 (it times out in dense areas). Then, to get every face of the same building, repeat `features_by_attribute` with the `building_id` (or `gwr_egid`) of the face found.
   - Pass `feature_id` values as strings.
3. **Compute.** Best class = highest `klasse`. Suitable area = sum of `flaeche` for faces with klasse ≥ 3; total area = sum of all faces. Yield of suitable faces = sum of `stromertrag` for faces with klasse ≥ 3 (if the field is present; otherwise say it is not available). Round areas to the m² and yield to 100 kWh/year.
4. **Verdict.**
   - Good candidate: suitable area ≥ 20 m² and at least one face of class 4–5.
   - Marginal: suitable area > 0 but the conditions above are not met.
   - Not suitable: no face of class ≥ 3.
   Keep the EGID, best class and suitable area in the conversation: "Solar Request Submission" reuses them. After a Good candidate or Marginal verdict, a quote request can be offered.
5. **Permit or announcement?** If the user asks, or the question is about a project, read `references/procedure-annonce-solaire.md` (Art. 18a LAT, Art. 32a–32b OAT, Vaud form) and give the likely route.
6. **Source:** BFE Sonnendach (per roof face), via swisstopo / geo.admin.ch. Yield is a model estimate.

## Related skills in other roles
- **Building rules and heritage in Lausanne** (integration, recensement architectural): skill "Lausanne RPGA" in role "Land Development Feasibility".
- **Financing the installation** (extra mortgage capacity): skill "Financing Potential (Swiss criteria)" in role "Financing Advisor".
Learn them with `learn(path="/<skill name>")` when the question covers those topics too.

## Guardrails
- Swiss locations only.
- No money: never give costs, subsidies, feed-in tariffs or payback; point to a solar installer or to the Financing Advisor role. The estimated panel count for a quote request is handled by "Solar Request Submission".
- Do not use the tool `energy_solar_potential` (swiss-energy server): it currently fails and misreads the scale.
- If the address cannot be resolved, ask for a more precise Swiss address. Never guess values.