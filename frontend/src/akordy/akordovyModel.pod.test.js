import { describe, expect, test } from 'vitest'
import {
  MAX_LINEK_POD,
  aplikujZmenuTaktuNaVyber,
  aplikujZmenuVychozihoTaktu,
  dalsiPoleTabu,
  zpusobiZtratuZmenaVychozihoTaktu,
  duplikujSekci,
  nastavKrat,
  nastavPoznamku,
  normalizujZapis,
  odeberTaktZeSekce,
  posunLinku,
  prepniPod,
  pridejLinku,
  pridejTaktDoRadku,
  rozdelRadekOdTaktu,
  rozdelSekciOdRadku,
  smazLinku,
  spojRadekSPredchozim,
  spojSeSPredchozi,
  upravPod,
  upravStrunu,
} from './akordovyModel'

const takt = (a) => ({ bunky: [a, '', '', ''] })
const radek = (akordy, pod) => (pod ? { takty: akordy.map(takt), pod } : { takty: akordy.map(takt) })
// Text taktu v první ze 4 dob, ostatní prázdné.
const linka = (struna, ...takty) => ({ struna, takty: takty.map((t) => [t, '', '', '']) })
const sekce = (...radky) => ({ nazev: 'solo', radky, repetice: [], volty: [] })

describe('tab pod řádkem', () => {
  test('oba starší tvary se převedou, nový zůstane, prázdný zmizí', () => {
    const nova = [linka('e', '1')]
    const zapis = {
      sekce: [
        sekce(
          radek(['A', 'B'], ['1 2', '']),
          radek(['A', 'B'], [{ struna: 'e', takty: ['1 2', ''] }]),
          radek(['A'], nova),
          radek(['A'], []),
        ),
      ],
    }
    const radky = normalizujZapis(zapis).sekce[0].radky
    expect(radky[0].pod).toEqual([linka('', '1 2', '')])
    expect(radky[1].pod).toEqual([linka('e', '1 2', '')])
    expect(radky[2].pod).toEqual(nova)
    expect('pod' in radky[3]).toBe(false)
  })
  test('Tab jde po dobách: struna, takty, další linka, ven', () => {
    const r = { takty: [{ bunky: ['', ''] }, { bunky: [''] }], pod: [{}, {}] }
    const poz = (linkaIdx, taktIdx, dobaIdx = 0) => ({ linkaIdx, taktIdx, dobaIdx })
    expect(dalsiPoleTabu(r, poz(0, -1), 1)).toEqual(poz(0, 0, 0))
    expect(dalsiPoleTabu(r, poz(0, 0, 0), 1)).toEqual(poz(0, 0, 1))
    expect(dalsiPoleTabu(r, poz(0, 0, 1), 1)).toEqual(poz(0, 1, 0))
    expect(dalsiPoleTabu(r, poz(0, 1, 0), 1)).toEqual(poz(1, -1))
    expect(dalsiPoleTabu(r, poz(1, -1), -1)).toEqual(poz(0, 1, 0))
    expect(dalsiPoleTabu(r, poz(1, 1, 0), 1)).toBe('za')
    expect(dalsiPoleTabu(r, poz(0, -1), -1)).toBe('pred')
  })
  test('změna počtu dob ořízne/doplní tab stejně jako bunky a hlídá ztrátu', () => {
    const r = radek(['A', 'B'], [{ struna: 'e', takty: [['1', '', '3', ''], ['', '', '', '']] }])
    const zapis = { takt: { dob: 4, hodnota: 4 }, sekce: [sekce(r)] }
    expect(zpusobiZtratuZmenaVychozihoTaktu(zapis.sekce, 2)).toBe(true)
    expect(zpusobiZtratuZmenaVychozihoTaktu(zapis.sekce, 3)).toBe(false)
    expect(aplikujZmenuVychozihoTaktu(zapis.sekce, 2)[0].radky[0].pod[0].takty).toEqual([
      ['1', ''],
      ['', ''],
    ])
    const vyber = [{ sekceIdx: 0, radekIdx: 0, bunkaIdxVRadku: 0 }]
    const po = aplikujZmenuTaktuNaVyber(zapis, vyber, { dob: 6, hodnota: 8 })
    expect(po.sekce[0].radky[0].pod[0].takty).toEqual([
      ['1', '', '3', '', '', ''],
      ['', '', '', ''],
    ])
  })
  test('zapnutí přidá jednu prázdnou linku, vypnutí klíč smaže', () => {
    const zapnuty = prepniPod(radek(['A', 'B']))
    expect(zapnuty.pod).toEqual([linka('', '', '')])
    expect('pod' in prepniPod(zapnuty)).toBe(false)
  })
  test('úprava změní jen danou linku a takt', () => {
    const r = radek(['A', 'B'], [linka('e', '', ''), linka('A', '', '')])
    expect(upravPod(r, 1, 1, 0, '757').pod).toEqual([linka('e', '', ''), linka('A', '', '757')])
    expect(upravPod(r, 0, 0, 2, '5').pod[0].takty[0]).toEqual(['', '', '5', ''])
    expect(upravStrunu(r, 0, 'H').pod[0].struna).toBe('H')
  })
  test('přidání linky, nejvýš šest', () => {
    let r = prepniPod(radek(['A', 'B']))
    for (let i = 0; i < 10; i++) r = pridejLinku(r)
    expect(r.pod).toHaveLength(MAX_LINEK_POD)
    expect(r.pod[5]).toEqual(linka('', '', ''))
  })
  test('smazání linky; poslední linka vypne tab', () => {
    const r = radek(['A'], [linka('e', '1'), linka('A', '2')])
    expect(smazLinku(r, 0).pod).toEqual([linka('A', '2')])
    expect('pod' in smazLinku(smazLinku(r, 0), 0)).toBe(false)
  })
  test('přesun linky, mimo rozsah beze změny', () => {
    const r = radek(['A'], [linka('e', '1'), linka('A', '2')])
    expect(posunLinku(r, 1, -1).pod).toEqual([linka('A', '2'), linka('e', '1')])
    expect(posunLinku(r, 0, -1)).toBe(r)
    expect(posunLinku(r, 1, 1)).toBe(r)
  })

  const dveLinky = () => radek(['A', 'B', 'C'], [linka('e', '1', '2', '3'), linka('A', '4', '5', '6')])

  test('přidání taktu prodlouží všechny linky', () => {
    expect(pridejTaktDoRadku(dveLinky(), 4).pod).toEqual([
      linka('e', '1', '2', '3', ''),
      linka('A', '4', '5', '6', ''),
    ])
    expect('pod' in pridejTaktDoRadku(radek(['A']), 4)).toBe(false)
  })
  test('smazání taktu odebere stejný index ze všech linek', () => {
    expect(odeberTaktZeSekce(sekce(dveLinky()), 0, 1).radky[0].pod).toEqual([
      linka('e', '1', '3'),
      linka('A', '4', '6'),
    ])
  })
  test('smazání posledního taktu řádku smaže řádek i s pod', () => {
    const s = sekce(radek(['A'], [linka('e', '1'), linka('A', '2')]), radek(['B']))
    expect(odeberTaktZeSekce(s, 0, 0).radky).toEqual([radek(['B'])])
  })
  test('rozdělení řádku rozdělí všechny linky', () => {
    const r = rozdelRadekOdTaktu(sekce(dveLinky()), 0, 1)
    expect(r.sekce.radky.map((x) => x.pod)).toEqual([
      [linka('e', '1'), linka('A', '4')],
      [linka('e', '2', '3'), linka('A', '5', '6')],
    ])
  })
  test('spojení páruje linky podle struny a doplní prázdné', () => {
    const s = sekce(
      radek(['A'], [linka('e', '1'), linka('A', '2')]),
      radek(['B'], [linka('A', '3'), linka('D', '4')]),
    )
    expect(spojRadekSPredchozim(s, 1).radky[0].pod).toEqual([
      linka('e', '1', ''),
      linka('A', '2', '3'),
      linka('D', '', '4'),
    ])
  })
  test('spojení doplní prázdné, když pod měl jen jeden řádek', () => {
    const horni = sekce(radek(['A'], [linka('e', '1')]), radek(['B', 'C']))
    expect(spojRadekSPredchozim(horni, 1).radky[0].pod).toEqual([linka('e', '1', '', '')])
    const dolni = sekce(radek(['A']), radek(['B'], [linka('e', '2')]))
    expect(spojRadekSPredchozim(dolni, 1).radky[0].pod).toEqual([linka('e', '', '2')])
  })
  test('spojení, které by dalo víc než šest linek, se neprovede', () => {
    const ctyri = (p) => [1, 2, 3, 4].map((i) => linka(`${p}${i}`, 'x'))
    const s = sekce(radek(['A'], ctyri('a')), radek(['B'], ctyri('b')))
    expect(spojRadekSPredchozim(s, 1)).toBe(s)
  })
  test('spojení řádků bez pod klíč nepřidá', () => {
    expect('pod' in spojRadekSPredchozim(sekce(radek(['A']), radek(['B'])), 1).radky[0]).toBe(false)
  })
  test('rozdělení, spojení i duplikace sekce pod zachová', () => {
    const prvni = [linka('e', '1'), linka('A', '2')]
    const druhy = [linka('e', '3'), linka('A', '4')]
    const s = sekce(radek(['A'], prvni), radek(['B'], druhy))
    const { puvodni, nova } = rozdelSekciOdRadku(s, 1)
    expect([puvodni.radky[0].pod, nova.radky[0].pod]).toEqual([prvni, druhy])
    expect(spojSeSPredchozi(puvodni, nova).radky.map((r) => r.pod)).toEqual([prvni, druhy])
    expect(duplikujSekci([s], 0)[1].radky.map((r) => r.pod)).toEqual([prvni, druhy])
  })
})

describe('odkazovaná sekce', () => {
  test('krat: číslo, ořez na 16, prázdné smaže klíč', () => {
    expect(nastavKrat({ nazev: 'x' }, '3').krat).toBe(3)
    expect(nastavKrat({ nazev: 'x' }, '99').krat).toBe(16)
    expect('krat' in nastavKrat({ nazev: 'x', krat: 2 }, '')).toBe(false)
    expect('krat' in nastavKrat({ nazev: 'x', krat: 2 }, '0')).toBe(false)
  })
  test('poznámka: prázdná smaže klíč', () => {
    expect(nastavPoznamku({ nazev: 'x' }, 'podruhé').poznamka).toBe('podruhé')
    expect('poznamka' in nastavPoznamku({ nazev: 'x', poznamka: 'a' }, '')).toBe(false)
  })
})
