import { useCallback, useLayoutEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useApiResource } from '../hooks/useApiResource'
import { useSirokyDisplej } from '../hooks/useMediaQuery'
import { useAuth } from '../auth/AuthContext'
import { api } from '../api/client'
import { extractErrorMessage } from '../api/errors'
import { filtrujPisne } from '../utils/hledani'
import SongRow, { SongList } from '../components/SongRow'
import BocniPanel from '../components/BocniPanel'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import EmptyState from '../components/EmptyState'
import ConfirmDeleteDialog from '../components/ConfirmDeleteDialog'
import '../components/ui.css'
import './SongbookPage.css'

// Hledaný text a scroll přežijí odskok do čtečky (per zpěvník, per relace).
const klicStavu = (id) => `zpevnik:seznam:${id}`

function nactiStav(id) {
  try {
    return JSON.parse(sessionStorage.getItem(klicStavu(id))) || {}
  } catch {
    return {}
  }
}

function ulozStav(id, stav) {
  try {
    sessionStorage.setItem(klicStavu(id), JSON.stringify(stav))
  } catch {
    // zakázané úložiště — stav se prostě nezapamatuje
  }
}

export default function SongbookPage() {
  const { id } = useParams()
  // `key` — jiný zpěvník si nese vlastní hledání a scroll.
  return <Zpevnik key={id} id={id} />
}

function Zpevnik({ id }) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const siroky = useSirokyDisplej()
  const { data: zpevnik, loading, error, reload } = useApiResource(`/api/zpevniky/${id}/`)

  const [ulozeny] = useState(() => nactiStav(id))
  const [dotaz, setDotaz] = useState(ulozeny.dotaz || '')
  const [zalozka, setZalozka] = useState('pisne')
  const [menu, setMenu] = useState(false)
  const scrollObnoven = useRef(false)

  const [nahledMazani, setNahledMazani] = useState(null)
  const [mazani, setMazani] = useState(false)
  const [chybaMazani, setChybaMazani] = useState(null)

  const zavritMenu = useCallback(() => setMenu(false), [])

  useLayoutEffect(() => {
    if (!zpevnik || scrollObnoven.current) return
    scrollObnoven.current = true
    window.scrollTo(0, ulozeny.scroll || 0)
  }, [zpevnik, ulozeny])

  if (loading) return <LoadingState label="Načítám zpěvník…" />
  if (error) {
    return (
      <ErrorState
        message={error.status === 404 ? 'Tenhle zpěvník neexistuje.' : 'Zpěvník se nepodařilo načíst.'}
        onRetry={error.status === 404 ? undefined : reload}
      />
    )
  }

  const jeAdmin = user?.role === 'admin'
  const pisne = filtrujPisne(zpevnik.pisne, dotaz)
  const verejnyOdkaz = zpevnik.verejny_token
    ? `${window.location.origin}/verejny/${zpevnik.verejny_token}`
    : null

  async function otevritSmazani() {
    setMenu(false)
    setChybaMazani(null)
    try {
      setNahledMazani(await api.get(`/api/zpevniky/${id}/smazat-nahled/`))
    } catch (err) {
      setChybaMazani(extractErrorMessage(err, 'Náhled smazání se nepodařilo načíst.'))
    }
  }

  async function smazatZpevnik() {
    setMazani(true)
    setChybaMazani(null)
    try {
      await api.delete(`/api/zpevniky/${id}/`)
      navigate('/zpevniky', { replace: true })
    } catch (err) {
      setChybaMazani(extractErrorMessage(err, 'Zpěvník se nepodařilo smazat.'))
      setMazani(false)
    }
  }

  return (
    <div>
      <div className="songbook-head">
        <Link className="breadcrumb-back songbook-zpet" to="/zpevniky">
          ← Zpěvníky
        </Link>
        <h1 className="section-heading">{zpevnik.nazev}</h1>
        <div className="songbook-head-akce">
          {siroky && (
            <Link to={`/zpevniky/${id}/nova-pisen-akordy`} className="btn btn-secondary songbook-odkaz-btn">
              + Píseň
            </Link>
          )}
          {jeAdmin && (
            <button
              type="button"
              className="btn btn-secondary songbook-menu-btn"
              onClick={() => setMenu(true)}
              aria-label="Menu zpěvníku"
            >
              ⋯
            </button>
          )}
        </div>
      </div>

      {menu && (
        <BocniPanel titulek={zpevnik.nazev} onClose={zavritMenu}>
          <div className="bocni-skupina">
            <Link to={`/import?zpevnik=${id}`} className="btn btn-secondary bocni-polozka">
              Import do tohoto zpěvníku
            </Link>
            {verejnyOdkaz && <VerejnyOdkaz url={verejnyOdkaz} />}
          </div>
          <div className="bocni-nebezpecne">
            <button type="button" className="btn bocni-polozka bocni-smazat" onClick={otevritSmazani}>
              Smazat zpěvník
            </button>
          </div>
        </BocniPanel>
      )}

      {chybaMazani && !nahledMazani && (
        <p className="bocni-chyba" role="alert">
          {chybaMazani}
        </p>
      )}

      {nahledMazani && (
        <ConfirmDeleteDialog
          title={`Smazat zpěvník „${zpevnik.nazev}“?`}
          nazev={zpevnik.nazev}
          mazani={mazani}
          chyba={chybaMazani}
          onPotvrdit={smazatZpevnik}
          onZrusit={() => setNahledMazani(null)}
        >
          <p>Nevratně zmizí:</p>
          <ul>
            <li>
              {nahledMazani.pisni_zmizi}{' '}
              {nahledMazani.pisni_zmizi === 1 ? 'píseň, která je' : 'písní, které jsou'} jen v
              tomhle zpěvníku (i s verzemi, soubory a poznámkami)
            </li>
            {nahledMazani.setlisty > 0 && (
              <li>
                položky z těchhle písní v {nahledMazani.setlisty}{' '}
                {nahledMazani.setlisty === 1 ? 'setlistu' : 'setlistech'}
              </li>
            )}
          </ul>
          {nahledMazani.pisni_zustane > 0 && (
            <p>
              {nahledMazani.pisni_zustane}{' '}
              {nahledMazani.pisni_zustane === 1 ? 'píseň zůstane' : 'písní zůstane'} — je/jsou i v
              jiném zpěvníku.
            </p>
          )}
        </ConfirmDeleteDialog>
      )}

      <div className="songbook-zalozky" role="tablist">
        {[
          ['pisne', 'Písně'],
          ['setlisty', 'Setlisty'],
        ].map(([klic, popisek]) => (
          <button
            key={klic}
            type="button"
            role="tab"
            aria-selected={zalozka === klic}
            className={`songbook-zalozka${zalozka === klic ? ' songbook-zalozka-aktivni' : ''}`}
            onClick={() => setZalozka(klic)}
          >
            {popisek}
          </button>
        ))}
      </div>

      {zalozka === 'setlisty' ? (
        <p className="songbook-pripravujeme">Setlisty připravujeme.</p>
      ) : zpevnik.pisne.length === 0 ? (
        <EmptyState
          title="Tenhle zpěvník zatím nemá žádné písně"
          description="Písně přidáš importem nebo jako novou píseň z akordů."
        />
      ) : (
        <>
          <input
            type="text"
            inputMode="search"
            autoComplete="off"
            className="field-input songbook-hledat"
            value={dotaz}
            onChange={(e) => {
              setDotaz(e.target.value)
              ulozStav(id, { dotaz: e.target.value, scroll: 0 })
            }}
            placeholder="Číslo nebo název"
            aria-label="Číslo nebo název"
          />
          {pisne.length === 0 ? (
            <EmptyState
              title={`Nic jsme nenašli pro „${dotaz.trim()}“`}
              actionLabel="Vymazat hledání"
              onAction={() => {
                setDotaz('')
                ulozStav(id, {})
              }}
            />
          ) : (
            <div onClickCapture={() => ulozStav(id, { dotaz, scroll: window.scrollY })}>
              <SongList>
                {pisne.map((song) => (
                  <SongRow key={song.id} song={song} zpevnikId={id} stitky />
                ))}
              </SongList>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function VerejnyOdkaz({ url }) {
  const [zkopirovano, setZkopirovano] = useState(false)
  return (
    <>
      <a href={url} className="songbook-verejny" target="_blank" rel="noopener">
        {url}
      </a>
      <button
        type="button"
        className="btn btn-secondary bocni-polozka"
        onClick={() => navigator.clipboard?.writeText(url).then(() => setZkopirovano(true))}
      >
        {zkopirovano ? 'Zkopírováno' : 'Kopírovat veřejný odkaz'}
      </button>
    </>
  )
}
