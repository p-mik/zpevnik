import { describe, expect, test } from 'vitest'
import {
  duplikujSekci,
  nastavKrat,
  nastavPoznamku,
  odeberTaktZeSekce,
  prepniPod,
  pridejTaktDoRadku,
  rozdelRadekOdTaktu,
  rozdelSekciOdRadku,
  spojRadekSPredchozim,
  spojSeSPredchozi,
  upravPod,
} from './akordovyModel'

const takt = (a) => ({ bunky: [a, '', '', ''] })
const radek = (akordy, pod) => (pod ? { takty: akordy.map(takt), pod } : { takty: akordy.map(takt) })
const sekce = (...radky) => ({ nazev: 'solo', radky, repetice: [], volty: [] })

describe('tab pod řádkem', () => {
  test('zapnutí vytvoří prázdné stringy, vypnutí klíč smaže', () => {
    const zapnuty = prepniPod(radek(['A', 'B']))
    expect(zapnuty.pod).toEqual(['', ''])
    expect('pod' in prepniPod(zapnuty)).toBe(false)
  })
  test('úprava změní jen daný takt', () => {
    expect(upravPod(radek(['A', 'B'], ['', '']), 1, '757').pod).toEqual(['', '757'])
  })
  test('přidání taktu přidá prázdný prvek na konec', () => {
    expect(pridejTaktDoRadku(radek(['A'], ['1']), 4).pod).toEqual(['1', ''])
    expect('pod' in pridejTaktDoRadku(radek(['A']), 4)).toBe(false)
  })
  test('smazání taktu odebere prvek na stejném indexu', () => {
    const s = sekce(radek(['A', 'B', 'C'], ['1', '2', '3']))
    expect(odeberTaktZeSekce(s, 0, 1).radky[0].pod).toEqual(['1', '3'])
  })
  test('smazání posledního taktu řádku smaže řádek i s pod', () => {
    const s = sekce(radek(['A'], ['1']), radek(['B']))
    expect(odeberTaktZeSekce(s, 0, 0).radky).toEqual([radek(['B'])])
  })
  test('rozdělení řádku rozdělí pod ve stejném místě', () => {
    const s = sekce(radek(['A', 'B', 'C'], ['1', '2', '3']))
    const r = rozdelRadekOdTaktu(s, 0, 1)
    expect(r.sekce.radky.map((x) => x.pod)).toEqual([['1'], ['2', '3']])
  })
  test('spojení řádků spojí pod', () => {
    const s = sekce(radek(['A'], ['1']), radek(['B'], ['2']))
    expect(spojRadekSPredchozim(s, 1).radky[0].pod).toEqual(['1', '2'])
  })
  test('spojení doplní prázdné, když pod měl jen jeden řádek', () => {
    const horni = sekce(radek(['A'], ['1']), radek(['B', 'C']))
    expect(spojRadekSPredchozim(horni, 1).radky[0].pod).toEqual(['1', '', ''])
    const dolni = sekce(radek(['A']), radek(['B'], ['2']))
    expect(spojRadekSPredchozim(dolni, 1).radky[0].pod).toEqual(['', '2'])
  })
  test('spojení řádků bez pod klíč nepřidá', () => {
    expect('pod' in spojRadekSPredchozim(sekce(radek(['A']), radek(['B'])), 1).radky[0]).toBe(false)
  })
  test('rozdělení, spojení i duplikace sekce pod zachová', () => {
    const s = sekce(radek(['A'], ['1']), radek(['B'], ['2']))
    const { puvodni, nova } = rozdelSekciOdRadku(s, 1)
    expect([puvodni.radky[0].pod, nova.radky[0].pod]).toEqual([['1'], ['2']])
    expect(spojSeSPredchozi(puvodni, nova).radky.map((r) => r.pod)).toEqual([['1'], ['2']])
    expect(duplikujSekci([s], 0)[1].radky.map((r) => r.pod)).toEqual([['1'], ['2']])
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
