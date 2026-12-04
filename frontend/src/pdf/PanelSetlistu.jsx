import { useEffect, useRef } from 'react'
import SongRow, { SongList } from '../components/SongRow'
import './PanelPisni.css'

// Levý panel čtečky při hraní setlistu: jeho položky v pořadí.
export default function PanelSetlistu({ setlist, index, hrefFor }) {
  const seznamRef = useRef(null)

  useEffect(() => {
    const seznam = seznamRef.current
    const radek = seznam?.querySelector('.song-row-current')
    if (!radek) return
    const s = seznam.getBoundingClientRect()
    const r = radek.getBoundingClientRect()
    seznam.scrollTop += r.top - s.top - (seznam.clientHeight - r.height) / 2
  }, [index])

  return (
    <nav className="panel-pisni" aria-label={`Setlist ${setlist.nazev}`}>
      <div className="panel-pisni-seznam" ref={seznamRef}>
        <SongList>
          {setlist.polozky.map((p, i) => (
            <SongRow key={p.id} song={p} poradi={i + 1} href={hrefFor(p, i)} current={i === index} />
          ))}
        </SongList>
      </div>
    </nav>
  )
}
