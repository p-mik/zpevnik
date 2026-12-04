import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, zahodBlob } from '../api/client'
import { extractErrorMessage } from '../api/errors'
import { cestaCtecky, cestaEditoru } from '../utils/navigace'
import BocniPanel, { PanelSkupina } from '../components/BocniPanel'
import UploadVersionButton from './UploadVersionButton'
import { popisekVerze } from './verzePopisky'

export default function CteckaMenu({
  song,
  user,
  verze,
  currentVerze,
  zpevnikId,
  kontext,
  onVerze,
  onNahrano,
  onClose,
}) {
  const navigate = useNavigate()
  const [pracuji, setPracuji] = useState(null)
  const [chyba, setChyba] = useState(null)
  const [nahled, setNahled] = useState(null)

  // Založí akordovou verzi a rovnou otevře editor; návrat vede do čtečky na
  // právě založenou verzi.
  async function novaVerze(druh, posli, hlaska) {
    setPracuji(druh)
    setChyba(null)
    try {
      const nova = await posli()
      zahodBlob(`/api/verze-pisni/${nova.id}/soubor/`)
      navigate(cestaEditoru(nova.id, cestaCtecky(song.id, { ...kontext, verze: nova.id })))
    } catch (err) {
      setChyba(extractErrorMessage(err, hlaska))
      setPracuji(null)
    }
  }

  function novaAkordova() {
    novaVerze(
      'akordy',
      () => api.post(`/api/pisne/${song.id}/verze-akordy/`),
      'Akordovou verzi se nepodařilo založit.',
    )
  }

  function importMusicXml(e) {
    const soubor = e.target.files?.[0]
    e.target.value = ''
    if (!soubor) return
    const formData = new FormData()
    formData.append('soubor', soubor)
    novaVerze(
      'musicxml',
      () => api.post(`/api/pisne/${song.id}/verze-musicxml/`, formData, { isFormData: true }),
      'MusicXML se nepodařilo naimportovat.',
    )
  }

  async function chciSmazat() {
    setChyba(null)
    try {
      setNahled(await api.get(`/api/pisne/${song.id}/smazat-nahled/`))
    } catch (err) {
      setChyba(extractErrorMessage(err, 'Náhled smazání se nepodařilo načíst.'))
    }
  }

  async function smazat() {
    setPracuji('mazani')
    setChyba(null)
    try {
      await api.delete(`/api/pisne/${song.id}/`)
      navigate(zpevnikId ? `/zpevniky/${zpevnikId}` : '/zpevniky', { replace: true })
    } catch (err) {
      setChyba(extractErrorMessage(err, 'Píseň se nepodařilo smazat.'))
      setPracuji(null)
    }
  }

  return (
    <BocniPanel titulek={song.nazev} onClose={onClose}>
      <PanelSkupina nazev="Verze">
        {verze.map((v) => (
          <button
            key={v.id}
            type="button"
            className={`btn bocni-polozka${v.id === currentVerze?.id ? ' bocni-polozka-aktivni' : ''}`}
            aria-pressed={v.id === currentVerze?.id}
            disabled={!v.ma_soubor}
            onClick={() => {
              onVerze(v.id)
              onClose()
            }}
          >
            {popisekVerze(v, user)}
            {!v.ma_soubor && ' (bez souboru)'}
          </button>
        ))}
        {verze.length === 0 && <span>Zatím žádná verze.</span>}
      </PanelSkupina>

      {currentVerze && (
        <PanelSkupina nazev="Export">
          <a
            className="btn btn-secondary bocni-polozka"
            href={`/api/verze-pisni/${currentVerze.id}/soubor/?stahnout=1${zpevnikId ? `&z=${zpevnikId}` : ''}`}
            download
          >
            Stáhnout PDF
          </a>
        </PanelSkupina>
      )}

      <PanelSkupina nazev="Přidat">
        <button type="button" className="btn btn-secondary bocni-polozka" onClick={novaAkordova} disabled={Boolean(pracuji)}>
          {pracuji === 'akordy' ? 'Zakládám…' : 'Nová akordová verze'}
        </button>
        <label className="btn btn-secondary bocni-polozka">
          {pracuji === 'musicxml' ? 'Importuji…' : 'Import MusicXML'}
          <input
            type="file"
            accept=".musicxml,.xml"
            className="bocni-skryte"
            onChange={importMusicXml}
            disabled={Boolean(pracuji)}
          />
        </label>
        <UploadVersionButton
          pisenId={song.id}
          onUploaded={(id) => {
            onNahrano(id)
            onClose()
          }}
        />
      </PanelSkupina>

      <PanelSkupina nazev="Píseň">
        <Link to={`/pisne/${song.id}`} className="btn btn-secondary bocni-polozka">
          Upravit údaje
        </Link>
      </PanelSkupina>

      {chyba && (
        <p className="bocni-chyba" role="alert">
          {chyba}
        </p>
      )}

      {user?.role === 'admin' && (
        <div className="bocni-nebezpecne">
          {!nahled ? (
            <button type="button" className="btn bocni-polozka bocni-smazat" onClick={chciSmazat}>
              Smazat píseň
            </button>
          ) : (
            <>
              <p className="bocni-chyba">
                Nevratně smazat „{song.nazev}“? Verzí: {nahled.verzi}, poznámek: {nahled.anotaci},
                zpěvníků: {nahled.zpevniky.length}
                {nahled.zpevniky.length > 0 && ` (${nahled.zpevniky.join(', ')})`}, setlistů:{' '}
                {nahled.setlisty}.
              </p>
              <button
                type="button"
                className="btn bocni-polozka bocni-smazat-potvrdit"
                onClick={smazat}
                disabled={pracuji === 'mazani'}
              >
                {pracuji === 'mazani' ? 'Mažu…' : 'Ano, smazat'}
              </button>
              <button type="button" className="btn bocni-polozka" onClick={() => setNahled(null)}>
                Nemazat
              </button>
            </>
          )}
        </div>
      )}
    </BocniPanel>
  )
}
