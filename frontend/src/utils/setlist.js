// Čistá logika setlistů: kde v setlistu jsem, co je před a za, a úpravy
// seznamu v editoru. Pozice (`i`) je nutná, protože píseň v něm smí být víckrát.
import { filtrujPisne } from './hledani'

// Index aktuální položky. `i` z URL platí, jen když na té pozici opravdu je
// otevřená píseň; po přeskládání se vezme nejbližší výskyt. -1 = píseň v
// setlistu není (čtečka pak jede bez setlistu).
export function indexVSetlistu(polozky, pisenId, i) {
  const cil = i == null || i === '' ? 0 : Number(i)
  let nejlepsi = -1
  ;(polozky || []).forEach((p, idx) => {
    if (String(p.pisen) !== String(pisenId)) return
    if (nejlepsi === -1 || Math.abs(idx - cil) < Math.abs(nejlepsi - cil)) nejlepsi = idx
  })
  return nejlepsi
}

// Sousedé podle pořadí setlistu, bez zacyklení.
export function sousedeVSetlistu(polozky, index) {
  const soused = (idx) =>
    index >= 0 && idx >= 0 && idx < polozky.length ? { ...polozky[idx], i: idx } : null
  return { predchozi: soused(index - 1), dalsi: soused(index + 1) }
}

export function pridejPisen(polozky, pisen) {
  const klic = polozky.reduce((max, p) => Math.max(max, p.klic), 0) + 1
  const { kod, nazev, interpret } = pisen
  return [...polozky, { klic, pisen: pisen.id, kod, nazev, interpret }]
}

export function presunPolozku(polozky, z, na) {
  if (z === na || z < 0 || na < 0 || z >= polozky.length || na >= polozky.length) return polozky
  const nove = [...polozky]
  const [polozka] = nove.splice(z, 1)
  nove.splice(na, 0, polozka)
  return nove
}

export const odeberPolozku = (polozky, index) => polozky.filter((_, i) => i !== index)

// Pozice (od 1), na kterých už píseň v setlistu je.
export const poziceVSetlistu = (polozky, pisenId) =>
  polozky.flatMap((p, i) => (String(p.pisen) === String(pisenId) ? [i + 1] : []))

// Stejný filtr jako seznam zpěvníku, jen přesná shoda čísla jde první — Enter
// přidává první výsledek a "201" musí znamenat píseň 201.
export function hledejProSetlist(pisne, dotaz) {
  const vysledky = filtrujPisne(pisne, dotaz)
  const q = dotaz.trim()
  if (!/^\d+$/.test(q)) return vysledky
  const presne = (p) => p.kod === Number(q)
  return [...vysledky.filter(presne), ...vysledky.filter((p) => !presne(p))]
}

// Co přidá Enter: první výsledek, u prázdného pole nic.
export const prvniVysledek = (pisne, dotaz) =>
  dotaz.trim() ? hledejProSetlist(pisne, dotaz)[0] || null : null

export function popisekPoctuPisni(n) {
  return `${n} ${n === 1 ? 'píseň' : n >= 2 && n <= 4 ? 'písně' : 'písní'}`
}

const DNY = ['ne', 'po', 'út', 'st', 'čt', 'pá', 'so']

// "2026-12-12" -> "so 12. 12."; bez data prázdný řetězec.
export function popisekDataSetlistu(datum) {
  if (!datum) return ''
  const [r, m, d] = datum.split('-').map(Number)
  return `${DNY[new Date(Date.UTC(r, m - 1, d)).getUTCDay()]} ${d}. ${m}.`
}
