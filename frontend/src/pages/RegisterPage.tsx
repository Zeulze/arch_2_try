import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/http'
import * as usersApi from '../api/users'

export function RegisterPage() {
  const nav = useNavigate()
  const [email, setEmail] = useState('demo@example.com')
  const [password, setPassword] = useState('test123')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [ok, setOk] = useState<string | null>(null)

  return (
    <div className="grid2">
      <div className="card">
        <h2>Register</h2>
        <div className="row">
          <label>Email</label>
          <input value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div className="row">
          <label>Password</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>
        <div className="actions">
          <button
            className="primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true)
              setError(null)
              setOk(null)
              try {
                await usersApi.register(email, password)
                setOk('Registered. Now you can login.')
                nav('/auth/login', { replace: true })
              } catch (e) {
                if (e instanceof ApiError) setError(e.bodyText ?? e.message)
                else setError((e as Error).message)
              } finally {
                setBusy(false)
              }
            }}
          >
            {busy ? 'Registering…' : 'Register'}
          </button>
          <Link to="/auth/login">Login</Link>
        </div>
        {error ? <div className="alert mono">{error}</div> : null}
        {ok ? <div className="alert mono">{ok}</div> : null}
      </div>

      <div className="card">
        <h2>Что создаётся</h2>
        <p className="muted">
          Вызов <code>POST /users/auth/register</code>.
        </p>
      </div>
    </div>
  )
}

