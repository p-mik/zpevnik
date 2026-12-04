import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useApiResource } from '../hooks/useApiResource'
import { useSirokyDisplej } from '../hooks/useMediaQuery'
import { useVarovaniPriOdchodu } from '../pdf/useAnotace'
import { api } from '../api/client'
import { extractErrorMessage } from '../api/errors'
import { cestaCtecky } from '../utils/navigace'
import { ulozStav } from '../utils/stavZpevniku'
import {
  hledejProSetlist,
  odeberPolozku,
  popisekPoctuPisni,
  poziceVSetlistu,
  presunPolozku,
  pridejPisen,
  prvniVysledek,
} from '../utils/setlist'
import SongRow, { SongList } from '../components/SongRow'
import BocniPanel from '../components/BocniPanel'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import '../components/ui.css'
import '../components/Setlisty.css'

export default function SetlistPage() {
  const { id, setlistId } = useParams()
  const setlist = useApiResource(`/api/setlisty/${setlistId}/`)
  const zpevnik = useApiResource(`/api/zpevniky/${id}/`)

  // Návrat odsud vede na záložku Setlisty.
  useEffect(() => {
    ulozStav(id, { zalozka: 'setlisty' })
  }, [id])

  if (setlist.loading || zpevnik.loading) return <LoadingState label="Načítám setlist…" />
  const chyba = setlist.error || zpevnik.error
  if (chyba || String(setlist.data.zpevnik) !== String(id)) {
    const nenalezeno = !chyba || chyba.status === 404
    return (
      <>
        <Link className="breadcrumb-back" to={`/zpevniky/${id}`}>
          ← Zpěvník
        </Link>
        <ErrorState
          message={nenalezeno ? 'Tenhle setlist tu neexistuje.' : 'Setlist se nepodařilo načíst.'}
          onRetry={
            nenalezeno
              ? undefined
              : () => {
                  setlist.reload()
                  zpevnik.reload()
                }
          }
        />
      </>
    )
  }

  return <Editor key={setlist.data.id} setlist={setlist.data} zpevnik={zpevnik.data} />
}

const otisk = (nazev, datum, polozky) =>
  JSON.stringify([nazev.trim(), datum, polozky.map((p) => p.pisen)])

const zeServeru = (setlist) =>
  setlist.polozky.map((p, i) => ({
    klic: i + 1,
    pisen: p.pisen,
    kod: p.kod,
    nazev: p.nazev,
    interpret: p.interpret,
  }))

function Editor({ setlist, zpevnik }) {
  const navigate = useNavigate()
  const siroky = useSirokyDisplej()
  const [nazev, setNazev] = useState(setlist.nazev)
  const [datum, setDatum] = useState(setlist.datum || '')
  const [polozky, setPolozky] = useState(() => zeServeru(setlist))
  const [ulozeno, setUlozeno] = useState(() =>
    otisk(setlist.nazev, setlist.datum || '', zeServeru(setlist)),
  )
  const [ukladam, setUkladam] = useState(false)
  const [chyba, setChyba] = useState(null)
  const [dotaz, setDotaz] = useState('')
  const [poznamka, setPoznamka] = useState(null)
  const [tazena, setTazena] = useState(null)
  const [menu, setMenu] = useState(false)
  const [potvrzeni, setPotvrzeni] = useState(false)
  const zavritMenu = useCallback(() => {
    setMenu(false)
    setPotvrzeni(false)
  }, [])

  const zmeneno = otisk(nazev, datum, polozky) !== ulozeno
  useVarovaniPriOdchodu(zmeneno)

  // `beforeunload` nepokryje odkazy uvnitř appky (← zpěvník, hlavička) —
  // BrowserRouter neumí navigaci blokovat, tak se zachytí samotný klik.
  useEffect(() => {
    if (!zmeneno) return undefined
    function klik(e) {
      if (!e.target.closest?.('a[href]')) return
      if (!window.confirm('Setlist má neuložené změny. Zahodit je?')) {
        e.preventDefault()
        e.stopPropagation()
      }
    }
    document.addEventListener('click', klik, true)
    return () => document.removeEventListener('click', klik, true)
  }, [zmeneno])

  async function uloz() {
    if (!nazev.trim()) {
      setChyba('Setlist musí mít název.')
      return false
    }
    setUkladam(true)
    setChyba(null)
    try {
      await api.patch(`/api/setlisty/${setlist.id}/`, {
        nazev: nazev.trim(),
        datum: datum || null,
        polozky: polozky.map((p) => ({ pisen: p.pisen })),
      })
      setUlozeno(otisk(nazev, datum, polozky))
      return true
    } catch (err) {
      setChyba(extractErrorMessage(err, 'Setlist se nepodařilo uložit.'))
      return false
    } finally {
      setUkladam(false)
    }
  }

  async function hrat() {
    if (zmeneno && !(await uloz())) return
    navigate(cestaCtecky(polozky[0].pisen, { z: zpevnik.id, s: setlist.id, i: 0 }))
  }

  async function smazat() {
    setChyba(null)
    try {
      await api.delete(`/api/setlisty/${setlist.id}/`)
      navigate(`/zpevniky/${zpevnik.id}`, { replace: true })
    } catch (err) {
      setChyba(extractErrorMessage(err, 'Setlist se nepodařilo smazat.'))
      zavritMenu()
    }
  }

  function pridej(pisen) {
    const uz = poziceVSetlistu(polozky, pisen.id)
    setPoznamka(uz.length ? `„${pisen.nazev}“ už je na pozici ${uz.join(', ')}.` : null)
    setPolozky((p) => pridejPisen(p, pisen))
  }

  function enter(e) {
    if (e.key !== 'Enter') return
    e.preventDefault()
    const prvni = prvniVysledek(zpevnik.pisne, dotaz)
    if (!prvni) return
    pridej(prvni)
    setDotaz('')
  }

  const vysledky = hledejProSetlist(zpevnik.pisne, dotaz)

  return (
    <div>
      <div className="setlist-lista">
        <Link className="breadcrumb-back setlist-zpet" to={`/zpevniky/${zpevnik.id}`}>
          ← {zpevnik.nazev}
        </Link>
        <input
          className="field-input setlist-nazev"
          value={nazev}
          onChange={(e) => setNazev(e.target.value)}
          maxLength={255}
          aria-label="Název setlistu"
        />
        <input
          type="date"
          className="field-input setlist-datum"
          value={datum}
          onChange={(e) => setDatum(e.target.value)}
          aria-label="Datum"
        />
        <span className="setlist-stav" role="status">
          {zmeneno ? 'neuloženo' : 'uloženo'}
        </span>
        <button type="button" className="btn btn-secondary" onClick={uloz} disabled={!zmeneno || ukladam}>
          {ukladam ? 'Ukládám…' : 'Uložit'}
        </button>
        <button type="button" className="btn btn-primary" onClick={hrat} disabled={!polozky.length || ukladam}>
          Hrát
        </button>
        <button
          type="button"
          className="btn btn-secondary"
          onClick={() => setMenu(true)}
          aria-label="Menu setlistu"
        >
          ⋯
        </button>
      </div>

      {chyba && (
        <p className="setlist-chyba" role="alert">
          {chyba}
        </p>
      )}

      {menu && (
        <BocniPanel titulek={nazev || 'Setlist'} onClose={zavritMenu}>
          <div className="bocni-nebezpecne">
            {!potvrzeni ? (
              <button type="button" className="btn bocni-polozka bocni-smazat" onClick={() => setPotvrzeni(true)}>
                Smazat setlist
              </button>
            ) : (
              <>
                <p className="bocni-chyba">Nevratně smazat setlist „{setlist.nazev}“? Písně zůstanou.</p>
                <button type="button" className="btn bocni-polozka bocni-smazat-potvrdit" onClick={smazat}>
                  Ano, smazat
                </button>
                <button type="button" className="btn bocni-polozka" onClick={() => setPotvrzeni(false)}>
                  Nemazat
                </button>
              </>
            )}
          </div>
        </BocniPanel>
      )}

      <div className="setlist-sloupce">
        <section aria-label="Setlist">
          <h2 className="setlist-nadpis">Setlist</h2>
          {polozky.length === 0 ? (
            <p className="setlist-prazdny">Zatím prázdný — přidej písně ze zpěvníku.</p>
          ) : (
            <ol className="setlist-polozky">
              {polozky.map((p, i) => (
                <li
                  key={p.klic}
                  className="setlist-polozka"
                  draggable={siroky}
                  onDragStart={(e) => {
                    e.dataTransfer.setData('text/plain', String(i))
                    setTazena(i)
                  }}
                  onDragOver={(e) => tazena != null && e.preventDefault()}
                  onDrop={(e) => {
                    e.preventDefault()
                    if (tazena != null) setPolozky((s) => presunPolozku(s, tazena, i))
                    setTazena(null)
                  }}
                  onDragEnd={() => setTazena(null)}
                >
                  <span className="setlist-cislo">{i + 1}.</span>
                  {p.kod != null ? (
                    <span className="code-chip">{String(p.kod).padStart(3, '0')}</span>
                  ) : (
                    <span className="setlist-mimo">není ve zpěvníku</span>
                  )}
                  <span className="setlist-titul">
                    <span className="setlist-pisen">{p.nazev}</span>
                    {p.interpret && <span className="setlist-interpret">{p.interpret}</span>}
                  </span>
                  <button
                    type="button"
                    className="btn btn-secondary setlist-akce"
                    onClick={() => setPolozky((s) => presunPolozku(s, i, i - 1))}
                    disabled={i === 0}
                    aria-label={`Posunout ${p.nazev} nahoru`}
                  >
                    ↑
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary setlist-akce"
                    onClick={() => setPolozky((s) => presunPolozku(s, i, i + 1))}
                    disabled={i === polozky.length - 1}
                    aria-label={`Posunout ${p.nazev} dolů`}
                  >
                    ↓
                  </button>
                  <button
                    type="button"
                    className="btn btn-secondary setlist-akce"
                    onClick={() => setPolozky((s) => odeberPolozku(s, i))}
                    aria-label={`Odebrat ${p.nazev}`}
                  >
                    ×
                  </button>
                </li>
              ))}
            </ol>
          )}
          <p className="setlist-soucet">{popisekPoctuPisni(polozky.length)}</p>
        </section>

        <section className="setlist-pridat" aria-label="Přidat">
          <h2 className="setlist-nadpis">Přidat</h2>
          <input
            type="text"
            inputMode="search"
            autoComplete="off"
            enterKeyHint="enter"
            className="field-input"
            value={dotaz}
            onChange={(e) => setDotaz(e.target.value)}
            onKeyDown={enter}
            placeholder="Číslo, název nebo interpret"
            aria-label="Číslo, název nebo interpret"
          />
          <p className="setlist-poznamka" role="status">
            {poznamka}
          </p>
          {vysledky.length === 0 ? (
            <p className="setlist-prazdny">Nic jsme nenašli.</p>
          ) : (
            // SongRow je odkaz; tady ťuk píseň přidá, nikam nevede.
            <div className="setlist-nabidka">
              <SongList>
                {vysledky.map((p) => (
                  <SongRow key={p.id} song={p} stitky onVybrat={() => pridej(p)} />
                ))}
              </SongList>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
