import { describe, expect, test } from 'vitest'
import { jeNizObsah, jeTap, krokScrollu, vyberFit } from './stageScroll'
import { akceKlavesy } from './usePagingKeys'

describe('vyberFit', () => {
  test('stránka vyšší než A4 se fituje na šířku', () => {
    expect(vyberFit(595, 1783)).toBe('width')
    expect(vyberFit(595, 900)).toBe('width')
  })
  test('A4 a nižší zůstává celá, na jakémkoli displeji', () => {
    expect(vyberFit(595.28, 841.89)).toBe('contain')
    expect(vyberFit(612, 792)).toBe('contain')
    expect(vyberFit(595, 622)).toBe('contain')
    expect(vyberFit(842, 595)).toBe('contain')
  })
})

describe('krokScrollu', () => {
  const rozmery = (scrollTop) => ({ scrollTop, clientHeight: 1000, scrollHeight: 2300 })
  test('dolů o 85 % výšky, nejvýš na konec', () => {
    expect(krokScrollu(1, rozmery(0))).toBe(850)
    expect(krokScrollu(1, rozmery(850))).toBe(1300)
  })
  test('na konci a na začátku vrací null (otočit stránku)', () => {
    expect(krokScrollu(1, rozmery(1300))).toBeNull()
    expect(krokScrollu(-1, rozmery(0))).toBeNull()
  })
  test('nahoru nejvýš na začátek', () => {
    expect(krokScrollu(-1, rozmery(500))).toBe(0)
  })
  test('stránka bez scrollu rovnou otáčí', () => {
    const r = { scrollTop: 0, clientHeight: 1000, scrollHeight: 1001 }
    expect(krokScrollu(1, r)).toBeNull()
    expect(jeNizObsah(r)).toBe(false)
  })
})

describe('jeTap', () => {
  const start = { x: 100, y: 100, scrollTop: 0 }
  test('malý pohyb je tap, tah nebo scroll ne', () => {
    expect(jeTap(start, { x: 105, y: 108, scrollTop: 0 })).toBe(true)
    expect(jeTap(start, { x: 100, y: 111, scrollTop: 0 })).toBe(false)
    expect(jeTap(start, { x: 100, y: 100, scrollTop: 40 })).toBe(false)
  })
})

describe('akceKlavesy', () => {
  test('svislé klávesy a mezerník scrollují, vodorovné listují', () => {
    for (const k of ['PageDown', ' ', 'ArrowDown']) expect(akceKlavesy(k)).toBe('dolu')
    for (const k of ['PageUp', 'ArrowUp']) expect(akceKlavesy(k)).toBe('nahoru')
    expect(akceKlavesy('ArrowLeft')).toBe('predchozi')
    expect(akceKlavesy('ArrowRight')).toBe('dalsi')
    expect(akceKlavesy('a')).toBeNull()
  })
})
