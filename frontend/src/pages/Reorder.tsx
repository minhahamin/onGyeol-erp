import { useState } from 'react'
import { num, useLoad, won } from '../api'
import { Badge, Card, ErrorText, useAction, usePaging } from '../ui'

type Suggestion = {
  item_id: number; name: string; unit: string; supplier: string; supplier_id: number
  qty: number; amount: number; urgent: boolean; days_left: number | null; why: string
}

export default function Reorder() {
  const { data, error, reload } = useLoad<Suggestion[] | null>('/reorder', null)
  const [qty, setQty] = useState<Record<number, string>>({})
  const action = useAction(reload)
  const list = usePaging(data ?? [], 5)
  return (
    <Card title="발주 추천">
      <p className="muted">최근 90일 자재 사용량, 납기, 입고 예정, 미출고 수주(BOM 환산)로 계산합니다. 수량은 고쳐서 발주할 수 있습니다.</p>
      <ErrorText>{error || action.error}</ErrorText>
      {data?.length === 0 && <p className="muted">지금 발주할 자재는 없습니다.</p>}
      {list.shown.map(s => {
        const value = qty[s.item_id] ?? String(s.qty)
        const count = Number(value)
        return (
          <div className="suggest" key={s.item_id}>
            <div>
              <h3>{s.name} {s.urgent && <Badge tone="red">⚠ 납기 전 소진 위험</Badge>}</h3>
              <p>{s.why}</p>
              <p className="muted">
                {s.supplier} · {s.days_left === null ? '사용 이력 없음' : `현재고로 약 ${s.days_left}일`} · 추천 {num(s.qty)}{s.unit} ({won(s.amount)})
              </p>
            </div>
            <div className="suggest-act">
              <label>수량<input type="number" min={1} max={100000} value={value}
                onChange={e => setQty({ ...qty, [s.item_id]: e.target.value })} /></label>
              <button disabled={action.busy || !Number.isInteger(count) || count < 1}
                onClick={() => action.run('/orders/purchase', { partner_id: s.supplier_id, lines: [{ item_id: s.item_id, qty: count }] })}>
                발주
              </button>
            </div>
          </div>
        )
      })}
      {list.pager}
    </Card>
  )
}
