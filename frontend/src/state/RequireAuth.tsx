import { Navigate, useLocation } from 'react-router-dom'
import type { ReactNode } from 'react'
import { useAuth } from './AuthContext'

export function RequireAuth({ children }: { children: ReactNode }) {
  const { isAuthed } = useAuth()
  const loc = useLocation()

  if (!isAuthed) {
    return <Navigate to="/auth/login" replace state={{ from: loc.pathname }} />
  }

  return children
}

