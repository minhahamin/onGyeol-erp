import { useState, type FormEvent } from 'react'
import { useLoad, won, type Item, type Order, type Partner, type Role } from '../api'
import { Badge, Card, ErrorText, Table, useAction } from '../ui'

export default function Orders({ kind, role }: { kind: 'sale' | 'purchase'; role: Role }) {
  const sale = kind === 'sale'
  const label = sale ? '수주' : '발주'
  const orders = useLoad<Order[]>(`/orders?kind=${kind}`, [])
  const items = useLoad<Item[]>('/items', [])
  const partners = useLoad<Partner[]>('/partners', [])
  const action = useAction(() => { orders.reload(); items.reload() })
  const [partner, setPartner] = useState('')
  const [item, setItem] = useState('')
  const [qty, setQty] = useState('')

  const choices = items.data.filter(i => i.active && i.kind === (sale ? 'product' : 'material'))
  const selected = choices.find(i => i.id === Number(item))
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (await action.run(`/orders/${kind}`, { partner_id: Number(partner), lines: [{ item_id: Number(item), qty: Number(qty) }] }))
      setQty('')
  }
  const status = (o: Order) =>
    o.status === 'pending' ? <Badge tone="amber">승인 대기</Badge>
      : o.status === 'ordered' ? <Badge tone="blue">{sale ? '출고 대기' : '입고 대기'}</Badge>
        : o.status === 'cancelled' ? <Badge tone="gray">취소</Badge>
          : o.paid_on ? <Badge tone="green">{sale ? '수금 완료' : '지급 완료'}</Badge>
            : <Badge tone="amber">{sale ? '미수금' : '미지급'}</Badge>

  return (
    <>
      <Card title={`${label} 등록`}>
        <form className="row" onSubmit={submit}>
          <label>{sale ? '거래처' : '공급처'}
            <select required value={partner} onChange={e => setPartner(e.target.value)}>
              <option value="">선택</option>
              {partners.data.filter(p => p.active && p.kind === (sale ? 'customer' : 'supplier')).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </label>
          <label>{sale ? '제품' : '자재'}
            <select required value={item} onChange={e => {
              setItem(e.target.value)
              const next = choices.find(i => i.id === Number(e.target.value))
              if (!sale && next?.supplier_id) setPartner(String(next.supplier_id))
            }}>
              <option value="">선택</option>
              {choices.map(i => <option key={i.id} value={i.id}>{i.name} (재고 {i.stock}{i.unit})</option>)}
            </select>
          </label>
          <label>수량<input type="number" required min={1} max={100000} value={qty} onChange={e => setQty(e.target.value)} /></label>
          <button disabled={action.busy}>{label} 등록</button>
          {selected && Number(qty) > 0 && <span className="muted">{won(selected.price * Number(qty))}</span>}
        </form>
        {!sale && <p className="muted">100만원 이상 발주는 관리자 승인 후 입고할 수 있습니다.</p>}
        <ErrorText>{action.error}</ErrorText>
      </Card>
      <Card title={`${label} 내역`}>
        <ErrorText>{orders.error}</ErrorText>
        <Table csv={`${label}내역`} csvOnly={1}
          columns={['번호', '일자', sale ? '거래처' : '공급처', '품목', '금액', '상태']}
          rows={orders.data.map(o => [`#${o.id}`, o.ordered_on.slice(2), o.partner,
            o.lines.map(l => `${l.item} ${l.qty}${l.unit}`).join(', '), o.total,
            o.status === 'done' ? (o.paid_on ? '완료' : sale ? '미수' : '미지급') : o.status === 'ordered' ? '대기' : o.status === 'pending' ? '승인 대기' : '취소'])}
          actions={i => {
            const o = orders.data[i]
            const button = (name: string, path: string, secondary = false) =>
              <button className={secondary ? 'small ghost' : 'small'} disabled={action.busy} onClick={() => action.run(`/orders/${o.id}/${path}`)}>{name}</button>
            return (
              <>
                {status(o)}
                <span className="btns">
                  {o.status === 'pending' && role === 'admin' && button('승인', 'approve')}
                  {o.status === 'ordered' && button(sale ? '출고' : '입고', 'complete')}
                  {(o.status === 'pending' || o.status === 'ordered') && button('취소', 'cancel', true)}
                  {o.status === 'done' && !o.paid_on && button(sale ? '수금 처리' : '지급 처리', 'pay')}
                </span>
              </>
            )
          }} />
      </Card>
    </>
  )
}
