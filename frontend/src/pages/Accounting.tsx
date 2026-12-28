import { useState, type FormEvent } from 'react'
import { num, useLoad, won, ymd, type Role } from '../api'
import { confirmToast, toast } from '../toast'
import { Badge, Card, ErrorText, Table, useAction } from '../ui'

type Row = { code: string; name: string; amount: number }
type Statements = {
  revenue: Row[]; expenses: Row[]; net_income: number; assets: Row[]; liabilities: Row[]; equity: Row[]; closed: boolean
}
type Journal = { id: number; day: string; memo: string; auto: boolean; by: string; reversed: boolean; lines: { account: string; debit: number; credit: number }[] }

const sum = (rows: Row[]) => rows.reduce((total, r) => total + r.amount, 0)

function Section({ title, rows }: { title: string; rows: Row[] }) {
  return (
    <>
      <tr className="section"><th>{title}</th><th className="num">{num(sum(rows))}</th></tr>
      {rows.map(r => <tr key={r.name}><td>{r.name}</td><td className="num">{num(r.amount)}</td></tr>)}
    </>
  )
}

export default function Accounting({ role }: { role: Role }) {
  const [tab, setTab] = useState<'report' | 'journal'>('report')
  const [month, setMonth] = useState(ymd().slice(0, 7))
  const report = useLoad<Statements | null>(`/accounting/statements?month=${month}`, null)
  const journals = useLoad<Journal[]>(`/accounting/journals?month=${month}`, [])
  const accounts = useLoad<{ code: string; name: string }[]>('/accounting/accounts', [])
  const action = useAction(() => { report.reload(); journals.reload() })
  const [form, setForm] = useState({ day: ymd(), account: '830', amount: '', memo: '' })
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (await action.run('/accounting/expenses', { ...form, amount: Number(form.amount) })) setForm({ ...form, amount: '', memo: '' })
  }
  const data = report.data
  return (
    <>
      <div className="toolbar">
        <div className="tabs" role="tablist">
          <button role="tab" aria-selected={tab === 'report'} onClick={() => setTab('report')}>재무제표</button>
          <button role="tab" aria-selected={tab === 'journal'} onClick={() => setTab('journal')}>전표</button>
        </div>
        <input type="month" aria-label="조회 월" value={month} max={ymd().slice(0, 7)} onChange={e => e.target.value && setMonth(e.target.value)} />
        {data?.closed && <Badge tone="green">마감 완료</Badge>}
        {data && !data.closed && role === 'admin' && month < ymd().slice(0, 7) && (
          <button className="ghost" disabled={action.busy}
            onClick={async () => {
              if (await confirmToast(`${month}을 마감할까요? 마감한 달에는 전표를 쓸 수 없고 되돌릴 수 없습니다.`)
                && await action.run(`/accounting/close?month=${month}`)) toast.success(`${month}을 마감했습니다.`)
            }}>
            월 마감
          </button>
        )}
      </div>
      <ErrorText>{action.error || report.error}</ErrorText>

      {tab === 'report' && data && (
        <>
          <div className="stats">
            {([['수익', sum(data.revenue)], ['비용', sum(data.expenses)], ['당기순이익', data.net_income], ['자산 총계', sum(data.assets)]] as const).map(([label, value]) => (
              <div className="stat" key={label}><span className="stat-label">{label}</span><b className={value < 0 ? 'down' : ''}>{won(value)}</b></div>
            ))}
          </div>
          <div className="grid">
            <Card title="손익계산서" aside={<span className="muted">{month} 한 달</span>}>
              <table className="statement"><tbody>
                <Section title="수익" rows={data.revenue} />
                <Section title="비용" rows={data.expenses} />
                <tr className="total"><th>당기순이익</th><th className="num">{num(data.net_income)}</th></tr>
              </tbody></table>
            </Card>
            <Card title="재무상태표" aside={<span className="muted">{month} 말 누계</span>}>
              <table className="statement"><tbody>
                <Section title="자산" rows={data.assets} />
                <Section title="부채" rows={data.liabilities} />
                <Section title="자본" rows={data.equity} />
                <tr className="total"><th>부채와 자본 총계</th><th className="num">{num(sum(data.liabilities) + sum(data.equity))}</th></tr>
              </tbody></table>
            </Card>
          </div>
          <p className="muted">부가세와 감가상각을 다루지 않는 데모 장부입니다. 매출원가는 BOM 자재비(표준원가)로 계산합니다.</p>
        </>
      )}

      {tab === 'journal' && (
        <>
          <Card title="지급 전표 입력">
            <form className="row" onSubmit={submit}>
              <label>일자<input type="date" required max={ymd()} value={form.day} onChange={e => setForm({ ...form, day: e.target.value })} /></label>
              <label>계정<select value={form.account} onChange={e => setForm({ ...form, account: e.target.value })}>
                {accounts.data.map(a => <option key={a.code} value={a.code}>{a.name}</option>)}
              </select></label>
              <label>금액<input type="number" required min={1} max={1000000000} value={form.amount} onChange={e => setForm({ ...form, amount: e.target.value })} /></label>
              <label className="grow">적요<input required minLength={2} maxLength={100} value={form.memo} onChange={e => setForm({ ...form, memo: e.target.value })} /></label>
              <button disabled={action.busy}>전표 작성</button>
            </form>
            <p className="muted">현금으로 지급한 비용과 예수금 납부만 직접 입력합니다. 매출·매입·급여 전표는 업무 처리 때 자동으로 만들어집니다.</p>
          </Card>
          <Card title={`전표 ${journals.data.length}건`}>
            <ErrorText>{journals.error}</ErrorText>
            <Table key={month} csv={`전표_${month}`} columns={['일자', '적요', '차변', '대변', '금액', '작성']}
              rows={journals.data.map(j => [
                j.day.slice(5), j.memo,
                j.lines.filter(l => l.debit).map(l => l.account).join(', '),
                j.lines.filter(l => l.credit).map(l => l.account).join(', '),
                j.lines.reduce((t, l) => t + l.debit, 0), j.auto ? '자동' : j.by,
              ])}
              actions={i => {
                const j = journals.data[i]
                return j.reversed ? <Badge tone="gray">취소됨</Badge> : j.auto ? null : <button className="small ghost" disabled={action.busy}
                  onClick={async () => {
                    if (await confirmToast('반대 전표를 작성해 취소할까요?')
                      && await action.run(`/accounting/journals/${j.id}/reverse`)) toast.success('전표를 취소했습니다.')
                  }}>취소</button>
              }} />
          </Card>
        </>
      )}
    </>
  )
}
