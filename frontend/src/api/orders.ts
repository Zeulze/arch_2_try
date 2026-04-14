import { apiFetch } from './http'

export type Order = {
  id?: string
  item: string
  quantity: number
  created_at?: string
}

export async function createOrder(token: string, order: Pick<Order, 'item' | 'quantity'>) {
  return apiFetch<Order>('/orders/orders', {
    method: 'POST',
    expectedStatus: 200,
    token,
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(order),
  })
}

export async function listOrders(token: string) {
  return apiFetch<Order[]>('/orders/orders', {
    method: 'GET',
    expectedStatus: 200,
    token,
  })
}

