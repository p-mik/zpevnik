import { useEffect, useRef } from 'react'
import './ui.css'
import './BocniPanel.css'

// Panel menu ⋯ zprava. Zavírá ho Esc a ťuk do ztmavené plochy vedle.
export default function BocniPanel({ titulek, onClose, children }) {
  const panelRef = useRef(null)

  useEffect(() => {
    panelRef.current?.focus()
    function klavesa(e) {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', klavesa)
    return () => document.removeEventListener('keydown', klavesa)
  }, [onClose])

  return (
    <div className="bocni-pozadi" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <aside className="bocni-panel" role="dialog" aria-modal="true" aria-label={titulek} tabIndex={-1} ref={panelRef}>
        <div className="bocni-hlavicka">
          <h2>{titulek}</h2>
          <button type="button" className="btn btn-secondary bocni-zavrit" onClick={onClose} aria-label="Zavřít">
            ✕
          </button>
        </div>
        {children}
      </aside>
    </div>
  )
}

export function PanelSkupina({ nazev, children }) {
  return (
    <section className="bocni-skupina">
      <h3>{nazev}</h3>
      {children}
    </section>
  )
}
