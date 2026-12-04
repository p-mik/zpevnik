import { Link } from 'react-router-dom'
import './ui.css'
import './SongRow.css'

// `href` přebije výchozí cíl (čtečka) — rychlý výběr ve stage módu tak vede
// zase do stage módu, ne ven z něj.
// `current` = právě otevřená píseň (rychlý výběr ve čtečce) — zvýrazní se
// a rychlý výběr na ni po otevření nascrolluje.
//
// `song.kod` je od fáze 2b vlastnost zařazení do KONKRÉTNÍHO zpěvníku, ne
// písně (viz PolozkaZpevniku) — je tam jen tehdy, když `song` pochází ze
// zpěvníkem SCOPENÉHO seznamu (SongbookPage). V plochém seznamu napříč vším
// (SongListPage, SongQuickPicker) `song.kod` chybí a odznak se prostě
// nevykreslí, místo aby ukázal nesmyslné "undefined".
export default function SongRow({ song, zpevnikId, href, current = false, stitky = false, poradi, onVybrat }) {
  // `onVybrat` = řádek nikam nevede, jen se vybírá (editor setlistu).
  const Obal = onVybrat ? 'button' : Link
  const vlastnosti = onVybrat
    ? { type: 'button', onClick: onVybrat }
    : {
        to: href ?? `/pisne/${song.id}/ctecka${zpevnikId ? `?z=${zpevnikId}` : ''}`,
        'aria-current': current ? 'page' : undefined,
      }
  return (
    <li>
      <Obal className={`song-row${current ? ' song-row-current' : ''}`} {...vlastnosti}>
        <div className="song-row-inner">
          {poradi != null && <span className="song-row-poradi">{poradi}.</span>}
          {song.kod != null && (
            <span className="code-chip">{String(song.kod).padStart(3, '0')}</span>
          )}
          <span className="titles">
            <span className="nazev">{song.nazev}</span>
            {song.interpret && <span className="interpret">{song.interpret}</span>}
          </span>
          {stitky && (
            <span className="song-row-stitky">
              {song.ma_akordy && <span className="song-row-stitek">akordy</span>}
              {song.ma_pdf && <span className="song-row-stitek">PDF</span>}
            </span>
          )}
        </div>
      </Obal>
    </li>
  )
}

export function SongList({ children }) {
  return <ul className="song-list">{children}</ul>
}
