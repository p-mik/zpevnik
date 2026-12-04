import { describe, expect, it } from 'vitest'
import { filtrujPisne } from './hledani'

const PISNE = [
  { id: 1, kod: 201, nazev: 'Žízeň', interpret: 'Kapela' },
  { id: 2, kod: 20, nazev: 'Řeka', interpret: 'Čechomor' },
  { id: 3, kod: 120, nazev: 'Léto 2000', interpret: '' },
  { id: 4, kod: 7, nazev: 'Anděl', interpret: 'Kryl' },
]
const ids = (dotaz) => filtrujPisne(PISNE, dotaz).map((p) => p.id)

describe('filtrujPisne', () => {
  it('bez dotazu vrací vše podle kódu', () => {
    expect(ids('  ')).toEqual([4, 2, 3, 1])
  })

  it('číslo hledá prefix kódu (i v názvu), ne prostředek kódu', () => {
    expect(ids('20')).toEqual([2, 3, 1])
    expect(ids('12')).toEqual([3])
    expect(ids('007')).toEqual([4])
  })

  it('název a interpret bez diakritiky a velikosti písmen', () => {
    expect(ids('zizen')).toEqual([1])
    expect(ids('REKA')).toEqual([2])
    expect(ids('cechom')).toEqual([2])
    expect(ids('Andě')).toEqual([4])
  })

  it('víc slov: každé zvlášť, sedět musí všechna', () => {
    expect(ids('kryl andel')).toEqual([4])
    expect(ids('  andel   kryl ')).toEqual([4])
    expect(ids('20 reka')).toEqual([2])
    expect(ids('andel cechomor')).toEqual([])
  })
})
