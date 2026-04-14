import { useCallback, useEffect, useMemo, useState } from 'react'
import { ApiError } from '../api/http'
import * as ordersApi from '../api/orders'
import { useAuth } from '../state/AuthContext'

export function OrdersPage() {
  const { token } = useAuth()
  const t = useMemo(() => token ?? '', [token])

  const [item, setItem] = useState('book')
  const [quantity, setQuantity] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const [orders, setOrders] = useState<ordersApi.Order[] | null>(null)
  const [loading, setLoading] = useState(false)

  const reload = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const list = await ordersApi.listOrders(t)
      setOrders(list)
    } catch (e) {
      if (e instanceof ApiError) setError(e.bodyText ?? e.message)
      else setError((e as Error).message)
    } finally {
      setLoading(false)
    }
  }, [t])

  useEffect(() => {
    void reload()
  }, [reload])

  return (
    <div className="grid2">
      <div className="card">
        <h2>Create order</h2>
        <div className="row">
          <label>Item</label>
          <input value={item} onChange={(e) => setItem(e.target.value)} />
        </div>
        <div className="row">
          <label>Quantity</label>
          <input
            type="number"
            min={1}
            value={quantity}
            onChange={(e) => setQuantity(Number(e.target.value))}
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
                await ordersApi.createOrder(t, { item, quantity })
                await reload()
              } catch (e) {
                if (e instanceof ApiError) setError(e.bodyText ?? e.message)
                else setError((e as Error).message)
              } finally {
                setBusy(false)
              }
            }}
          >
            {busy ? 'Creating…' : 'Create'}
          </button>
          <button type="button" disabled={loading} onClick={reload}>
            {loading ? 'Loading…' : 'Reload'}
          </button>
        </div>
        {error ? <div className="alert mono">{error}</div> : null}
      </div>

      <div className="card">
        <h2>Orders</h2>
        {orders === null ? (
          <p className="muted">No data yet.</p>
        ) : orders.length === 0 ? (
          <p className="muted">Empty.</p>
        ) : (
          <div className="mono" style={{ whiteSpace: 'pre-wrap' }}>
            {orders.map((o, idx) => (
              <div key={o.id ?? idx} style={{ padding: '10px 0', borderBottom: '1px solid var(--border)' }}>
                <div>
                  <strong>{o.item}</strong> × {o.quantity}
                </div>
                <div className="muted">
                  id: {o.id ?? '—'} | created_at: {o.created_at ?? '—'}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  )
}

