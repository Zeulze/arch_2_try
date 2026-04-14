import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../state/AuthContext'
import { getApiBaseUrl } from '../api/http'

export function Layout() {
  const auth = useAuth()
  const nav = useNavigate()
  const baseUrl = getApiBaseUrl()

  return (
    <div className="appShell">
      <header className="topBar">
        <NavLink className="brand" to="/">
          <strong>Сервисы</strong>
          <span className="pill">{baseUrl ? `API: ${baseUrl}` : 'API: /'}</span>
        </NavLink>

        <nav className="nav">
          <NavLink to="/orders">Заказы</NavLink>
          <NavLink to="/media">Файлы</NavLink>
          {!auth.isAuthed ? (
            <>
              <NavLink to="/auth/login">Вход</NavLink>
              <NavLink to="/auth/register">Регистрация</NavLink>
            </>
          ) : (
            <button
              type="button"
              onClick={() => {
                auth.logout()
                nav('/auth/login')
              }}
            >
              Выйти
            </button>
          )}
        </nav>
      </header>

      <main className="container">
        <Outlet />
      </main>
    </div>
  )
}

