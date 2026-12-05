---
name: Swiss parcel and cadastre lookup
description: 'Look up a Swiss land parcel from an address or coordinates: parcel number, EGRID, municipality, harmonised building zone, altitude and, where supported, the ÖREB/RDPPF restrictions. Uses the swisstopo MCP server (geo.admin.ch, open data).'
---

# Swiss parcel and cadastre lookup

Use this skill when someone asks about a plot of land in Switzerland: which parcel is at an address, its EGRID or parcel number, its building zone, municipality or altitude, or the public-law restrictions on it.

## Workflow

1. **Get coordinates.**
   - From an address or place: `swisstopo_geocode`.
   - From coordinates in LV95 (EPSG:2056): pass them as easting/northing, or convert with `swisstopo_convert_coordinates`. Watch the axis order: for wgs84_to_lv95, easting is the longitude.
   - To show a readable address for a point: `swisstopo_reverse_geocode` (limit 1, radius_m 150).

2. **Identify the parcel (works in every canton).** Call `swisstopo_map_query` with:
   `{"params": {"operation": "features_at_point", "layers": "ch.kantone.cadastralwebmap-farbe", "lat": <lat>, "lon": <lon>}}`
   Note the field is `layers` (plural). The result gives `number` (parcel number), `egris_egrid`, `identnd` (survey area), `ak` (canton) and `geoportal_url`.
   For the outline, call `swisstopo_map_query` with `operation: "feature_by_id"`, `layer: "ch.kantone.cadastralwebmap-farbe"` and the `feature_id` **as a string** (e.g. `"12345"`, not `12345`). The geometry comes back as WGS84 rings (pass `sr: 2056` for LV95).
   Do NOT use `ch.swisstopo-vd.amtliche-vermessung` for this: it often returns nothing.

3. **Add context**, in parallel:
   - `swisstopo_municipality_at`: municipality, BFS number, canton.
   - `swisstopo_zoning_at`: harmonised ARE building zone.
   - `swisstopo_get_height`: altitude in m.

4. **Public-law restrictions (ÖREB / RDPPF).**
   - `swisstopo_oereb_at` and `swisstopo_get_egrid` only support the cantons the server is configured for (currently ZH). Try them only for ZH.
   - For any other canton (for example VD, GE, BE), do not call them. Give the EGRID and point to the official extract: https://oereb.cadastre.ch, or the canton's geoportal (`geoportal_url` from step 2).

5. **Show it on a map: App "Carte d'adresse".** Whenever the user gives an address, asks where something is, or asks to see the parcel, open the App once you have the address (it does its own lookups and draws the parcel and commune):
   `open_app(name="Carte d'adresse", args="--address \"<address>\"")`
   It shows Switzerland with the location, and a zoomable local view in LV95 with the official address point, the parcel outline and number, the commune outline, and LV95 / WGS84 coordinates. If the user clicks "Utiliser cette adresse", you receive a message with the address, LV95, EGID, parcel, EGRID and commune: reuse those values instead of looking them up again. Do not describe the map in text; give the facts the user asked for.
   A `swisstopo_map_url` link (layer `ch.kantone.cadastralwebmap-farbe`, `zoom` an integer from 1 to 13, 12 or 13 for a parcel) is only a fallback when the App cannot be opened.

## Content rules
- Area: the layer has no official area. If computed from the outline, say it is approximate and not the surveyed area.
- **Zone: the ARE harmonised zone is a national synthesis, not the communal zone.** It is not legally binding and one ARE code (e.g. "Wohnzonen, code 11") covers several communal zones and special-plan sectors. Report it as "ARE harmonised zone", never as the communal zone, and never derive a communal zone from it. Only the cantonal or communal land-use plan is binding. In Lausanne, hand over to skill "Lausanne RPGA", which explains how to proceed when the RPGA zone is unknown.
- Source: swisstopo / geo.admin.ch, Swiss Open Government Data.
- If a tool returns `is_error: true` or an empty result, say what is missing and use the fallback above. If the error names a wrong argument type or range, fix that argument and retry once. Never guess values.