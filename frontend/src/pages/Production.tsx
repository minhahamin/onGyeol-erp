import { useState, type FormEvent } from 'react'
import { useLoad } from '../api'
import { Badge, Card, ErrorText, useAction, usePaging } from '../ui'

type Work = {
  id: number; product: string; qty: number; status: 'planned' | 'done' | 'cancelled'; planned_on: string
  needs: { name: string; unit: string; need: number; stock: number }[]
}
type Bom = { id: number; name: string }

export default function Production() {
  const works = useLoad<Work[]>('/works', [])
  const boms = useLoad<Bom[]>('/boms', [])
  const action = useAction(works.reload)
  const [product, setProduct] = useState('')
  const [qty, setQty] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (await action.run('/works', { product_id: Number(product), qty: Number(qty) })) setQty('')
  }
  const list = usePaging(works.data, 5)
  return (
    <>
      <Card title="작업지시">
        <form className="row" onSubmit={submit}>
          <label>제품
            <select required value={product} onChange={e => setProduct(e.target.value)}>
              <option value="">선택</option>
              {boms.data.map(b => <option key={b.id} value={b.id}>{b.name}</option>)}
            </select>
          </label>
          <label>수량<input type="number" required min={1} max={10000} value={qty} onChange={e => setQty(e.target.value)} /></label>
          <button disabled={action.busy}>지시 등록</button>
        </form>
        <ErrorText>{action.error || works.error}</ErrorText>
        {list.shown.map(w => (
          <div className="suggest" key={w.id}>
            <div>
              <h3>{w.product} {w.qty}개 {w.status === 'planned' ? <Badge tone="amber">대기</Badge> : w.status === 'done' ? <Badge tone="green">완료</Badge> : <Badge tone="gray">취소</Badge>}</h3>
              <p className="muted">{w.planned_on}</p>
              {w.status === 'planned' && (
                <p className="needs">
                  {w.needs.map(n => <span key={n.name} className={n.stock < n.need ? 'short' : ''}>{n.name} {n.need}{n.unit} / 재고 {n.stock}{n.stock < n.need ? ' (부족)' : ''}</span>)}
                </p>
              )}
            </div>
            {w.status === 'planned' && (
              <div className="suggest-act">
                <button disabled={action.busy} onClick={() => action.run(`/works/${w.id}/complete`)}>생산 완료</button>
                <button className="ghost" disabled={action.busy} onClick={() => action.run(`/works/${w.id}/cancel`)}>취소</button>
              </div>
            )}
          </div>
        ))}
        {list.pager}
      </Card>
    </>
  )
}
