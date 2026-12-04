import { Link, Navigate, useParams, useSearchParams } from 'react-router-dom'
import { useApiResource } from '../hooks/useApiResource'
import { useReaderAuth } from '../pdf/useReaderAuth'
import { resolveVerze } from '../pdf/resolveVerze'
import { useSongNavigation } from '../pdf/useSongNavigation'
import { useZpevnikKontext } from '../pdf/useZpevnikKontext'
import { useAnotace } from '../pdf/useAnotace'
import { kodVeZpevniku, zarazeniVeZpevniku } from '../pdf/kodVeZpevniku'
import StageView from '../pdf/StageView'
import AnnotationLayer from '../pdf/AnnotationLayer'
import ZpevnikVolba from '../pdf/ZpevnikVolba'
import LoadingState from '../components/LoadingState'
import { cestaCtecky, cestaStage } from '../utils/navigace'
import { useSetlist } from '../pdf/useSetlist'
import '../pdf/StageView.css'

// Kód je vlastnost zařazení do KONKRÉTNÍHO zpěvníku (viz kodVeZpevniku.js) —
// bez zpevnikId ho appka nemá odkud vzít, odznak se pak prostě nezobrazí.
function formatKod(kod) {
  return kod != null ? String(kod).padStart(3, '0') : undefined
}

export default function StageModePage() {
  const auth = useReaderAuth()
  const { id } = useParams()
  const [searchParams] = useSearchParams()
  // „Konec“ vrací do čtečky se stejnou písní (a zpěvníkem i verzí).
  const backHref = cestaCtecky(id, {
    z: searchParams.get('z'),
    verze: searchParams.get('verze'),
    s: searchParams.get('s'),
    i: searchParams.get('i'),
  })

  const { data: song, loading, error } = useApiResource(
    auth.status === 'ready' ? `/api/pisne/${id}/` : null,
  )

  if (auth.status === 'loading') return <LoadingState label="Ověřuji přihlášení…" />
  if (auth.status === 'redirect') return <Navigate to="/prihlaseni" replace state={{ from: auth.from }} />

  if (loading || (song && String(song.id) !== String(id))) {
    return (
      <div className="stage-root stage-root-static">
        <span className="stage-loading">Načítám píseň…</span>
      </div>
    )
  }

  if (error) {
    return (
      <div className="stage-root stage-root-static">
        <div className="stage-unavailable">
          <h2>{error.status === 404 ? 'Tahle píseň neexistuje' : 'Nepodařilo se načíst'}</h2>
          <Link to={backHref} className="stage-btn">
            Zpět
          </Link>
        </div>
      </div>
    )
  }

  // Vlastní stage je zvlášť kvůli hookům (anotace), které nejdou volat nad
  // ještě nenačtenou písní — stejné dělení jako ve čtečce.
  return (
    <HranaPisen
      key={song.id}
      song={song}
      backHref={backHref}
      sessionLost={auth.sessionLost}
      pozadovanaVerze={Number(searchParams.get('verze'))}
      setlistId={searchParams.get('s')}
      pozice={searchParams.get('i')}
    />
  )
}

function HranaPisen({ song, backHref, sessionLost, pozadovanaVerze, setlistId, pozice }) {
  const { zpevnikId, potrebaVolby, volby, zvolZpevnik } = useZpevnikKontext(song)
  const podleKodu = useSongNavigation(String(song.id), zpevnikId)
  const hrani = useSetlist(setlistId, song.id, pozice)
  const bezSetlistu = !hrani.aktivni && !hrani.ceka
  const { currentVerze, unavailableTitle, unavailableMessage } = resolveVerze(
    song,
    pozadovanaVerze,
  )
  // Na pódiu se jen čte — žádné úpravy, žádné úchyty.
  const anotace = useAnotace(currentVerze?.id)

  const hrefPisne = (pisen) => cestaStage(pisen.id, { z: zpevnikId })
  const hrefSouseda = (podleSetlistu, podleZpevniku) => {
    if (hrani.aktivni) {
      return podleSetlistu
        ? cestaStage(podleSetlistu.pisen, { z: zpevnikId, s: setlistId, i: podleSetlistu.i })
        : undefined
    }
    return bezSetlistu && podleZpevniku ? hrefPisne(podleZpevniku) : undefined
  }

  // Píseň je ve víc zpěvnících a žádný nebyl použitý naposled v týhle relaci
  // — na pódiu obzvlášť nesmí hádat, tak nechá napřed vybrat (viz
  // PC_zpevnik_kontext_zpevniku).
  if (potrebaVolby) {
    return (
      <div className="stage-root stage-root-static">
        <Link to={backHref} className="stage-btn stage-volba-back">
          ← Zpět
        </Link>
        <ZpevnikVolba title={song.nazev} volby={volby} onZvolit={zvolZpevnik} variant="stage" />
      </div>
    )
  }

  return (
    <StageView
      pdfPath={currentVerze ? `/api/verze-pisni/${currentVerze.id}/soubor/` : null}
      unavailableTitle={unavailableTitle}
      unavailableMessage={unavailableMessage}
      title={song.nazev}
      codeLabel={formatKod(kodVeZpevniku(song, zpevnikId))}
      zpevnikLabel={zarazeniVeZpevniku(song, zpevnikId)?.zpevnik_nazev}
      zpevnikId={zpevnikId}
      exitHref={cestaCtecky(song.id, {
        z: zpevnikId,
        verze: currentVerze?.id,
        s: bezSetlistu ? null : setlistId,
        i: hrani.aktivni ? hrani.index : pozice,
      })}
      klicPozice={hrani.index}
      setlistPozice={hrani.aktivni ? hrani.pozice : undefined}
      notice={hrani.hlaska}
      sessionLost={sessionLost}
      prevSongHref={hrefSouseda(hrani.predchozi, podleKodu.prevSong)}
      nextSongHref={hrefSouseda(hrani.dalsi, podleKodu.nextSong)}
      pickerHrefFor={hrefPisne}
      currentSongId={song.id}
      renderOverlay={(strana) => (
        <AnnotationLayer
          objekty={anotace.objekty.filter((o) => o.strana === strana)}
          varianta="stage"
        />
      )}
    />
  )
}
