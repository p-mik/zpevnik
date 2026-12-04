// Hledání v seznamu písní zpěvníku: prefix kódu NEBO podřetězec názvu či
// interpreta, bez ohledu na diakritiku a velikost písmen.
export function bezDiakritiky(text) {
  return (text || '').normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()
}

export function filtrujPisne(pisne, dotaz) {
  const serazene = [...(pisne || [])].sort((a, b) => a.kod - b.kod)
  const q = bezDiakritiky(dotaz).trim()
  if (!q) return serazene
  const cislo = /^\d+$/.test(q)
  return serazene.filter(
    (p) =>
      // Kód se zobrazuje na tři místa („007“), platí obojí zápis.
      (cislo && (String(p.kod).startsWith(q) || String(p.kod).padStart(3, '0').startsWith(q))) ||
      bezDiakritiky(p.nazev).includes(q) ||
      bezDiakritiky(p.interpret).includes(q),
  )
}
