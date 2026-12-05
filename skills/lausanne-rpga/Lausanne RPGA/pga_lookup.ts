// pga_lookup.ts: navigator for the Lausanne RPGA (Règlement du plan général d'affectation, 2006).
// Reads the article index data/articles.json from this skill and prints Markdown.
//
// Usage:
//   article <num> [<num> ...]          full text of the articles + the articles they cite (--no-refs to skip)
//   search "<words>" [--zone <zone>]   ranked full-text search (each hit lists what it cites); --zone = zone + Titre III
//   zone <zone>                        every article of a zone chapter, in full, + the articles they cite
//   hypotheses "<words>" [--zones a,b] when the RPGA zone is NOT known: best article per candidate zone, labelled as hypotheses
//   toc                                table of contents with the reference file of each article
// Zones: centre, urbaine, forte, moyenne, faible, utilite, ferroviaire, parcs, sport, rives, foret, naturelle
// --zone only takes an RPGA zone that a tool result or the user gave. An ARE code (11, 13…) or an ARE label
// (Wohnzonen…) is refused with an explanation: it is not an RPGA zone.
import { getSkillContent, listSkillContent, output } from '@skilder-ai/script-sdk';

const buf: string[] = [];
const log = (s: string) => { buf.push(s); };

type Article = {
  num: string; title: string; titre: string; chapitre: string | null;
  reference: string; text: string; figure?: string;
};

const ZONES: Record<string, string> = {
  centre: '4.1', historique: '4.1', urbaine: '4.2', forte: '4.3', moyenne: '4.4', faible: '4.5',
  utilite: '4.6', publique: '4.6', ferroviaire: '4.7', parcs: '4.8', parc: '4.8', sport: '4.9',
  sports: '4.9', rives: '4.10', lac: '4.10', foret: '4.11', forestiere: '4.11', naturelle: '4.12',
};
const ZONE_LABEL: Record<string, string> = {
  centre: 'Centre historique', urbaine: 'Zone urbaine', forte: 'Zone mixte de forte densité',
  moyenne: 'Zone mixte de moyenne densité', faible: 'Zone mixte de faible densité',
  utilite: "Zone d'utilité publique", ferroviaire: 'Zone ferroviaire', parcs: 'Zone de parcs',
  sport: 'Zone de sport', rives: 'Zone des rives du lac', foret: 'Aire forestière', naturelle: 'Zone naturelle protégée',
};
const BUILDING_ZONES = ['centre', 'urbaine', 'forte', 'moyenne', 'faible'];

// ARE harmonised building zones (ch.are.bauzonen): national synthesis, one code covers several RPGA zones.
const ARE: Record<string, { label: string; candidates: string[] }> = {
  '11': { label: 'Wohnzonen / zones d\'habitation', candidates: ['urbaine', 'forte', 'moyenne', 'faible'] },
  '12': { label: 'Arbeitszonen / zones d\'activités', candidates: [] },
  '13': { label: 'Mischzonen / zones mixtes', candidates: ['urbaine', 'forte', 'moyenne', 'faible'] },
  '14': { label: 'Zentrumszonen / zones centrales', candidates: ['centre', 'urbaine', 'forte'] },
  '15': { label: 'Zonen für öffentliche Nutzungen / utilité publique', candidates: ['utilite'] },
  '16': { label: 'eingeschränkte Bauzonen / zones à constructibilité restreinte', candidates: [] },
  '17': { label: 'Tourismus- und Freizeitzonen / tourisme et loisirs', candidates: ['sport', 'parcs'] },
  '18': { label: 'Verkehrszonen / zones de transport', candidates: ['ferroviaire'] },
  '19': { label: 'weitere Bauzonen / autres zones à bâtir', candidates: [] },
};
const ARE_WORDS: Record<string, string> = {
  wohnzone: '11', wohnzonen: '11', habitation: '11', arbeitszone: '12', arbeitszonen: '12',
  mischzone: '13', mischzonen: '13', zentrumszone: '14', zentrumszonen: '14', verkehrszone: '18', verkehrszonen: '18',
};

const fold = (s: string) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase();

function areCode(zone: string): string | null {
  const z = fold(zone).trim();
  const m = z.match(/^(?:code\s*)?(1\d)$/);
  if (m) return m[1];
  return ARE_WORDS[z] ?? null;
}

function areMessage(zone: string, code: string): string {
  const a = ARE[code];
  const cands = a && a.candidates.length ? a.candidates.map(c => `${c} (${ZONE_LABEL[c]})`).join(', ') : 'aucune correspondance sûre';
  return [
    `REFUS : « ${zone} » est un code de la zone harmonisée ARE${a ? ` (${code}, ${a.label})` : ''}, pas une zone du RPGA.`,
    `Un même code ARE regroupe plusieurs zones RPGA. Zones RPGA possibles : ${cands}. Le secteur peut aussi être soumis à un plan spécial d'affectation, qui prime sur le RPGA (art. 155).`,
    `Ne choisis PAS une zone toi-même. Fais l'une de ces trois choses :`,
    `1. demande la zone à l'utilisateur (plan des zones : map.lausanne.ch ou geo.vd.ch) ;`,
    `2. lance \`hypotheses "<mots>"\` pour obtenir l'article de chaque zone candidate et présente chaque valeur comme une hypothèse ;`,
    `3. lance \`search "<mots>"\` sans --zone pour les règles communes (Titre III).`,
  ].join('\n');
}

function asText(v: unknown): string {
  if (typeof v === 'string') return v;
  if (v && typeof v === 'object') {
    const o = v as Record<string, unknown>;
    for (const k of ['instructions', 'content', 'text', 'data', 'body']) {
      if (typeof o[k] === 'string') return o[k] as string;
    }
  }
  throw new Error('unexpected getSkillContent result: ' + JSON.stringify(v).slice(0, 200));
}

async function loadArticles(): Promise<Article[]> {
  const attempts: unknown[] = ['data/articles.json', '/data/articles.json', 'articles.json',
    { name: 'articles.json', path: 'data' }, { name: '/data/articles.json' }];
  const errors: string[] = [];
  for (const a of attempts) {
    try {
      const raw = asText(await (getSkillContent as (x: unknown) => Promise<unknown>)(a));
      return JSON.parse(raw) as Article[];
    } catch (e) {
      errors.push(`${JSON.stringify(a)} -> ${(e as Error).message}`);
    }
  }
  let listing = '';
  try { listing = JSON.stringify(await (listSkillContent as () => Promise<unknown>)()).slice(0, 800); } catch { /* ignore */ }
  throw new Error('Could not read data/articles.json.\n' + errors.join('\n') + (listing ? '\nlistSkillContent: ' + listing : ''));
}

function show(a: Article): string {
  const fig = a.figure ? `\n_${a.figure} : figure dans le PDF original_` : '';
  const where = [a.titre, a.chapitre].filter(Boolean).join(' › ');
  return `### Art. ${a.num}. ${a.title}\n_${where} (référence : ${a.reference})_${fig}\n${refLine(a)}\n${a.text}\n`;
}

const REF = /\bart(?:icles?|\.)\s*(\d+[a-z]?)(?:\.\d+)?(?:\s*(?:à|a)\s*(\d+))?/gi;
const CHAP = /Chapitre\s+(\d+\.\d+)/g;

// Articles and chapters an article points to ("voir art. 20 à 22", "Chapitre 3.5 ... n'est pas applicable").
function citations(a: Article): { arts: string[]; chaps: string[] } {
  const arts: string[] = [];
  for (const m of a.text.matchAll(REF)) {
    if (m[2]) { for (let i = parseInt(m[1], 10); i <= parseInt(m[2], 10); i++) arts.push(String(i)); }
    else arts.push(m[1].toLowerCase());
  }
  const chaps = [...a.text.matchAll(CHAP)].map(m => m[1]);
  return { arts: [...new Set(arts)].filter(n => n !== a.num), chaps: [...new Set(chaps)] };
}

function refLine(a: Article): string {
  const { arts, chaps } = citations(a);
  const parts = [...arts.map(n => `Art. ${n}`), ...chaps.map(c => `Chapitre ${c}`)];
  return parts.length ? `_Renvoie à : ${parts.join(', ')}_\n` : '';
}

// One level of cross-references for a set of articles, full text for articles, a pointer for chapters.
function expandRefs(shown: Article[], arts: Article[], byNum: Map<string, Article>) {
  const seen = new Set(shown.map(a => a.num));
  const extra: Article[] = [];
  const chaps = new Set<string>();
  for (const a of shown) {
    const c = citations(a);
    for (const n of c.arts) { const r = byNum.get(n); if (r && !seen.has(r.num)) { seen.add(r.num); extra.push(r); } }
    c.chaps.forEach(x => chaps.add(x));
  }
  if (!extra.length && !chaps.size) return;
  log('\n---\n## Articles cités (à lire avant de conclure)\n');
  for (const r of extra.sort((x, y) => parseInt(x.num, 10) - parseInt(y.num, 10))) log(show(r));
  for (const c of chaps) {
    const sel = arts.filter(a => a.chapitre?.startsWith(`Chapitre ${c} `));
    if (sel.length) log(`### ${sel[0].chapitre}\nArt. ${sel[0].num} à ${sel[sel.length - 1].num}, référence ${sel[0].reference}. Lire le chapitre entier (\`article ${sel.map(a => a.num).join(' ')}\`).\n`);
  }
}

class AreZoneError extends Error {}

function zoneFilter(arts: Article[], zone: string): Article[] {
  const code = areCode(zone);
  if (code) throw new AreZoneError(areMessage(zone, code));
  const ch = ZONES[fold(zone)];
  if (!ch) throw new Error(`Zone inconnue « ${zone} ». Ce n'est ni une zone RPGA ni un code ARE connu. Zones RPGA : ${Object.keys(ZONE_LABEL).join(', ')}. N'en choisis pas une au hasard : si la zone n'est dans aucun résultat d'outil, demande-la ou utilise \`hypotheses\`.`);
  return arts.filter(a => a.chapitre?.startsWith(`Chapitre ${ch} `) ?? false);
}

// Light stemming so plural and singular match ("attiques" finds "attique", "combles" finds "comble").
const stem = (w: string) => (w.length > 4 && /[sx]$/.test(w) ? w.slice(0, -1) : w);

function rank(pool: Article[], rawTerms: string[]) {
  const terms = [...new Set(rawTerms.map(stem))];
  return pool.map(a => {
    const t = fold(a.title), b = fold(a.text);
    let s = 0, hit = 0;
    for (const w of terms) {
      const inT = t.includes(w), n = b.split(w).length - 1;
      if (inT || n) hit++;
      s += (inT ? 5 : 0) + Math.min(n, 5);
    }
    return { a, s: s + (hit === terms.length ? 10 : 0), hit };
  }).filter(x => x.hit > 0).sort((x, y) => y.s - x.s);
}

function splitArgs(argv: string[], flag: string): { words: string; value?: string } {
  const i = argv.indexOf(flag);
  const value = i > 0 ? argv[i + 1] : undefined;
  const words = argv.slice(1).filter((_, k) => i < 0 || (k + 1 !== i && k + 1 !== i + 1)).join(' ');
  return { words, value };
}

async function main() {
  const argv = process.argv.slice(2);
  const cmd = (argv[0] || '').toLowerCase();
  const arts = await loadArticles();
  const byNum = new Map(arts.map(a => [a.num.toLowerCase(), a]));

  if (cmd === 'article' || cmd === 'art') {
    const noRefs = argv.includes('--no-refs');
    const nums = argv.slice(1).filter(s => s !== '--no-refs').flatMap(s => s.split(/[\s,]+/)).map(s => s.replace(/^art\.?/i, '').toLowerCase()).filter(Boolean);
    if (!nums.length) throw new Error('Usage: article <num> [<num> ...]');
    const shown: Article[] = [];
    for (const n of nums) {
      const a = byNum.get(n);
      if (a) shown.push(a);
      log(a ? show(a) : `### Art. ${n}\nIntrouvable. Les articles vont de 1 à 160 (plus 154a).\n`);
    }
    if (!noRefs) expandRefs(shown, arts, byNum);
    return;
  }

  if (cmd === 'search') {
    const { words, value: zone } = splitArgs(argv, '--zone');
    const terms = fold(words).split(/\s+/).filter(t => t.length > 2);
    if (!terms.length) throw new Error('Usage: search "<mots>" [--zone <zone>]');
    let pool = arts;
    if (zone) {
      const z = new Set(zoneFilter(arts, zone).map(a => a.num));
      pool = arts.filter(a => z.has(a.num) || a.titre.startsWith('Titre III'));
    }
    const scored = rank(pool, terms).slice(0, 8);
    if (!scored.length) { log(`Aucun article ne contient « ${words} ».`); return; }
    log(`Résultats pour « ${words} »${zone ? ` (zone ${zone} + Titre III)` : ''}, du plus pertinent au moins pertinent. Un résultat plein texte n'est pas forcément applicable : vérifie que l'article vise bien la question avant de le citer.\n`);
    for (const { a } of scored) log(show(a));
    return;
  }

  if (cmd === 'hypotheses' || cmd === 'hypothese') {
    const { words, value } = splitArgs(argv, '--zones');
    const terms = fold(words).split(/\s+/).filter(t => t.length > 2);
    if (!terms.length) throw new Error('Usage: hypotheses "<mots>" [--zones moyenne,faible]');
    const zones = value ? value.split(',').map(z => fold(z.trim())).filter(Boolean) : BUILDING_ZONES;
    for (const z of zones) if (!ZONE_LABEL[z]) throw new Error(`Zone inconnue « ${z} » dans --zones. Zones : ${Object.keys(ZONE_LABEL).join(', ')}`);
    log(`# Hypothèses par zone pour « ${words} »\n`);
    log(`**La zone RPGA de la parcelle n'est pas connue.** Chaque bloc ci-dessous vaut seulement SI la parcelle est dans cette zone. Présente-les comme des hypothèses, sans en choisir une, et rappelle qu'un plan spécial d'affectation peut s'appliquer et primer (art. 155). Pour trancher : plan des zones (map.lausanne.ch / geo.vd.ch).\n`);
    for (const z of zones) {
      const pool = zoneFilter(arts, z);
      const best = rank(pool, terms).slice(0, 2);
      log(`## Hypothèse : ${ZONE_LABEL[z]}`);
      if (!best.length) { log(`Aucun article propre à cette zone ne contient « ${words} » ; les règles communes (Titre III) s'appliquent.\n`); continue; }
      for (const { a } of best) log(show(a));
    }
    const common = rank(arts.filter(a => a.titre.startsWith('Titre III')), terms).slice(0, 3);
    if (common.length) {
      log(`## Règles communes à toutes les zones (Titre III), à vérifier`);
      for (const { a } of common) log(show(a));
    }
    return;
  }

  if (cmd === 'zone') {
    const z = argv[1];
    if (!z) throw new Error(`Usage: zone <zone>. Zones : ${Object.keys(ZONE_LABEL).join(', ')}`);
    const sel = zoneFilter(arts, z);
    log(`## ${sel[0].chapitre}\nLes articles cités par la zone suivent. Les règles communes du Titre III s'appliquent aussi (références 02 à 05).\n`);
    for (const a of sel) log(show(a));
    expandRefs(sel, arts, byNum);
    return;
  }

  if (cmd === 'toc' || cmd === '') {
    let ch = '';
    for (const a of arts) {
      const head = a.chapitre || a.titre;
      if (head !== ch) { ch = head; log(`\n**${head}** (${a.reference})`); }
      log(`- Art. ${a.num}. ${a.title}`);
    }
    if (cmd === '') log('\nCommandes : article <num…> | search "<mots>" [--zone <zone>] | zone <zone> | hypotheses "<mots>" | toc');
    return;
  }

  throw new Error(`Commande inconnue « ${cmd} ». Commandes : article, search, zone, hypotheses, toc`);
}

main()
  .then(() => (output as (v: unknown) => unknown)(buf.join('\n')))
  .catch(async e => {
    const msg = e instanceof AreZoneError ? e.message : 'ERREUR : ' + String((e as Error).message || e);
    await (output as (v: unknown) => unknown)(msg);
  });
