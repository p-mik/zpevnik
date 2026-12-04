import { useCallback, useEffect, useState } from 'react'
import { Link, Navigate, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useApiResource } from '../hooks/useApiResource'
import { useReaderAuth } from '../pdf/useReaderAuth'
import { resolveVerze } from '../pdf/resolveVerze'
import { useSongNavigationFromList } from '../pdf/useSongNavigation'
import { useSirokyDisplej } from '../hooks/useMediaQuery'
import { useAuth } from '../auth/AuthContext'
import { cestaCtecky, cestaEditoru, cestaSetlistu, cestaStage } from '../utils/navigace'
import { useSetlist } from '../pdf/useSetlist'
import PanelSetlistu from '../pdf/PanelSetlistu'
import { popisekVerze, rezimUpravy, viditelneVerze } from '../pdf/verzePopisky'
import { useZpevnikKontext } from '../pdf/useZpevnikKontext'
import { useAnotace, useVarovaniPriOdchodu } from '../pdf/useAnotace'
import { novaAnotace } from '../pdf/anotaceModel'
import { kodVeZpevniku, zarazeniVeZpevniku } from '../pdf/kodVeZpevniku'
import ReaderView from '../pdf/ReaderView'
import CteckaLista, { ListaUprav } from '../pdf/CteckaLista'
import CteckaMenu from '../pdf/CteckaMenu'
import PanelPisni from '../pdf/PanelPisni'
import AnnotationLayer from '../pdf/AnnotationLayer'
import AnnotationToolbar from '../pdf/AnnotationToolbar'
import ZpevnikVolba from '../pdf/ZpevnikVolba'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'

// Kód je vlastnost zařazení do KONKRÉTNÍHO zpěvníku (viz kodVeZpevniku.js) —
// bez zpevnikId ho appka nemá odkud vzít, odznak se pak prostě nezobrazí.
function formatKod(kod) {
  return kod != null ? String(kod).padStart(3, '0') : undefined
}

export default function SongReaderPage() {
  const auth = useReaderAuth()
  const { id } = useParams()
  const [searchParams] = useSearchParams()

  const { data: song, loading, error, reload } = useApiResource(
    auth.status === 'ready' ? `/api/pisne/${id}/` : null,
  )

  if (auth.status === 'loading') return <LoadingState label="Ověřuji přihlášení…" />
  if (auth.status === 'redirect') {
    return <Navigate to="/prihlaseni" replace state={{ from: auth.from }} />
  }

  // Po přechodu na jinou píseň je jeden render ještě se starou — ta by se
  // spárovala s novým `i` ze setlistu.
  if (loading || (song && String(song.id) !== String(id))) {
    return <LoadingState label="Načítám píseň…" />
  }
  if (error) {
    return (
      <ErrorState
        message={error.status === 404 ? 'Tahle píseň neexistuje.' : 'Píseň se nepodařilo načíst.'}
        onRetry={error.status === 404 ? undefined : reload}
      />
    )
  }

  // Vlastní čtečka je zvlášť, protože pracuje s hooky (anotace), které by nad
  // ještě nenačtenou písní nešlo volat bez podmínky.
  return (
    <CtenaPisen
      key={song.id}
      song={song}
      reload={reload}
      sessionLost={auth.sessionLost}
      pozadovanaVerze={Number(searchParams.get('verze'))}
      setlistId={searchParams.get('s')}
      pozice={searchParams.get('i')}
    />
  )
}

function CtenaPisen({ song, reload, sessionLost, pozadovanaVerze, setlistId, pozice }) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const siroky = useSirokyDisplej()
  const [, setSearchParams] = useSearchParams()
  const { zpevnikId, potrebaVolby, volby, zvolZpevnik } = useZpevnikKontext(song)
  const { data: zpevnik } = useApiResource(zpevnikId ? `/api/zpevniky/${zpevnikId}/` : null)
  const kod = kodVeZpevniku(song, zpevnikId)
  const podleKodu = useSongNavigationFromList(zpevnik?.pisne, kod)
  const hrani = useSetlist(setlistId, song.id, pozice)
  const bezSetlistu = !hrani.aktivni && !hrani.ceka
  const prevSong = hrani.aktivni ? hrani.predchozi : bezSetlistu ? podleKodu.prevSong : null
  const nextSong = hrani.aktivni ? hrani.dalsi : bezSetlistu ? podleKodu.nextSong : null
  // Parametry, které se nesou přes Upravit, verze a stage.
  const kontext = {
    z: zpevnikId,
    s: bezSetlistu ? null : setlistId,
    i: hrani.aktivni ? hrani.index : pozice,
  }

  // Cizí osobní verze se ne-adminovi vůbec nenabízejí.
  const verze = viditelneVerze(song.verze, user)
  const { currentVerze, dostupne, unavailableTitle, unavailableMessage } = resolveVerze(
    { ...song, verze },
    pozadovanaVerze,
  )

  const [rezimUprav, setRezimUprav] = useState(false)
  const [menu, setMenu] = useState(false)
  const zavritMenu = useCallback(() => setMenu(false), [])
  const [vybranyId, setVybranyId] = useState(null)
  // "Nástroj" pro vkládání — styl, který dostane příští nové pole. Přepnutí
  // platí, dokud ho uživatel nezmění, ať psaní víc akordů/značek za sebou
  // nevyžaduje po každém dvojkliku znovu sahat na lištu.
  const [typProNove, setTypProNove] = useState('normal')
  const anotace = useAnotace(currentVerze?.id)
  useVarovaniPriOdchodu(anotace.zmeneno)

  // Poznámky patří ke konkrétní verzi — po přepnutí verze se načtou jiné a
  // výběr z té předchozí by ukazoval na neexistující pole.
  useEffect(() => {
    setVybranyId(null)
  }, [currentVerze?.id])

  const vybrany = anotace.objekty.find((o) => o.id === vybranyId) || null
  const hrefPisne = (pisen) => cestaCtecky(pisen.id, { z: zpevnikId })
  const hrefPolozky = (p, i) => cestaCtecky(p.pisen, { z: zpevnikId, s: setlistId, i })
  const hrefSouseda = (p) => (hrani.aktivni ? hrefPolozky(p, p.i) : hrefPisne(p))
  const rezim = unavailableMessage ? null : rezimUpravy(currentVerze, user, siroky)

  function prepniNaVerzi(verzeId) {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev)
      next.set('verze', String(verzeId))
      return next
    })
  }

  // Klik na typ v liště vždy nastaví "nástroj" pro příští vložení a navíc,
  // pokud je zrovna něco vybrané, rovnou přebarví i to pole.
  function nastavStyl(styl) {
    setTypProNove(styl)
    if (vybrany) anotace.zmen(vybrany.id, { styl })
  }

  function upravit() {
    if (rezim === 'editor') {
      const zpet = cestaCtecky(song.id, { ...kontext, verze: currentVerze.id })
      navigate(cestaEditoru(currentVerze.id, zpet))
    } else {
      setRezimUprav(true)
    }
  }

  function konecUprav() {
    setVybranyId(null)
    setRezimUprav(false)
  }

  function zrusit() {
    if (anotace.zmeneno && !window.confirm('Máš neuložené poznámky. Zahodit je?')) return
    anotace.zahod()
    konecUprav()
  }

  async function hotovo() {
    if (anotace.zmeneno && !(await anotace.uloz())) return
    konecUprav()
  }

  // Píseň je ve víc zpěvnících a žádný nebyl použitý naposled v týhle relaci
  // (viz useZpevnikKontext) — čtečka bez vyřešeného kontextu neotvírá noty
  // "bez kódu", nechá napřed vybrat (viz PC_zpevnik_kontext_zpevniku).
  if (potrebaVolby) {
    return (
      <div className="song-detail-page">
        <Link to="/zpevniky" className="breadcrumb-back">
          ← Zpěvníky
        </Link>
        <ZpevnikVolba title={song.nazev} volby={volby} onZvolit={zvolZpevnik} variant="app" />
      </div>
    )
  }

  const zpevnikHref = zpevnikId ? `/zpevniky/${zpevnikId}` : '/zpevniky'
  const poradi = zpevnik ? zpevnik.pisne.findIndex((p) => p.id === song.id) : -1

  const setlistHref = hrani.aktivni ? cestaSetlistu(hrani.setlist.zpevnik, hrani.setlist.id) : null

  const lista = rezimUprav ? (
    <ListaUprav
      popisek={popisekVerze(currentVerze, user)}
      onZrusit={zrusit}
      onHotovo={hotovo}
      ukladam={anotace.ukladam}
    />
  ) : (
    <CteckaLista
      zpetHref={setlistHref || zpevnikHref}
      zpetLabel={
        hrani.aktivni
          ? hrani.setlist.nazev
          : zarazeniVeZpevniku(song, zpevnikId)?.zpevnik_nazev || 'Zpěvníky'
      }
      codeLabel={formatKod(kod)}
      title={song.nazev}
      subtitle={song.interpret}
      user={user}
      verze={dostupne}
      currentVerze={currentVerze}
      onVerze={prepniNaVerzi}
      onUpravit={rezim ? upravit : undefined}
      stageHref={
        currentVerze ? cestaStage(song.id, { ...kontext, verze: currentVerze.id }) : undefined
      }
      onMenu={() => setMenu(true)}
      zpevnikId={zpevnikId}
      pickerHrefFor={hrefPisne}
      currentSongId={song.id}
    />
  )

  return (
    <>
      <ReaderView
        pdfPath={currentVerze ? `/api/verze-pisni/${currentVerze.id}/soubor/` : null}
        unavailableTitle={unavailableTitle}
        unavailableMessage={unavailableMessage}
        backHref={setlistHref || zpevnikHref}
        topbar={lista}
        // Přídavek hned po sobě = stejné PDF, jiná pozice; začíná od 1. strany.
        klicPozice={hrani.index}
        listovatBezNot={hrani.aktivni}
        notice={hrani.hlaska}
        // Při úpravách se neodskakuje na jinou píseň — rozdělané by zmizelo.
        sidePanel={
          !siroky || rezimUprav ? null : hrani.aktivni ? (
            <PanelSetlistu setlist={hrani.setlist} index={hrani.index} hrefFor={hrefPolozky} />
          ) : zpevnik && bezSetlistu ? (
            <PanelPisni zpevnik={zpevnik} currentSongId={song.id} hrefFor={hrefPisne} />
          ) : null
        }
        position={
          hrani.aktivni
            ? `${hrani.pozice} · ${hrani.setlist.nazev}`
            : poradi >= 0
              ? `${poradi + 1} / ${zpevnik.pisne.length} v ${zpevnik.nazev}`
              : undefined
        }
        prevSongLabel={prevSong ? formatKod(prevSong.kod) : undefined}
        nextSongLabel={nextSong ? formatKod(nextSong.kod) : undefined}
        prevSongHref={!rezimUprav && prevSong ? hrefSouseda(prevSong) : undefined}
        nextSongHref={!rezimUprav && nextSong ? hrefSouseda(nextSong) : undefined}
        sessionBanner={sessionLost}
        annotationBar={
          rezimUprav ? (
            <>
              {currentVerze.zdroj === 'akordy' && !siroky && (
                <p className="cl-poznamka-pc">Akordy se upravují na PC, tady jen poznámky.</p>
              )}
              <AnnotationToolbar
                vybrany={vybrany}
                typProNove={typProNove}
                onStyl={nastavStyl}
                onVelikost={(velikost) => vybrany && anotace.zmen(vybrany.id, { velikost })}
                onText={(text) => vybrany && anotace.zmen(vybrany.id, { text })}
                onSmazat={() => {
                  if (!vybrany) return
                  anotace.smaz(vybrany.id)
                  setVybranyId(null)
                }}
                zmeneno={anotace.zmeneno}
                ukladam={anotace.ukladam}
                chyba={anotace.chyba}
              />
            </>
          ) : null
        }
        renderOverlay={(strana) => (
          <AnnotationLayer
            objekty={anotace.objekty.filter((o) => o.strana === strana)}
            varianta="app"
            editovatelne={rezimUprav}
            vybranyId={vybranyId}
            onVybrat={setVybranyId}
            onVytvorit={(x, y) => {
              const objekt = novaAnotace(strana, x, y, typProNove)
              anotace.pridej(objekt)
              setVybranyId(objekt.id)
              // Návratová hodnota: AnnotationLayer podle ní rovnou otevře
              // editaci textu nového pole, bez druhého dvojkliku navíc.
              return objekt.id
            }}
            onZmenit={anotace.zmen}
            onSmazat={(id) => {
              anotace.smaz(id)
              setVybranyId(null)
            }}
          />
        )}
      />
      {menu && (
        <CteckaMenu
          song={song}
          user={user}
          verze={verze}
          currentVerze={currentVerze}
          zpevnikId={zpevnikId}
          kontext={kontext}
          onVerze={prepniNaVerzi}
          onNahrano={(verzeId) => {
            // Pořadí: nejdřív URL, pak načtení písně — výběr verzí novou
            // položku uvidí až po reloadu a rovnou ji ukáže jako vybranou.
            prepniNaVerzi(verzeId)
            reload()
          }}
          onClose={zavritMenu}
        />
      )}
    </>
  )
}
