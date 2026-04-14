import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

type AuthState = {
  token: string | null
}

type AuthContextValue = {
  token: string | null
  isAuthed: boolean
  setToken: (token: string | null) => void
  logout: () => void
}

const STORAGE_KEY = 'aps.jwt'

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState>(() => {
    const token = localStorage.getItem(STORAGE_KEY)
    return { token }
  })

  const setToken = useCallback((token: string | null) => {
    if (token) localStorage.setItem(STORAGE_KEY, token)
    else localStorage.removeItem(STORAGE_KEY)
    setState({ token })
  }, [])

  const logout = useCallback(() => setToken(null), [setToken])

  const value = useMemo<AuthContextValue>(() => {
    return {
      token: state.token,
      isAuthed: Boolean(state.token),
      setToken,
      logout,
    }
  }, [logout, setToken, state.token])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}

