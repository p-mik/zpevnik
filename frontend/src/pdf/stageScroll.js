// Čistá logika stage módu pro vysoké stránky (viz StageView).

// O kolik musí být stránka vyšší (v poměru stran) než plocha, aby se místo
// 'contain' fitovala na šířku. Rezerva drží běžnou A4 na iPadu na výšku v
// 'contain' i po odečtení bezpečných zón.
export const TOLERANCE_POMERU = 1.05
export const PODIL_KROKU = 0.85
export const PRAH_TAHU = 10 // px — delší pohyb prstu už není tap
const REZERVA_KONCE = 2 // px — zaokrouhlení canvasu

export function vyberFit(sirkaStranky, vyskaStranky, sirkaPlochy, vyskaPlochy) {
  const stranka = vyskaStranky / sirkaStranky
  const plocha = vyskaPlochy / sirkaPlochy
  return stranka > plocha * TOLERANCE_POMERU ? 'width' : 'contain'
}

export function jeNizObsah({ scrollTop, clientHeight, scrollHeight }) {
  return scrollTop + clientHeight < scrollHeight - REZERVA_KONCE
}

// Cílové scrollTop po stisku klávesy/pedálu, nebo null = jsme na kraji a má
// se otočit stránka. `smer` 1 dolů, -1 nahoru.
export function krokScrollu(smer, rozmery) {
  const { scrollTop, clientHeight, scrollHeight } = rozmery
  if (smer > 0 ? !jeNizObsah(rozmery) : scrollTop <= REZERVA_KONCE) return null
  const cil = scrollTop + smer * clientHeight * PODIL_KROKU
  return Math.max(0, Math.min(cil, scrollHeight - clientHeight))
}

// `start`/`konec`: {x, y, scrollTop}. Tap = prst se skoro nehnul a obsah
// neodjel.
export function jeTap(start, konec) {
  if (!start) return true
  return (
    Math.hypot(konec.x - start.x, konec.y - start.y) <= PRAH_TAHU &&
    Math.abs(konec.scrollTop - start.scrollTop) <= PRAH_TAHU
  )
}
