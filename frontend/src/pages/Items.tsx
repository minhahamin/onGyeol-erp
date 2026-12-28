import { useState, type FormEvent } from 'react'
import { useLoad, type Item, type Partner } from '../api'
import { Card, ErrorText, Table, useAction } from '../ui'

const blank = { code: '', name: '', kind: 'material', unit: '개', price: '', safety_stock: '0', lead_days: '7', moq: '1', supplier_id: '', active: true }

export default function Items() {
  const items = useLoad<Item[]>('/items', [])
  const partners = useLoad<Partner[]>('/partners', [])
  const action = useAction(items.reload)
  const [form, setForm] = useState(blank)
  const [editing, setEditing] = useState<number | null>(null)
  const material = form.kind === 'material'
  const clear = () => { setForm(blank); setEditing(null) }
  const field = (key: keyof typeof blank) => ({
    value: String(form[key]),
    onChange: (e: { target: { value: string } }) => setForm({ ...form, [key]: e.target.value }),
  })
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const body = {
      ...form, price: Number(form.price), safety_stock: Number(form.safety_stock), lead_days: Number(form.lead_days),
      moq: Number(form.moq), supplier_id: material && form.supplier_id ? Number(form.supplier_id) : null,
    }
    if (await action.run(editing ? `/items/${editing}` : '/items', body, editing ? 'PUT' : 'POST')) clear()
  }
  const edit = (i: Item) => {
    setEditing(i.id)
    setForm({ code: i.code, name: i.name, kind: i.kind, unit: i.unit, price: String(i.price), safety_stock: String(i.safety_stock),
      lead_days: String(i.lead_days), moq: String(i.moq), supplier_id: String(i.supplier_id ?? ''), active: i.active })
    scrollTo(0, 0)
  }
  return (
    <>
      <Card title={editing ? '품목 수정' : '품목 등록'}>
        <form className="row" onSubmit={submit}>
          <label>구분<select {...field('kind')} disabled={!!editing}><option value="material">자재</option><option value="product">완제품</option></select></label>
          <label>품목 코드<input required maxLength={20} {...field('code')} /></label>
          <label>품목명<input required maxLength={40} {...field('name')} /></label>
          <label>단위<input required maxLength={8} {...field('unit')} /></label>
          <label>{material ? '기준 매입가' : '판매가'}<input type="number" required min={0} max={100000000} {...field('price')} /></label>
          <label>안전재고<input type="number" required min={0} {...field('safety_stock')} /></label>
          {material && (
            <>
              <label>공급처<select {...field('supplier_id')}>
                <option value="">없음</option>
                {partners.data.filter(p => p.kind === 'supplier').map(p => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select></label>
              <label>납기(일)<input type="number" required min={0} max={365} {...field('lead_days')} /></label>
              <label>최소 발주량<input type="number" required min={1} {...field('moq')} /></label>
            </>
          )}
          <label className="check"><input type="checkbox" checked={form.active} onChange={e => setForm({ ...form, active: e.target.checked })} />사용</label>
          <button disabled={action.busy}>{editing ? '저장' : '등록'}</button>
          {editing && <button type="button" className="ghost" onClick={clear}>취소</button>}
        </form>
        <p className="muted">재고 수량은 여기서 바꾸지 않습니다. 입고·생산·재고 조정으로만 바뀝니다.</p>
        <ErrorText>{action.error}</ErrorText>
      </Card>
      <Card title={`품목 ${items.data.length}개`}>
        <ErrorText>{items.error}</ErrorText>
        <Table csv="품목" columns={['코드', '품목', '구분', '단위', '단가', '안전재고', '공급처', '상태']}
          rows={items.data.map(i => [i.code, i.name, i.kind === 'product' ? '완제품' : '자재', i.unit, i.price, i.safety_stock, i.supplier ?? '-', i.active ? '사용' : '중지'])}
          actions={n => <button className="small ghost" onClick={() => edit(items.data[n])}>수정</button>} />
      </Card>
    </>
  )
}
