import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAllPages } from '../hooks/useAllPages'
import { useAuth } from '../auth/AuthContext'
import { NovyZpevnikForm } from './FoldersPage'
import LoadingState from '../components/LoadingState'
import ErrorState from '../components/ErrorState'
import EmptyState from '../components/EmptyState'
import '../components/ui.css'
import './FoldersPage.css'
import './ZpevnikyPage.css'

// „Rodič / Složka“ — složky jsou tu jen nadpisy skupin.
function cestaSlozky(slozka, podleId) {
  const nazvy = []
  const videne = new Set()
  for (let s = slozka; s && !videne.has(s.id); s = podleId.get(s.rodic)) {
    videne.add(s.id)
    nazvy.unshift(s.nazev)
  }
  return nazvy.join(' / ')
}

function skupinyZpevniku(zpevniky, slozky) {
  const podleId = new Map(slozky.map((s) => [s.id, s]))
  const skupiny = new Map()
  for (const z of zpevniky) {
    const nazev = z.slozka ? cestaSlozky(podleId.get(z.slozka), podleId) : ''
    if (!skupiny.has(nazev)) skupiny.set(nazev, [])
    skupiny.get(nazev).push(z)
  }
  return [...skupiny.entries()]
    .sort(([a], [b]) => a.localeCompare(b, 'cs'))
    .map(([nazev, polozky]) => ({
      nazev,
      polozky: polozky.sort((a, b) => a.nazev.localeCompare(b.nazev, 'cs')),
    }))
}

export default function ZpevnikyPage() {
  const navigate = useNavigate()
  const { user } = useAuth()
  const slozky = useAllPages('/api/slozky/')
  const zpevniky = useAllPages('/api/zpevniky/')
  const [formOtevreny, setFormOtevreny] = useState(false)

  if (slozky.loading || zpevniky.loading) return <LoadingState label="Načítám zpěvníky…" />
  if (slozky.error || zpevniky.error) {
    return (
      <ErrorState
        message="Zpěvníky se nepodařilo načíst."
        onRetry={() => {
          slozky.reload()
          zpevniky.reload()
        }}
      />
    )
  }

  const skupiny = skupinyZpevniku(zpevniky.data, slozky.data)

  return (
    <div>
      <div className="zpevniky-head">
        <h1 className="section-heading">Zpěvníky</h1>
        {user?.role === 'admin' && (
          <button type="button" className="btn btn-secondary" onClick={() => setFormOtevreny((v) => !v)}>
            + Nový zpěvník
          </button>
        )}
      </div>

      {formOtevreny && (
        <NovyZpevnikForm
          slozkaId={null}
          onZalozeno={(z) => navigate(`/zpevniky/${z.id}`)}
          onZrusit={() => setFormOtevreny(false)}
        />
      )}

      {skupiny.length === 0 && (
        <EmptyState title="Zatím tu není žádný zpěvník" description="Zpěvníky zakládá admin." />
      )}

      {skupiny.map((skupina) => (
        <section key={skupina.nazev}>
          {skupina.nazev && <h2 className="zpevniky-skupina">{skupina.nazev}</h2>}
          <ul className="zpevniky-dlazdice">
            {skupina.polozky.map((z) => (
              <li key={z.id}>
                <Link className="zpevniky-dlazdice-odkaz" to={`/zpevniky/${z.id}`}>
                  <span className="zpevniky-nazev">{z.nazev}</span>
                  <span className="zpevniky-pocet">Písní: {z.pisne.length}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  )
}
