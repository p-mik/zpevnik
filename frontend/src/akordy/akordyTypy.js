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
// kousků. Bas: /kořen. Koncový ! = stopka. Stejný vzor je v backendu.
const KOREN = '[A-H](?:#|b|is|es)?'
const KVALITA = '(?:maj|mi|m|-|dim|°|ø|\\+|aug|sus2|sus4|sus|add|13|11|9|7|6|5|4|2|b5|#5|b9|#9|#11|b13)*'
export const AKORD_RE = new RegExp(`^(${KOREN}${KVALITA})(?:/(${KOREN}))?(!)?$`)

// Rozbor obsahu buňky:
//  druh: 'prazdne' | 'akord' | 'text'
//  akord (kořen + kvalita bez basu a stopky), bas, stopka
//  text: u druhu 'text' text k vykreslení (bez uvozovek)
export function rozlozBunku(text) {
  const t = text || ''
  if (t === '') return { druh: 'prazdne', akord: null, bas: null, stopka: false, text: '' }
  if (t.length >= 2 && t[0] === '"' && t[t.length - 1] === '"') {
    return { druh: 'text', akord: null, bas: null, stopka: false, text: t.slice(1, -1) }
  }
  const m = AKORD_RE.exec(t)
  if (!m) return { druh: 'text', akord: null, bas: null, stopka: false, text: t }
  return { druh: 'akord', akord: m[1], bas: m[2] ?? null, stopka: m[3] !== undefined, text: t }
}
