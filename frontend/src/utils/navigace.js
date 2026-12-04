// Sestavování cest mezi zpěvníkem, čtečkou a editorem na jednom místě.

export function cestaCtecky(pisenId, { z, verze } = {}) {
  const params = new URLSearchParams()
  if (z) params.set('z', String(z))
  if (verze) params.set('verze', String(verze))
  const dotaz = params.toString()
  return `/pisne/${pisenId}/ctecka${dotaz ? `?${dotaz}` : ''}`
}

export function cestaEditoru(verzeId, zpet) {
  return `/verze-pisni/${verzeId}/akordy${zpet ? `?zpet=${encodeURIComponent(zpet)}` : ''}`
}

// `zpet` přichází z URL, takže ho může kdokoli podstrčit — pustí se jen cesta
// uvnitř appky (ne `//jinam.cz`, `/\jinam.cz` ani `https://…`).
export function cilNavratu(zpet, verze) {
  if (zpet && /^\/(?![/\\])[^\\\s]*$/.test(zpet)) return zpet
  return cestaCtecky(verze.pisen, { verze: verze.id })
}
