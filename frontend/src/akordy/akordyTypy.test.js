import { describe, expect, test } from 'vitest'
import {
  TYPY_SEKCE,
  barvaTypuVar,
  efektivniTyp,
  odvodTypSekce,
  rozlozBunku,
} from './akordyTypy'
import { PRAZDNY_ZAPIS, nastavTypSekce } from './akordovyModel'
// STEJNÁ sada případů jako pytest (zpevnik/tests.py) — drží obě strany pohromadě.
import pripady from '../../../tests/fixtures/akordy_typy_pripady.json'

describe('odvodTypSekce (sdílená sada případů)', () => {
  test.each(pripady.typ_sekce)('%j → %s', (nazev, typ) => {
    expect(odvodTypSekce(nazev)).toBe(typ)
  })
})

describe('rozlozBunku (sdílená sada případů)', () => {
  test.each(pripady.bunka)('%j', (text, druh, akord, bas, stopka, vykresli, akord2, sipka) => {
    const r = rozlozBunku(text)
    expect(r.sipka).toBe(sipka ?? null)
    expect(r.druh).toBe(druh)
    expect(r.akord).toBe(akord)
    expect(r.bas).toBe(bas)
    expect(r.akord2).toBe(akord2 ?? null)
    expect(r.stopka).toBe(stopka)
    if (druh !== 'prazdne' && druh !== 'akord') expect(r.text).toBe(vykresli)
  })
})

describe('efektivniTyp', () => {
  test('výslovný typ má přednost před názvem', () => {
    expect(efektivniTyp({ nazev: 'night', typ: 'ref' })).toBe('ref')
  })
  test('bez typu se odvodí z názvu', () => {
    expect(efektivniTyp({ nazev: 'Refrén' })).toBe('ref')
  })
})

describe('barvaTypuVar', () => {
  test('každý typ má token --akordy-*', () => {
    for (const typ of TYPY_SEKCE) expect(barvaTypuVar(typ)).toMatch(/^var\(--akordy-[a-z]+\)$/)
  })
})

describe('nastavTypSekce', () => {
  test('nastaví typ výslovně', () => {
    expect(nastavTypSekce({ nazev: 'X' }, 'ref')).toEqual({ nazev: 'X', typ: 'ref' })
  })
  test('null smaže klíč typ (zpět na auto)', () => {
    const vysledek = nastavTypSekce({ nazev: 'X', typ: 'ref' }, null)
    expect(vysledek).toEqual({ nazev: 'X' })
    expect('typ' in vysledek).toBe(false)
  })
})

test('prázdný zápis je schéma 3', () => {
  expect(PRAZDNY_ZAPIS.schema).toBe(3)
})
