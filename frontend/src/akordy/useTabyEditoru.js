import { useEffect, useRef, useState } from 'react'
import { jeTazeni, rozeberCil } from './taby'

// Výběr a přesun tabů. Myš táhne, prst ťuká (tah prstem nechává stránku
// scrollovat); obojí na pointer events, HTML5 drag & drop na iPadu nefunguje.
export function useTabyEditoru(onPresun) {
  const [vybrany, setVybrany] = useState(null)
  const [tazeni, setTazeni] = useState(null) // {id, x, y, cil}
  const potlacKlikRef = useRef(false)

  useEffect(() => {
    if (!vybrany) return undefined
    const klavesa = (e) => {
      if (e.key === 'Escape') setVybrany(null)
    }
    const mimo = (e) => {
      if (!e.target.closest('[data-tab], [data-cil], .akordy-toolbar')) setVybrany(null)
    }
    window.addEventListener('keydown', klavesa)
    document.addEventListener('pointerdown', mimo)
    return () => {
      window.removeEventListener('keydown', klavesa)
      document.removeEventListener('pointerdown', mimo)
    }
  }, [vybrany])

  function presun(id, cil) {
    setVybrany(null)
    onPresun(id, rozeberCil(cil))
  }

  function naPointerDown(e, id) {
    potlacKlikRef.current = false
    if (e.pointerType !== 'mouse' || e.button !== 0) return
    e.preventDefault() // ať se při tažení neoznačuje text
    const start = { x: e.clientX, y: e.clientY }
    let tahne = false
    const cilPod = (ev) =>
      document.elementFromPoint(ev.clientX, ev.clientY)?.closest('[data-cil]')?.dataset.cil || null
    const pohyb = (ev) => {
      if (!tahne && !jeTazeni(start, { x: ev.clientX, y: ev.clientY })) return
      tahne = true
      setTazeni({ id, x: ev.clientX, y: ev.clientY, cil: cilPod(ev) })
    }
    const konec = (ev) => {
      window.removeEventListener('pointermove', pohyb)
      window.removeEventListener('pointerup', konec)
      window.removeEventListener('pointercancel', konec)
      if (!tahne) return
      potlacKlikRef.current = true
      const cil = ev.type === 'pointerup' ? cilPod(ev) : null
      setTazeni(null)
      if (cil) presun(id, cil)
    }
    window.addEventListener('pointermove', pohyb)
    window.addEventListener('pointerup', konec)
    window.addEventListener('pointercancel', konec)
  }

  function naKlik(id) {
    if (potlacKlikRef.current) {
      potlacKlikRef.current = false
      return
    }
    setVybrany((v) => (v === id ? null : id))
  }

  return {
    vybrany,
    tazeni,
    zrusVyber: () => setVybrany(null),
    vyber: setVybrany,
    naPointerDown,
    naKlik,
    // Ťuk na cíl s vybraným tabem.
    naCil: (cil) => vybrany && presun(vybrany, cil),
    cileViditelne: Boolean(vybrany || tazeni),
  }
}
