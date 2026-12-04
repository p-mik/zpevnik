// Záložka, hledaný text a scroll stránky zpěvníku přežijí odskok do čtečky
// nebo editoru setlistu (per zpěvník, per relace).
const klicStavu = (id) => `zpevnik:seznam:${id}`

export function nactiStav(id) {
  try {
    return JSON.parse(sessionStorage.getItem(klicStavu(id))) || {}
  } catch {
    return {}
  }
}

// Přepíše jen předané klíče.
export function ulozStav(id, stav) {
  try {
    sessionStorage.setItem(klicStavu(id), JSON.stringify({ ...nactiStav(id), ...stav }))
  } catch {
    // zakázané úložiště — stav se prostě nezapamatuje
  }
}
