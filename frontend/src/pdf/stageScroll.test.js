import { describe, expect, test } from 'vitest'
import { jeNizObsah, jeTap, krokScrollu, vyberFit } from './stageScroll'
import { akceKlavesy } from './usePagingKeys'

describe('vyberFit', () => {
  test('vysoká akordová stránka na iPadu na výšku se fituje na šířku', () => {
    expect(vyberFit(595, 1783, 820, 1180)).toBe('width')
  })
  test('běžná A4 zůstává celá, i po odečtení bezpečných zón', () => {
    expect(vyberFit(595, 842, 820, 1180)).toBe('contain')
    expect(vyberFit(595, 842, 820, 1136)).toBe('contain')
  })
  test('stránka nižší než plocha zůstává celá', () => {
    expect(vyberFit(595, 552, 820, 1180)).toBe('contain')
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
