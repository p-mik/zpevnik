import { describe, expect, it } from 'vitest'
import { popisekVerze, rezimUpravy, viditelneVerze } from './verzePopisky'

const JA = { id: 1, username: 'ja', role: 'clen' }
const ADMIN = { id: 9, username: 'admin', role: 'admin' }
const v = (zdroj, stav, vlastnik = null, cislo = 2) => ({
  zdroj,
  stav,
  cislo,
  vlastnik: vlastnik && { id: vlastnik, username: vlastnik === 1 ? 'ja' : 'Franta' },
})

describe('popisekVerze', () => {
  it.each([
    [v('akordy', 'personal', 1), 'Moje akordy · v2'],
    [v('akordy', 'confirmed', 1), 'Moje akordy · v2'],
    [v('akordy', 'personal', 3), 'Akordy Franta · v2'],
    [v('akordy', 'confirmed'), 'Akordy · v2'],
    [v('pdf', 'download'), 'Původní PDF · v2'],
    [v('pdf', 'confirmed', 3), 'Potvrzené PDF · v2'],
    [v('pdf', 'personal', 1), 'Moje PDF · v2'],
    [v('pdf', 'personal', 3), 'PDF Franta · v2'],
    [v('pdf', 'personal'), 'PDF Osobní · v2'],
    [v('pdf', 'draft'), 'PDF Koncept · v2'],
    [v('pdf', 'handmade'), 'PDF Ručně vyrobené · v2'],
    [v('pdf', 'download', null, null), 'Původní PDF'],
  ])('%o → %s', (verze, ocekavano) => {
    expect(popisekVerze(verze, JA)).toBe(ocekavano)
  })
})

describe('viditelnost a režim úpravy', () => {
  const cizi = v('akordy', 'personal', 3)

  it('cizí osobní verzi vidí jen admin', () => {
    expect(viditelneVerze([cizi], JA)).toEqual([])
    expect(viditelneVerze([cizi], ADMIN)).toEqual([cizi])
    expect(rezimUpravy(cizi, JA, true)).toBeNull()
  })

  it('editor jen pro akordy, širokou obrazovku a právo zápisu', () => {
    expect(rezimUpravy(v('akordy', 'personal', 1), JA, true)).toBe('editor')
    expect(rezimUpravy(cizi, ADMIN, true)).toBe('editor')
    expect(rezimUpravy(v('akordy', 'personal', 1), JA, false)).toBe('poznamky')
    expect(rezimUpravy(v('akordy', 'confirmed'), JA, true)).toBe('poznamky')
    expect(rezimUpravy(v('pdf', 'download'), JA, true)).toBe('poznamky')
    expect(rezimUpravy(null, JA, true)).toBeNull()
  })
})
