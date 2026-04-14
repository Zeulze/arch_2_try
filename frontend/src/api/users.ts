import { apiFetch } from './http'

export type AuthResponse = {
  access_token?: string
  token?: string
}

export async function register(email: string, password: string) {
  return apiFetch<AuthResponse>('/users/auth/register', {
    method: 'POST',
    expectedStatus: 200,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
}

export async function login(email: string, password: string) {
  return apiFetch<AuthResponse>('/users/auth/login', {
    method: 'POST',
    expectedStatus: 200,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
}

