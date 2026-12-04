import { useNavigate, Link, NavLink } from 'react-router-dom'
import { useAuth } from '../auth/AuthContext'
import { useSirokyDisplej } from '../hooks/useMediaQuery'
import './Header.css'

export default function Header() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const siroky = useSirokyDisplej()

  async function handleLogout() {
    try {
      await logout()
    } finally {
      navigate('/prihlaseni', { replace: true })
    }
  }

  return (
    <header className="header-frame">
      <div className="header-text">
        <Link to="/zpevniky">
          <h1>Zpěvník</h1>
        </Link>
      </div>
      <nav className="header-nav" aria-label="Hlavní navigace">
        <NavItem to="/zpevniky">Zpěvníky</NavItem>
        {siroky && user?.role === 'admin' && <NavItem to="/import">Import</NavItem>}
        <button type="button" className="nav-item nav-ghost" onClick={handleLogout}>
          Odhlásit{user?.username ? ` (${user.username})` : ''}
        </button>
      </nav>
    </header>
  )
}

function NavItem({ to, children }) {
  // Aktivní sekce je zvýrazněná, ostatní neutrální — barva teď nese "kde
  // jsem", ne identitu sekce (viz zpětná vazba po prvním prokliknutí appky).
  return (
    <NavLink to={to} className={({ isActive }) => `nav-item${isActive ? ' nav-active' : ''}`}>
      {children}
    </NavLink>
  )
}
