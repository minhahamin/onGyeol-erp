import { useCallback, useEffect, useState } from 'react'

export type Role = 'admin' | 'sales' | 'scm' | 'hr' | 'acct' | 'staff'
export type User = { name: string; role: Role }
export type Item = {
  id: number; code: string; name: string; kind: 'product' | 'material'; unit: string; price: number
  stock: number; safety_stock: number; supplier: string | null; supplier_id: number | null
  lead_days: number; moq: number; active: boolean
}
export type Partner = { id: number; name: string; kind: 'customer' | 'supplier'; contact: string; phone: string; memo: string; active: boolean }
export type Order = {
  id: number; kind: 'sale' | 'purchase'; partner: string; status: 'pending' | 'ordered' | 'done' | 'cancelled'
  ordered_on: string; done_on: string | null; paid_on: string | null; total: number
  lines: { item: string; unit: string; qty: number; price: number }[]
}
export type Leave = {
  id: number; name: string; team: string; start: string; end: string; days: number
  kind: 'annual' | 'unpaid'; reason: string; status: 'pending' | 'approved' | 'rejected'
}
export type Payslip = {
  id: number; month: string; name: string; team: string; base: number; overtime_hours: number
  overtime_pay: number; unpaid_deduction: number; pension: number; health: number; care: number
  employment: number; tax: number; net: number; confirmed: boolean
}

export const num = (value: number) => value.toLocaleString('ko-KR')
export const won = (value: number) => `${num(value)}원`

export async function api<T = unknown>(path: string, method = 'GET', body?: unknown): Promise<T> {
  const token = sessionStorage.getItem('token')
  const res = await fetch(`/api${path}`, {
    method,
    headers: {
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (res.status === 401 && token) {
    sessionStorage.clear()
    location.reload()
  }
  const data = res.status === 204 ? null : await res.json().catch(() => null)
  if (!res.ok) throw new Error(typeof data?.detail === 'string' ? data.detail : '입력값을 확인해 주세요.')
  return data as T
}

export function useLoad<T>(path: string, initial: T) {
  const [data, setData] = useState<T>(initial)
  const [error, setError] = useState('')
  const [version, setVersion] = useState(0)
  useEffect(() => {
    let alive = true
    api<T>(path).then(
      d => { if (alive) { setData(d); setError('') } },
      e => { if (alive) setError(e.message) },
    )
    return () => { alive = false }
  }, [path, version])
  const reload = useCallback(() => setVersion(v => v + 1), [])
  return { data, error, reload }
}

export type CalendarEvent = {
  id: number | null; title: string; start: string; end: string; time: string; owner: string; shared: boolean
  category: 'meeting' | 'delivery' | 'production' | 'etc' | 'leave' | 'pay'; editable: boolean
}
export const CATEGORY = { meeting: '회의', delivery: '납품', production: '생산·재고', etc: '기타', leave: '휴가', pay: '급여' }

/** 이 컴퓨터 시간 기준의 YYYY-MM-DD */
export const ymd = (d = new Date()) => new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 10)
