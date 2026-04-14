export class ApiError extends Error {
  status: number
  bodyText?: string
  constructor(message: string, status: number, bodyText?: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.bodyText = bodyText
  }
}

function joinUrl(base: string, path: string) {
  const p = path.startsWith('/') ? path : `/${path}`
  const trimmed = base.trim()
  if (!trimmed) return p
  const b = trimmed.replace(/\/+$/, '')
  return `${b}${p}`
}

export function getApiBaseUrl() {
  return (import.meta.env.VITE_API_BASE_URL as string | undefined) ?? ''
}

export async function apiFetch<T>(
  path: string,
  opts: RequestInit & { token?: string | null; expectedStatus?: number } = {},
) {
  const baseUrl = getApiBaseUrl()
  const url = joinUrl(baseUrl, path)

  const headers = new Headers(opts.headers)
  if (!headers.has('Accept')) headers.set('Accept', 'application/json')
  if (opts.token) headers.set('Authorization', `Bearer ${opts.token}`)

  const res = await fetch(url, { ...opts, headers })
  const expected = opts.expectedStatus ?? 200

  if (res.status !== expected) {
    const bodyText = await res.text().catch(() => undefined)
    throw new ApiError(`HTTP ${res.status} for ${path}`, res.status, bodyText)
  }

  const ct = res.headers.get('content-type') ?? ''
  if (ct.includes('application/json')) return (await res.json()) as T
  return (await res.text()) as T
}

