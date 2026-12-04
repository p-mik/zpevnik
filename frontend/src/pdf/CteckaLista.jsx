import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import SongQuickPicker from './SongQuickPicker'
import { requestDocumentFullscreen } from './fullscreen'
import { popisekVerze } from './verzePopisky'
import '../components/ui.css'
import './CteckaLista.css'

// Jediná lišta čtečky přihlášeného uživatele (veřejná čtečka má dál svou
// jednodušší v ReaderView).
export default function CteckaLista({
  zpetHref,
  zpetLabel,
  codeLabel,
  title,
  subtitle,
  user,
  verze,
  currentVerze,
  onVerze,
  onUpravit,
  stageHref,
  onMenu,
  zpevnikId,
  pickerHrefFor,
  currentSongId,
}) {
  const [pickerOpen, setPickerOpen] = useState(false)
  const titleRef = useRef(null)

  return (
    <header className="cl">
      <Link to={zpetHref} className="cl-zpet">
        ← <span className="cl-zpet-text">{zpetLabel}</span>
      </Link>
      {codeLabel && <span className="code-chip cl-kod">{codeLabel}</span>}
      <button
        ref={titleRef}
        type="button"
        className="cl-titul"
        onClick={() => setPickerOpen((v) => !v)}
        aria-expanded={pickerOpen}
        aria-label="Přepnout na jinou píseň"
        disabled={!zpevnikId}
      >
        <span className="cl-nazev">{title}</span>
        {subtitle && <span className="cl-interpret">{subtitle}</span>}
      </button>

      {verze.length > 1 ? (
        <select
          className="cl-verze"
          value={currentVerze?.id ?? ''}
          onChange={(e) => onVerze(Number(e.target.value))}
          aria-label="Verze písně"
        >
          {verze.map((v) => (
            <option key={v.id} value={v.id}>
              {popisekVerze(v, user)}
            </option>
          ))}
        </select>
      ) : (
        currentVerze && <span className="cl-verze-text">{popisekVerze(currentVerze, user)}</span>
      )}

      {onUpravit && (
        <button type="button" className="btn btn-secondary cl-btn" onClick={onUpravit} aria-label="Upravit">
          ✎<span className="cl-upravit-text"> Upravit</span>
        </button>
      )}
      {stageHref && (
        <Link to={stageHref} className="btn btn-primary cl-btn" onClick={requestDocumentFullscreen}>
          Stage
        </Link>
      )}
      <button type="button" className="btn btn-secondary cl-btn" onClick={onMenu} aria-label="Menu písně">
        ⋯
      </button>

      {pickerOpen && zpevnikId && (
        <SongQuickPicker
          onClose={() => setPickerOpen(false)}
          anchorRef={titleRef}
          hrefFor={pickerHrefFor}
          currentSongId={currentSongId}
          zpevnikId={zpevnikId}
        />
      )}
    </header>
  )
}

// Lišta režimu úprav (poznámky i akordový editor) — jinou barvou, ať je jasné,
// že se neprohlíží, ale mění.
export function ListaUprav({ popisek, onZrusit, onHotovo, ukladam }) {
  return (
    <header className="cl cl-upravy">
      <span className="cl-upravy-popisek">Upravuješ: {popisek}</span>
      <button type="button" className="btn cl-upravy-btn" onClick={onZrusit} disabled={ukladam}>
        Zrušit
      </button>
      <button type="button" className="btn cl-upravy-btn cl-upravy-hotovo" onClick={onHotovo} disabled={ukladam}>
        {ukladam ? 'Ukládám…' : 'Hotovo'}
      </button>
    </header>
  )
}
