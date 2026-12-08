import { Fragment, useEffect, useRef, useState } from 'react'
import {
  MAX_KRAT,
  MAX_LINEK_POD,
  MAX_ZNAKU_POD,
  MAX_ZNAKU_POZNAMKA,
  MAX_ZNAKU_STRUNA,
  SEKCE_NAVRHY,
  efektivniTakt,
  flatIndexZPozice,
  maObsahPod,
  dalsiPoleTabu,
  nejdelsiRadekVDobach,
  pocetTaktuVSekci,
  poziceVRadku,
  prepniVeVyberu,
  radekCelkemBunek,
  repeticeVRadku,
  rozdelRadekOdTaktu,
  rozdelSekciOdRadku,
  rozsahMeziPozicemi,
  globalniIndexTaktu,
  spojRadekSPredchozim,
  tabyOdlozeneSmazanim,
  vyberObsahuje,
  voltyVRadku,
  zkontrolujVyberProRepetici,
  zkontrolujVyberProVoltu,
  zpusobiZtratuZmenaVyberu,
} from './akordovyModel'
import {
  IkonaDolu,
  IkonaDuplikovat,
  IkonaKrizek,
  IkonaNahoru,
  IkonaNuzky,
  IkonaPlus,
  IkonaSmazat,
  IkonaSpojitSPredchozi,
} from './AkordyIkony'
import AkordovyToolbar from './AkordovyToolbar'
import Dotaz from './Dotaz'
import TabDialog from './TabDialog'
import TabNahled from './TabKresba'
import TabyVrstva from './TabyVrstva'
import { useTabyEditoru } from './useTabyEditoru'
import {
  MAX_TABU,
  duplikujTab,
  kotva,
  najdiTab,
  popisTabu,
  prevedPodVZapisu,
  vsechnyTaby,
} from './taby'
import { TYPY_SEKCE, TYP_POPISKY, barvaTypuVar, efektivniTyp, odvodTypSekce, rozlozBunku } from './akordyTypy'
import RepeticePopover from './RepeticePopover'
import VoltaPopover from './VoltaPopover'
import ZmenitTaktPopover from './ZmenitTaktPopover'
import './AkordovyMrizka.css'

const NAZEV_SEKCE_PLACEHOLDER = 'Název sekce'

// Barva sekce (proužek vlevo + akordy v buňkách) jako CSS proměnná na bloku
// sekce — hodnota je odkaz na token --akordy-* (tokens.css), nic natvrdo.
function stylSekce(sekce) {
  return { '--akordy-barva-sekce': barvaTypuVar(efektivniTyp(sekce)) }
}

// Přepínač typu sekce. První volba "auto (…)" = typ odvozený z názvu (klíč
// `typ` v datech chybí), ostatní volby ho nastaví výslovně.
function TypSekceSelect({ sekce, sekceIdx, onNastavTypSekce }) {
  return (
    <select
      className="akordy-typ-select"
      value={sekce.typ || ''}
      onChange={(e) => onNastavTypSekce(sekceIdx, e.target.value || null)}
      aria-label={`Typ sekce ${sekceIdx + 1} (barva akordů)`}
      title="Typ sekce — určuje barvu akordů"
    >
      <option value="">{`auto (${TYP_POPISKY[odvodTypSekce(sekce.nazev)].toLowerCase()})`}</option>
      {TYPY_SEKCE.map((typ) => (
        <option key={typ} value={typ}>
          {TYP_POPISKY[typ]}
        </option>
      ))}
    </select>
  )
}

// Zadání (docs/zadani_redesign_akordovy_zapis.md bod 4) mluví o "pevné
// šířce ~216px" na takt, ale doslova jen pro výchozí 4dobý takt — jinak
// by 2dobý takt vyšel zbytečně široký (prázdné misto místo poloviční
// šířky) a 6/8 nebo 12/8 naopak nespravedlivě úzké (viz zadavatelova
// vlastní poznámka o "možná moc úzký takt, bude potřeba doladit").
// Řešení: šířka NENÍ vlastnost taktu, ale POČTU DOB — 216/4 = 54px na
// dobu, aplikováno na SKUTEČNÝ počet dob KAŽDÉHO taktu (takt.bunky.length,
// ne jen na dokumentový výchozí takt). Výsledek pro 4/4 zůstává
// nezměněn (přesně 216px), 2/4 vyjde 108px, 6/8 324px, 12/8 648px.
const SIRKA_NA_DOBU = 54
// 16px pruh nad taktem + 40px akordy, pak linky tabu po 20px (viz CSS).
const horniOkrajLinky = (linkaIdx) => 56 + linkaIdx * 20

const TRIDY_DRUHU = { text: ' akordy-bunka-text', riff: ' akordy-bunka-riff' }

// Skloňování "takt" — 1 takt, 2-4 takty, 0 a 5+ taktů (viz zadání bod 3,
// meta info v hlavičce sekce).
function metaSekce(sekce) {
  const pocet = pocetTaktuVSekci(sekce)
  if (pocet === 0) return 'prázdná'
  if (pocet === 1) return '1 takt'
  if (pocet <= 4) return `${pocet} takty`
  return `${pocet} taktů`
}

// Mřížka akordového zápisu — sekce jsou bloky (jméno jednou nahoře, pod
// ním řádky taktů), viz PC_zpevnik_akordovy_zapis_upravy.md bod 1. ŘÁDEK
// SE NIKDY SÁM NEZALAMUJE (bod 4) — delší řádek prostě odscrolluje
// vodorovně, PDF ho zmenší jako celek (viz info hláška dole). Scroll je
// SDÍLENÝ pro celou sekci (viz .akordy-sekce-scroll) — všechny řádky
// jedné sekce se posouvají spolu, ne každý zvlášť.
//
// Klávesy:
//  Tab        další buňka; na konci řádku přidá nový takt a skočí do něj
//  Shift+Tab  předchozí buňka; přes hranici řádku (i sekce) do konce předchozího
//  Enter      zalomí řádek ZA taktem, kde stojí kurzor — takty za ním se
//             přesunou na nový řádek pod ním, ve STEJNÉ sekci. Když je
//             kurzor v POSLEDNÍM taktu řádku, jednoduše založí nový
//             prázdný řádek pod ním (zalomení by nemělo co přesouvat).
//             Repetice přes místo zalomení: odmítnuto se stejnou hláškou
//             jako u dělení sekce.
//  Backspace  v PRVNÍ (prázdné) buňce řádku spojí takty řádku na konec
//             PŘEDCHOZÍHO řádku téže sekce, řádek zmizí, kurzor zůstane
//             na stejné (teď přesunuté) buňce. První řádek sekce: nic
//             (hranice sekcí se nespojuje). Jinak maže text jako obvykle.
//  ↑ / ↓      stejná pozice v řádku nad/pod (napříč celým zápisem), jen
//             když tam buňka existuje
export default function AkordovyMrizka({
  zapis,
  onUpravBunku,
  onNastavNazevSekce,
  onNastavTypSekce,
  onNastavKrat,
  onNastavPoznamku,
  onPrepniPod,
  onUpravPod,
  onUpravStrunu,
  onPridejLinku,
  onSmazLinku,
  onPosunLinku,
  onPridejTakt,
  onSmazTakt,
  onVlozRadekPo,
  onRozdelRadek,
  onSpojRadek,
  onSmazSekci,
  onPridejSekci,
  onPridejSekciBezRadku,
  onRozdelSekci,
  onSpojSePredchozi,
  onPosunSekci,
  onDuplikujSekci,
  onPridejRepetici,
  onSmazRepetici,
  onPridejVoltu,
  onSmazVoltu,
  onZmenTaktVyberu,
  onPridejTab,
  onUpravTab,
  onPresunTab,
  onSmazTab,
  onSirkaTabu,
  onNahradZapis,
}) {
  const dob = zapis.takt.dob
  const [okenko, setOkenko] = useState(null) // {id, cil, popisek}
  const [mazanyTab, setMazanyTab] = useState(null)
  const [hlaskaTabu, setHlaskaTabu] = useState(null)
  const nastrojRef = useRef(null)
  const taby = useTabyEditoru(onPresunTab)
  const odlozene = zapis.odlozene_taby || []
  const [vyber, setVyber] = useState([])
  const posledniKlikRef = useRef(null)
  const zamereniRef = useRef({ typ: null, poz: null })
  const inputyRef = useRef(new Map())
  const nazvySekciRef = useRef(new Map())
  const podRef = useRef(new Map())
  const [repeticeChyba, setRepeticeChyba] = useState(null)
  const [repeticePopoverOtevreny, setRepeticePopoverOtevreny] = useState(false)
  const [voltaPopoverOtevreny, setVoltaPopoverOtevreny] = useState(false)
  const [taktPopoverOtevreny, setTaktPopoverOtevreny] = useState(false)
  const [chybaRozdeleni, setChybaRozdeleni] = useState(null)

  useEffect(() => {
    const { typ, poz } = zamereniRef.current
    if (!typ) return
    zamereniRef.current = { typ: null, poz: null }
    if (typ === 'bunka') {
      inputyRef.current.get(bunkaKlic(poz))?.focus()
    } else if (typ === 'pod') {
      podRef.current.get(poz)?.focus()
    } else if (typ === 'sekce') {
      nazvySekciRef.current.get(poz)?.focus()
    }
  })

  useEffect(() => {
    if (!hlaskaTabu) return undefined
    const casovac = setTimeout(() => setHlaskaTabu(null), 5000)
    return () => clearTimeout(casovac)
  }, [hlaskaTabu])

  function novyTab(cil, popisek) {
    taby.zrusVyber()
    if (vsechnyTaby(zapis).length >= MAX_TABU) {
      setHlaskaTabu(`V dokumentu může být nejvýš ${MAX_TABU} tabů.`)
      return
    }
    setOkenko({ id: null, cil, popisek })
  }

  function upravitTab(id) {
    taby.zrusVyber()
    setOkenko({ id, cil: null, popisek: 'Uložit' })
  }

  function duplikovatTab(id) {
    if (vsechnyTaby(zapis).length >= MAX_TABU) {
      taby.zrusVyber()
      setHlaskaTabu(`V dokumentu může být nejvýš ${MAX_TABU} tabů.`)
      return
    }
    const vysledek = duplikujTab(zapis, id)
    if (!vysledek.id) return
    onNahradZapis(vysledek.zapis)
    taby.vyber(vysledek.id)
    setHlaskaTabu('Kopie je v odložených a vybraná — ťukni, kam ji umístit.')
  }

  function vlozitZOkenka(tab) {
    nastrojRef.current = tab.nastroj
    if (okenko.id) onUpravTab(okenko.id, tab)
    else onPridejTab(tab, okenko.cil)
    setOkenko(null)
  }

  function smazatTakt(sekceIdx, radekIdx, taktIdx) {
    if (tabyOdlozeneSmazanim(zapis.sekce[sekceIdx], radekIdx, taktIdx).length) {
      setHlaskaTabu('Tab ze smazaného taktu je v odložených.')
    }
    onSmazTakt(sekceIdx, radekIdx, taktIdx)
  }

  function prevestPod(sekceIdx, radekIdx) {
    const vysledek = prevedPodVZapisu(zapis, sekceIdx, radekIdx)
    if (!vysledek.ok) {
      setChybaRozdeleni({ sekceIdx, hlaska: vysledek.hlaska })
      return
    }
    setChybaRozdeleni(null)
    onNahradZapis(vysledek.zapis)
  }

  const vrstvaProps = {
    takt: zapis.takt,
    sirkaDoby: SIRKA_NA_DOBU,
    vybrany: taby.vybrany,
    onPointerDownTabu: taby.naPointerDown,
    onKlikTabu: taby.naKlik,
    onUpravit: upravitTab,
    onDuplikovat: duplikovatTab,
    onOdlozit: (id) => {
      taby.zrusVyber()
      onPresunTab(id, null)
    },
    onSmazat: setMazanyTab,
    onSirka: onSirkaTabu,
  }

  const cil = (hodnota, trida, text, popisek) => (
    <button
      type="button"
      className={`${trida}${taby.tazeni?.cil === hodnota ? ' akordy-cil-aktivni' : ''}`}
      data-cil={hodnota}
      onClick={() => taby.naCil(hodnota)}
      aria-label={popisek}
    >
      {text}
    </button>
  )

  // Bloky mezi řádky: za řádkem s kotevním taktem (`od`..`doo`), -1 před prvním.
  function blokyMeziRadky(sekce, sekceIdx, od, doo, kotvaPruhu) {
    const bloky = (sekce.taby || []).filter(
      (t) => t.misto.typ === 'blok' && kotva(t) >= od && kotva(t) < doo,
    )
    if (!bloky.length && !taby.cileViditelne) return null
    return (
      <li className={`akordy-blok-radek${bloky.length ? '' : ' akordy-blok-radek-prazdny'}`}>
        {bloky.map((t) => (
          <TabyVrstva key={t.id} {...vrstvaProps} polozky={[{ tab: t, lokalniTakt: 0 }]} />
        ))}
        {taby.cileViditelne &&
          cil(
            `blok:${sekceIdx}:${kotvaPruhu}`,
            'akordy-cil-blok',
            'sem jako blok',
            'Umístit tab mezi řádky',
          )}
      </li>
    )
  }

  function bunkaKlic(p) {
    return `${p.sekceIdx}:${p.radekIdx}:${p.taktIdx}:${p.dobaIdx}`
  }
  function refProBunku(p) {
    return (el) => {
      const klic = bunkaKlic(p)
      if (el) inputyRef.current.set(klic, el)
      else inputyRef.current.delete(klic)
    }
  }
  function zaostrBunku(sekceIdx, radekIdx, taktIdx, dobaIdx) {
    zamereniRef.current = { typ: 'bunka', poz: { sekceIdx, radekIdx, taktIdx, dobaIdx } }
  }
  function zaostrNazevSekce(sekceIdx) {
    zamereniRef.current = { typ: 'sekce', poz: sekceIdx }
  }

  // --- plochý seznam všech řádků dokumentu (pro šipky napříč sekcemi) ---
  function plochySeznamRadku() {
    const vysledek = []
    zapis.sekce.forEach((s, si) => s.radky.forEach((_, ri) => vysledek.push({ sekceIdx: si, radekIdx: ri })))
    return vysledek
  }

  function focusFlatVRadku(sekceIdx, radekIdx, flatIdx) {
    const radek = zapis.sekce[sekceIdx].radky[radekIdx]
    const p = poziceVRadku(radek, flatIdx)
    if (!p) return
    inputyRef.current.get(bunkaKlic({ sekceIdx, radekIdx, ...p }))?.focus()
  }

  function naKlavesu(e, sekceIdx, radekIdx, taktIdx, dobaIdx) {
    const radek = zapis.sekce[sekceIdx].radky[radekIdx]
    const flatIdx = flatIndexZPozice(radek, taktIdx, dobaIdx)
    const celkem = radekCelkemBunek(radek)

    if (e.key === 'Tab' && !e.shiftKey) {
      e.preventDefault()
      if (flatIdx === celkem - 1) {
        const novyTaktIdx = radek.takty.length
        onPridejTakt(sekceIdx, radekIdx)
        zaostrBunku(sekceIdx, radekIdx, novyTaktIdx, 0)
      } else {
        focusFlatVRadku(sekceIdx, radekIdx, flatIdx + 1)
      }
      return
    }

    if (e.key === 'Tab' && e.shiftKey) {
      e.preventDefault()
      if (flatIdx > 0) {
        focusFlatVRadku(sekceIdx, radekIdx, flatIdx - 1)
        return
      }
      // Na první buňce řádku — přes hranici řádku (i sekce) do konce předchozího.
      const seznam = plochySeznamRadku()
      const tady = seznam.findIndex((r) => r.sekceIdx === sekceIdx && r.radekIdx === radekIdx)
      if (tady > 0) {
        const predchozi = seznam[tady - 1]
        const predRadek = zapis.sekce[predchozi.sekceIdx].radky[predchozi.radekIdx]
        focusFlatVRadku(predchozi.sekceIdx, predchozi.radekIdx, radekCelkemBunek(predRadek) - 1)
      }
      return
    }

    if (e.key === 'Enter') {
      e.preventDefault()
      const jePosledniTaktRadku = taktIdx === radek.takty.length - 1
      if (jePosledniTaktRadku) {
        onVlozRadekPo(sekceIdx, radekIdx)
        zaostrBunku(sekceIdx, radekIdx + 1, 0, 0)
        return
      }
      // Zalomení validujeme TADY (čistá funkce nad aktuálním zápisem,
      // stejný vzor jako "Nová sekce od tohoto řádku") — akce v
      // useAkordovyEditor pak jen aplikuje.
      const vysledek = rozdelRadekOdTaktu(zapis.sekce[sekceIdx], radekIdx, taktIdx + 1)
      if (!vysledek.ok) {
        setChybaRozdeleni({ sekceIdx, hlaska: vysledek.hlaska })
        return
      }
      setChybaRozdeleni(null)
      onRozdelRadek(sekceIdx, radekIdx, taktIdx + 1)
      zaostrBunku(sekceIdx, radekIdx, taktIdx, dobaIdx)
      return
    }

    if (e.key === 'Backspace') {
      // Jen v PRVNÍ (flatIdx 0) buňce řádku, kterou je PRÁZDNÁ, a jen
      // když je co spojit (ne první řádek sekce — hranice sekcí se
      // nespojuje). Jinak Backspace maže text jako obvykle — nic se tu
      // nedělá, žádný preventDefault.
      if (flatIdx === 0 && !e.target.value && radekIdx > 0) {
        e.preventDefault()
        const predchoziRadek = zapis.sekce[sekceIdx].radky[radekIdx - 1]
        const noveTaktIdx = predchoziRadek.takty.length
        if (spojRadekSPredchozim(zapis.sekce[sekceIdx], radekIdx) === zapis.sekce[sekceIdx]) {
          setChybaRozdeleni({
            sekceIdx,
            hlaska: `Spojený řádek by měl víc než ${MAX_LINEK_POD} strun v tabu, nejdřív některou smaž.`,
          })
          return
        }
        setChybaRozdeleni(null)
        onSpojRadek(sekceIdx, radekIdx)
        zaostrBunku(sekceIdx, radekIdx - 1, noveTaktIdx, 0)
      }
      return
    }

    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      const seznam = plochySeznamRadku()
      const tady = seznam.findIndex((r) => r.sekceIdx === sekceIdx && r.radekIdx === radekIdx)
      const cil = seznam[e.key === 'ArrowUp' ? tady - 1 : tady + 1]
      if (!cil) return
      const cilRadek = zapis.sekce[cil.sekceIdx].radky[cil.radekIdx]
      if (radekCelkemBunek(cilRadek) <= flatIdx) return
      e.preventDefault()
      focusFlatVRadku(cil.sekceIdx, cil.radekIdx, flatIdx)
    }
  }

  // Tab/Shift+Tab v tabu jde po dobách (viz dalsiPoleTabu). `taktIdx` -1 =
  // pole struny.
  function podKlic(sekceIdx, radekIdx, linkaIdx, taktIdx, dobaIdx = 0) {
    return `${sekceIdx}:${radekIdx}:${linkaIdx}:${taktIdx}:${dobaIdx}`
  }
  function refProPod(klic) {
    return (el) => {
      if (el) podRef.current.set(klic, el)
      else podRef.current.delete(klic)
    }
  }
  function naKlavesuPod(e, sekceIdx, radekIdx, linkaIdx, taktIdx, dobaIdx = 0) {
    if (e.key !== 'Tab') return
    const radek = zapis.sekce[sekceIdx].radky[radekIdx]
    const cil = dalsiPoleTabu(radek, { linkaIdx, taktIdx, dobaIdx }, e.shiftKey ? -1 : 1)

    if (cil === 'pred') {
      e.preventDefault()
      focusFlatVRadku(sekceIdx, radekIdx, radekCelkemBunek(radek) - 1)
      return
    }
    if (cil === 'za') {
      const seznam = plochySeznamRadku()
      const tady = seznam.findIndex((r) => r.sekceIdx === sekceIdx && r.radekIdx === radekIdx)
      const dalsi = seznam[tady + 1]
      // Za posledním řádkem dokumentu necháme Tab na prohlížeči.
      if (!dalsi) return
      e.preventDefault()
      focusFlatVRadku(dalsi.sekceIdx, dalsi.radekIdx, 0)
      return
    }
    e.preventDefault()
    podRef.current.get(podKlic(sekceIdx, radekIdx, cil.linkaIdx, cil.taktIdx, cil.dobaIdx))?.focus()
  }

  function naKlikBunky(e, sekceIdx, radekIdx, taktIdx, dobaIdx) {
    const radek = zapis.sekce[sekceIdx].radky[radekIdx]
    const bunkaIdxVRadku = flatIndexZPozice(radek, taktIdx, dobaIdx)
    const pozice = { sekceIdx, radekIdx, bunkaIdxVRadku }
    if (e.ctrlKey || e.metaKey) {
      e.preventDefault()
      setVyber((prev) => prepniVeVyberu(prev, pozice))
      posledniKlikRef.current = pozice
      setRepeticeChyba(null)
    } else if (e.shiftKey && posledniKlikRef.current) {
      e.preventDefault()
      setVyber(rozsahMeziPozicemi(zapis, posledniKlikRef.current, pozice))
      setRepeticeChyba(null)
    } else {
      posledniKlikRef.current = pozice
    }
  }

  function otevriRepetici() {
    const kontrola = zkontrolujVyberProRepetici(zapis, vyber)
    if (!kontrola.ok) {
      setRepeticeChyba(kontrola.hlaska)
      return
    }
    setRepeticeChyba(null)
    setRepeticePopoverOtevreny(true)
  }

  function potvrdRepetici(krat) {
    const kontrola = zkontrolujVyberProRepetici(zapis, vyber)
    setRepeticePopoverOtevreny(false)
    if (!kontrola.ok) {
      setRepeticeChyba(kontrola.hlaska)
      return
    }
    onPridejRepetici(kontrola.sekceIdx, kontrola.od_taktu, kontrola.do_taktu, krat)
    setVyber([])
  }

  function otevriVoltu() {
    const kontrola = zkontrolujVyberProVoltu(zapis, vyber)
    if (!kontrola.ok) {
      setRepeticeChyba(kontrola.hlaska)
      return
    }
    setRepeticeChyba(null)
    setVoltaPopoverOtevreny(true)
  }

  function potvrdVoltu(cislo) {
    const kontrola = zkontrolujVyberProVoltu(zapis, vyber)
    setVoltaPopoverOtevreny(false)
    if (!kontrola.ok) {
      setRepeticeChyba(kontrola.hlaska)
      return
    }
    onPridejVoltu(kontrola.sekceIdx, kontrola.od_taktu, kontrola.do_taktu, cislo)
    setVyber([])
  }

  function potvrdZmenuTaktu(novyTakt) {
    const dobCil = novyTakt ? novyTakt.dob : zapis.takt.dob
    if (zpusobiZtratuZmenaVyberu(zapis, vyber, dobCil)) {
      if (
        !window.confirm(
          'Zúžení taktu zahodí obsah buněk, které se do nového počtu dob nevejdou. Pokračovat?',
        )
      ) {
        return
      }
    }
    onZmenTaktVyberu(vyber, novyTakt)
    setTaktPopoverOtevreny(false)
    setVyber([])
  }

  function smazatSekci(sekceIdx) {
    const sekce = zapis.sekce[sekceIdx]
    const neprazdna = sekce.radky.some(
      (r) => r.takty.some((t) => t.bunky.some((b) => b)) || maObsahPod(r.pod),
    )
    if (neprazdna && !window.confirm(`Smazat sekci „${sekce.nazev || 'bez názvu'}“ i s obsahem?`)) {
      return
    }
    if (sekce.taby) setHlaskaTabu('Taby ze smazané sekce jsou v odložených.')
    onSmazSekci(sekceIdx)
  }

  function pridatSekci() {
    const novyIndex = zapis.sekce.length
    onPridejSekci()
    zaostrNazevSekce(novyIndex)
  }

  function pridatSekciBezRadku() {
    const novyIndex = zapis.sekce.length
    onPridejSekciBezRadku()
    zaostrNazevSekce(novyIndex)
  }

  // Rozdělení se validuje TADY (čistá funkce nad aktuálním zápisem, stejný
  // vzor jako potvrzení "Změnit takt") — akce v useAkordovyEditor pak jen
  // aplikuje, beze změny se stará jen o no-op, kdyby se sem přesto dostal
  // neplatný požadavek.
  function rozdelit(sekceIdx, radekIdx) {
    const vysledek = rozdelSekciOdRadku(zapis.sekce[sekceIdx], radekIdx)
    if (!vysledek.ok) {
      setChybaRozdeleni({ sekceIdx, hlaska: vysledek.hlaska })
      return
    }
    setChybaRozdeleni(null)
    onRozdelSekci(sekceIdx, radekIdx)
    zaostrNazevSekce(sekceIdx + 1)
  }

  function spojit(sekceIdx) {
    setChybaRozdeleni(null)
    onSpojSePredchozi(sekceIdx)
  }

  function duplikovat(sekceIdx) {
    onDuplikujSekci(sekceIdx)
    zaostrNazevSekce(sekceIdx + 1)
  }

  const nejdelsi = nejdelsiRadekVDobach(zapis.sekce, zapis.takt)
  const cilDob = 4 * dob
  const infoRadek =
    nejdelsi > cilDob
      ? `Nejdelší řádek má ${nejdelsi} dob → PDF bude zmenšené na ${Math.round((cilDob / nejdelsi) * 100)} %.`
      : null

  return (
    <>
      <AkordovyToolbar
        vyberAktivni={vyber.length > 0}
        onRepetice={otevriRepetici}
        onVolta={otevriVoltu}
        onTakt={() => setTaktPopoverOtevreny(true)}
        onPridejSekci={pridatSekci}
        onPridejSekciBezRadku={pridatSekciBezRadku}
        onPridejTab={() => novyTab(null, 'Vložit do odložených')}
        vybranyTab={Boolean(taby.vybrany)}
      />

      <div className="akordy-pracovni">
      {odlozene.length > 0 && (
        <aside className="tab-odlozene" aria-label="Odložené taby">
          <h2>Odložené taby</h2>
          {odlozene.map((t) => (
            <div
              key={t.id}
              className={`tab-odlozeny${taby.vybrany === t.id ? ' tab-blok-vybrany' : ''}`}
              data-tab={t.id}
            >
              <div
                className="tab-odlozeny-nahled"
                role="button"
                tabIndex={0}
                aria-label={`Umístit tab ${popisTabu(t)}`}
                aria-pressed={taby.vybrany === t.id}
                onPointerDown={(e) => taby.naPointerDown(e, t.id)}
                onClick={() => taby.naKlik(t.id)}
                onKeyDown={(e) => {
                  if (e.key !== 'Enter' && e.key !== ' ') return
                  e.preventDefault()
                  taby.naKlik(t.id)
                }}
              >
                <TabNahled tab={t} maxSirka={192} />
              </div>
              <span className="tab-odlozeny-popis">{popisTabu(t)}</span>
              <div className="tab-odlozeny-akce">
                <button type="button" onClick={() => upravitTab(t.id)}>
                  Upravit
                </button>
                <button type="button" onClick={() => duplikovatTab(t.id)}>
                  Duplikovat
                </button>
                <button type="button" onClick={() => setMazanyTab(t.id)}>
                  Smazat
                </button>
              </div>
            </div>
          ))}
        </aside>
      )}

      <div className="akordy-mrizka">
        {zapis.sekce.length === 0 && (
          <p className="akordy-prazdno">Zápis je zatím prázdný — přidej první sekci.</p>
        )}

        {zapis.sekce.map((sekce, sekceIdx) => {
          const jePrvni = sekceIdx === 0
          const jePosledni = sekceIdx === zapis.sekce.length - 1

          if (sekce.radky.length === 0) {
            // "Nadpis" (docs/zadani_redesign_akordovy_zapis.md bod 3,
            // poslední odrážka) — POZOR: `radky: []` v datech vzniká DVOJÍM
            // způsobem, appka mezi nimi nerozlišuje (jedno pole, žádný nový
            // příznak — zadání výslovně zakazuje měnit data): buď záměrně
            // (toolbar "Nadpis"), nebo smazáním úplně posledního taktu
            // normální sekce (viz odeberTaktZeSekce). Obě cesty proto
            // dostávají STEJNÝ štíhlý vzhled bez boxu. Zadání pro "Nadpis"
            // popisuje jen šipky+název+linku+smazání, ale současná appka umí
            // pro tenhle stav i "Spojit s předchozí"/"Duplikovat"/založit
            // první řádek (dřívější "+ Přidat řádek") — jejich smazání by
            // byl regres funkčnosti, ne jen vzhledu, takže zůstávají, jen
            // zaskládané za linku jako malé ikony/odkaz.
            return (
              <div key={sekceIdx} className="akordy-nadpis-radek" style={stylSekce(sekce)}>
                <div className="akordy-sekce-presun">
                  {!jePrvni && (
                    <button
                      type="button"
                      className="akordy-ikona-btn akordy-ikona-btn-presun"
                      onClick={() => onPosunSekci(sekceIdx, -1)}
                      aria-label="Posunout sekci nahoru"
                      title="Posunout sekci nahoru"
                    >
                      <IkonaNahoru size={10} />
                    </button>
                  )}
                  {!jePosledni && (
                    <button
                      type="button"
                      className="akordy-ikona-btn akordy-ikona-btn-presun"
                      onClick={() => onPosunSekci(sekceIdx, 1)}
                      aria-label="Posunout sekci dolů"
                      title="Posunout sekci dolů"
                    >
                      <IkonaDolu size={10} />
                    </button>
                  )}
                </div>
                <input
                  ref={(el) => {
                    if (el) nazvySekciRef.current.set(sekceIdx, el)
                    else nazvySekciRef.current.delete(sekceIdx)
                  }}
                  list="akordy-sekce-navrhy"
                  className="akordy-nazev-input akordy-nadpis-nazev"
                  value={sekce.nazev}
                  placeholder={NAZEV_SEKCE_PLACEHOLDER}
                  onChange={(e) => onNastavNazevSekce(sekceIdx, e.target.value)}
                  aria-label={`Název sekce ${sekceIdx + 1}`}
                />
                <TypSekceSelect sekce={sekce} sekceIdx={sekceIdx} onNastavTypSekce={onNastavTypSekce} />
                <label className="akordy-nadpis-krat">
                  ×
                  <input
                    type="number"
                    min={1}
                    max={MAX_KRAT}
                    value={sekce.krat ?? ''}
                    onChange={(e) => onNastavKrat(sekceIdx, e.target.value)}
                    aria-label={`Počet opakování sekce ${sekceIdx + 1}`}
                  />
                </label>
                <input
                  type="text"
                  className="akordy-nadpis-poznamka"
                  value={sekce.poznamka ?? ''}
                  maxLength={MAX_ZNAKU_POZNAMKA}
                  placeholder="poznámka"
                  onChange={(e) => onNastavPoznamku(sekceIdx, e.target.value)}
                  aria-label={`Poznámka sekce ${sekceIdx + 1}`}
                />
                <span className="akordy-nadpis-linka" aria-hidden="true" />
                <button
                  type="button"
                  className="akordy-radek-pridat-male"
                  onClick={() => onVlozRadekPo(sekceIdx, -1)}
                >
                  <IkonaPlus size={11} />
                  řádek
                </button>
                {!jePrvni && (
                  <button
                    type="button"
                    className="akordy-ikona-btn"
                    onClick={() => spojit(sekceIdx)}
                    aria-label="Spojit s předchozí"
                    title="Spojí tuhle sekci s předchozí — název téhle se zahodí."
                  >
                    <IkonaSpojitSPredchozi size={15} />
                  </button>
                )}
                <button
                  type="button"
                  className="akordy-ikona-btn"
                  onClick={() => duplikovat(sekceIdx)}
                  aria-label="Duplikovat"
                  title="Vloží kopii téhle sekce hned pod ni."
                >
                  <IkonaDuplikovat size={15} />
                </button>
                <button
                  type="button"
                  className="akordy-ikona-btn akordy-ikona-btn-nebezpecna"
                  onClick={() => smazatSekci(sekceIdx)}
                  aria-label="Smazat nadpis"
                  title="Smazat sekci"
                >
                  <IkonaSmazat size={15} />
                </button>
              </div>
            )
          }

          return (
          <div key={sekceIdx} className="akordy-sekce-blok" style={stylSekce(sekce)}>
            <div className="akordy-sekce-hlavicka">
              <div className="akordy-sekce-presun">
                {!jePrvni && (
                  <button
                    type="button"
                    className="akordy-ikona-btn akordy-ikona-btn-presun"
                    onClick={() => onPosunSekci(sekceIdx, -1)}
                    aria-label="Posunout sekci nahoru"
                    title="Posunout sekci nahoru"
                  >
                    <IkonaNahoru size={10} />
                  </button>
                )}
                {!jePosledni && (
                  <button
                    type="button"
                    className="akordy-ikona-btn akordy-ikona-btn-presun"
                    onClick={() => onPosunSekci(sekceIdx, 1)}
                    aria-label="Posunout sekci dolů"
                    title="Posunout sekci dolů"
                  >
                    <IkonaDolu size={10} />
                  </button>
                )}
              </div>
              <input
                ref={(el) => {
                  if (el) nazvySekciRef.current.set(sekceIdx, el)
                  else nazvySekciRef.current.delete(sekceIdx)
                }}
                list="akordy-sekce-navrhy"
                className="akordy-nazev-input akordy-sekce-nazev"
                value={sekce.nazev}
                placeholder={NAZEV_SEKCE_PLACEHOLDER}
                onChange={(e) => onNastavNazevSekce(sekceIdx, e.target.value)}
                aria-label={`Název sekce ${sekceIdx + 1}`}
              />
              <TypSekceSelect sekce={sekce} sekceIdx={sekceIdx} onNastavTypSekce={onNastavTypSekce} />
              <span className="akordy-sekce-meta">{metaSekce(sekce)}</span>
              {sekce.repetice.map((rep, repIdx) => (
                <span key={repIdx} className="akordy-sekce-badge-repetice">
                  {rep.od_taktu + 1}–{rep.do_taktu + 1} ×{rep.krat}
                  <button
                    type="button"
                    className="akordy-sekce-badge-smazat"
                    onClick={() => onSmazRepetici(sekceIdx, repIdx)}
                    aria-label="Zrušit repetici"
                    title="Zrušit repetici"
                  >
                    <IkonaKrizek size={10} />
                  </button>
                </span>
              ))}
              <div className="akordy-sekce-mezera" />
              {!jePrvni && (
                <button
                  type="button"
                  className="akordy-ikona-btn"
                  onClick={() => spojit(sekceIdx)}
                  aria-label="Spojit s předchozí"
                  title="Spojí tuhle sekci s předchozí — název téhle se zahodí."
                >
                  <IkonaSpojitSPredchozi size={15} />
                </button>
              )}
              <button
                type="button"
                className="akordy-ikona-btn"
                onClick={() => duplikovat(sekceIdx)}
                aria-label="Duplikovat"
                title="Vloží kopii téhle sekce hned pod ni."
              >
                <IkonaDuplikovat size={15} />
              </button>
              <button
                type="button"
                className="akordy-ikona-btn akordy-ikona-btn-nebezpecna"
                onClick={() => smazatSekci(sekceIdx)}
                aria-label="Smazat sekci"
                title="Smazat sekci"
              >
                <IkonaSmazat size={15} />
              </button>
            </div>

            <div className="akordy-sekce-telo">
            <div className="akordy-sekce-scroll">
              <ul className="akordy-radky">
                {sekce.radky.map((radek, radekIdx) => {
                  const voltySeznam = voltyVRadku(sekce, radekIdx)
                  const voltaProTakt = (taktIdx) =>
                    voltySeznam.find((v) => taktIdx >= v.odTaktLokalni && taktIdx <= v.doTaktLokalni)
                  const repeticeSeznam = repeticeVRadku(sekce, radekIdx)
                  const repeticeProTakt = (taktIdx) =>
                    repeticeSeznam.find((r) => taktIdx >= r.odTaktLokalni && taktIdx <= r.doTaktLokalni)
                  const posledniTaktIdx = radek.takty.length - 1
                  const odG = globalniIndexTaktu(sekce, radekIdx, 0)
                  const doG = odG + radek.takty.length
                  const tabyRadku = (sekce.taby || [])
                    .filter((t) => t.misto.typ === 'takt' && kotva(t) >= odG && kotva(t) < doG)
                    .map((t) => ({ tab: t, lokalniTakt: kotva(t) - odG }))
                  return (
                  <Fragment key={radekIdx}>
                  {radekIdx === 0 && blokyMeziRadky(sekce, sekceIdx, -1, 0, -1)}
                  <li className={`akordy-radek${tabyRadku.length ? ' akordy-radek-s-taby' : ''}`}>
                    <div className="akordy-radek-obsah">
                    <div className="akordy-takty">
                      {radek.takty.map((takt, taktIdx) => {
                        const efektivni = efektivniTakt(takt, zapis.takt)
                        const voltaTady = voltaProTakt(taktIdx)
                        const jeZacatekVoltyVRadku =
                          voltaTady && taktIdx === voltaTady.odTaktLokalni && voltaTady.kresliZacatek
                        const jeKonecVoltyVRadku =
                          voltaTady && taktIdx === voltaTady.doTaktLokalni && voltaTady.kresliKonec
                        const repeticeTady = repeticeProTakt(taktIdx)
                        const jeZacatekRepeticeVRadku =
                          repeticeTady && taktIdx === repeticeTady.odTaktLokalni && repeticeTady.kresliZacatek
                        const jeKonecRepeticeVRadku =
                          repeticeTady && taktIdx === repeticeTady.doTaktLokalni && repeticeTady.kresliKonec
                        return (
                          <div
                            key={taktIdx}
                            className="akordy-takt"
                            style={{ minWidth: `${takt.bunky.length * SIRKA_NA_DOBU}px` }}
                          >
                            {/* Pruh nad taktem (bod 4) — rezervovaný u VŠECH
                                taktů (i bez volty), ať řádky nelítají podle
                                toho, jestli zrovna nějaká volta je. Vlastní
                                takt (badge N/M) se do něj vejde, jen když tam
                                zrovna není volta — souběh obojího na jednom
                                taktu je natolik vzácný okrajový případ, že
                                zadání ho neřeší a volta má přednost. */}
                            <div className="akordy-takt-pruh">
                              {voltaTady ? (
                                <button
                                  type="button"
                                  className={`akordy-volta-segment${jeZacatekVoltyVRadku ? ' akordy-volta-zacatek' : ''}${
                                    jeKonecVoltyVRadku && voltaTady.volta.cislo !== 1 ? ' akordy-volta-konec-uzavrena' : ''
                                  }`}
                                  onClick={() => onSmazVoltu(sekceIdx, voltaTady.voltaIdx)}
                                  title={`Volta ${voltaTady.volta.cislo} — kliknutím smazat`}
                                >
                                  {jeZacatekVoltyVRadku && (
                                    <span className="akordy-volta-cislo">{voltaTady.volta.cislo}.</span>
                                  )}
                                </button>
                              ) : (
                                takt.takt && (
                                  <span className="akordy-takt-badge">
                                    {efektivni.dob}/{efektivni.hodnota}
                                  </span>
                                )
                              )}
                            </div>
                            <div className="akordy-takt-beat-radek">
                              {jeZacatekRepeticeVRadku && (
                                <span className="akordy-repetice-znacka akordy-repetice-znacka-zacatek" aria-hidden="true">
                                  <span className="akordy-repetice-cara" />
                                  <span className="akordy-repetice-tecky">
                                    <span className="akordy-repetice-tecka" />
                                    <span className="akordy-repetice-tecka" />
                                  </span>
                                </span>
                              )}
                              <div
                                className="akordy-takt-bunky"
                                style={{ gridTemplateColumns: `repeat(${takt.bunky.length}, minmax(max-content, 1fr))` }}
                              >
                                {takt.bunky.map((text, dobaIdx) => (
                                  <div className="akordy-doba" key={dobaIdx}>
                                  <input
                                    ref={refProBunku({ sekceIdx, radekIdx, taktIdx, dobaIdx })}
                                    type="text"
                                    placeholder=" "
                                    className={`akordy-bunka${TRIDY_DRUHU[rozlozBunku(text).druh] || ''}${
                                      vyberObsahuje(vyber, {
                                        sekceIdx,
                                        radekIdx,
                                        bunkaIdxVRadku: flatIndexZPozice(radek, taktIdx, dobaIdx),
                                      })
                                        ? ' akordy-bunka-vybrana'
                                        : ''
                                    }`}
                                    value={text}
                                    autoCorrect="off"
                                    autoCapitalize="off"
                                    spellCheck={false}
                                    onChange={(e) => onUpravBunku(sekceIdx, radekIdx, taktIdx, dobaIdx, e.target.value)}
                                    onKeyDown={(e) => naKlavesu(e, sekceIdx, radekIdx, taktIdx, dobaIdx)}
                                    onClick={(e) => naKlikBunky(e, sekceIdx, radekIdx, taktIdx, dobaIdx)}
                                    aria-label={`Doba ${dobaIdx + 1}, takt ${taktIdx + 1}, řádek ${radekIdx + 1}, sekce ${sekceIdx + 1}`}
                                  />
                                  {radek.pod?.map((linka, linkaIdx) => {
                                    const hodnota = linka.takty[taktIdx]?.[dobaIdx] ?? ''
                                    return (
                                      <input
                                        key={linkaIdx}
                                        ref={refProPod(podKlic(sekceIdx, radekIdx, linkaIdx, taktIdx, dobaIdx))}
                                        type="text"
                                        className="akordy-pod-input"
                                        placeholder="·"
                                        value={hodnota}
                                        title={hodnota || undefined}
                                        maxLength={MAX_ZNAKU_POD}
                                        autoCorrect="off"
                                        autoCapitalize="off"
                                        spellCheck={false}
                                        onChange={(e) =>
                                          onUpravPod(sekceIdx, radekIdx, linkaIdx, taktIdx, dobaIdx, e.target.value)
                                        }
                                        onKeyDown={(e) =>
                                          naKlavesuPod(e, sekceIdx, radekIdx, linkaIdx, taktIdx, dobaIdx)
                                        }
                                        aria-label={`Tab, doba ${dobaIdx + 1}, takt ${taktIdx + 1}, linka ${linkaIdx + 1}, řádek ${radekIdx + 1}, sekce ${sekceIdx + 1}`}
                                      />
                                    )
                                  })}
                                  </div>
                                ))}
                              </div>
                              {jeKonecRepeticeVRadku && (
                                <span className="akordy-repetice-znacka akordy-repetice-znacka-konec" aria-hidden="true">
                                  <span className="akordy-repetice-tecky">
                                    <span className="akordy-repetice-tecka" />
                                    <span className="akordy-repetice-tecka" />
                                  </span>
                                  <span className="akordy-repetice-cara" />
                                </span>
                              )}
                              {taktIdx === posledniTaktIdx && (
                                <span className="akordy-takt-zaviraci-cara" aria-hidden="true" />
                              )}
                            </div>
                            {/* Struna a akce linky stojí mimo sloupce dob, ať
                                se políčka tabu kryjí s akordy. */}
                            {radek.pod?.map((linka, linkaIdx) => (
                              <Fragment key={linkaIdx}>
                                {taktIdx === 0 && (
                                  <input
                                    ref={refProPod(podKlic(sekceIdx, radekIdx, linkaIdx, -1))}
                                    type="text"
                                    className="akordy-pod-input akordy-pod-struna"
                                    style={{ top: horniOkrajLinky(linkaIdx) }}
                                    value={linka.struna}
                                    maxLength={MAX_ZNAKU_STRUNA}
                                    autoCorrect="off"
                                    autoCapitalize="off"
                                    spellCheck={false}
                                    onChange={(e) => onUpravStrunu(sekceIdx, radekIdx, linkaIdx, e.target.value)}
                                    onKeyDown={(e) => naKlavesuPod(e, sekceIdx, radekIdx, linkaIdx, -1)}
                                    aria-label={`Struna, linka ${linkaIdx + 1}, řádek ${radekIdx + 1}, sekce ${sekceIdx + 1}`}
                                  />
                                )}
                                {taktIdx === posledniTaktIdx && (
                                  <span className="akordy-pod-akce" style={{ top: horniOkrajLinky(linkaIdx) }}>
                                    <button
                                      type="button"
                                      onClick={() => onPosunLinku(sekceIdx, radekIdx, linkaIdx, -1)}
                                      disabled={linkaIdx === 0}
                                      aria-label={`Posunout linku ${linkaIdx + 1} nahoru`}
                                      title="Linku nahoru"
                                    >
                                      ↑
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => onPosunLinku(sekceIdx, radekIdx, linkaIdx, 1)}
                                      disabled={linkaIdx === radek.pod.length - 1}
                                      aria-label={`Posunout linku ${linkaIdx + 1} dolů`}
                                      title="Linku dolů"
                                    >
                                      ↓
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => {
                                        if (maObsahPod([linka]) && !window.confirm('Smazat tuhle linku tabu?')) {
                                          return
                                        }
                                        onSmazLinku(sekceIdx, radekIdx, linkaIdx)
                                      }}
                                      aria-label={`Smazat linku ${linkaIdx + 1}`}
                                      title="Smazat linku"
                                    >
                                      ×
                                    </button>
                                  </span>
                                )}
                              </Fragment>
                            ))}
                            {radek.pod && (
                              // Ve všech taktech kvůli zarovnání (takty se rovnají ke spodku),
                              // vidět a klikatelné je jen to první.
                              <div
                                className="akordy-pod-nastroje"
                                style={taktIdx === 0 ? undefined : { visibility: 'hidden' }}
                              >
                                {radek.pod.length < MAX_LINEK_POD && (
                                  <button
                                    type="button"
                                    className="akordy-pod-pridat"
                                    onClick={() => {
                                      onPridejLinku(sekceIdx, radekIdx)
                                      zamereniRef.current = {
                                        typ: 'pod',
                                        poz: podKlic(sekceIdx, radekIdx, radek.pod.length, -1),
                                      }
                                    }}
                                  >
                                    + struna
                                  </button>
                                )}
                                <button
                                  type="button"
                                  className="akordy-pod-pridat"
                                  onClick={() => prevestPod(sekceIdx, radekIdx)}
                                >
                                  Převést na tabový blok
                                </button>
                              </div>
                            )}
                            <button
                              type="button"
                              className="akordy-takt-smazat"
                              onClick={() => smazatTakt(sekceIdx, radekIdx, taktIdx)}
                              aria-label={`Smazat takt ${taktIdx + 1}`}
                              title="Smazat takt"
                            >
                              <IkonaKrizek size={10} />
                            </button>
                            <button
                              type="button"
                              className="akordy-takt-tab"
                              onClick={() =>
                                novyTab(
                                  { sekceIdx, misto: { typ: 'takt', takt: odG + taktIdx } },
                                  `Vložit pod takt ${odG + taktIdx + 1}`,
                                )
                              }
                              aria-label={`Přidat tab pod takt ${odG + taktIdx + 1}, sekce ${sekceIdx + 1}`}
                            >
                              + tab
                            </button>
                            {taby.cileViditelne &&
                              cil(
                                `takt:${sekceIdx}:${odG + taktIdx}`,
                                'akordy-cil-takt',
                                '',
                                `Umístit tab pod takt ${odG + taktIdx + 1}`,
                              )}
                          </div>
                        )
                      })}
                    </div>
                    {tabyRadku.length > 0 && (
                      <TabyVrstva {...vrstvaProps} polozky={tabyRadku} podTakty />
                    )}
                    </div>
                    {radek.pod && (
                    <button
                      type="button"
                      className="akordy-radek-rozdelit akordy-radek-pod"
                      onClick={() => {
                        if (maObsahPod(radek.pod) && !window.confirm('Smazat tab pod tímto řádkem?')) {
                          return
                        }
                        onPrepniPod(sekceIdx, radekIdx)
                      }}
                      aria-pressed
                      aria-label="Tab pod řádkem"
                      title="Smazat tab pod řádkem"
                    >
                      tab
                    </button>
                    )}
                    {radekIdx > 0 && (
                      <button
                        type="button"
                        className="akordy-radek-rozdelit"
                        onClick={() => rozdelit(sekceIdx, radekIdx)}
                        aria-label="Nová sekce od tohoto řádku"
                        title="Nová sekce od tohoto řádku"
                      >
                        <IkonaNuzky size={15} />
                      </button>
                    )}
                  </li>
                  {blokyMeziRadky(sekce, sekceIdx, odG, doG, doG - 1)}
                  </Fragment>
                  )
                })}
              </ul>
            </div>
            <button
              type="button"
              className="akordy-radek-pridat-male"
              onClick={() => onVlozRadekPo(sekceIdx, sekce.radky.length - 1)}
            >
              <IkonaPlus size={11} />
              řádek
            </button>
            </div>

            {chybaRozdeleni && chybaRozdeleni.sekceIdx === sekceIdx && (
              <p className="akordy-repetice-chyba" role="alert">
                {chybaRozdeleni.hlaska}
              </p>
            )}
          </div>
          )
        })}

        <datalist id="akordy-sekce-navrhy">
          {SEKCE_NAVRHY.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>

        {vyber.length > 0 && (
          <div className="akordy-vyber-akce">
            <span className="akordy-vyber-info">{vyber.length} vybraných buněk</span>
            <button type="button" className="btn akordy-vyber-zrusit" onClick={() => setVyber([])}>
              Zrušit výběr
            </button>
          </div>
        )}

        {repeticeChyba && (
          <p className="akordy-repetice-chyba" role="alert">
            {repeticeChyba}
          </p>
        )}
        {infoRadek && <p className="akordy-info-radek">{infoRadek}</p>}

        {repeticePopoverOtevreny && (
          <RepeticePopover onPotvrdit={potvrdRepetici} onZrusit={() => setRepeticePopoverOtevreny(false)} />
        )}
        {voltaPopoverOtevreny && (
          <VoltaPopover onPotvrdit={potvrdVoltu} onZrusit={() => setVoltaPopoverOtevreny(false)} />
        )}
        {taktPopoverOtevreny && (
          <ZmenitTaktPopover onPotvrdit={potvrdZmenuTaktu} onZrusit={() => setTaktPopoverOtevreny(false)} />
        )}
      </div>
      </div>

      {okenko && (
        <TabDialog
          tab={okenko.id ? najdiTab(zapis, okenko.id)?.tab : null}
          takt={zapis.takt}
          vychoziNastroj={nastrojRef.current || vsechnyTaby(zapis).at(-1)?.nastroj || 'kyt'}
          popisekVlozit={okenko.popisek}
          onVlozit={vlozitZOkenka}
          onZavrit={() => setOkenko(null)}
        />
      )}
      {mazanyTab && (
        <Dotaz
          text="Smazat tenhle tab?"
          potvrdit="Smazat"
          onPotvrdit={() => {
            taby.zrusVyber()
            onSmazTab(mazanyTab)
            setMazanyTab(null)
          }}
          onZrusit={() => setMazanyTab(null)}
        />
      )}
      {taby.tazeni && (
        <div className="tab-tazeny" style={{ left: taby.tazeni.x + 12, top: taby.tazeni.y + 12 }}>
          {popisTabu(najdiTab(zapis, taby.tazeni.id).tab)}
        </div>
      )}
      {hlaskaTabu && (
        <div className="tab-hlaska" role="status">
          {hlaskaTabu}
        </div>
      )}
    </>
  )
}
