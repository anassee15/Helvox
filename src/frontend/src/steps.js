// Plain-language labels for the agent's tool calls (the Skilder tools), shown
// while it works instead of tool names and JSON.

const LABELS = {
  swisstopo_geocode: 'Looking up the address',
  swisstopo_reverse_geocode: 'Looking up the nearest address',
  swisstopo_map_url: 'Preparing the map link',
  swisstopo_get_height: 'Reading the altitude',
  swisstopo_zoning_at: 'Looking up the building zone',
  swisstopo_municipality_at: 'Identifying the municipality',
  swisstopo_convert_coordinates: 'Converting the coordinates',
  swisstopo_get_egrid: 'Identifying the plot',
  swisstopo_get_oereb_extract: 'Reading the public-law restrictions (RDPPF)',
  swisstopo_oereb_at: 'Reading the public-law restrictions (RDPPF)',
}

function parse(json) {
  try {
    const args = JSON.parse(json)
    return args?.params ?? args ?? {}
  } catch {
    return {}
  }
}

/** One tool call -> { label, detail }. */
export function describeCall(name, argumentsJson) {
  const args = parse(argumentsJson)
  switch (name) {
    case 'swisstopo_geocode':
      return { label: LABELS[name], detail: args.search_text }
    case 'swisstopo_map_query':
      return String(args.layers ?? '').includes('cadastralwebmap')
        ? { label: 'Finding the plot in the land register' }
        : { label: 'Querying the federal maps (swisstopo)' }
    case 'execute_script': {
      // "/Lausanne RPGA/pga_lookup.ts zone urbaine", "… article 101",
      // '… search "zone urbaine" --zone urbaine': show "zone urbaine", "article 101".
      const query = String(args.path ?? '').split(/\.ts\s+/)[1] ?? ''
      const quoted = query.match(/"([^"]+)"/)
      const detail = quoted ? quoted[1] : query.replace(/\s*--.*$/, '')
      return { label: 'Searching the municipal regulations (RPGA)', detail }
    }
    case 'open_app':
      return { label: 'Opening a Skilder App', detail: args.name }
    case 'load_commune_rules':
      return { label: `Loading the building rules of ${args.commune ?? 'the municipality'}`, detail: args.skill }
    case 'learn':
      return String(args.path ?? '').includes('RPGA')
        ? { label: 'Reading the municipal regulations (RPGA)' }
        : { label: 'Reading the documentation' }
    default:
      return { label: LABELS[name] ?? 'Querying an official source' }
  }
}

/** What Helvox is doing when no tool is running and no answer text is shown yet. */
export function idleLabel(toolCalls) {
  return toolCalls.length === 0 ? 'Analysing your question' : 'Analysing the results'
}
