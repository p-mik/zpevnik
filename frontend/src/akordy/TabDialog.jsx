import { useEffect, useRef, useState } from 'react'
import {
  MAX_DELKA,
  MAX_ZNAKU_POLICKA,
  NASTROJE,
  dalsiPolicko,
  hodnotyNaMrizku,
  klicPolicka,
  mrizkaNaHodnoty,
  noveId,
  policekNaDobu,
  polickoOk,
  pouziteStruny,
  sSirkou,
  sirkaTabu,
} from './taby'
import Dotaz from './Dotaz'
import TabNahled from './TabKresba'
import './Taby.css'

function Segmenty({ popisek, volby, hodnota, onZmen }) {
  return (
    <div className="tab-volba">
      <span className="tab-volba-popisek">{popisek}</span>
      <div className="akordy-takt-presety" role="group" aria-label={popisek}>
        {volby.map(([klic, text]) => (
          <button
            key={klic}
            type="button"
            className={`akordy-takt-preset${klic === hodnota ? ' akordy-takt-preset-aktivni' : ''}`}
            aria-pressed={klic === hodnota}
            onClick={() => onZmen(klic)}
          >
            {text}
          </button>
        ))}
      </div>
    </div>
  )
}

// Okénko tabu. `tab` = upravovaný blok, nebo null pro nový.
export default function TabDialog({ tab, takt, vychoziNastroj, popisekVlozit, onVlozit, onZavrit }) {
  const [nastaveni, setNastaveni] = useState(
    tab
      ? { nastroj: tab.nastroj, deleni: tab.deleni, delka: tab.delka }
      : { nastroj: vychoziNastroj, deleni: 8, delka: 1 },
  )
  // Hodnoty podle času, ne podle indexu: přepnutí nastavení tam a zpět nic
  // neztratí.
  const [hodnoty, setHodnoty] = useState(() => (tab ? mrizkaNaHodnoty(tab, takt) : {}))
  const [prazdny, setPrazdny] = useState(false)
  const [ptaSe, setPtaSe] = useState(false)
  const polickaRef = useRef(new Map())
  const mrizka = hodnotyNaMrizku(hodnoty, nastaveni, takt)
  const otisk = JSON.stringify([nastaveni, mrizka])
  const [puvodniOtisk] = useState(otisk)

  const struny = NASTROJE[nastaveni.nastroj].struny
  const pocet = mrizka[struny[0]].length
  const naDobu = policekNaDobu(takt.hodnota, nastaveni.deleni)
  const naTakt = takt.dob * naDobu

  useEffect(() => {
    polickaRef.current.get('0:0')?.focus()
  }, [])

  function zavrit() {
    if (otisk !== puvodniOtisk) setPtaSe(true)
    else onZavrit()
  }

  function nastav(klic, hodnota) {
    setNastaveni((n) => ({ ...n, [klic]: hodnota }))
    setPrazdny(false)
  }

  function napis(struna, i, text) {
    const nizky = text.toLowerCase()
    if (!polickoOk(nizky)) return
    setHodnoty((h) => ({ ...h, [klicPolicka(takt, nastaveni, struna, i)]: nizky }))
    setPrazdny(false)
  }

  function naKlavesu(e, r, i) {
    const { selectionStart, selectionEnd, value } = e.target
    const cil = dalsiPolicko(e, { r, i }, struny.length, pocet, {
      naZacatku: selectionStart === 0 && selectionEnd === 0,
      naKonci: selectionStart === value.length,
    })
    if (cil) {
      e.preventDefault()
      const el = polickaRef.current.get(`${cil.r}:${cil.i}`)
      el?.focus()
      el?.select()
    } else if (e.key === 'Enter') {
      e.preventDefault()
    }
  }

  function vlozit() {
    let novy = { id: tab?.id || noveId(), ...nastaveni, mrizka }
    if (!pouziteStruny(novy).length) {
      setPrazdny(true)
      return
    }
    if (tab && sirkaTabu(tab) > tab.delka * 8) novy = sSirkou(novy, sirkaTabu(tab))
    onVlozit(novy)
  }

  const tridaSloupce = (i) =>
    `${i % naTakt === 0 ? ' tab-takt-zacatek' : ''}${
      Math.floor(i / naDobu) % 2 ? ' tab-doba-seda' : ''
    }`

  return (
    <div
      className="tab-prekryv"
      onKeyDown={(e) => {
        if (e.key === 'Escape') zavrit()
      }}
    >
      <div className="tab-okno" role="dialog" aria-modal="true" aria-label="Tab">
        <div className="tab-volby">
          <Segmenty
            popisek="Nástroj"
            volby={Object.entries(NASTROJE).map(([k, v]) => [k, v.popisek])}
            hodnota={nastaveni.nastroj}
            onZmen={(v) => nastav('nastroj', v)}
          />
          <Segmenty
            popisek="Dělení"
            volby={[
              [8, 'Osminy'],
              [16, 'Šestnáctiny'],
            ]}
            hodnota={nastaveni.deleni}
            onZmen={(v) => nastav('deleni', v)}
          />
          <Segmenty
            popisek="Délka"
            volby={Array.from({ length: MAX_DELKA }, (_, i) => [i + 1, `${i + 1} t.`])}
            hodnota={nastaveni.delka}
            onZmen={(v) => nastav('delka', v)}
          />
        </div>

        <div className="tab-mrizka-scroll">
          <table className="tab-mrizka">
            <thead>
              <tr>
                <th />
                {Array.from({ length: pocet }, (_, i) => (
                  <th key={i} className={tridaSloupce(i)}>
                    {i % naDobu === 0 ? (Math.floor(i / naDobu) % takt.dob) + 1 : ''}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {struny.map((struna, r) => (
                <tr key={struna}>
                  <th scope="row">{struna}</th>
                  {mrizka[struna].map((text, i) => (
                    <td key={i} className={tridaSloupce(i)}>
                      <input
                        ref={(el) => {
                          if (el) polickaRef.current.set(`${r}:${i}`, el)
                          else polickaRef.current.delete(`${r}:${i}`)
                        }}
                        type="text"
                        value={text}
                        placeholder="–"
                        maxLength={MAX_ZNAKU_POLICKA}
                        autoComplete="off"
                        autoCorrect="off"
                        autoCapitalize="off"
                        spellCheck={false}
                        onChange={(e) => napis(struna, i, e.target.value)}
                        onKeyDown={(e) => naKlavesu(e, r, i)}
                        aria-label={`Struna ${struna}, políčko ${i + 1}`}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <span className="tab-volba-popisek">Náhled</span>
        <TabNahled tab={{ ...nastaveni, mrizka }} />

        {prazdny && (
          <p className="akordy-repetice-chyba" role="alert">
            Prázdný tab vložit nejde, napiš aspoň jedno číslo.
          </p>
        )}

        <div className="tab-okno-akce">
          <button type="button" className="btn btn-secondary" onClick={zavrit}>
            Zrušit
          </button>
          <button type="button" className="btn btn-primary" onClick={vlozit}>
            {popisekVlozit}
          </button>
        </div>
      </div>
      {ptaSe && (
        <Dotaz
          text="Zahodit neuložené změny v tabu?"
          potvrdit="Zahodit"
          onPotvrdit={onZavrit}
          onZrusit={() => setPtaSe(false)}
        />
      )}
    </div>
  )
}
