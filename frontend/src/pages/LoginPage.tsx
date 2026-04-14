import { useMemo, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { ApiError } from '../api/http'
import * as usersApi from '../api/users'
import { useAuth } from '../state/AuthContext'

function extractToken(res: usersApi.AuthResponse) {
  return res.access_token ?? res.token ?? null
}

export function LoginPage() {
  const auth = useAuth()
  const nav = useNavigate()
  const loc = useLocation() as { state?: { from?: string } }
  const backTo = useMemo(() => loc.state?.from ?? '/orders', [loc.state?.from])

  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  return (
    <div className="card">
      <h2>Вход</h2>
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
            try {
              const res = await usersApi.login(email, password)
              const token = extractToken(res)
              if (!token) throw new Error('Token not found in response')
              auth.setToken(token)
              nav(backTo, { replace: true })
            } catch (e) {
              if (e instanceof ApiError) setError(e.bodyText ?? e.message)
              else setError((e as Error).message)
            } finally {
              setBusy(false)
            }
          }}
        >
          {busy ? 'Входим…' : 'Войти'}
        </button>
        <Link to="/auth/register">Регистрация</Link>
      </div>
      {error ? <div className="alert mono">{error}</div> : null}
    </div>
  )
}

