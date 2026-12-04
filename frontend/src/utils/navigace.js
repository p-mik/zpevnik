// Sestavování cest mezi zpěvníkem, čtečkou a editorem na jednom místě.

// `s` = setlist, `i` = pozice v něm od 0 (píseň v něm smí být víckrát).
function cestaPisne(pisenId, rezim, { z, verze, s, i } = {}) {
  const params = new URLSearchParams()
  if (z) params.set('z', String(z))
  if (verze) params.set('verze', String(verze))
  if (s) {
    params.set('s', String(s))
    if (i != null) params.set('i', String(i))
  }
  const dotaz = params.toString()
  return `/pisne/${pisenId}/${rezim}${dotaz ? `?${dotaz}` : ''}`
}

export const cestaCtecky = (pisenId, parametry) => cestaPisne(pisenId, 'ctecka', parametry)
export const cestaStage = (pisenId, parametry) => cestaPisne(pisenId, 'stage', parametry)
export const cestaSetlistu = (zpevnikId, setlistId) =>
  `/zpevniky/${zpevnikId}/setlisty/${setlistId}`

export function cestaEditoru(verzeId, zpet) {
  return `/verze-pisni/${verzeId}/akordy${zpet ? `?zpet=${encodeURIComponent(zpet)}` : ''}`
}

// `zpet` přichází z URL, takže ho může kdokoli podstrčit — pustí se jen cesta
// uvnitř appky (ne `//jinam.cz`, `/\jinam.cz` ani `https://…`).
export function cilNavratu(zpet, verze) {
  if (zpet && /^\/(?![/\\])[^\\\s]*$/.test(zpet)) return zpet
  return cestaCtecky(verze.pisen, { verze: verze.id })
}
