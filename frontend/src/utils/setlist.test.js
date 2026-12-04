import { describe, expect, it } from 'vitest'
import {
  hledejProSetlist,
  indexVSetlistu,
  odeberPolozku,
  popisekDataSetlistu,
  poziceVSetlistu,
  presunPolozku,
  pridejPisen,
  prvniVysledek,
  sousedeVSetlistu,
} from './setlist'

// Píseň 1 je v setlistu dvakrát (přídavek).
const POLOZKY = [{ pisen: 1 }, { pisen: 2 }, { pisen: 3 }, { pisen: 1 }]

describe('pozice v setlistu', () => {
  it('duplicitní píseň rozliší podle i', () => {
    expect(indexVSetlistu(POLOZKY, '1', '0')).toBe(0)
    expect(indexVSetlistu(POLOZKY, '1', '3')).toBe(3)
    expect(sousedeVSetlistu(POLOZKY, 3).predchozi).toMatchObject({ pisen: 3, i: 2 })
    expect(sousedeVSetlistu(POLOZKY, 2).dalsi).toMatchObject({ pisen: 1, i: 3 })
  })

  it('na okrajích nikam dál, žádné zacyklení', () => {
    expect(sousedeVSetlistu(POLOZKY, 0).predchozi).toBeNull()
    expect(sousedeVSetlistu(POLOZKY, 3).dalsi).toBeNull()
  })

  it('po přeskládání najde nejbližší výskyt, odebraná píseň je -1', () => {
    expect(indexVSetlistu(POLOZKY, 1, 2)).toBe(3)
    expect(indexVSetlistu(POLOZKY, 2, 9)).toBe(1)
    expect(indexVSetlistu(POLOZKY, 7, 0)).toBe(-1)
    expect(sousedeVSetlistu(POLOZKY, -1)).toEqual({ predchozi: null, dalsi: null })
  })
})

const PISNE = [
  { id: 10, kod: 5, nazev: 'Léto 201', interpret: '' },
  { id: 11, kod: 201, nazev: 'Anděl', interpret: 'Kryl' },
  { id: 12, kod: 215, nazev: 'Batalion', interpret: '' },
]

describe('editor setlistu', () => {
  it('přidá na konec i podruhé a ví, kde už píseň je', () => {
    let s = pridejPisen([], PISNE[1])
    s = pridejPisen(s, PISNE[2])
    expect(poziceVSetlistu(s, 11)).toEqual([1])
    s = pridejPisen(s, PISNE[1])
    expect(s.map((p) => p.pisen)).toEqual([11, 12, 11])
    expect(new Set(s.map((p) => p.klic)).size).toBe(3)
    expect(poziceVSetlistu(s, 11)).toEqual([1, 3])
  })

  it('přesun a odebrání', () => {
    const s = [{ klic: 1 }, { klic: 2 }, { klic: 3 }]
    expect(presunPolozku(s, 2, 1).map((p) => p.klic)).toEqual([1, 3, 2])
    expect(presunPolozku(s, 0, 2).map((p) => p.klic)).toEqual([2, 3, 1])
    expect(presunPolozku(s, 0, -1)).toBe(s)
    expect(presunPolozku(s, 2, 3)).toBe(s)
    expect(odeberPolozku(s, 1).map((p) => p.klic)).toEqual([1, 3])
  })

  it('Enter bere první výsledek, přesné číslo má přednost', () => {
    expect(prvniVysledek(PISNE, '201').id).toBe(11)
    expect(hledejProSetlist(PISNE, '201').map((p) => p.id)).toEqual([11, 10])
    expect(prvniVysledek(PISNE, 'batal').id).toBe(12)
    expect(prvniVysledek(PISNE, '  ')).toBeNull()
    expect(prvniVysledek(PISNE, 'nic takového')).toBeNull()
  })

  it('datum v řádku', () => {
    expect(popisekDataSetlistu('2026-12-12')).toBe('so 12. 12.')
    expect(popisekDataSetlistu(null)).toBe('')
  })
})
