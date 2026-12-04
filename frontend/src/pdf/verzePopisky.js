import { STAV_LABELS } from '../constants'

const jeMoje = (verze, user) => Boolean(user) && verze.vlastnik?.id === user.id
const jeAdmin = (user) => user?.role === 'admin'

// API vrací v detailu písně i cizí osobní verze; jejich soubor ale dostane jen
// vlastník a admin, takže je ostatním nemá smysl nabízet.
export function viditelneVerze(verze, user) {
  return verze.filter((v) => v.stav !== 'personal' || jeMoje(v, user) || jeAdmin(user))
}

export function popisekVerze(verze, user) {
  const cislo = verze.cislo != null ? ` · v${verze.cislo}` : ''
  const cizi = verze.vlastnik && !jeMoje(verze, user) ? verze.vlastnik.username : null
  if (verze.zdroj === 'akordy') {
    if (jeMoje(verze, user)) return `Moje akordy${cislo}`
    return `Akordy${cizi ? ` ${cizi}` : ''}${cislo}`
  }
  if (verze.stav === 'download') return `Původní PDF${cislo}`
  if (verze.stav === 'confirmed') return `Potvrzené PDF${cislo}`
  if (verze.stav === 'personal') {
    if (jeMoje(verze, user)) return `Moje PDF${cislo}`
    if (cizi) return `PDF ${cizi}${cislo}`
  }
  return `PDF ${STAV_LABELS[verze.stav] || verze.stav}${cislo}`
}

// Stejné pravidlo jako VerzePisnePermission na serveru.
export function smiZapisovat(verze, user) {
  return jeAdmin(user) || (verze.stav === 'personal' && jeMoje(verze, user))
}

// Co udělá tlačítko Upravit: 'editor' (akordy na širokém displeji), 'poznamky'
// (anotace ve čtečce), nebo null (tlačítko se nenabízí). Poznámky jsou osobní,
// takže je smí mít každý nad vším, co vidí — jen ne nad cizí osobní verzí.
export function rezimUpravy(verze, user, siroky) {
  if (!verze || viditelneVerze([verze], user).length === 0) return null
  if (verze.zdroj === 'akordy' && siroky && smiZapisovat(verze, user)) return 'editor'
  return 'poznamky'
}
