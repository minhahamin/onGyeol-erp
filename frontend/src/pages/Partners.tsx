import { useState, type FormEvent } from 'react'
import { useLoad, type Partner, type Role } from '../api'
import { Card, ErrorText, Table, useAction } from '../ui'

export default function Partners({ role }: { role: Role }) {
  const kinds = (['customer', 'supplier'] as const).filter(k => role === 'admin' || (k === 'customer' ? role === 'sales' : role === 'scm'))
  const [kind, setKind] = useState<Partner['kind']>(kinds[0])
  const blank = { name: '', contact: '', phone: '', memo: '', active: true }
  const [form, setForm] = useState(blank)
  const [editing, setEditing] = useState<number | null>(null)
  const partners = useLoad<Partner[]>('/partners', [])
  const action = useAction(partners.reload)
  const label = kind === 'customer' ? '거래처' : '공급처'
  const rows = partners.data.filter(p => p.kind === kind)

  const clear = () => { setForm(blank); setEditing(null) }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const ok = await action.run(editing ? `/partners/${editing}` : '/partners', { ...form, kind }, editing ? 'PUT' : 'POST')
    if (ok) clear()
  }
  return (
    <>
      {kinds.length > 1 && (
        <div className="toolbar">
          <div className="tabs" role="tablist">
            {kinds.map(k => <button key={k} role="tab" aria-selected={kind === k} onClick={() => { setKind(k); clear() }}>{k === 'customer' ? '판매 거래처' : '공급처'}</button>)}
          </div>
        </div>
      )}
      <Card title={editing ? `${label} 수정` : `${label} 등록`}>
        <form className="row" onSubmit={submit}>
          <label>상호<input required maxLength={40} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></label>
          <label>담당자<input maxLength={30} value={form.contact} onChange={e => setForm({ ...form, contact: e.target.value })} /></label>
          <label>연락처<input type="tel" maxLength={30} value={form.phone} onChange={e => setForm({ ...form, phone: e.target.value })} /></label>
          <label className="grow">메모<input maxLength={100} value={form.memo} onChange={e => setForm({ ...form, memo: e.target.value })} /></label>
          <label className="check"><input type="checkbox" checked={form.active} onChange={e => setForm({ ...form, active: e.target.checked })} />거래 중</label>
          <button disabled={action.busy}>{editing ? '저장' : '등록'}</button>
          {editing && <button type="button" className="ghost" onClick={clear}>취소</button>}
        </form>
        <ErrorText>{action.error}</ErrorText>
      </Card>
      <Card title={`${label} ${rows.length}곳`}>
        <ErrorText>{partners.error}</ErrorText>
        <Table key={kind} csv={label} columns={['상호', '담당자', '연락처', '메모', '상태']}
          rows={rows.map(p => [p.name, p.contact || '-', p.phone || '-', p.memo || '-', p.active ? '거래 중' : '중지'])}
          actions={i => {
            const p = rows[i]
            return <button className="small ghost" onClick={() => { setEditing(p.id); setForm({ name: p.name, contact: p.contact, phone: p.phone, memo: p.memo, active: p.active }); scrollTo(0, 0) }}>수정</button>
          }} />
      </Card>
    </>
  )
}
