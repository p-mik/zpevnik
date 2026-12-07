import { useCallback, useEffect, useMemo, useState } from 'react'
import { api, zahodBlob } from '../api/client'
import { extractErrorMessage } from '../api/errors'
import {
  PRAZDNY_ZAPIS,
  SCHEMA_ZAPISU,
  aplikujZmenuTaktuNaVyber,
  aplikujZmenuVychozihoTaktu,
  duplikujSekci,
  novaSekce,
  novaSekceBezRadku,
  novyTakt,
  nastavTypSekce as nastavTypSekceModel,
  nastavKrat as nastavKratModel,
  nastavPoznamku as nastavPoznamkuModel,
  prepniPod as prepniPodModel,
  upravPod as upravPodModel,
  upravStrunu as upravStrunuModel,
  pridejLinku as pridejLinkuModel,
  smazLinku as smazLinkuModel,
  posunLinku as posunLinkuModel,
  normalizujZapis,
  nastavTaktuNaRadek as nastavTaktuNaRadekModel,
  posunSekciVPoli,
  pridejTaktVSekci,
  smazSekciVZapisu,
  smazTaktVZapisu,
  vlozRadekVSekci,
  rozdelRadekOdTaktu,
  rozdelSekciOdRadku,
  spojRadekSPredchozim,
  spojSeSPredchozi,
} from './akordovyModel'
import {
  nastavSirku,
  presunTab as presunTabModel,
  pridejTab as pridejTabModel,
  prizpusobTabyTaktu,
  smazTab as smazTabModel,
  upravTab as upravTabModel,
} from './taby'

const CHYBA_NACTENI = 'Akordový zápis se nepodařilo načíst.'
const CHYBA_ULOZENI = 'Akordový zápis se nepodařilo uložit.'

// Stejný vzor jako useAnotace: explicitní Uložit, "neuloženo" odvozené
// porovnáním s posledním uloženým stavem.
export function useAkordovyEditor(verzeId) {
  const [zapis, setZapis] = useState(PRAZDNY_ZAPIS)
  const [ulozeno, setUlozeno] = useState(JSON.stringify(PRAZDNY_ZAPIS))
  const [nacitam, setNacitam] = useState(true)
  const [ukladam, setUkladam] = useState(false)
  const [chyba, setChyba] = useState(null)
  const [pocetAnotaciKtereMohlyUjet, setPocetAnotaciKtereMohlyUjet] = useState(null)

  useEffect(() => {
    if (!verzeId) {
      setNacitam(false)
      return undefined
    }
    let zruseno = false
    setNacitam(true)
    setChyba(null)
    api
      .get(`/api/verze-pisni/${verzeId}/akordy/`)
      .then((data) => {
        if (zruseno) return
        const nacteny = data && data.schema ? normalizujZapis(data) : PRAZDNY_ZAPIS
        setZapis(nacteny)
        setUlozeno(JSON.stringify(nacteny))
      })
      .catch((err) => {
        if (!zruseno) setChyba(extractErrorMessage(err, CHYBA_NACTENI))
      })
      .finally(() => {
        if (!zruseno) setNacitam(false)
      })
    return () => {
      zruseno = true
    }
  }, [verzeId])

  const zmeneno = useMemo(() => JSON.stringify(zapis) !== ulozeno, [zapis, ulozeno])
  const dob = zapis.takt.dob

  // --- takt / tempo ---

  // Volající (komponenta) MUSÍ napřed ověřit zpusobiZtratuZmenaVychozihoTaktu
  // a případně potvrdit u uživatele — tahle akce jen aplikuje.
  const nastavTakt = useCallback((novyDob, novaHodnota) => {
    setZapis((prev) => {
      const takt = { dob: novyDob, hodnota: novaHodnota }
      const sTaby = prizpusobTabyTaktu(prev, takt)
      return { ...sTaby, takt, sekce: aplikujZmenuVychozihoTaktu(sTaby.sekce, novyDob) }
    })
  }, [])

  const nastavTempo = useCallback((tempo) => {
    setZapis((prev) => ({ ...prev, tempo }))
  }, [])

  const nastavTaktuNaRadek = useCallback((hodnota) => {
    setZapis((prev) => nastavTaktuNaRadekModel(prev, hodnota))
  }, [])

  // --- sekce ---

  const pridejSekci = useCallback(() => {
    setZapis((prev) => ({ ...prev, sekce: [...prev.sekce, novaSekce(prev.takt.dob)] }))
  }, [])

  const pridejSekciBezRadku = useCallback(() => {
    setZapis((prev) => ({ ...prev, sekce: [...prev.sekce, novaSekceBezRadku()] }))
  }, [])

  const smazSekci = useCallback((sekceIdx) => {
    setZapis((prev) => smazSekciVZapisu(prev, sekceIdx))
  }, [])

  const nastavTypSekce = useCallback((sekceIdx, typ) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) => (i === sekceIdx ? nastavTypSekceModel(s, typ) : s)),
    }))
  }, [])

  const nastavKrat = useCallback((sekceIdx, hodnota) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) => (i === sekceIdx ? nastavKratModel(s, hodnota) : s)),
    }))
  }, [])

  const nastavPoznamku = useCallback((sekceIdx, text) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) => (i === sekceIdx ? nastavPoznamkuModel(s, text) : s)),
    }))
  }, [])

  const upravRadek = useCallback((sekceIdx, radekIdx, uprava) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) =>
        i === sekceIdx
          ? { ...s, radky: s.radky.map((r, ri) => (ri === radekIdx ? uprava(r) : r)) }
          : s,
      ),
    }))
  }, [])

  const prepniPod = useCallback(
    (sekceIdx, radekIdx) => upravRadek(sekceIdx, radekIdx, prepniPodModel),
    [upravRadek],
  )

  const upravPod = useCallback(
    (sekceIdx, radekIdx, linkaIdx, taktIdx, dobaIdx, text) =>
      upravRadek(sekceIdx, radekIdx, (r) => upravPodModel(r, linkaIdx, taktIdx, dobaIdx, text)),
    [upravRadek],
  )

  const upravStrunu = useCallback(
    (sekceIdx, radekIdx, linkaIdx, struna) =>
      upravRadek(sekceIdx, radekIdx, (r) => upravStrunuModel(r, linkaIdx, struna)),
    [upravRadek],
  )

  const pridejLinku = useCallback(
    (sekceIdx, radekIdx) => upravRadek(sekceIdx, radekIdx, pridejLinkuModel),
    [upravRadek],
  )

  const smazLinku = useCallback(
    (sekceIdx, radekIdx, linkaIdx) =>
      upravRadek(sekceIdx, radekIdx, (r) => smazLinkuModel(r, linkaIdx)),
    [upravRadek],
  )

  const posunLinku = useCallback(
    (sekceIdx, radekIdx, linkaIdx, smer) =>
      upravRadek(sekceIdx, radekIdx, (r) => posunLinkuModel(r, linkaIdx, smer)),
    [upravRadek],
  )

  const nastavNazevSekce = useCallback((sekceIdx, text) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) => (i === sekceIdx ? { ...s, nazev: text } : s)),
    }))
  }, [])

  // Validaci (repetice přes hranici dělení) dělá volající PŘED zavoláním
  // téhle akce — stejný vzor jako potvrzení u "Změnit takt" (viz
  // AkordovyMrizka.potvrdZmenuTaktu). Když by přesto přišel neplatný
  // požadavek, `rozdelSekciOdRadku` vrátí `{ok:false}` a tady se prostě
  // nic nezmění (žádný pád, jen tichý no-op).
  const rozdelSekci = useCallback((sekceIdx, radekIdx) => {
    setZapis((prev) => {
      const vysledek = rozdelSekciOdRadku(prev.sekce[sekceIdx], radekIdx)
      if (!vysledek.ok) return prev
      const noveSekce = [...prev.sekce]
      noveSekce.splice(sekceIdx, 1, vysledek.puvodni, vysledek.nova)
      return { ...prev, sekce: noveSekce }
    })
  }, [])

  const spojSePredchozi = useCallback((sekceIdx) => {
    setZapis((prev) => {
      if (sekceIdx <= 0 || sekceIdx >= prev.sekce.length) return prev
      const spojena = spojSeSPredchozi(prev.sekce[sekceIdx - 1], prev.sekce[sekceIdx])
      const noveSekce = [...prev.sekce]
      noveSekce.splice(sekceIdx - 1, 2, spojena)
      return { ...prev, sekce: noveSekce }
    })
  }, [])

  const posunSekci = useCallback((sekceIdx, smer) => {
    setZapis((prev) => ({ ...prev, sekce: posunSekciVPoli(prev.sekce, sekceIdx, smer) }))
  }, [])

  const duplikuj = useCallback((sekceIdx) => {
    setZapis((prev) => ({ ...prev, sekce: duplikujSekci(prev.sekce, sekceIdx) }))
  }, [])

  // --- řádky ---

  const vlozRadekPo = useCallback((sekceIdx, radekIdx) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) =>
        i === sekceIdx ? vlozRadekVSekci(s, radekIdx, prev.takt.dob) : s,
      ),
    }))
  }, [])

  // Validaci (repetice přes hranici zalomení) dělá volající PŘED
  // zavoláním téhle akce — stejný vzor jako `rozdelSekci`. Neplatný
  // požadavek: `rozdelRadekOdTaktu` vrátí `{ok:false}`, tady se nic
  // nezmění (tichý no-op).
  const rozdelRadek = useCallback((sekceIdx, radekIdx, taktIdx) => {
    setZapis((prev) => {
      const vysledek = rozdelRadekOdTaktu(prev.sekce[sekceIdx], radekIdx, taktIdx)
      if (!vysledek.ok) return prev
      return {
        ...prev,
        sekce: prev.sekce.map((s, i) => (i === sekceIdx ? vysledek.sekce : s)),
      }
    })
  }, [])

  // Validaci (radekIdx > 0, buňka prázdná) dělá volající (AkordovyMrizka,
  // na Backspace v první buňce řádku) — `spojRadekSPredchozim` sama
  // nic neodmítá, jen mimo rozsah vrátí sekci beze změny.
  const spojRadek = useCallback((sekceIdx, radekIdx) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) => (i === sekceIdx ? spojRadekSPredchozim(s, radekIdx) : s)),
    }))
  }, [])

  // --- takty a buňky ---

  const pridejTakt = useCallback((sekceIdx, radekIdx) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) =>
        i === sekceIdx ? pridejTaktVSekci(s, radekIdx, prev.takt.dob) : s,
      ),
    }))
  }, [])

  const smazTakt = useCallback((sekceIdx, radekIdx, taktIdx) => {
    setZapis((prev) => smazTaktVZapisu(prev, sekceIdx, radekIdx, taktIdx))
  }, [])

  const upravBunku = useCallback((sekceIdx, radekIdx, taktIdx, dobaIdx, text) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, si) => {
        if (si !== sekceIdx) return s
        return {
          ...s,
          radky: s.radky.map((r, ri) => {
            if (ri !== radekIdx) return r
            return {
              ...r,
              takty: r.takty.map((t, ti) => {
                if (ti !== taktIdx) return t
                const bunky = [...t.bunky]
                bunky[dobaIdx] = text
                return { ...t, bunky }
              }),
            }
          }),
        }
      }),
    }))
  }, [])

  // --- "Změnit takt" na výběru — validace/potvrzení dělá volající ---

  const zmenTaktVyberu = useCallback((vyber, novyTakt) => {
    setZapis((prev) => aplikujZmenuTaktuNaVyber(prev, vyber, novyTakt))
  }, [])

  // --- repetice ---

  const pridejRepetici = useCallback((sekceIdx, od_taktu, do_taktu, krat) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) =>
        i === sekceIdx ? { ...s, repetice: [...s.repetice, { od_taktu, do_taktu, krat }] } : s,
      ),
    }))
  }, [])

  const smazRepetici = useCallback((sekceIdx, repIdx) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) =>
        i === sekceIdx ? { ...s, repetice: s.repetice.filter((_, j) => j !== repIdx) } : s,
      ),
    }))
  }, [])

  // --- volty (PC_zpevnik_akordy_ovladani.md bod 5) ---

  const pridejVoltu = useCallback((sekceIdx, od_taktu, do_taktu, cislo) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) =>
        i === sekceIdx ? { ...s, volty: [...(s.volty || []), { od_taktu, do_taktu, cislo }] } : s,
      ),
    }))
  }, [])

  const smazVoltu = useCallback((sekceIdx, voltaIdx) => {
    setZapis((prev) => ({
      ...prev,
      sekce: prev.sekce.map((s, i) =>
        i === sekceIdx ? { ...s, volty: (s.volty || []).filter((_, j) => j !== voltaIdx) } : s,
      ),
    }))
  }, [])

  // --- tabové bloky (cil = {sekceIdx, misto} nebo null = odložené) ---

  const pridejTab = useCallback((tab, cil) => {
    setZapis((prev) => pridejTabModel(prev, tab, cil))
  }, [])
  const upravTab = useCallback((id, tab) => {
    setZapis((prev) => upravTabModel(prev, id, tab))
  }, [])
  const presunTab = useCallback((id, cil) => {
    setZapis((prev) => presunTabModel(prev, id, cil))
  }, [])
  const smazTab = useCallback((id) => {
    setZapis((prev) => smazTabModel(prev, id))
  }, [])
  const nastavSirkuTabu = useCallback((id, sirka) => {
    setZapis((prev) => nastavSirku(prev, id, sirka))
  }, [])
  // Převod `pod` počítá volající (může odmítnout s hláškou).
  const nahradZapis = useCallback((novy) => setZapis(novy), [])

  // --- ukládání ---

  const uloz = useCallback(async () => {
    if (!verzeId) return false
    setUkladam(true)
    setChyba(null)
    try {
      // Frontend vždycky ukládá schéma 3 (starší zápis schématu 2 se při
      // uložení jen přepíše na 3, obsah je kompatibilní).
      const odpoved = await api.put(`/api/verze-pisni/${verzeId}/akordy/`, {
        ...zapis,
        schema: SCHEMA_ZAPISU,
      })
      zahodBlob(`/api/verze-pisni/${verzeId}/soubor/`)
      const data = odpoved?.akordy ?? zapis
      setZapis(data)
      setUlozeno(JSON.stringify(data))
      setPocetAnotaciKtereMohlyUjet(odpoved?.pocet_anotaci_ktere_mohly_ujet ?? 0)
      return true
    } catch (err) {
      setChyba(extractErrorMessage(err, CHYBA_ULOZENI))
      return false
    } finally {
      setUkladam(false)
    }
  }, [verzeId, zapis])

  return {
    zapis,
    dob,
    nacitam,
    ukladam,
    chyba,
    zmeneno,
    pocetAnotaciKtereMohlyUjet,
    nastavTakt,
    nastavTempo,
    pridejSekci,
    pridejSekciBezRadku,
    smazSekci,
    nastavNazevSekce,
    nastavTypSekce,
    nastavKrat,
    nastavPoznamku,
    prepniPod,
    upravPod,
    upravStrunu,
    pridejLinku,
    smazLinku,
    posunLinku,
    rozdelSekci,
    spojSePredchozi,
    posunSekci,
    duplikuj,
    vlozRadekPo,
    rozdelRadek,
    spojRadek,
    pridejTakt,
    smazTakt,
    upravBunku,
    zmenTaktVyberu,
    pridejRepetici,
    smazRepetici,
    pridejVoltu,
    smazVoltu,
    uloz,
    nastavTaktuNaRadek,
    pridejTab,
    upravTab,
    presunTab,
    smazTab,
    nastavSirkuTabu,
    nahradZapis,
  }
}

// Znovu-exportovat i konstruktor prázdné buňky/taktu pro komponenty (focus
// po vytvoření nové sekce apod.), ať netahají akordovyModel duplicitně.
export { novyTakt }
