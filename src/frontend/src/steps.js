// Plain-language labels for the agent's tool calls (the Skilder tools), shown
// while it works instead of tool names and JSON.

const LABELS = {
  swisstopo_geocode: 'Recherche de l’adresse',
  swisstopo_reverse_geocode: 'Recherche de l’adresse la plus proche',
  swisstopo_map_url: 'Préparation du lien vers la carte',
  swisstopo_get_height: 'Lecture de l’altitude',
  swisstopo_zoning_at: 'Recherche de la zone à bâtir',
  swisstopo_municipality_at: 'Identification de la commune',
  swisstopo_convert_coordinates: 'Conversion des coordonnées',
  swisstopo_get_egrid: 'Identification de la parcelle',
  swisstopo_get_oereb_extract: 'Lecture des restrictions de droit public (RDPPF)',
  swisstopo_oereb_at: 'Lecture des restrictions de droit public (RDPPF)',
}

function parse(json) {
  try {
    const args = JSON.parse(json)
    return args?.params ?? args ?? {}
  } catch {
    return {}
  }
}

/** One tool call -> { label, detail } in French. */
export function describeCall(name, argumentsJson) {
  const args = parse(argumentsJson)
  switch (name) {
    case 'swisstopo_geocode':
      return { label: LABELS[name], detail: args.search_text }
    case 'swisstopo_map_query':
      return String(args.layers ?? '').includes('cadastralwebmap')
        ? { label: 'Identification de la parcelle au cadastre' }
        : { label: 'Consultation des cartes fédérales (swisstopo)' }
    case 'execute_script': {
      // "/Lausanne RPGA/pga_lookup.ts zone urbaine", "… article 101",
      // '… search "zone urbaine" --zone urbaine': show "zone urbaine", "article 101".
      const query = String(args.path ?? '').split(/\.ts\s+/)[1] ?? ''
      const quoted = query.match(/"([^"]+)"/)
      const detail = quoted ? quoted[1] : query.replace(/\s*--.*$/, '')
      return { label: 'Recherche dans le règlement communal (RPGA)', detail }
    }
    case 'learn':
      return String(args.path ?? '').includes('RPGA')
        ? { label: 'Lecture du règlement communal (RPGA)' }
        : { label: 'Lecture de la documentation' }
    default:
      return { label: LABELS[name] ?? 'Consultation d’une source officielle' }
  }
}

/** What Helvox is doing when no tool is running and no answer text is shown yet. */
export function idleLabel(toolCalls) {
  return toolCalls.length === 0 ? 'Analyse de votre question' : 'Analyse des résultats'
}
