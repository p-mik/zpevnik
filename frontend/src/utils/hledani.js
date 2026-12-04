// Hledání v seznamu písní zpěvníku: každé slovo dotazu zvlášť musí sedět na
// prefix kódu NEBO podřetězec názvu či interpreta (všechna naráz), bez ohledu
// na diakritiku a velikost písmen.
export function bezDiakritiky(text) {
  return (text || '').normalize('NFD').replace(/\p{Diacritic}/gu, '').toLowerCase()
}

export function filtrujPisne(pisne, dotaz) {
  const serazene = [...(pisne || [])].sort((a, b) => a.kod - b.kod)
  const slova = bezDiakritiky(dotaz).split(/\s+/).filter(Boolean)
  return serazene.filter((p) => slova.every((slovo) => sedi(p, slovo)))
}

function sedi(p, slovo) {
  // Kód se zobrazuje na tři místa („007“), platí obojí zápis.
  if (/^\d+$/.test(slovo) && (String(p.kod).startsWith(slovo) || String(p.kod).padStart(3, '0').startsWith(slovo))) {
    return true
  }
  return bezDiakritiky(p.nazev).includes(slovo) || bezDiakritiky(p.interpret).includes(slovo)
}
