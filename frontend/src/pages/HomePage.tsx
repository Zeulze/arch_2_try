import { Link } from 'react-router-dom'
import { useAuth } from '../state/AuthContext'

export function HomePage() {
  const auth = useAuth()
  return (
    <div className="card">
      <h1>Фронт для работы с сервисами</h1>
      <p className="muted">
        Этот UI ходит в API gateway по префиксам <code>/users</code>, <code>/orders</code>,{' '}
        <code>/media</code>.
      </p>

      <div className="actions">
        {!auth.isAuthed ? (
          <>
            <Link className="btn primary" to="/auth/login">
              Login
            </Link>
            <Link className="btn" to="/auth/register">
              Register
            </Link>
          </>
        ) : (
          <>
            <Link className="btn primary" to="/orders">
              Orders
            </Link>
            <Link className="btn" to="/media">
              Media upload
            </Link>
          </>
        )}
      </div>
    </div>
  )
}

