import { describe, expect, it } from 'vitest'
import pripady from '../../../tests/fixtures/akordy_taby_kotvy.json'
import {
  duplikujSekci,
  pridejTaktVSekci,
  rozdelSekciOdRadku,
  smazSekciVZapisu,
  smazTaktVZapisu,
  spojSeSPredchozi,
  vlozRadekVSekci,
} from './akordovyModel'
import {
  NASTROJE,
  dalsiPolicko,
  duplikujTab,
  duplikujTaby,
  hodnotyNaMrizku,
  jeTazeni,
  mrizkaNaHodnoty,
  nastavSirku,
  pocetPolicek,
  poSmazaniTaktu,
  poVlozeniTaktu,
  polickoOk,
  pouziteStruny,
  presunTab,
  prevedPod,
  prevedPodVZapisu,
  pridejTab,
  prizpusobTabyTaktu,
  rozdelTaby,
  rozeberCil,
  rozlozTab,
  rozvrhniPruhy,
  sirkaZTazeni,
  spojTaby,
  textyRady,
  upravTab,
  zpusobiZtratuTabu,
} from './taby'

const TAKT = { dob: 4, hodnota: 4 }

function tab(id, noty = {}, { nastroj = 'kyt', deleni = 8, delka = 1, ...dalsi } = {}) {
  const pocet = pocetPolicek(TAKT, deleni, delka)
  const mrizka = Object.fromEntries(NASTROJE[nastroj].struny.map((s) => [s, Array(pocet).fill('')]))
  for (const [struna, hodnoty] of Object.entries(noty)) {
    for (const [i, text] of Object.entries(hodnoty)) mrizka[struna][i] = text
  }
  return { id, nastroj, deleni, delka, mrizka, ...dalsi }
}

const radek = (taktu) => ({
  takty: Array.from({ length: taktu }, () => ({ bunky: ['', '', '', ''] })),
})
const sekce = (radky, taby) => ({
  nazev: 'S',
  radky: radky.map(radek),
  repetice: [],
  volty: [],
  ...(taby ? { taby } : {}),
})
const zapis = (...s) => ({ schema: 3, takt: TAKT, sekce: s })
const pod = (g) => ({ typ: 'takt', takt: g })
const blok = (g) => ({ typ: 'blok', po_taktu: g })
const mista = (taby) => (taby || []).map((t) => [t.id, t.misto])

describe('posuny kotev (stejná sada jako pytest)', () => {
  it.each(pripady.vlozeni)('$nazev', (p) => {
    expect(poVlozeniTaktu(p.taby, p.index)).toEqual(p.vysledek)
  })
  it.each(pripady.smazani)('$nazev', (p) => {
    expect(poSmazaniTaktu(p.taby, p.index, p.zbyva)).toEqual({
      zustavaji: p.zustavaji,
      odlozene: p.odlozene,
    })
  })
  it.each(pripady.rozdeleni)('$nazev', (p) => {
    expect(rozdelTaby(p.taby, p.hranice)).toEqual({ horni: p.horni, dolni: p.dolni })
  })
  it.each(pripady.spojeni)('$nazev', (p) => {
    expect(spojTaby(p.horni, p.dolni, p.taktu_horni)).toEqual(p.vysledek)
  })
  it.each(pripady.duplikace)('$nazev', (p) => {
    let n = 0
    expect(duplikujTaby(p.taby, () => `n${++n}`)).toEqual(p.vysledek)
  })
})

describe('operace editoru', () => {
  it('přidání taktu a řádku posune taby za nimi', () => {
    const s = sekce([2, 2], [tab('a', {}, { misto: pod(1) }), tab('b', {}, { misto: pod(2) })])
    expect(mista(pridejTaktVSekci(s, 0, 4).taby)).toEqual([['a', pod(1)], ['b', pod(3)]])
    expect(mista(vlozRadekVSekci(s, 0, 4).taby)).toEqual([['a', pod(1)], ['b', pod(3)]])
    expect(mista(vlozRadekVSekci(s, 1, 4).taby)).toEqual([['a', pod(1)], ['b', pod(2)]])
  })

  it('smazání kotevního taktu tab odloží, nikdy nezmizí', () => {
    const z = zapis(sekce([3], [tab('a', {}, { misto: pod(1) }), tab('b', {}, { misto: pod(2) })]))
    const po = smazTaktVZapisu(z, 0, 0, 1)
    expect(mista(po.sekce[0].taby)).toEqual([['b', pod(1)]])
    expect(po.odlozene_taby.map((t) => [t.id, t.misto])).toEqual([['a', undefined]])
  })

  it('smazání sekce odloží její taby', () => {
    const po = smazSekciVZapisu(zapis(sekce([1], [tab('a', {}, { misto: blok(-1) })])), 0)
    expect(po.sekce).toEqual([])
    expect(po.odlozene_taby.map((t) => t.id)).toEqual(['a'])
  })

  it('rozdělení a spojení sekcí drží taby u taktů', () => {
    const s = sekce([2, 2], [tab('a', {}, { misto: pod(0) }), tab('b', {}, { misto: pod(3) })])
    const { puvodni, nova } = rozdelSekciOdRadku(s, 1)
    expect(mista(puvodni.taby)).toEqual([['a', pod(0)]])
    expect(mista(nova.taby)).toEqual([['b', pod(1)]])
    expect(mista(spojSeSPredchozi(puvodni, nova).taby)).toEqual(mista(s.taby))
  })

  it('duplikace sekce dá kopii nová id', () => {
    const [a, b] = duplikujSekci([sekce([1], [tab('a', {}, { misto: pod(0) })])], 0)
    expect(b.taby[0].id).not.toBe(a.taby[0].id)
    expect(b.taby[0].misto).toEqual(pod(0))
  })

  it('sekce bez tabů nedostane prázdný klíč', () => {
    const { puvodni, nova } = rozdelSekciOdRadku(sekce([1, 1]), 1)
    expect('taby' in puvodni || 'taby' in nova).toBe(false)
    expect('odlozene_taby' in smazTaktVZapisu(zapis(sekce([2])), 0, 0, 0)).toBe(false)
  })
})

describe('okénko', () => {
  const puvodni = tab('a', { A: { 0: '5', 3: '7' }, E: { 2: '3' } })

  const preved = (od, kroky) => {
    const hodnoty = mrizkaNaHodnoty(od, TAKT)
    return kroky.map((n) => hodnotyNaMrizku(hodnoty, n, TAKT))
  }

  it('změna dělení, délky a nástroje zachová, co se vejde', () => {
    const [sestnactiny, dva, basa] = preved(puvodni, [
      { nastroj: 'kyt', deleni: 16, delka: 1 },
      { nastroj: 'kyt', deleni: 8, delka: 2 },
      { nastroj: 'b4', deleni: 8, delka: 1 },
    ])
    expect(sestnactiny.A[0]).toBe('5')
    expect(sestnactiny.A[6]).toBe('7')
    expect(dva.A).toHaveLength(16)
    expect(dva.A.slice(0, 4)).toEqual(['5', '', '', '7'])
    expect(basa.A[3]).toBe('7')
    expect(basa.E[2]).toBe('3')
  })

  it('přepnutí tam a zpět nic neztratí', () => {
    const hodnoty = mrizkaNaHodnoty(puvodni, TAKT)
    expect(hodnotyNaMrizku(hodnoty, puvodni, TAKT)).toEqual(puvodni.mrizka)
  })

  it('kytarové H není spodní H pětistrunné basy', () => {
    const [basa] = preved(tab('a', { H: { 0: '1' } }), [{ nastroj: 'b5', deleni: 8, delka: 1 }])
    expect(basa.H[0]).toBe('')
  })

  it('klávesy', () => {
    const k = (key, r, i, kurzor, shiftKey = false) =>
      dalsiPolicko({ key, shiftKey }, { r, i }, 4, 8, kurzor)
    expect(k('Tab', 0, 0)).toEqual({ r: 0, i: 1 })
    expect(k('Tab', 0, 7)).toEqual({ r: 1, i: 0 })
    expect(k('Tab', 1, 0, {}, true)).toEqual({ r: 0, i: 7 })
    expect(k('Tab', 3, 7)).toBeNull()
    expect(k('Enter', 0, 3)).toEqual({ r: 1, i: 3 })
    expect(k('ArrowDown', 3, 3)).toBeNull()
    expect(k('ArrowUp', 1, 3)).toEqual({ r: 0, i: 3 })
    expect(k('ArrowLeft', 0, 3, { naZacatku: true })).toEqual({ r: 0, i: 2 })
    expect(k('ArrowLeft', 0, 3, { naZacatku: false })).toBeNull()
    expect(k('ArrowRight', 0, 3, { naKonci: true })).toEqual({ r: 0, i: 4 })
  })

  it('obsah políčka', () => {
    for (const t of ['', '0', '24', 'x', '5h7', '(5)', '~', '\\']) expect(polickoOk(t), t).toBe(true)
    for (const t of ['25', 'q', '1234', 'X']) expect(polickoOk(t), t).toBe(false)
  })

  it('jen použité struny a pomlčky', () => {
    expect(pouziteStruny(tab('a', { A: { 0: '1' }, G: { 1: '2' } }))).toEqual(['G', 'D', 'A'])
    expect(pouziteStruny(tab('a'))).toEqual([])
    expect(textyRady(['12', '', '']).map((p) => p.i)).toEqual([0, 2])
  })

  it('změna výchozího taktu přeskládá mřížky a hlásí ztrátu', () => {
    const z = { ...zapis(sekce([1])), odlozene_taby: [tab('a', { A: { 0: '5', 7: '7' } })] }
    expect(zpusobiZtratuTabu(z, { dob: 3, hodnota: 4 })).toBe(true)
    expect(zpusobiZtratuTabu(z, { dob: 5, hodnota: 4 })).toBe(false)
    expect(prizpusobTabyTaktu(z, { dob: 3, hodnota: 4 }).odlozene_taby[0].mrizka.A).toEqual(
      ['5', '', '', '', '', ''],
    )
  })
})

describe('přesun', () => {
  const start = () => ({ ...zapis(sekce([2], undefined)), odlozene_taby: [tab('a', { A: { 0: '1' } })] })

  it('odložený na takt, mezi řádky a zpět (myš i ťuk volají totéž)', () => {
    const pod1 = presunTab(start(), 'a', rozeberCil('takt:0:1'))
    expect(mista(pod1.sekce[0].taby)).toEqual([['a', pod(1)]])
    expect('odlozene_taby' in pod1).toBe(false)
    const mezi = presunTab(pod1, 'a', rozeberCil('blok:0:-1'))
    expect(mista(mezi.sekce[0].taby)).toEqual([['a', blok(-1)]])
    const zpet = presunTab(mezi, 'a', null)
    expect('taby' in zpet.sekce[0]).toBe(false)
    expect(zpet.odlozene_taby).toEqual(start().odlozene_taby)
  })

  it('tažení od ťuknutí rozliší vzdálenost', () => {
    expect(jeTazeni({ x: 0, y: 0 }, { x: 3, y: 3 })).toBe(false)
    expect(jeTazeni({ x: 0, y: 0 }, { x: 10, y: 0 })).toBe(true)
  })

  it('úprava obsahu nechá tab na místě', () => {
    const z = pridejTab(zapis(sekce([2])), tab('a', { A: { 0: '1' } }), { sekceIdx: 0, misto: pod(1) })
    const po = upravTab(z, 'a', tab('x', { A: { 0: '9' } }))
    expect(po.sekce[0].taby[0]).toMatchObject({ id: 'a', misto: pod(1) })
    expect(po.sekce[0].taby[0].mrizka.A[0]).toBe('9')
  })
})

// Takty 216 px, doby po 54 px.
const sloty = [0, 1, 2, 3].map((t) => ({
  od: t * 216,
  do: (t + 1) * 216,
  kotvy: [0, 1, 2, 3].map((b) => t * 216 + b * 54 + 8),
  sirky: [54, 54, 54, 54],
}))

describe('duplikace', () => {
  it('kopie umístěného tabu jde do odložených s novým id, originál zůstává', () => {
    const puvodni = { ...tab('a', { A: { 0: '5' } }, { sirka: 12 }), misto: pod(1) }
    const z = zapis(sekce([2], [puvodni]))
    const { zapis: po, id } = duplikujTab(z, 'a', () => 'b')
    expect(id).toBe('b')
    expect(mista(po.sekce[0].taby)).toEqual([['a', pod(1)]])
    const { misto: _m, ...bezMista } = puvodni
    expect(po.odlozene_taby).toEqual([{ ...bezMista, id: 'b' }])
    po.odlozene_taby[0].mrizka.A[0] = '7'
    expect(po.sekce[0].taby[0].mrizka.A[0]).toBe('5')
  })
  it('neznámé id nic nemění', () => {
    const z = zapis(sekce([1]))
    expect(duplikujTab(z, 'x')).toEqual({ zapis: z, id: null })
  })
})

describe('rozložení a roztažení', () => {
  it('nestažený tab sedí na doby, u konce řádku se posune', () => {
    const r = rozlozTab(tab('a'), sloty, 1, TAKT)
    expect(r.xs.filter((_, i) => i % 2 === 0)).toEqual([224, 278, 332, 386])
    expect(rozlozTab(tab('a', {}, { delka: 2 }), sloty, 3, TAKT).odSlotu).toBe(2)
  })

  it('čáry tabu leží na hranicích taktů, ne u políček', () => {
    expect(rozlozTab(tab('a', {}, { delka: 2 }), sloty, 1, TAKT).cary).toEqual([216, 432])
    expect(rozlozTab(tab('a', {}, { delka: 2, sirka: 24 }), sloty, 0, TAKT).cary).toEqual([0, 324])
  })

  it('roztažený má políčka rovnoměrně', () => {
    const r = rozlozTab(tab('a', {}, { sirka: 16 }), sloty, 0, TAKT)
    expect(r.xs).toEqual([0, 54, 108, 162, 216, 270, 324, 378])
  })

  it('úchyt přichytává po půl taktu v mezích', () => {
    expect(sirkaZTazeni(430, sloty, 0, 1)).toBe(16)
    expect(sirkaZTazeni(330, sloty, 0, 1)).toBe(12)
    expect(sirkaZTazeni(10, sloty, 0, 1)).toBe(8)
    expect(sirkaZTazeni(5000, sloty, 2, 1)).toBe(16)
    expect(sirkaZTazeni(5000, sloty, 3, 2)).toBe(16)
  })

  it('roztažení se ukládá jen když přesahuje takty', () => {
    const z = pridejTab(zapis(sekce([4])), tab('a'), { sekceIdx: 0, misto: pod(0) })
    const siroky = nastavSirku(z, 'a', 16)
    expect(siroky.sekce[0].taby[0].sirka).toBe(16)
    expect('sirka' in nastavSirku(siroky, 'a', 8).sekce[0].taby[0]).toBe(false)
  })

  it('pruhy: překrývající se pod sebou', () => {
    const p = (odSlotu, doSlotu) => ({ odSlotu, doSlotu, popisekOd: odSlotu * 100, obsahDo: doSlotu * 100 - 10 })
    expect(rozvrhniPruhy([p(0, 2), p(1, 2), p(2, 3)]).map((r) => r.length)).toEqual([2, 1])
  })
})

describe('převod tabu pod řádkem', () => {
  const linka = (struna, ...takty) => ({ struna, takty })
  const doby = (a = '', b = '') => [a, b, '', '']

  it('kytarové struny → Kytara, text doby do jejího prvního políčka', () => {
    const r = { ...radek(2), pod: [linka('e', doby('3'), doby()), linka('A', doby('', '5'), doby('12'))] }
    const { ok, bloky } = prevedPod(r, TAKT, () => 'n')
    expect(ok).toBe(true)
    expect(bloky[0].tab).toMatchObject({ nastroj: 'kyt', deleni: 8, delka: 2 })
    expect(bloky[0].tab.mrizka.e[0]).toBe('3')
    expect(bloky[0].tab.mrizka.A[2]).toBe('5')
    expect(bloky[0].tab.mrizka.A[8]).toBe('12')
  })

  it('basové struny → Basa 5, delší řádek po 4 taktech', () => {
    const r = { ...radek(6), pod: [linka('G', ...Array(6).fill(doby('1')))] }
    const { bloky } = prevedPod(r, TAKT, () => 'n')
    expect(bloky.map((b) => [b.tab.nastroj, b.tab.delka, b.lokalniTakt])).toEqual([
      ['b5', 4, 0],
      ['b5', 2, 4],
    ])
  })

  it('delší text se rozloží do políček, co se nevejde, převod zastaví', () => {
    const r = { ...radek(1), pod: [linka('A', doby('5-7-5'))] }
    expect(prevedPod(r, TAKT).bloky[0].tab.mrizka.A.slice(0, 3)).toEqual(['5', '7', '5'])
    expect(prevedPod({ ...radek(1), pod: [linka('A', doby('riff'))] }, TAKT).ok).toBe(false)
    expect(prevedPod({ ...radek(1), pod: [linka('', doby('5'))] }, TAKT).ok).toBe(false)
    expect(prevedPod({ ...radek(1), pod: [linka('A', doby())] }, TAKT).ok).toBe(false)
  })

  it('v zápisu: pod zmizí, blok je pod prvním taktem řádku', () => {
    const s = sekce([2, 1])
    s.radky[1].pod = [linka('A', doby('5'))]
    const { zapis: po } = prevedPodVZapisu(zapis(s), 0, 1)
    expect('pod' in po.sekce[0].radky[1]).toBe(false)
    expect(po.sekce[0].taby[0].misto).toEqual(pod(2))
  })
})
