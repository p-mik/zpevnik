import { describe, expect, it } from 'vitest'
import { cestaCtecky, cestaEditoru, cilNavratu } from './navigace'

const VERZE = { id: 5, pisen: 1 }

describe('navigace mezi čtečkou a editorem', () => {
  it('cesta čtečky nese jen vyplněné parametry', () => {
    expect(cestaCtecky(1)).toBe('/pisne/1/ctecka')
    expect(cestaCtecky(1, { z: '2', verze: 5 })).toBe('/pisne/1/ctecka?z=2&verze=5')
  })

  it('zpet se zakóduje a přečte beze změny', () => {
    const zpet = cestaCtecky(1, { z: 2, verze: 5 })
    const url = new URL(cestaEditoru(5, zpet), 'http://x')
    expect(url.pathname).toBe('/verze-pisni/5/akordy')
    expect(url.searchParams.get('zpet')).toBe(zpet)
    expect(cilNavratu(url.searchParams.get('zpet'), VERZE)).toBe(zpet)
  })

  it('bez zpet vede do čtečky té písně', () => {
    expect(cilNavratu(null, VERZE)).toBe('/pisne/1/ctecka?verze=5')
  })

  it('cizí adresu v zpet nepustí', () => {
    for (const zle of ['https://zle.cz', '//zle.cz', '/\\zle.cz', 'javascript:alert(1)', '/\t/zle.cz']) {
      expect(cilNavratu(zle, VERZE)).toBe('/pisne/1/ctecka?verze=5')
    }
  })
})
