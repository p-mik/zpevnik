import { useEffect } from 'react'

const AKCE_KLAVES = {
  ArrowLeft: 'predchozi',
  ArrowRight: 'dalsi',
  ArrowUp: 'nahoru',
  PageUp: 'nahoru',
  ArrowDown: 'dolu',
  PageDown: 'dolu',
  ' ': 'dolu',
}

export const akceKlavesy = (key) => AKCE_KLAVES[key] ?? null
const TYPING_TAGS = new Set(['INPUT', 'TEXTAREA', 'SELECT'])

export function isTypingTarget(target) {
  if (!(target instanceof Element)) return false
  return TYPING_TAGS.has(target.tagName) || target.isContentEditable
}

// Šipky/PageUp/PageDown/mezerník. Nejsou to jen desktop zkratky — Bluetooth
// footswitch pedály se systému hlásí jako klávesnice, takže tohle je zároveň
// příprava na pedál (viz zadání fáze 1d).
// `onUp`/`onDown` (stage mode: scroll po vysoké stránce) jsou nepovinné —
// bez nich svislé klávesy listují jako vodorovné.
export function usePagingKeys({ onPrev, onNext, onUp = onPrev, onDown = onNext, enabled = true }) {
  useEffect(() => {
    if (!enabled) return

    function onKeyDown(e) {
      if (e.metaKey || e.ctrlKey || e.altKey) return
      // Když se píše (hledání v rychlém výběru písně), mezerník a šipky
      // patří poli, ne listování — jinak by nešlo napsat ani mezeru.
      if (isTypingTarget(e.target)) return
      const akce = akceKlavesy(e.key)
      if (!akce) return
      e.preventDefault()
      const obsluha = { predchozi: onPrev, dalsi: onNext, nahoru: onUp, dolu: onDown }
      obsluha[akce]()
    }

    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onPrev, onNext, onUp, onDown, enabled])
}
