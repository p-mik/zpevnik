// Typy sekcí akordového zápisu a rozbor buňky (schéma 3, fáze F1).
//
// Zrcadlo backendu `zpevnik/akordy_typy.py` — odvození typu z názvu i regex
// akordu MUSÍ dávat stejné výsledky (obě strany se testují nad společnou
// sadou případů `tests/fixtures/akordy_typy_pripady.json`). Barvy typů jsou
// CSS tokeny `--akordy-*` v tokens.css (musí sedět s PALETA_AKORDU v
// akordy_typy.py).

export const TYPY_SEKCE = ['intro', 'sloka', 'pre', 'ref', 'mezi', 'solo', 'spec', 'outro', 'jine']

export const TYP_POPISKY = {
  intro: 'Intro',
  sloka: 'Sloka',
  pre: 'Předrefrén',
  ref: 'Refrén',
  mezi: 'Mezihra',
  solo: 'Sólo',
  spec: 'Bridge',
  outro: 'Outro',
  jine: 'Jiné',
}

// Prefixy PRVNÍHO slova názvu (po normalizaci) → typ. Při shodě víc prefixů
// vyhrává nejdelší, takže pořadí v tabulce nehraje roli.
const PREFIXY_TYPU = {
  intro: ['intro', 'uvod'],
  sloka: ['sl', 'sloka', 'verse'],
  pre: ['pre', 'predref'],
  ref: ['ref', 'refren', 'chorus'],
  mezi: ['mezi', 'mez', 'tap', 'spoj', 'instr', 'riff', 'interlude'],
  solo: ['solo'],
  spec: ['spec', 'special', 'bridge'],
  outro: ['out', 'outro', 'konec', 'coda'],
}

// Typ → CSS token barvy (viz tokens.css).
const TOKEN_BARVY = {
  sloka: '--akordy-sloka',
  pre: '--akordy-pre',
  ref: '--akordy-ref',
  intro: '--akordy-zelena',
  mezi: '--akordy-zelena',
  solo: '--akordy-zelena',
  outro: '--akordy-zelena',
  spec: '--akordy-spec',
  jine: '--akordy-jine',
}

function normalizuj(text) {
  return String(text || '')
    .normalize('NFD')
    .replace(/[̀-ͯ]/g, '')
    .toLowerCase()
    .trim()
}

export function odvodTypSekce(nazev) {
  const slova = normalizuj(nazev).split(/\s+/).filter(Boolean)
  if (slova.length === 0) return 'jine'
  const prvni = slova[0]
  let nejlepsi = 'jine'
  let delka = 0
  for (const [typ, prefixy] of Object.entries(PREFIXY_TYPU)) {
    for (const prefix of prefixy) {
      if (prvni.startsWith(prefix) && prefix.length > delka) {
        nejlepsi = typ
        delka = prefix.length
      }
    }
  }
  return nejlepsi
}

// Výslovně nastavený `typ`, jinak odvozený z názvu (odvozená hodnota se
// NIKDY neukládá — změna názvu tak mění barvu, dokud typ nikdo nezvolí).
export function efektivniTyp(sekce) {
  return sekce.typ || odvodTypSekce(sekce.nazev)
}

// `var(--akordy-…)` pro dosazení do inline stylu / CSS.
export function barvaTypuVar(typ) {
  return `var(${TOKEN_BARVY[typ] || TOKEN_BARVY.jine})`
}

// --- akord ---
// Kořen: A-H + volitelně #/b/is/es. Kvalita: libovolná kombinace povolených
// kousků. Za lomítkem může být čistý kořen (C/E, Am/G → BAS, v PDF zmenšený
// index) nebo celý akord s kvalitou (G#m7/D#m7, C/Am7 → DRUHÝ AKORD v téže
// době, oba plnou velikostí). Koncový ! = stopka. Koncová šipka ↑/↓ (stopka /
// nechat znít) je součást akordu, v PDF černě za ním. Stejný vzor je v backendu.
const KOREN = '[A-H](?:#|b|is|es)?'
const KVALITA = '(?:maj|mi|m|-|dim|°|ø|\\+|aug|sus2|sus4|sus|add|13|11|9|7|6|5|4|2|b5|#5|b9|#9|#11|b13)*'
const AKORD = `${KOREN}${KVALITA}`
export const AKORD_RE = new RegExp(`^(${AKORD})(?:/(${AKORD}))?(!)?([↑↓])?$`)
const KOREN_RE = new RegExp(`^${KOREN}$`)

// Riff (F2): hraná věc, která není akord — jen číslice a hrací značky a aspoň
// jedna číslice nebo / \ ~. Prefix `=` riff vynutí. Stejné jako v backendu.
const RIFF_ZNAKY_RE = /^[0-9/\\~\-_.() ]+$/
const RIFF_JADRO_RE = /[0-9/\\~]/

// Rozbor obsahu buňky (pořadí: uvozovky → `=` → akord → riff → text):
//  druh: 'prazdne' | 'akord' | 'akordy' | 'riff' | 'text'
//  ('akordy' = víc akordů oddělených mezerami; slepená písmena se nedělí)
//  akord ((první) akord bez basu a stopky), bas (čistý kořen za lomítkem),
//  akord2 (druhý akord za lomítkem, má-li kvalitu), stopka,
//  sipka ('↑' / '↓' za akordem, jinak null), text: u druhu 'text'/'riff' text k vykreslení (bez uvozovek / `=`)
export function rozlozBunku(text) {
  const t = text || ''
  const prazdne = { akord: null, bas: null, akord2: null, stopka: false, sipka: null }
  if (t === '') return { druh: 'prazdne', ...prazdne, text: '' }
  if (t.length >= 2 && t[0] === '"' && t[t.length - 1] === '"') {
    return { druh: 'text', ...prazdne, text: t.slice(1, -1) }
  }
  if (t.length > 1 && t[0] === '=') return { druh: 'riff', ...prazdne, text: t.slice(1) }
  const m = AKORD_RE.exec(t)
  if (!m) {
    const casti = t.trim().split(/\s+/)
    if (casti.length > 1 && casti.every((c) => AKORD_RE.test(c))) {
      return { druh: 'akordy', ...prazdne, akordy: casti.map(rozlozBunku), text: casti.join(' ') }
    }
    const druh = RIFF_ZNAKY_RE.test(t) && RIFF_JADRO_RE.test(t) ? 'riff' : 'text'
    return { druh, ...prazdne, text: t }
  }
  const zaLomitkem = m[2] ?? null
  const jeBas = zaLomitkem !== null && KOREN_RE.test(zaLomitkem)
  return {
    druh: 'akord',
    akord: m[1],
    bas: jeBas ? zaLomitkem : null,
    akord2: zaLomitkem !== null && !jeBas ? zaLomitkem : null,
    stopka: m[3] !== undefined,
    sipka: m[4] ?? null,
    text: t,
  }
}
