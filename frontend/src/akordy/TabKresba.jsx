import { POMLCKA, pouziteStruny, textyRady } from './taby'
import './Taby.css'

export const VYSKA_STRUNY = 15
export const SIRKA_ZNAKU = 6.6 // JetBrains Mono 11px

// Struny, políčka a čáry na daných x: `cary` = začátky taktů tabu (první je
// čára za jmény strun). Rodič je position:relative.
export function TabKresba({ tab, struny, xs, cary, popisekDo }) {
  return (
    <>
      {cary.map((x, k) => (
        <span key={k} className="tab-cara" style={{ left: x, height: struny.length * VYSKA_STRUNY }} />
      ))}
      {struny.map((struna, r) => (
        <span key={struna}>
          <span
            className="tab-struna"
            style={{ left: popisekDo - SIRKA_ZNAKU, top: r * VYSKA_STRUNY }}
          >
            {struna}
          </span>
          {textyRady(tab.mrizka[struna]).map(({ i, text, pomlcka }) => (
            <span
              key={i}
              className={pomlcka ? 'tab-pole tab-pomlcka' : 'tab-pole'}
              style={{ left: xs[i], top: r * VYSKA_STRUNY }}
            >
              {pomlcka ? POMLCKA : text}
            </span>
          ))}
        </span>
      ))}
    </>
  )
}

// Rovnoměrný náhled (okénko, odložené): přesně to, co se vloží.
export default function TabNahled({ tab, maxSirka = Infinity }) {
  const struny = pouziteStruny(tab)
  if (!struny.length) return <p className="tab-nahled-prazdny">Zatím prázdný tab.</p>
  const pocet = tab.mrizka[struny[0]].length
  // V úzkém panelu se políčka zhustí, ať se tab vejde bez posuvníku.
  const krok = Math.max(8, Math.min(tab.deleni === 16 ? 13 : 18, (maxSirka - 26) / pocet))
  const xs = Array.from({ length: pocet }, (_, i) => 18 + i * krok)
  const naTakt = pocet / tab.delka
  const cary = Array.from({ length: tab.delka }, (_, k) => xs[k * naTakt] - 3)
  return (
    <div className="tab-nahled">
      <div
        className="tab-nahled-platno"
        style={{ width: 18 + pocet * krok + 8, height: struny.length * VYSKA_STRUNY }}
      >
        <TabKresba tab={tab} struny={struny} xs={xs} cary={cary} popisekDo={12} />
      </div>
    </div>
  )
}
