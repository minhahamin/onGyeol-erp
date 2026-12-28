import { useState, type FormEvent } from 'react'
import { useLoad, type Item, type Role } from '../api'
import { Card, ErrorText, Table, useAction } from '../ui'

type Move = { id: number; item: string; unit: string; qty: number; reason: string; ref: string; at: string }
const REASON: Record<string, string> = { opening: '기초', purchase: '입고', sale: '출고', produce: '생산', consume: '자재 투입', adjust: '조정' }

export default function Inventory({ role }: { role: Role }) {
  const items = useLoad<Item[]>('/items', [])
  const [selected, setSelected] = useState('')
  const moves = useLoad<Move[]>(selected ? `/moves?item_id=${selected}` : '/moves', [])
  const action = useAction(() => { items.reload(); moves.reload() })
  const [qty, setQty] = useState('')
  const [note, setNote] = useState('')
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (await action.run(`/items/${selected}/adjust`, { qty: Number(qty), note })) { setQty(''); setNote('') }
  }
  return (
    <>
      <Card title="재고 현황">
        <ErrorText>{items.error}</ErrorText>
        <Table csv="재고현황" columns={['코드', '품목', '구분', '재고', '단위', '안전재고', '상태']}
          rows={items.data.map(i => [i.code, i.name, i.kind === 'product' ? '완제품' : '자재', i.stock, i.unit, i.safety_stock, i.stock < i.safety_stock ? '⚠ 미달' : '정상'])} />
      </Card>
      <Card title="입출고 이력 (최근 100건)">
        <form className="row" onSubmit={submit}>
          <label>품목
            <select value={selected} onChange={e => setSelected(e.target.value)}>
              <option value="">전체</option>
              {items.data.map(i => <option key={i.id} value={i.id}>{i.name}</option>)}
            </select>
          </label>
          {selected && role !== 'sales' && (
            <>
              <label>조정 수량(±)<input type="number" required value={qty} onChange={e => setQty(e.target.value)} /></label>
              <label>사유<input required minLength={2} maxLength={100} value={note} onChange={e => setNote(e.target.value)} /></label>
              <button disabled={action.busy}>재고 조정</button>
            </>
          )}
        </form>
        <ErrorText>{action.error || moves.error}</ErrorText>
        <Table key={selected} csv="입출고이력" columns={['일시', '품목', '구분', '수량', '참조']}
          rows={moves.data.map(m => [m.at.slice(0, 16).replace('T', ' '), m.item, REASON[m.reason] ?? m.reason, m.qty, m.ref || '-'])} />
      </Card>
    </>
  )
}
