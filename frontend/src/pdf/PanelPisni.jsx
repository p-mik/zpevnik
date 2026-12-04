import { useEffect, useRef, useState } from 'react'
import SongRow, { SongList } from '../components/SongRow'
import { filtrujPisne } from '../utils/hledani'
import './PanelPisni.css'

// Levý panel čtečky na PC: písně aktuálního zpěvníku, přeskakování bez návratu.
export default function PanelPisni({ zpevnik, currentSongId, hrefFor }) {
  const klic = `zpevnik:panel:${zpevnik.id}`
  const [dotaz, setDotaz] = useState(() => {
    try {
      return sessionStorage.getItem(klic) || ''
    } catch {
      return ''
    }
  })
  const seznamRef = useRef(null)

  // Po přeskočení na jinou píseň se čtečka skládá znovu — ať je aktuální vidět.
  useEffect(() => {
    const seznam = seznamRef.current
    const radek = seznam?.querySelector('.song-row-current')
    if (!radek) return
    const s = seznam.getBoundingClientRect()
    const r = radek.getBoundingClientRect()
    seznam.scrollTop += r.top - s.top - (seznam.clientHeight - r.height) / 2
  }, [currentSongId])

  function zmen(text) {
    setDotaz(text)
    try {
      sessionStorage.setItem(klic, text)
    } catch {
      // zakázané úložiště — hledání se mezi písněmi nezapamatuje
    }
  }

  return (
    <nav className="panel-pisni" aria-label={`Písně ve zpěvníku ${zpevnik.nazev}`}>
      <input
        type="text"
        inputMode="search"
        autoComplete="off"
        className="field-input"
        value={dotaz}
        onChange={(e) => zmen(e.target.value)}
        placeholder="Číslo nebo název"
        aria-label="Hledat v panelu písní"
      />
      <div className="panel-pisni-seznam" ref={seznamRef}>
        <SongList>
          {filtrujPisne(zpevnik.pisne, dotaz).map((p) => (
            <SongRow key={p.id} song={p} href={hrefFor(p)} current={String(p.id) === String(currentSongId)} />
          ))}
        </SongList>
      </div>
    </nav>
  )
}
