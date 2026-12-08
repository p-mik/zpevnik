// Tabové bloky: čistá logika (žádný React, žádný DOM). Zrcadlo
// zpevnik/akordy_taby.py — posuny kotev se testují nad společnou sadou
// tests/fixtures/akordy_taby_kotvy.json.
//
// Umístěný blok žije v `sekce.taby[]` a má `misto`:
//   {typ:'takt', takt:g}     pod takt s indexem g v sekci (jako repetice)
//   {typ:'blok', po_taktu:g} za řádkem s taktem g; -1 = před prvním řádkem
// Odložený žije v `zapis.odlozene_taby[]` a `misto` nemá. Prázdné seznamy se
// z dat mažou, ať dokument bez tabů zůstane beze změny.

export const NASTROJE = {
  b4: { popisek: 'Basa 4', struny: ['G', 'D', 'A', 'E'] },
  b5: { popisek: 'Basa 5', struny: ['G', 'D', 'A', 'E', 'H'] },
  kyt: { popisek: 'Kytara', struny: ['e', 'H', 'G', 'D', 'A', 'E'] },
}
export const MAX_DELKA = 4
export const SLOUPCU_NA_TAKT = 8
export const KROK_SIRKY = 4
export const MAX_SIRKA = 32
export const MAX_TABU = 60
export const MAX_ZNAKU_POLICKA = 3
const MAX_PRAZEC = 24
export const POMLCKA = '–'

const POLICKO_RE = /^[0-9xhpbr/\\~().]{0,3}$/

export function polickoOk(text) {
  return POLICKO_RE.test(text) && (text.match(/\d+/g) || []).every((c) => Number(c) <= MAX_PRAZEC)
}

export const policekNaDobu = (hodnota, deleni) => Math.max(1, Math.floor(deleni / hodnota))

export const pocetPolicek = (takt, deleni, delka) =>
  delka * takt.dob * policekNaDobu(takt.hodnota, deleni)

export function noveId() {
  return `t${Math.random().toString(36).slice(2, 8)}`
}

export const sirkaTabu = (tab) => tab.sirka || tab.delka * SLOUPCU_NA_TAKT

// `sirka` se ukládá jen když je tab roztažený.
export function sSirkou(tab, sirka) {
  const { sirka: _stara, ...zbytek } = tab
  const min = tab.delka * SLOUPCU_NA_TAKT
  const orezana = Math.min(MAX_SIRKA, Math.max(min, sirka || min))
  return orezana > min ? { ...zbytek, sirka: orezana } : zbytek
}

export function pouziteStruny(tab) {
  const struny = NASTROJE[tab.nastroj].struny
  const obsazene = struny.flatMap((s, i) => (tab.mrizka[s].some(Boolean) ? [i] : []))
  if (!obsazene.length) return []
  return struny.slice(obsazene[0], obsazene[obsazene.length - 1] + 1)
}

// [{i, text, pomlcka}] — dvouciferné číslo zabere i následující prázdné políčko.
export function textyRady(rada) {
  return rada.flatMap((text, i) => {
    if (text) return [{ i, text, pomlcka: false }]
    if (i > 0 && rada[i - 1].length >= 2) return []
    return [{ i, text: POMLCKA, pomlcka: true }]
  })
}

const SKLONOVANI_TAKTU = ['', '1 takt', '2 takty', '3 takty', '4 takty']

export function popisTabu(tab) {
  const deleni = tab.deleni === 16 ? 'šestnáctiny' : 'osminy'
  return `${NASTROJE[tab.nastroj].popisek} · ${deleni} · ${SKLONOVANI_TAKTU[tab.delka]}`
}

export function popisSirky(tab) {
  if (sirkaTabu(tab) <= tab.delka * SLOUPCU_NA_TAKT) return 'v šířce taktu'
  return `roztaženo na ${String(sirkaTabu(tab) / SLOUPCU_NA_TAKT).replace('.', ',')} t.`
}

// --- převod mřížky (jiný nástroj / dělení / délka / takt) ---
// Hodnoty se drží podle času (takt, doba, zlomek doby), takže co se do nového
// tvaru vejde, zůstane na svém místě.

const klicStruny = (nastroj, struna) =>
  struna === 'H' ? `H-${nastroj === 'kyt' ? 'kytara' : 'basa'}` : struna

export function klicPolicka(takt, { nastroj, deleni }, struna, i) {
  const naDobu = policekNaDobu(takt.hodnota, deleni)
  const doba = Math.floor(i / naDobu)
  return [
    klicStruny(nastroj, struna),
    Math.floor(doba / takt.dob),
    doba % takt.dob,
    (i % naDobu) / naDobu,
  ].join('|')
}

export function mrizkaNaHodnoty(tab, takt) {
  const hodnoty = {}
  for (const struna of NASTROJE[tab.nastroj].struny) {
    tab.mrizka[struna].forEach((text, i) => {
      if (text) hodnoty[klicPolicka(takt, tab, struna, i)] = text
    })
  }
  return hodnoty
}

export function hodnotyNaMrizku(hodnoty, nastaveni, takt) {
  const pocet = pocetPolicek(takt, nastaveni.deleni, nastaveni.delka)
  return Object.fromEntries(
    NASTROJE[nastaveni.nastroj].struny.map((struna) => [
      struna,
      Array.from({ length: pocet }, (_, i) => hodnoty[klicPolicka(takt, nastaveni, struna, i)] || ''),
    ]),
  )
}

// Kam skočí klávesa v okénku z políčka {r (struna), i}. null = nechat prohlížeči.
export function dalsiPolicko({ key, shiftKey }, { r, i }, strun, pocet, kurzor = {}) {
  const v = (nr, ni) => (nr >= 0 && nr < strun && ni >= 0 && ni < pocet ? { r: nr, i: ni } : null)
  if (key === 'Tab') {
    if (shiftKey) return i > 0 ? v(r, i - 1) : v(r - 1, pocet - 1)
    return i < pocet - 1 ? v(r, i + 1) : v(r + 1, 0)
  }
  if (key === 'Enter' || key === 'ArrowDown') return v(r + 1, i)
  if (key === 'ArrowUp') return v(r - 1, i)
  if (key === 'ArrowLeft' && kurzor.naZacatku) return v(r, i - 1)
  if (key === 'ArrowRight' && kurzor.naKonci) return v(r, i + 1)
  return null
}

const pocetHodnot = (mrizka) => Object.values(mrizka).reduce((n, r) => n + r.filter(Boolean).length, 0)

function tabProTakt(tab, staryTakt, novyTakt) {
  return { ...tab, mrizka: hodnotyNaMrizku(mrizkaNaHodnoty(tab, staryTakt), tab, novyTakt) }
}

export function vsechnyTaby(zapis) {
  return [...zapis.sekce.flatMap((s) => s.taby || []), ...(zapis.odlozene_taby || [])]
}

export function zpusobiZtratuTabu(zapis, novyTakt) {
  return vsechnyTaby(zapis).some(
    (t) => pocetHodnot(tabProTakt(t, zapis.takt, novyTakt).mrizka) < pocetHodnot(t.mrizka),
  )
}

// --- posuny kotev ---

const klicKotvy = (misto) => (misto.typ === 'takt' ? 'takt' : 'po_taktu')

export const kotva = (tab) => tab.misto[klicKotvy(tab.misto)]

const sKotvou = (tab, g) => ({ ...tab, misto: { ...tab.misto, [klicKotvy(tab.misto)]: g } })

export function odloz(tab) {
  const { misto: _zahozeno, ...zbytek } = tab
  return zbytek
}

export function poVlozeniTaktu(taby, index) {
  return taby.map((t) => (kotva(t) >= index ? sKotvou(t, kotva(t) + 1) : t))
}

export function poSmazaniTaktu(taby, index, zbyvaTaktu) {
  const zustavaji = []
  const odlozene = []
  for (const t of taby) {
    const g = kotva(t)
    if (g === index || zbyvaTaktu === 0) odlozene.push(odloz(t))
    else zustavaji.push(g > index ? sKotvou(t, g - 1) : t)
  }
  return { zustavaji, odlozene }
}

export function rozdelTaby(taby, hranice) {
  return {
    horni: taby.filter((t) => kotva(t) < hranice),
    dolni: taby.filter((t) => kotva(t) >= hranice).map((t) => sKotvou(t, kotva(t) - hranice)),
  }
}

export function spojTaby(horni, dolni, taktuHorni) {
  return [...horni, ...dolni.map((t) => sKotvou(t, kotva(t) + taktuHorni))]
}

export function duplikujTaby(taby, vytvorId = noveId) {
  return taby.map((t) => ({ ...structuredClone(t), id: vytvorId() }))
}

// Sekce s danými taby (prázdný seznam klíč smaže).
export function sTaby(sekce, taby) {
  const { taby: _stare, ...zbytek } = sekce
  return taby.length ? { ...zbytek, taby } : zbytek
}

function sOdlozenymi(zapis, odlozene) {
  const { odlozene_taby: _stare, ...zbytek } = zapis
  return odlozene.length ? { ...zbytek, odlozene_taby: odlozene } : zbytek
}

export function pridejOdlozene(zapis, taby) {
  return taby.length ? sOdlozenymi(zapis, [...(zapis.odlozene_taby || []), ...taby]) : zapis
}

// Výchozí takt se mění → mřížky všech tabů se přeskládají na nový počet políček.
export function prizpusobTabyTaktu(zapis, novyTakt) {
  const uprav = (t) => tabProTakt(t, zapis.takt, novyTakt)
  return sOdlozenymi(
    { ...zapis, sekce: zapis.sekce.map((s) => (s.taby ? sTaby(s, s.taby.map(uprav)) : s)) },
    (zapis.odlozene_taby || []).map(uprav),
  )
}

// --- operace nad zápisem ---
// `cil` = {sekceIdx, misto} nebo null (odložené).

export function najdiTab(zapis, id) {
  for (let sekceIdx = 0; sekceIdx < zapis.sekce.length; sekceIdx++) {
    const tab = (zapis.sekce[sekceIdx].taby || []).find((t) => t.id === id)
    if (tab) return { tab, sekceIdx }
  }
  const tab = (zapis.odlozene_taby || []).find((t) => t.id === id)
  return tab ? { tab, sekceIdx: null } : null
}

export function pridejTab(zapis, tab, cil) {
  if (!cil) return pridejOdlozene(zapis, [odloz(tab)])
  return {
    ...zapis,
    sekce: zapis.sekce.map((s, i) =>
      i === cil.sekceIdx ? sTaby(s, [...(s.taby || []), { ...tab, misto: cil.misto }]) : s,
    ),
  }
}

export function smazTab(zapis, id) {
  const bez = (seznam) => seznam.filter((t) => t.id !== id)
  return sOdlozenymi(
    { ...zapis, sekce: zapis.sekce.map((s) => (s.taby ? sTaby(s, bez(s.taby)) : s)) },
    bez(zapis.odlozene_taby || []),
  )
}

// Kopie tabu (i se šířkou) do odložených, odkud se umístí jako každý jiný.
export function duplikujTab(zapis, id, vytvorId = noveId) {
  const nalez = najdiTab(zapis, id)
  if (!nalez) return { zapis, id: null }
  const kopie = { ...odloz(structuredClone(nalez.tab)), id: vytvorId() }
  return { zapis: pridejOdlozene(zapis, [kopie]), id: kopie.id }
}

export function presunTab(zapis, id, cil) {
  const nalez = najdiTab(zapis, id)
  if (!nalez) return zapis
  return pridejTab(smazTab(zapis, id), nalez.tab, cil)
}

// Úprava obsahu v okénku — místo v dokumentu zůstává.
export function upravTab(zapis, id, novy) {
  const uprav = (seznam) =>
    seznam.map((t) => (t.id === id ? { ...novy, id, ...(t.misto ? { misto: t.misto } : {}) } : t))
  return sOdlozenymi(
    { ...zapis, sekce: zapis.sekce.map((s) => (s.taby ? sTaby(s, uprav(s.taby)) : s)) },
    uprav(zapis.odlozene_taby || []),
  )
}

export function nastavSirku(zapis, id, sirka) {
  const nalez = najdiTab(zapis, id)
  return nalez ? upravTab(zapis, id, sSirkou(odloz(nalez.tab), sirka)) : zapis
}

// Cíl přesunu zapsaný v `data-cil` ("takt:sekce:g" / "blok:sekce:g").
export function rozeberCil(text) {
  const [typ, sekceIdx, g] = text.split(':')
  return {
    sekceIdx: Number(sekceIdx),
    misto: typ === 'takt' ? { typ, takt: Number(g) } : { typ, po_taktu: Number(g) },
  }
}

// Pohyb ukazatele o víc než pár px je tažení, jinak ťuknutí.
export const jeTazeni = (start, ted) => Math.hypot(ted.x - start.x, ted.y - start.y) > 6

// --- geometrie (stejný výpočet jako rozloz_tab / rozvrhni_pruhy v PDF) ---
// `sloty` — takty mřížky: {od, do, kotvy:[x začátku textu doby], sirky:[dob]}.

export function rozlozTab(tab, sloty, lokalniTakt, takt) {
  const delka = tab.delka
  const taktu = sirkaTabu(tab) / SLOUPCU_NA_TAKT
  const n = sloty.length
  const w = Math.min(taktu, n)
  const s = Math.min(lokalniTakt, n - w)
  const pocet = tab.mrizka[NASTROJE[tab.nastroj].struny[0]].length
  const naTakt = pocet / delka
  const naDobu = naTakt / takt.dob
  const poDobach = sirkaTabu(tab) === delka * SLOUPCU_NA_TAKT && w === taktu

  const xV = (t) => {
    const i = Math.min(Math.floor(t), n - 1)
    return sloty[i].od + (t - i) * (sloty[i].do - sloty[i].od)
  }
  const x0 = xV(s)
  const x1 = xV(s + w)
  let xs = []
  // Začátky taktů tabu: první je čára za jmény strun, další taktové čáry.
  let cary
  if (poDobach) {
    cary = sloty.slice(s, s + delka).map((slot) => slot.od)
    for (const slot of sloty.slice(s, s + delka)) {
      if (slot.kotvy.length === takt.dob) {
        slot.kotvy.forEach((a, b) => {
          const dalsi = b + 1 < slot.kotvy.length ? slot.kotvy[b + 1] : a + slot.sirky[b]
          for (let i = 0; i < naDobu; i++) xs.push(a + (i * (dalsi - a)) / naDobu)
        })
      } else {
        const a = slot.kotvy[0]
        for (let i = 0; i < naTakt; i++) xs.push(a + (i * (slot.do - a)) / naTakt)
      }
    }
  } else {
    cary = Array.from({ length: delka }, (_, k) => x0 + (k * (x1 - x0)) / delka)
    xs = Array.from({ length: pocet }, (_, i) => x0 + (i * (x1 - x0)) / pocet)
  }
  return { odSlotu: s, doSlotu: s + w, xs, cary, poDobach, od: x0, do: x1 }
}

// Položky potřebují `odSlotu`, `doSlotu`, `popisekOd`, `obsahDo`.
export function rozvrhniPruhy(polozky) {
  const pruhy = []
  for (const p of [...polozky].sort((a, b) => a.odSlotu - b.odSlotu)) {
    const pruh = pruhy.find((r) =>
      r.every((a) => a.doSlotu <= p.odSlotu && a.obsahDo <= p.popisekOd),
    )
    if (pruh) pruh.push(p)
    else pruhy.push([p])
  }
  return pruhy
}

// Šířka podle toho, kam se táhne úchyt: po půl taktu, nejméně vlastní takty,
// nejvýš do konce řádku mřížky.
export function sirkaZTazeni(x, sloty, lokalniTakt, delka) {
  const n = sloty.length
  let t = n
  const i = sloty.findIndex((s) => x < s.do)
  if (i >= 0) t = i + Math.max(0, x - sloty[i].od) / (sloty[i].do - sloty[i].od)
  const min = delka * SLOUPCU_NA_TAKT
  const max = Math.max(min, Math.min(MAX_SIRKA, (n - lokalniTakt) * SLOUPCU_NA_TAKT))
  const od = Math.min(lokalniTakt, n - delka)
  const sirka = Math.round(((t - od) * SLOUPCU_NA_TAKT) / KROK_SIRKY) * KROK_SIRKY
  return Math.min(max, Math.max(min, sirka))
}

// --- převod starého tabu pod řádkem (`radek.pod`) na bloky ---

function strunyProPod(linky) {
  const jmena = linky.map((l) => l.struna.trim())
  const kytarove =
    jmena.includes('e') ||
    // H nad ostatními strunami je kytarové, H na konci je spodní struna basy.
    jmena.findIndex((j) => /^[HhBb]$/.test(j)) === 0
  return kytarove ? 'kyt' : 'b5'
}

function strunaNastroje(jmeno, nastroj) {
  const j = jmeno.trim()
  if (/^[Bb]$|^h$/.test(j)) return 'H'
  if (nastroj === 'kyt' && j === 'e') return 'e'
  const velke = j.toUpperCase()
  return NASTROJE[nastroj].struny.includes(velke) ? velke : null
}

// {ok, bloky:[{tab, lokalniTakt}]} nebo {ok:false, hlaska}. Nic se tiše
// nezahazuje: co se do tabové mřížky nevejde, převod zastaví.
export function prevedPod(radek, takt, vytvorId = noveId) {
  const linky = (radek.pod || []).filter((l) => l.takty.some((d) => d.some(Boolean)))
  if (!linky.length) return { ok: false, hlaska: 'Tab pod řádkem je prázdný, není co převést.' }
  const nastroj = strunyProPod(radek.pod)
  const struny = linky.map((l) => strunaNastroje(l.struna, nastroj))
  if (struny.includes(null) || new Set(struny).size !== struny.length) {
    return { ok: false, hlaska: 'Každá linka tabu musí mít vlastní strunu (e, H, G, D, A, E).' }
  }
  const naDobu = policekNaDobu(takt.hodnota, 8)
  const bloky = []
  for (let od = 0; od < radek.takty.length; od += MAX_DELKA) {
    const delka = Math.min(MAX_DELKA, radek.takty.length - od)
    const pocet = pocetPolicek(takt, 8, delka)
    const mrizka = Object.fromEntries(
      NASTROJE[nastroj].struny.map((s) => [s, Array(pocet).fill('')]),
    )
    for (const [i, linka] of linky.entries()) {
      const rada = mrizka[struny[i]]
      for (let t = 0; t < delka; t++) {
        const doby = linka.takty[od + t]
        const konecTaktu = (t + 1) * takt.dob * naDobu
        for (const [d, text] of doby.entries()) {
          if (!text) continue
          const casti = polickoOk(text) ? [text] : text.split(/[\s\-–]+/).filter(Boolean)
          let p = (t * takt.dob + d) * naDobu
          for (const cast of casti) {
            if (d >= takt.dob || p >= konecTaktu || rada[p] || !polickoOk(cast)) {
              return {
                ok: false,
                hlaska: `Takt ${od + t + 1}: „${text}“ se do tabové mřížky nevejde, uprav ho.`,
              }
            }
            rada[p++] = cast
          }
        }
      }
    }
    if (pocetHodnot(mrizka)) {
      bloky.push({ tab: { id: vytvorId(), nastroj, deleni: 8, delka, mrizka }, lokalniTakt: od })
    }
  }
  return { ok: true, bloky }
}

export function prevedPodVZapisu(zapis, sekceIdx, radekIdx) {
  const sekce = zapis.sekce[sekceIdx]
  const radek = sekce.radky[radekIdx]
  const vysledek = prevedPod(radek, zapis.takt)
  if (!vysledek.ok) return vysledek
  if (vsechnyTaby(zapis).length + vysledek.bloky.length > MAX_TABU) {
    return { ok: false, hlaska: `V dokumentu může být nejvýš ${MAX_TABU} tabů.` }
  }
  const od = sekce.radky.slice(0, radekIdx).reduce((n, r) => n + r.takty.length, 0)
  const { pod: _zahozeno, ...bezPod } = radek
  const nova = sTaby(
    { ...sekce, radky: sekce.radky.map((r, i) => (i === radekIdx ? bezPod : r)) },
    [
      ...(sekce.taby || []),
      ...vysledek.bloky.map((b) => ({
        ...b.tab,
        misto: { typ: 'takt', takt: od + b.lokalniTakt },
      })),
    ],
  )
  return { ok: true, zapis: { ...zapis, sekce: zapis.sekce.map((s, i) => (i === sekceIdx ? nova : s)) } }
}
