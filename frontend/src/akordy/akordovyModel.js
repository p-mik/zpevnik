// Čistá logika akordového zápisu, schéma 2 (viz
// PC_zpevnik_akordovy_zapis_upravy.md a PC_zpevnik_akordy_ovladani.md) —
// žádné React, žádné API, jen transformace nad daty. Zrcadlí schéma, které
// ověřuje server (AkordovyZapisSerializer): sekce[] -> radky[] -> takty[]
// -> bunky[]. `takty[].takt` je VOLITELNÝ přepis výchozího taktu
// dokumentu. `repetice` i `volty` žijí na SEKCI a indexují takty přes
// VŠECHNY její řádky (0-based, `do_taktu` včetně) — obě smí přes víc
// řádků JEDNÉ sekce, ne přes sekce. Volta (jiný závěr při 1./2. průchodu
// repeticí, PC_zpevnik_akordy_ovladani.md bod 5) musí ležet UVNITŘ nějaké
// repetice, NEBO HNED ZA NÍ (viz zkontrolujVyberProVoltu, stejná kontrola
// jako na serveru v serializers.AkordovyZapisSerializer.validate).

import {
  duplikujTaby,
  poSmazaniTaktu,
  poVlozeniTaktu,
  pridejOdlozene,
  odloz,
  rozdelTaby,
  sTaby,
  spojTaby,
} from './taby'

// Schéma 3 = schéma 2 + nepovinný `sekce[].typ` (typ sekce → barva akordů,
// viz akordyTypy.js). Server přijímá 2 i 3, frontend od teď posílá 3.
export const SCHEMA_ZAPISU = 3
export const PRAZDNY_ZAPIS = { schema: SCHEMA_ZAPISU, takt: { dob: 4, hodnota: 4 }, tempo: null, sekce: [] }

export const TAKTY_PRESETY = [
  { dob: 2, hodnota: 4, popisek: '2/4' },
  { dob: 3, hodnota: 4, popisek: '3/4' },
  { dob: 4, hodnota: 4, popisek: '4/4' },
  { dob: 6, hodnota: 8, popisek: '6/8' },
  { dob: 12, hodnota: 8, popisek: '12/8' },
]

export const SEKCE_NAVRHY = [
  'Úvod',
  'Intro',
  'Sloka',
  'Refrén',
  'Předrefrén',
  'Mezihra',
  'Sólo',
  'Bridge',
  'Outro',
  'Konec',
]

// --- vytváření prázdných kousků ---

export function novyTakt(dob) {
  return { bunky: Array(dob).fill('') }
}

export function novyRadek(dob) {
  return { takty: [novyTakt(dob)] }
}

export function novaSekce(dob) {
  return { nazev: '', radky: [novyRadek(dob)], repetice: [], volty: [] }
}

// Sekce jen s nadpisem, bez řádků (viz schéma — "Sloka 2 = Sloka 1" apod.,
// obsah přijde přes repetici nebo se odkazuje jinak, nepotřebuje vlastní
// takty). Jednu z variant "+ Přidat sekci" v AkordovyMrizka.
export function novaSekceBezRadku() {
  return { nazev: '', radky: [], repetice: [], volty: [] }
}

// Výslovný typ sekce (barva akordů). `null`/prázdný = zpět na automatické
// odvození z názvu — klíč `typ` se pak z sekce SMAŽE (odvozená hodnota se
// neukládá, viz akordyTypy.efektivniTyp).
export function nastavTypSekce(sekce, typ) {
  if (!typ) {
    const { typ: _zahozeno, ...zbytek } = sekce
    return zbytek
  }
  return { ...sekce, typ }
}

// --- odkazovaná sekce (jen bez řádků): počet a poznámka ---
// Prázdná hodnota klíč SMAŽE. `krat` se ořízne na 1–16.
export const MAX_KRAT = 16
export const MAX_ZNAKU_POZNAMKA = 40
export const MAX_ZNAKU_POD = 40
export const MAX_LINEK_POD = 6
export const MAX_ZNAKU_STRUNA = 3

export function nastavKrat(sekce, hodnota) {
  const { krat: _stare, ...zbytek } = sekce
  const cislo = Number.parseInt(hodnota, 10)
  if (!Number.isFinite(cislo) || cislo < 1) return zbytek
  return { ...zbytek, krat: Math.min(cislo, MAX_KRAT) }
}

export function nastavPoznamku(sekce, text) {
  const { poznamka: _stara, ...zbytek } = sekce
  return text ? { ...zbytek, poznamka: text } : zbytek
}

// --- tab pod řádkem (`radek.pod`: linky `{struna, takty}`, na takt seznam dob
// stejně dlouhý jako jeho `bunky`) ---

const prazdneDoby = (takt) => Array(takt.bunky.length).fill('')
const prazdnaLinka = (takty, struna = '') => ({ struna, takty: takty.map(prazdneDoby) })

// Starší tvary (string na takt; seznam stringů po taktech = jedna linka bez
// struny) → celý text do první doby. Stejné jako `normalizuj_pod` v backendu.
export function normalizujRadek(radek) {
  if (!radek.pod) return radek
  if (!radek.pod.length) {
    const { pod: _zahozeno, ...zbytek } = radek
    return zbytek
  }
  const linky = radek.pod.every((p) => typeof p === 'string')
    ? [{ struna: '', takty: radek.pod }]
    : radek.pod
  const doby = (text, i) =>
    typeof text === 'string' ? [text, ...Array((radek.takty[i]?.bunky.length || 1) - 1).fill('')] : text
  return { ...radek, pod: linky.map((l) => ({ ...l, takty: l.takty.map(doby) })) }
}

export function normalizujZapis(zapis) {
  return { ...zapis, sekce: zapis.sekce.map((s) => ({ ...s, radky: s.radky.map(normalizujRadek) })) }
}

// Ruční volba dělení řádků v PDF. Auto (`null`) klíč SMAŽE.
export function nastavTaktuNaRadek(zapis, hodnota) {
  if (!hodnota) {
    const { pdf_taktu_na_radek: _zahozeno, ...zbytek } = zapis
    return zbytek
  }
  return { ...zapis, pdf_taktu_na_radek: hodnota }
}

export function popisSazby(sazba) {
  if (!sazba) return ''
  const scale = sazba.scale.toFixed(2).replace('.', ',')
  return `auto → ${sazba.taktu_na_radek} takty, scale ${scale}`
}

export function maObsahPod(pod) {
  return Boolean(pod?.some((l) => l.struna || l.takty.some((doby) => doby.some(Boolean))))
}

export function prepniPod(radek) {
  if (radek.pod) {
    const { pod: _zahozeno, ...zbytek } = radek
    return zbytek
  }
  return { ...radek, pod: [prazdnaLinka(radek.takty)] }
}

function upravLinku(radek, linkaIdx, uprava) {
  if (!radek.pod) return radek
  return { ...radek, pod: radek.pod.map((l, i) => (i === linkaIdx ? uprava(l) : l)) }
}

export function upravPod(radek, linkaIdx, taktIdx, dobaIdx, text) {
  return upravLinku(radek, linkaIdx, (l) => ({
    ...l,
    takty: l.takty.map((doby, i) =>
      i === taktIdx ? doby.map((d, j) => (j === dobaIdx ? text : d)) : doby,
    ),
  }))
}

// Kam skočí Tab (`smer` 1) / Shift+Tab (-1) z pole tabu. Pořadí: struna → doby
// všech taktů → další linka. `taktIdx` -1 = pole struny. 'pred' / 'za' = ven
// z tabu (na akordy tohoto / dalšího řádku).
export function dalsiPoleTabu(radek, pozice, smer) {
  const pole = radek.pod.flatMap((_, linkaIdx) => [
    { linkaIdx, taktIdx: -1, dobaIdx: 0 },
    ...radek.takty.flatMap((t, taktIdx) =>
      t.bunky.map((__, dobaIdx) => ({ linkaIdx, taktIdx, dobaIdx })),
    ),
  ])
  const tady = pole.findIndex(
    (p) =>
      p.linkaIdx === pozice.linkaIdx && p.taktIdx === pozice.taktIdx && p.dobaIdx === pozice.dobaIdx,
  )
  return pole[tady + smer] || (smer < 0 ? 'pred' : 'za')
}

export function upravStrunu(radek, linkaIdx, struna) {
  return upravLinku(radek, linkaIdx, (l) => ({ ...l, struna }))
}

export function pridejLinku(radek) {
  if (!radek.pod || radek.pod.length >= MAX_LINEK_POD) return radek
  return { ...radek, pod: [...radek.pod, prazdnaLinka(radek.takty)] }
}

// Smazání poslední linky = vypnutí tabu.
export function smazLinku(radek, linkaIdx) {
  if (!radek.pod) return radek
  if (radek.pod.length === 1) return prepniPod(radek)
  return { ...radek, pod: radek.pod.filter((_, i) => i !== linkaIdx) }
}

export function posunLinku(radek, linkaIdx, smer) {
  const cil = linkaIdx + smer
  if (!radek.pod || cil < 0 || cil >= radek.pod.length) return radek
  const pod = [...radek.pod]
  ;[pod[linkaIdx], pod[cil]] = [pod[cil], pod[linkaIdx]]
  return { ...radek, pod }
}

// Řádek z daných taktů; `pod` jen když ho řádek měl.
function sestavRadek(takty, pod) {
  return pod ? { takty, pod } : { takty }
}

// Totéž na `takty` KAŽDÉ linky.
function mapTaktyPod(pod, uprava) {
  return pod && pod.map((l) => ({ ...l, takty: uprava(l.takty) }))
}

// Spojení tabů dvou řádků: linky se párují podle struny (stejnojmenné v pořadí
// výskytu), nespárované dostanou na druhé straně prázdné takty.
function spojPod(horni, dolni) {
  if (!horni.pod && !dolni.pod) return undefined
  const zbyva = [...(dolni.pod || [])]
  const prazdne = (r) => r.takty.map(prazdneDoby)
  const vysledek = (horni.pod || []).map((linka) => {
    const i = zbyva.findIndex((l) => l.struna === linka.struna)
    const par = i >= 0 ? zbyva.splice(i, 1)[0] : null
    return { ...linka, takty: [...linka.takty, ...(par ? par.takty : prazdne(dolni))] }
  })
  zbyva.forEach((linka) => vysledek.push({ ...linka, takty: [...prazdne(horni), ...linka.takty] }))
  return vysledek
}

// --- efektivní takt taktu v řádku (vlastní přepis, nebo výchozí) ---

export function efektivniTakt(taktVRadku, taktVychozi) {
  return taktVRadku.takt || taktVychozi
}

// --- adresace uvnitř řádku: "flat" index buňky napříč VŠEMI takty řádku
// (takty mají různou šířku, když mají vlastní přepis, takže "index // dob"
// jako ve schématu 1 už nejde použít) ---

export function radekCelkemBunek(radek) {
  return radek.takty.reduce((sum, t) => sum + t.bunky.length, 0)
}

// {taktIdx, dobaIdx} pro daný flat index, nebo null mimo rozsah.
export function poziceVRadku(radek, flatIdx) {
  let zbyva = flatIdx
  for (let ti = 0; ti < radek.takty.length; ti++) {
    const len = radek.takty[ti].bunky.length
    if (zbyva < len) return { taktIdx: ti, dobaIdx: zbyva }
    zbyva -= len
  }
  return null
}

export function flatIndexZPozice(radek, taktIdx, dobaIdx) {
  let flat = 0
  for (let ti = 0; ti < taktIdx; ti++) flat += radek.takty[ti].bunky.length
  return flat + dobaIdx
}

// --- přidání/odebrání taktu (Tab na konci řádku / tlačítko smazat takt) ---

export function pridejTaktDoRadku(radek, dobVychozi) {
  const takty = [...radek.takty, novyTakt(dobVychozi)]
  return sestavRadek(takty, mapTaktyPod(radek.pod, (p) => [...p, Array(dobVychozi).fill('')]))
}

// Sdílená logika pro repetice I volty: po smazání taktu na globálním
// indexu `globalni` se úseky OBSAHUJÍCÍ ten takt zahodí, úseky PO něm
// se posunou o 1 dolů, úseky PŘED ním zůstanou beze změny.
function posunPoOdstraneniTaktu(useky, globalni) {
  return useky
    .filter((u) => u.do_taktu < globalni || u.od_taktu > globalni)
    .map((u) =>
      u.od_taktu > globalni ? { ...u, od_taktu: u.od_taktu - 1, do_taktu: u.do_taktu - 1 } : u,
    )
}

// Smazání taktu je operace NA SEKCI (ne jen na řádku) — repetice i volty
// indexují takty přes celou sekci, takže po smazání se musí posunout i
// ony, když odkazují na takty PO tom smazaném, napříč VŠEMI řádky sekce.
//
// Smazání POSLEDNÍHO taktu řádku smaže i řádek — žádné samostatné
// "Smazat řádek" tlačítko není potřeba. Smazání posledního taktu
// JEDINÉHO řádku sekce nechá sekci BEZ řádků (`radky: []`, viz schéma
// — sekce jen s nadpisem) místo dřívějšího resetu na 1 prázdný takt;
// zpátky na obsah se jde přes "+ Přidat řádek" (viz AkordovyMrizka).
export function odeberTaktZeSekce(sekce, radekIdx, taktIdx) {
  const globalni = globalniIndexTaktu(sekce, radekIdx, taktIdx)
  const radek = sekce.radky[radekIdx]
  const jePosledniTaktRadku = radek.takty.length === 1
  const jeJedinyRadekSekce = sekce.radky.length === 1

  let noveRadky
  if (jePosledniTaktRadku && jeJedinyRadekSekce) {
    noveRadky = []
  } else if (jePosledniTaktRadku) {
    noveRadky = sekce.radky.filter((_, ri) => ri !== radekIdx)
  } else {
    noveRadky = sekce.radky.map((r, ri) => {
      if (ri !== radekIdx) return r
      const takty = r.takty.filter((_, ti) => ti !== taktIdx)
      return sestavRadek(
        takty,
        mapTaktyPod(r.pod, (p) => p.filter((_, ti) => ti !== taktIdx)),
      )
    })
  }

  const { zustavaji } = poSmazaniTaktu(sekce.taby || [], globalni, pocetTaktuVSekci(sekce) - 1)
  return sTaby(
    {
      ...sekce,
      radky: noveRadky,
      repetice: posunPoOdstraneniTaktu(sekce.repetice, globalni),
      volty: posunPoOdstraneniTaktu(sekce.volty || [], globalni),
    },
    zustavaji,
  )
}

// Taby kotvené na smazaném taktu (nebo všechny, když sekce zůstane bez taktů).
export function tabyOdlozeneSmazanim(sekce, radekIdx, taktIdx) {
  const globalni = globalniIndexTaktu(sekce, radekIdx, taktIdx)
  return poSmazaniTaktu(sekce.taby || [], globalni, pocetTaktuVSekci(sekce) - 1).odlozene
}

// Smazání taktu/sekce v celém zápisu — taby, které přijdou o místo, se odloží.
export function smazTaktVZapisu(zapis, sekceIdx, radekIdx, taktIdx) {
  const odlozene = tabyOdlozeneSmazanim(zapis.sekce[sekceIdx], radekIdx, taktIdx)
  const sekce = zapis.sekce.map((s, i) => (i === sekceIdx ? odeberTaktZeSekce(s, radekIdx, taktIdx) : s))
  return pridejOdlozene({ ...zapis, sekce }, odlozene)
}

export function smazSekciVZapisu(zapis, sekceIdx) {
  const odlozene = (zapis.sekce[sekceIdx].taby || []).map(odloz)
  return pridejOdlozene({ ...zapis, sekce: zapis.sekce.filter((_, i) => i !== sekceIdx) }, odlozene)
}

// Přidání taktu na konec řádku a nového řádku za `radekIdx` (-1 = na začátek).
// Taby kotvené za vloženým taktem se posunou s ním.
export function pridejTaktVSekci(sekce, radekIdx, dob) {
  const index = globalniIndexTaktu(sekce, radekIdx, sekce.radky[radekIdx].takty.length)
  const radky = sekce.radky.map((r, i) => (i === radekIdx ? pridejTaktDoRadku(r, dob) : r))
  return sTaby({ ...sekce, radky }, poVlozeniTaktu(sekce.taby || [], index))
}

export function vlozRadekVSekci(sekce, radekIdx, dob) {
  const index = globalniIndexTaktu(sekce, radekIdx + 1, 0)
  const radky = [...sekce.radky]
  radky.splice(radekIdx + 1, 0, novyRadek(dob))
  return sTaby({ ...sekce, radky }, poVlozeniTaktu(sekce.taby || [], index))
}

// --- globální (v rámci sekce) index taktu — pro repetice ---

export function globalniIndexTaktu(sekce, radekIdx, taktIdx) {
  let idx = 0
  for (let r = 0; r < radekIdx; r++) idx += sekce.radky[r].takty.length
  return idx + taktIdx
}

export function pocetTaktuVSekci(sekce) {
  return sekce.radky.reduce((sum, r) => sum + r.takty.length, 0)
}

// Volty, které zasahují do řádku `radekIdx` sekce — s LOKÁLNÍMI (v rámci
// řádku) indexy taktů a příznaky, jestli SKUTEČNÝ začátek/konec volty
// padne zrovna do tohoto řádku (volta smí, stejně jako repetice, přes
// víc řádků jedné sekce — viz modul docstring). Zrcadlí
// zpevnik/akordy_pdf.py _volty_v_radku/_kresli_voltu (stejná logika,
// jen tady navíc s indexem volty v `sekce.volty`, ať se dá kliknutím
// smazat) — používá AkordovyMrizka pro vykreslení hranaté závorky.
export function voltyVRadku(sekce, radekIdx) {
  const od_g = globalniIndexTaktu(sekce, radekIdx, 0)
  const do_g = od_g + sekce.radky[radekIdx].takty.length
  const vysledek = []
  ;(sekce.volty || []).forEach((volta, voltaIdx) => {
    const segOd = Math.max(volta.od_taktu, od_g)
    const segDo = Math.min(volta.do_taktu, do_g - 1)
    if (segOd > segDo) return
    vysledek.push({
      voltaIdx,
      volta,
      odTaktLokalni: segOd - od_g,
      doTaktLokalni: segDo - od_g,
      kresliZacatek: volta.od_taktu >= od_g,
      kresliKonec: volta.do_taktu < do_g,
    })
  })
  return vysledek
}

// Repetice, které zasahují do řádku `radekIdx` sekce — stejný vzor jako
// voltyVRadku výš, zrcadlí zpevnik/akordy_pdf.py (repetice smí, stejně
// jako volty, přes víc řádků jedné sekce). Používá AkordovyMrizka pro
// vykreslení notových značek (‖: na začátku, :‖ na konci, docs/
// zadani_redesign_akordovy_zapis.md bod 4) — samotné zrušení repetice
// zůstává na badge v hlavičce sekce (bod 3), tyhle značky jsou jen
// vizuální, neklikací.
export function repeticeVRadku(sekce, radekIdx) {
  const od_g = globalniIndexTaktu(sekce, radekIdx, 0)
  const do_g = od_g + sekce.radky[radekIdx].takty.length
  const vysledek = []
  ;(sekce.repetice || []).forEach((rep, repIdx) => {
    const segOd = Math.max(rep.od_taktu, od_g)
    const segDo = Math.min(rep.do_taktu, do_g - 1)
    if (segOd > segDo) return
    vysledek.push({
      repIdx,
      rep,
      odTaktLokalni: segOd - od_g,
      doTaktLokalni: segDo - od_g,
      kresliZacatek: rep.od_taktu >= od_g,
      kresliKonec: rep.do_taktu < do_g,
    })
  })
  return vysledek
}

// --- délka řádku v dobách (pro info hlášku pod editorem, zrcadlí PDF) ---

export function delkaRadkuVDobach(radek, taktVychozi) {
  return radek.takty.reduce((sum, t) => sum + efektivniTakt(t, taktVychozi).dob, 0)
}

export function nejdelsiRadekVDobach(sekce, taktVychozi) {
  let max = 0
  for (const s of sekce) {
    for (const r of s.radky) {
      max = Math.max(max, delkaRadkuVDobach(r, taktVychozi))
    }
  }
  return max
}

// --- změna počtu dob taktu (globální výchozí i jednotlivý přepis sdílí
// tuhle logiku): doplnit prázdnými, nebo oříznout zprava ---

export function zpusobiZtratuZmenaTaktu(bunky, novyDob) {
  return bunky.slice(novyDob).some((b) => b !== '')
}

function zmenDobBunek(bunky, novyDob) {
  if (novyDob >= bunky.length) return [...bunky, ...Array(novyDob - bunky.length).fill('')]
  return bunky.slice(0, novyDob)
}

// Linky tabu srovná na (nové) počty dob taktů — ořízne/doplní jako `bunky`.
function srovnejPod(radek, takty) {
  return sestavRadek(
    takty,
    mapTaktyPod(radek.pod, (p) => p.map((doby, i) => zmenDobBunek(doby, takty[i].bunky.length))),
  )
}

// Zahodila by změna počtu dob taktu `ti` něco z akordů nebo z tabu?
function zpusobiZtratuTaktu(radek, ti, novyDob) {
  return (
    zpusobiZtratuZmenaTaktu(radek.takty[ti].bunky, novyDob) ||
    Boolean(radek.pod?.some((l) => zpusobiZtratuZmenaTaktu(l.takty[ti], novyDob)))
  )
}

// Zjistí, jestli změna VÝCHOZÍHO taktu (jen na taktech BEZ vlastního
// přepisu) zahodí nějaký neprázdný obsah — dřív, než se zeptá na potvrzení.
export function zpusobiZtratuZmenaVychozihoTaktu(vsechnySekce, novyDob) {
  return vsechnySekce.some((s) =>
    s.radky.some((r) => r.takty.some((t, ti) => !t.takt && zpusobiZtratuTaktu(r, ti, novyDob))),
  )
}

// Aplikuje změnu výchozího taktu — jen na taktech BEZ vlastního přepisu.
// Repetice se NEZAHAZUJÍ: počet taktů se neměnil, jen počet dob v nich.
export function aplikujZmenuVychozihoTaktu(vsechnySekce, novyDob) {
  return vsechnySekce.map((s) => ({
    ...s,
    radky: s.radky.map((r) =>
      srovnejPod(
        r,
        r.takty.map((t) => (t.takt ? t : { ...t, bunky: zmenDobBunek(t.bunky, novyDob) })),
      ),
    ),
  }))
}

// --- výběr buněk: pozice = {sekceIdx, radekIdx, bunkaIdxVRadku} ---

export function pozicePodobne(a, b) {
  return a.sekceIdx === b.sekceIdx && a.radekIdx === b.radekIdx && a.bunkaIdxVRadku === b.bunkaIdxVRadku
}

function porovnejPozice(a, b) {
  if (a.sekceIdx !== b.sekceIdx) return a.sekceIdx - b.sekceIdx
  if (a.radekIdx !== b.radekIdx) return a.radekIdx - b.radekIdx
  return a.bunkaIdxVRadku - b.bunkaIdxVRadku
}

export function vyberObsahuje(vyber, pozice) {
  return vyber.some((p) => pozicePodobne(p, pozice))
}

export function prepniVeVyberu(vyber, pozice) {
  return vyberObsahuje(vyber, pozice)
    ? vyber.filter((p) => !pozicePodobne(p, pozice))
    : [...vyber, pozice]
}

// Všechny pozice MEZI dvěma kliky "v pořadí čtení" (sekce, pak řádek, pak
// buňka) — pro Shift+klik. Může přeskočit přes víc řádků i sekcí; jestli to
// smí být repetice, se řeší až při kliku na tlačítko Repetice.
export function rozsahMeziPozicemi(zapis, a, b) {
  const [od, doPoz] = porovnejPozice(a, b) <= 0 ? [a, b] : [b, a]
  const vysledek = []
  for (let si = od.sekceIdx; si <= doPoz.sekceIdx; si++) {
    const sekce = zapis.sekce[si]
    const radekOd = si === od.sekceIdx ? od.radekIdx : 0
    const radekDo = si === doPoz.sekceIdx ? doPoz.radekIdx : sekce.radky.length - 1
    for (let ri = radekOd; ri <= radekDo; ri++) {
      const radek = sekce.radky[ri]
      const celkem = radekCelkemBunek(radek)
      const bunkaOd = si === od.sekceIdx && ri === od.radekIdx ? od.bunkaIdxVRadku : 0
      const bunkaDo = si === doPoz.sekceIdx && ri === doPoz.radekIdx ? doPoz.bunkaIdxVRadku : celkem - 1
      for (let bk = bunkaOd; bk <= bunkaDo; bk++) {
        vysledek.push({ sekceIdx: si, radekIdx: ri, bunkaIdxVRadku: bk })
      }
    }
  }
  return vysledek
}

// Unikátní seznam CELÝCH TAKTŮ (bary), které výběr zasahuje (zarovnání na
// celé takty, viz zadání) — {sekceIdx, radekIdx, taktIdx}.
export function taktyVeVyberu(zapis, vyber) {
  const klice = new Set()
  const vysledek = []
  for (const pozice of vyber) {
    const radek = zapis.sekce[pozice.sekceIdx].radky[pozice.radekIdx]
    const p = poziceVRadku(radek, pozice.bunkaIdxVRadku)
    if (!p) continue
    const klic = `${pozice.sekceIdx}:${pozice.radekIdx}:${p.taktIdx}`
    if (!klice.has(klic)) {
      klice.add(klic)
      vysledek.push({ sekceIdx: pozice.sekceIdx, radekIdx: pozice.radekIdx, taktIdx: p.taktIdx })
    }
  }
  return vysledek
}

// --- kontrola výběru + založení repetice (jen v rámci JEDNÉ sekce) ---

export function zkontrolujVyberProRepetici(zapis, vyber) {
  if (vyber.length === 0) {
    return { ok: false, hlaska: 'Nejdřív vyber aspoň jeden takt.' }
  }
  const sekceIdxy = new Set(vyber.map((p) => p.sekceIdx))
  if (sekceIdxy.size > 1) {
    return { ok: false, hlaska: 'Repetice jen v rámci jedné sekce.' }
  }
  const sekceIdx = [...sekceIdxy][0]
  const sekce = zapis.sekce[sekceIdx]
  const takty = taktyVeVyberu(zapis, vyber)
  const globalniIndexy = takty.map((t) => globalniIndexTaktu(sekce, t.radekIdx, t.taktIdx))
  const od_taktu = Math.min(...globalniIndexy)
  const do_taktu = Math.max(...globalniIndexy)
  const prekryv = sekce.repetice.some((r) => od_taktu <= r.do_taktu && do_taktu >= r.od_taktu)
  if (prekryv) {
    return { ok: false, hlaska: 'Tenhle úsek se překrývá s existující repeticí.' }
  }
  return { ok: true, sekceIdx, od_taktu, do_taktu }
}

// --- kontrola výběru + založení volty (PC_zpevnik_akordy_ovladani.md bod
// 5) — stejný vzor jako zkontrolujVyberProRepetici, plus schémou vyžadovaná
// vazba na repetici (musí ležet UVNITŘ nějaké repetice, NEBO HNED ZA NÍ,
// bez mezery — viz serializers.VoltaSerializer/AkordovyZapisSerializer.validate,
// tohle je ta samá kontrola na klientu, ať se chyba ukáže hned, ne až po
// uložení) ---

export function zkontrolujVyberProVoltu(zapis, vyber) {
  if (vyber.length === 0) {
    return { ok: false, hlaska: 'Nejdřív vyber aspoň jeden takt.' }
  }
  const sekceIdxy = new Set(vyber.map((p) => p.sekceIdx))
  if (sekceIdxy.size > 1) {
    return { ok: false, hlaska: 'Volta jen v rámci jedné sekce.' }
  }
  const sekceIdx = [...sekceIdxy][0]
  const sekce = zapis.sekce[sekceIdx]
  const takty = taktyVeVyberu(zapis, vyber)
  const globalniIndexy = takty.map((t) => globalniIndexTaktu(sekce, t.radekIdx, t.taktIdx))
  const od_taktu = Math.min(...globalniIndexy)
  const do_taktu = Math.max(...globalniIndexy)

  const prekryv = (sekce.volty || []).some((v) => od_taktu <= v.do_taktu && do_taktu >= v.od_taktu)
  if (prekryv) {
    return { ok: false, hlaska: 'Tenhle úsek se překrývá s existující voltou.' }
  }

  const lezi = sekce.repetice.some(
    (r) => (od_taktu >= r.od_taktu && do_taktu <= r.do_taktu) || od_taktu === r.do_taktu + 1,
  )
  if (!lezi) {
    return { ok: false, hlaska: 'Volta musí ležet uvnitř repetice, nebo hned za ní.' }
  }

  return { ok: true, sekceIdx, od_taktu, do_taktu }
}

// --- kontrola + aplikace tlačítka "Změnit takt" (bez omezení na 1 sekci —
// jde jen o přepsání/zrušení taktu vybraných barů, počet barů se neměnní,
// takže repetice zůstávají v pořádku beze změny) ---

export function zpusobiZtratuZmenaVyberu(zapis, vyber, novyDob) {
  return taktyVeVyberu(zapis, vyber).some(({ sekceIdx, radekIdx, taktIdx }) => {
    return zpusobiZtratuTaktu(zapis.sekce[sekceIdx].radky[radekIdx], taktIdx, novyDob)
  })
}

// --- přesun sekcí (PC_zpevnik_akordy_ovladani.md bod 2) ---

// Posune sekci na indexu `sekceIdx` o jednu pozici (`smer` -1 nahoru,
// +1 dolů) — prosté prohození dvou položek pole. Repetice (a volty)
// se NEPŘEPOČÍTÁVAJÍ: indexují takty v RÁMCI SEKCE, ne napříč sekcemi
// (viz modul docstring), takže přesun celé sekce s sebou nic netahá.
// Mimo rozsah (první sekce nahoru, poslední dolů) vrátí pole beze
// změny — volající (AkordovyMrizka) tlačítko pro tenhle směr ani
// nezobrazí, tohle je jen pojistka.
export function posunSekciVPoli(vsechnySekce, sekceIdx, smer) {
  const cil = sekceIdx + smer
  if (cil < 0 || cil >= vsechnySekce.length) return vsechnySekce
  const nove = [...vsechnySekce]
  ;[nove[sekceIdx], nove[cil]] = [nove[cil], nove[sekceIdx]]
  return nove
}

// --- duplikace sekce (PC_zpevnik_akordy_ovladani.md bod 3) ---

// Vloží HLUBOKOU kopii sekce `sekceIdx` hned pod ni — název beze změny
// (na rozdíl od "Nová sekce od tohoto řádku", kde nová sekce nemá
// název), řádky i repetice (a volty, až budou) jdou s ní. Hluboká
// kopie (structuredClone), ať psaní do kopie nemutuje pole/objekty
// sdílené s originálem.
export function duplikujSekci(vsechnySekce, sekceIdx) {
  const zdroj = structuredClone(vsechnySekce[sekceIdx])
  const kopie = zdroj.taby ? sTaby(zdroj, duplikujTaby(zdroj.taby)) : zdroj
  const nove = [...vsechnySekce]
  nove.splice(sekceIdx + 1, 0, kopie)
  return nove
}

// --- rozdělení / spojení sekcí (viz zadání bod 3) ---

// Rozdělí SEZNAM úseků (repetice NEBO volty — stejný tvar {od_taktu,
// do_taktu, ...}) na "horní" (celé před hranicí) a "dolní" (celé za ní,
// s indexy posunutými o hraniceTaktu) — sdílené mezi repetice a volty
// v rozdelSekciOdRadku/spojSeSPredchozi níž.
function rozdelUsekyOdHranice(useky, hraniceTaktu) {
  const horni = useky.filter((u) => u.do_taktu < hraniceTaktu)
  const dolni = useky
    .filter((u) => u.od_taktu >= hraniceTaktu)
    .map((u) => ({ ...u, od_taktu: u.od_taktu - hraniceTaktu, do_taktu: u.do_taktu - hraniceTaktu }))
  return { horni, dolni }
}

// Rozdělí sekci na dvě OD `radekIdx` (musí být >0 — první řádek sekce se
// dělit nedá, tam by vznikla prázdná horní část). Horní si nechá řádky
// [0..radekIdx-1] a repetice/volty, které leží CELÉ v ní; dolní dostane
// řádky [radekIdx..] a repetice/volty, které leží CELÉ v ní, s indexy
// posunutými o počet taktů horní části (repetice/volty indexují takty
// relativně k VLASTNÍ sekci, viz modul docstring). Repetice NEBO volta
// PŘES hranici dělení (začíná nahoře, končí dole) rozdělení jako celek
// odmítne — vrátí `{ok:false}` místo aby ji tiše osekala nebo přesunula.
export function rozdelSekciOdRadku(sekce, radekIdx) {
  const hraniceTaktu = sekce.radky
    .slice(0, radekIdx)
    .reduce((sum, r) => sum + r.takty.length, 0)

  const volty = sekce.volty || []
  const pretinaRepetici = sekce.repetice.some(
    (r) => r.od_taktu < hraniceTaktu && r.do_taktu >= hraniceTaktu,
  )
  const pretinaVoltu = volty.some((v) => v.od_taktu < hraniceTaktu && v.do_taktu >= hraniceTaktu)
  if (pretinaRepetici || pretinaVoltu) {
    return { ok: false, hlaska: 'Tady je repetice nebo volta přes více řádků, nejdřív ji zruš.' }
  }

  const { horni: horniRepetice, dolni: dolniRepetice } = rozdelUsekyOdHranice(sekce.repetice, hraniceTaktu)
  const { horni: horniVolty, dolni: dolniVolty } = rozdelUsekyOdHranice(volty, hraniceTaktu)

  const taby = rozdelTaby(sekce.taby || [], hraniceTaktu)
  const puvodni = sTaby(
    {
      ...sekce,
      radky: sekce.radky.slice(0, radekIdx),
      repetice: horniRepetice,
      volty: horniVolty,
    },
    taby.horni,
  )
  const nova = sTaby(
    {
      nazev: '',
      // Výslovně zvolený typ (barva) platí i pro druhou půlku — jinak by
      // bezejmenná sekce spadla na "jine".
      ...(sekce.typ ? { typ: sekce.typ } : {}),
      radky: sekce.radky.slice(radekIdx),
      repetice: dolniRepetice,
      volty: dolniVolty,
    },
    taby.dolni,
  )
  return { ok: true, puvodni, nova }
}

// Spojí `aktualni` sekci S PŘEDCHOZÍ (`predchozi`) do jedné — opak
// `rozdelSekciOdRadku`. Název: vyhrává `predchozi` (název `aktualni` se
// zahodí, viz zadání). Repetice i volty `aktualni` se přeindexují o počet
// taktů `predchozi` (v součtu jsou teď až ZA nimi), repetice/volty
// `predchozi` zůstávají beze změny (jsou pořád na začátku).
export function spojSeSPredchozi(predchozi, aktualni) {
  const posun = pocetTaktuVSekci(predchozi)
  const posunUseku = (u) => ({ ...u, od_taktu: u.od_taktu + posun, do_taktu: u.do_taktu + posun })
  const spojena = {
    nazev: predchozi.nazev,
    ...(predchozi.typ ? { typ: predchozi.typ } : {}),
    ...(predchozi.krat ? { krat: predchozi.krat } : {}),
    ...(predchozi.poznamka ? { poznamka: predchozi.poznamka } : {}),
    radky: [...predchozi.radky, ...aktualni.radky],
    repetice: [...predchozi.repetice, ...aktualni.repetice.map(posunUseku)],
    volty: [...(predchozi.volty || []), ...(aktualni.volty || []).map(posunUseku)],
  }
  return sTaby(spojena, spojTaby(predchozi.taby || [], aktualni.taby || [], posun))
}

// --- rozdělení řádku na Enter uprostřed (viz zadání) ---

// Rozdělí řádek `radekIdx` v sekci NA DVA od taktu `taktIdx` (musí být
// >0 a < počet taktů řádku — na hranici MEZI takty, ne na začátku ani na
// konci, tam by split nedělal nic užitečného). Takty [taktIdx..] se
// přesunou do NOVÉHO řádku vloženého hned za `radekIdx`, UVNITŘ STEJNÉ
// sekce — pořadí (a tedy globální indexy, viz `globalniIndexTaktu`)
// taktů v sekci se tím vůbec nemění, jen se mezi ně vloží zalomení
// řádku, takže na rozdíl od `rozdelSekciOdRadku` repetice/volty
// nepotřebují přepočet indexů. Přesto: repetice NEBO volta přes hranici
// zalomení (začíná před `taktIdx`, končí na něm nebo za ním) rozdělení
// odmítne stejnou hláškou jako `rozdelSekciOdRadku` — i když by šla
// geometricky zobrazit (obě smí přes víc řádků JEDNÉ sekce), řádkový
// split je úmyslně nepodporuje (zadání to výslovně chce takhle).
export function rozdelRadekOdTaktu(sekce, radekIdx, taktIdx) {
  const radek = sekce.radky[radekIdx]
  const hraniceTaktu = globalniIndexTaktu(sekce, radekIdx, taktIdx)

  const pretinaRepetici = sekce.repetice.some(
    (r) => r.od_taktu < hraniceTaktu && r.do_taktu >= hraniceTaktu,
  )
  const pretinaVoltu = (sekce.volty || []).some(
    (v) => v.od_taktu < hraniceTaktu && v.do_taktu >= hraniceTaktu,
  )
  if (pretinaRepetici || pretinaVoltu) {
    return { ok: false, hlaska: 'Tady je repetice nebo volta přes více řádků, nejdřív ji zruš.' }
  }

  const noveRadky = [...sekce.radky]
  noveRadky.splice(
    radekIdx,
    1,
    sestavRadek(radek.takty.slice(0, taktIdx), mapTaktyPod(radek.pod, (p) => p.slice(0, taktIdx))),
    sestavRadek(radek.takty.slice(taktIdx), mapTaktyPod(radek.pod, (p) => p.slice(taktIdx))),
  )
  return { ok: true, sekce: { ...sekce, radky: noveRadky } }
}

// --- spojení řádku s předchozím na Backspace (PC_zpevnik_akordy_ovladani.md
// bod 4) — přesná inverze rozdelRadekOdTaktu výš ---

// Spojí řádek `radekIdx` s PŘEDCHOZÍM (`radekIdx - 1`) V RÁMCI TÉŽE
// SEKCE — jeho takty se připojí na konec předchozího řádku, řádek
// `radekIdx` zmizí. `radekIdx <= 0` (první řádek sekce — nespojovat
// přes hranici sekcí, o to se ale musí postarat už volající, viz
// AkordovyMrizka) vrátí sekci beze změny, jen jako pojistka.
//
// Repetice se NEPŘEPOČÍTÁVAJÍ ani neodmítají: spojení dvou SOUSEDNÍCH
// řádků neměni pořadí taktů v sekci (na rozdíl od rozdelSekciOdRadku
// tu žádná hranice sekce nevzniká ani nemizí) — žádný globální index
// taktu (viz globalniIndexTaktu) se posunem nezmění, je to přesná
// inverze rozdelRadekOdTaktu.
export function spojRadekSPredchozim(sekce, radekIdx) {
  if (radekIdx <= 0 || radekIdx >= sekce.radky.length) return sekce
  const predchozi = sekce.radky[radekIdx - 1]
  const aktualni = sekce.radky[radekIdx]
  const pod = spojPod(predchozi, aktualni)
  // Víc linek, než se vejde: nespojovat, ať se nic neztratí.
  if (pod && pod.length > MAX_LINEK_POD) return sekce
  const spojenyRadek = sestavRadek([...predchozi.takty, ...aktualni.takty], pod)
  const radky = [...sekce.radky]
  radky.splice(radekIdx - 1, 2, spojenyRadek)
  return { ...sekce, radky }
}

// `novyTakt` je {dob, hodnota}, nebo null pro "výchozí" (zruší přepis).
export function aplikujZmenuTaktuNaVyber(zapis, vyber, novyTakt) {
  const cile = new Set(
    taktyVeVyberu(zapis, vyber).map((c) => `${c.sekceIdx}:${c.radekIdx}:${c.taktIdx}`),
  )
  return {
    ...zapis,
    sekce: zapis.sekce.map((s, si) => ({
      ...s,
      radky: s.radky.map((r, ri) =>
        srovnejPod(
          r,
          r.takty.map((t, ti) => {
            if (!cile.has(`${si}:${ri}:${ti}`)) return t
            const dob = novyTakt ? novyTakt.dob : zapis.takt.dob
            const bunky = zmenDobBunek(t.bunky, dob)
            return novyTakt ? { bunky, takt: novyTakt } : { bunky }
          }),
        ),
      ),
    })),
  }
}
