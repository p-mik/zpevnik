import { useLayoutEffect, useRef, useState } from 'react'
import {
  popisSirky,
  popisTabu,
  pouziteStruny,
  rozlozTab,
  rozvrhniPruhy,
  sirkaZTazeni,
} from './taby'
import { SIRKA_ZNAKU, TabKresba, VYSKA_STRUNY } from './TabKresba'
import './Taby.css'

const TAKTU_V_MRIZCE = 4
const ODSAZENI_AKORDU = 8 // padding-left buňky akordu
const VYSKA_PATY = 24 // popisek šířky / menu pod tabem

// Takty mřížky: změřené takty řádku a za nimi do čtyř prázdné výchozí délky.
function zmerSloty(taktyEl, dob, sirkaDoby) {
  const sloty = [...(taktyEl?.children || [])].map((takt) => {
    const doby = [...takt.querySelectorAll('.akordy-doba')]
    return {
      od: takt.offsetLeft,
      do: takt.offsetLeft + takt.offsetWidth,
      kotvy: doby.map((d) => takt.offsetLeft + d.offsetLeft + ODSAZENI_AKORDU),
      sirky: doby.map((d) => d.offsetWidth),
    }
  })
  while (sloty.length < TAKTU_V_MRIZCE) {
    const od = sloty.length ? sloty[sloty.length - 1].do : 0
    sloty.push({
      od,
      do: od + dob * sirkaDoby,
      kotvy: Array.from({ length: dob }, (_, b) => od + b * sirkaDoby + ODSAZENI_AKORDU),
      sirky: Array(dob).fill(sirkaDoby),
    })
  }
  return sloty
}

// Taby pod jedním řádkem (`podTakty` — měří se předchozí sourozenec) nebo jeden
// blok mezi řádky. `polozky` = [{tab, lokalniTakt}].
export default function TabyVrstva({
  polozky,
  takt,
  podTakty,
  sirkaDoby,
  vybrany,
  onPointerDownTabu,
  onKlikTabu,
  onUpravit,
  onDuplikovat,
  onOdlozit,
  onSmazat,
  onSirka,
}) {
  const ref = useRef(null)
  const [sloty, setSloty] = useState(null)

  useLayoutEffect(() => {
    const taktyEl = podTakty ? ref.current?.previousElementSibling : null
    const zmer = () => {
      const nove = zmerSloty(taktyEl, takt.dob, sirkaDoby)
      setSloty((stare) => (JSON.stringify(stare) === JSON.stringify(nove) ? stare : nove))
    }
    zmer()
    if (!taktyEl) return undefined
    const pozorovatel = new ResizeObserver(zmer)
    pozorovatel.observe(taktyEl)
    return () => pozorovatel.disconnect()
  })

  const rozlozene = (sloty ? polozky : []).flatMap(({ tab, lokalniTakt }) => {
    const struny = pouziteStruny(tab)
    if (!struny.length) return []
    const r = rozlozTab(tab, sloty, lokalniTakt, takt)
    const xs = r.poDobach ? r.xs : r.xs.map((x) => x + ODSAZENI_AKORDU)
    const popisekDo = r.cary[0] - 3 // jména strun před čárou na začátku tabu
    const konce = struny.flatMap((s) =>
      tab.mrizka[s].flatMap((text, i) => (text ? [xs[i] + text.length * SIRKA_ZNAKU] : [])),
    )
    return [
      {
        ...r,
        xs,
        tab,
        lokalniTakt,
        struny,
        popisekDo,
        popisekOd: popisekDo - SIRKA_ZNAKU,
        obsahDo: Math.max(...konce),
      },
    ]
  })

  // Všechny taby v jedné vrstvě (ne po pruzích), ať se element při roztahování
  // nepřemontuje a nepřijde o zachycený ukazatel.
  const horni = new Map()
  let vyska = 0
  for (const pruh of rozvrhniPruhy(rozlozene)) {
    pruh.forEach((p) => horni.set(p.tab.id, vyska))
    vyska += Math.max(...pruh.map((p) => p.struny.length)) * VYSKA_STRUNY + VYSKA_PATY
  }
  const sirka = Math.max(0, ...rozlozene.map((p) => p.do))

  function tahni(e, p) {
    if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
    const x = e.clientX - ref.current.getBoundingClientRect().left
    onSirka(p.tab.id, sirkaZTazeni(x, sloty, p.lokalniTakt, p.tab.delka))
  }

  return (
    <div ref={ref} className="taby-vrstva" style={{ height: vyska, minWidth: sirka }}>
      {rozlozene.map((p) => {
        const levy = p.popisekOd - 2
        const pravy = Math.max(p.do, p.obsahDo) + 2
        const jeVybrany = vybrany === p.tab.id
        const vyskaKresby = p.struny.length * VYSKA_STRUNY
        return (
          <div
            key={p.tab.id}
            className={`tab-blok${jeVybrany ? ' tab-blok-vybrany' : ''}`}
            style={{ left: levy, top: horni.get(p.tab.id), width: pravy - levy }}
            data-tab={p.tab.id}
          >
            <div
              className="tab-blok-kresba"
              role="button"
              tabIndex={0}
              aria-label={`Tab ${popisTabu(p.tab)}`}
              aria-pressed={jeVybrany}
              style={{ height: vyskaKresby }}
              onPointerDown={(e) => onPointerDownTabu(e, p.tab.id)}
              onClick={() => onKlikTabu(p.tab.id)}
              onKeyDown={(e) => {
                if (e.key !== 'Enter' && e.key !== ' ') return
                e.preventDefault()
                onKlikTabu(p.tab.id)
              }}
            >
              <TabKresba
                tab={p.tab}
                struny={p.struny}
                xs={p.xs.map((x) => x - levy)}
                cary={p.cary.map((x) => x - levy)}
                popisekDo={p.popisekDo - levy}
              />
            </div>
            <span
              className="tab-uchyt"
              role="separator"
              aria-label="Roztáhnout tab"
              title="Roztáhnout"
              style={{ height: vyskaKresby }}
              onPointerDown={(e) => {
                e.preventDefault()
                e.currentTarget.setPointerCapture(e.pointerId)
              }}
              onPointerMove={(e) => tahni(e, p)}
            />
            {jeVybrany ? (
              <div className="tab-menu">
                <button type="button" onClick={() => onUpravit(p.tab.id)}>
                  Upravit
                </button>
                <button type="button" onClick={() => onDuplikovat(p.tab.id)}>
                  Duplikovat
                </button>
                <button type="button" onClick={() => onOdlozit(p.tab.id)}>
                  Odložit
                </button>
                <button type="button" onClick={() => onSmazat(p.tab.id)}>
                  Smazat
                </button>
              </div>
            ) : (
              <span className="tab-popis-sirky">{popisSirky(p.tab)}</span>
            )}
          </div>
        )
      })}
    </div>
  )
}
