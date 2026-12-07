// Čistá logika stage módu pro vysoké stránky (viz StageView).

// Na šířku se fitují jen stránky vyšší než A4 (výška/šířka A4 je 1,41).
// A4 a nižší zůstávají celé ('contain') na jakémkoli displeji.
export const POMER_VYSOKE_STRANKY = 1.5
export const PODIL_KROKU = 0.85
export const PRAH_TAHU = 10 // px — delší pohyb prstu už není tap
const REZERVA_KONCE = 2 // px — zaokrouhlení canvasu

export function vyberFit(sirkaStranky, vyskaStranky) {
  return vyskaStranky / sirkaStranky > POMER_VYSOKE_STRANKY ? 'width' : 'contain'
}

// Výška A4 vůči šířce.
export const POMER_A4 = 841.89 / 595.28

// Scale vysoké stránky ('width'). Na displeji na výšku (iPad na pódiu) plná
// šířka. Na displeji na šířku by plná šířka nafoukla noty přes celou obrazovku,
// proto nanejvýš tak velké jako stránka A4 vidět celá (stejně jako krátká píseň).
export function scaleVysokeStranky(sirkaStranky, dostupnaSirka, dostupnaVyska) {
  const naSirku = dostupnaSirka / sirkaStranky
  if (dostupnaSirka <= dostupnaVyska) return naSirku
  return Math.min(naSirku, dostupnaVyska / (sirkaStranky * POMER_A4))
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
