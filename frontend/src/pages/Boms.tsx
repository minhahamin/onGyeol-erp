import { useState, type FormEvent } from 'react'
import { useLoad, won, type Item } from '../api'
import { Icon } from '../icons'
import { Card, ErrorText, Table, useAction } from '../ui'

type Bom = { id: number; name: string; price: number; material_cost: number; lines: { material_id: number; name: string; qty: number; unit: string }[] }
type Draft = { material_id: string; qty: string }

export default function Boms() {
  const boms = useLoad<Bom[]>('/boms', [])
  const items = useLoad<Item[]>('/items', [])
  const [product, setProduct] = useState<Bom | null>(null)
  const [lines, setLines] = useState<Draft[]>([])
  const [saved, setSaved] = useState(false)
  const action = useAction(() => { setSaved(true); boms.reload() })
  const materials = items.data.filter(i => i.kind === 'material')
  const cost = lines.reduce((t, l) => t + (materials.find(m => m.id === Number(l.material_id))?.price ?? 0) * Number(l.qty), 0)

  const edit = (bom: Bom) => {
    setProduct(bom); setSaved(false)
    setLines(bom.lines.map(l => ({ material_id: String(l.material_id), qty: String(l.qty) })))
    scrollTo(0, 0)
  }
  const change = (index: number, patch: Partial<Draft>) => { setSaved(false); setLines(lines.map((l, i) => i === index ? { ...l, ...patch } : l)) }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    action.run(`/boms/${product!.id}`, { lines: lines.map(l => ({ material_id: Number(l.material_id), qty: Number(l.qty) })) }, 'PUT')
  }
  return (
    <>
      {product && (
        <Card title={`${product.name} BOM 편집`} aside={<button className="ghost small" onClick={() => setProduct(null)}>닫기</button>}>
          <form className="stack" onSubmit={submit}>
            {lines.map((line, i) => (
              <div className="row" key={i}>
                <label className="grow">자재<select required value={line.material_id} onChange={e => change(i, { material_id: e.target.value })}>
                  <option value="">선택</option>
                  {materials.map(m => <option key={m.id} value={m.id}>{m.name} ({won(m.price)}/{m.unit})</option>)}
                </select></label>
                <label>소요량<input type="number" required min={1} max={10000} value={line.qty} onChange={e => change(i, { qty: e.target.value })} /></label>
                <button type="button" className="icon" aria-label="자재 빼기" onClick={() => { setSaved(false); setLines(lines.filter((_, j) => j !== i)) }}><Icon name="trash" /></button>
              </div>
            ))}
            <p>자재비 <b>{won(cost)}</b> <span className="muted">판매가의 {product.price ? Math.round((cost / product.price) * 100) : 0}%</span></p>
            <div className="row">
              <button type="button" className="ghost" onClick={() => setLines([...lines, { material_id: '', qty: '1' }])}><Icon name="plus" size={16} />자재 추가</button>
              <button disabled={action.busy}>BOM 저장</button>
              {saved && <span className="ok">저장했습니다.</span>}
            </div>
            <ErrorText>{action.error}</ErrorText>
          </form>
        </Card>
      )}
      <Card title="제품별 BOM (1개당 자재)">
        <ErrorText>{boms.error}</ErrorText>
        <Table columns={['제품', '자재 구성', '판매가', '자재비', '자재비율']}
          rows={boms.data.map(b => [b.name, b.lines.map(l => `${l.name} ${l.qty}${l.unit}`).join(', ') || '등록 안 됨', b.price, b.material_cost, b.price ? `${Math.round((b.material_cost / b.price) * 100)}%` : '-'])}
          actions={i => <button className="small ghost" onClick={() => edit(boms.data[i])}>편집</button>} />
        <p className="muted">새 제품은 품목관리에서 완제품으로 등록하면 여기에 나타납니다. 저장한 구성은 아직 완료하지 않은 작업지시에도 적용됩니다.</p>
      </Card>
    </>
  )
}
