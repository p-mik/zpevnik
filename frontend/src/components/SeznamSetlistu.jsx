import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAllPages } from '../hooks/useAllPages'
import { api } from '../api/client'
import { extractErrorMessage } from '../api/errors'
import { cestaCtecky, cestaSetlistu } from '../utils/navigace'
import { popisekDataSetlistu, popisekPoctuPisni } from '../utils/setlist'
import LoadingState from './LoadingState'
import ErrorState from './ErrorState'
import EmptyState from './EmptyState'
import './ui.css'
import './Setlisty.css'

// Záložka „Setlisty“ ve zpěvníku.
export default function SeznamSetlistu({ zpevnikId }) {
  const navigate = useNavigate()
  const { data: setlisty, loading, error, reload } = useAllPages(`/api/setlisty/?zpevnik=${zpevnikId}`)
  const [formular, setFormular] = useState(false)
  const [nazev, setNazev] = useState('')
  const [datum, setDatum] = useState('')
  const [zakladam, setZakladam] = useState(false)
  const [chyba, setChyba] = useState(null)

  async function vytvor(e) {
    e.preventDefault()
    if (!nazev.trim()) return
    setZakladam(true)
    setChyba(null)
    try {
      const novy = await api.post('/api/setlisty/', {
        nazev: nazev.trim(),
        datum: datum || null,
        zpevnik: Number(zpevnikId),
      })
      navigate(cestaSetlistu(zpevnikId, novy.id))
    } catch (err) {
      setChyba(extractErrorMessage(err, 'Setlist se nepodařilo založit.'))
      setZakladam(false)
    }
  }

  if (loading) return <LoadingState label="Načítám setlisty…" />
  if (error) return <ErrorState message="Setlisty se nepodařilo načíst." onRetry={reload} />

  return (
    <div>
      {formular ? (
        <form className="setlist-novy" onSubmit={vytvor}>
          <label className="setlist-novy-nazev">
            <span className="field-label">Název</span>
            <input
              className="field-input"
              value={nazev}
              onChange={(e) => setNazev(e.target.value)}
              required
              maxLength={255}
              autoFocus
            />
          </label>
          <label>
            <span className="field-label">Datum (nepovinné)</span>
            <input type="date" className="field-input" value={datum} onChange={(e) => setDatum(e.target.value)} />
          </label>
          <button type="submit" className="btn btn-primary" disabled={zakladam || !nazev.trim()}>
            {zakladam ? 'Zakládám…' : 'Vytvořit'}
          </button>
          <button type="button" className="btn btn-secondary" onClick={() => setFormular(false)}>
            Zrušit
          </button>
          {chyba && (
            <p className="setlist-chyba" role="alert">
              {chyba}
            </p>
          )}
        </form>
      ) : (
        <button type="button" className="btn btn-secondary setlist-novy-btn" onClick={() => setFormular(true)}>
          + Nový setlist
        </button>
      )}

      {setlisty.length === 0 ? (
        <EmptyState title="Zatím žádný setlist." description="Založ první pro zkoušku nebo koncert." />
      ) : (
        <ul className="setlist-seznam">
          {setlisty.map((s) => (
            <li key={s.id} className="setlist-radek">
              <Link to={cestaSetlistu(zpevnikId, s.id)} className="setlist-radek-odkaz">
                <span className="setlist-radek-nazev">{s.nazev}</span>
                <span className="setlist-radek-meta">
                  {[popisekDataSetlistu(s.datum), popisekPoctuPisni(s.polozky.length)]
                    .filter(Boolean)
                    .join(' · ')}
                </span>
              </Link>
              {s.polozky.length > 0 ? (
                <Link
                  to={cestaCtecky(s.polozky[0].pisen, { z: zpevnikId, s: s.id, i: 0 })}
                  className="btn btn-primary setlist-hrat"
                >
                  Hrát
                </Link>
              ) : (
                <button type="button" className="btn btn-primary setlist-hrat" disabled>
                  Hrát
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
