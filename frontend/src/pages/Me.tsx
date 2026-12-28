import { useState, type FormEvent } from 'react'
import { useLoad, type Leave, type Payslip } from '../api'
import { Card, ErrorText, Table, useAction } from '../ui'
import { LEAVE_KIND, LEAVE_STATUS, PAY_COLUMNS, payRow } from './Hr'

type Mine = {
  name: string; team: string; position: string; leave_total: number; leave_used: number
  clock_in: string | null; clock_out: string | null; leaves: Leave[]; payslips: Payslip[]
}

export default function Me() {
  const { data, error, reload } = useLoad<Mine | null>('/me/hr', null)
  const action = useAction(reload)
  const [form, setForm] = useState({ start: '', end: '', kind: 'annual', reason: '' })
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (await action.run('/me/leaves', form)) setForm({ start: '', end: '', kind: 'annual', reason: '' })
  }
  if (!data) return <ErrorText>{error}</ErrorText>
  const time = (v: string | null) => v?.slice(11, 16) ?? '-'
  return (
    <>
      <ErrorText>{action.error}</ErrorText>
      <Card title={`${data.name} · ${data.team} ${data.position}`}>
        <p>오늘 출근 <b>{time(data.clock_in)}</b> · 퇴근 <b>{time(data.clock_out)}</b></p>
        <button disabled={action.busy || !!data.clock_out} onClick={() => action.run('/me/clock')}>
          {data.clock_out ? '오늘 근무 종료' : data.clock_in ? '퇴근하기' : '출근하기'}
        </button>
      </Card>
      <Card title={`휴가 (연차 ${data.leave_total - data.leave_used}일 남음)`}>
        <form className="row" onSubmit={submit}>
          <label>시작<input type="date" required value={form.start} onChange={e => setForm({ ...form, start: e.target.value })} /></label>
          <label>종료<input type="date" required min={form.start} value={form.end} onChange={e => setForm({ ...form, end: e.target.value })} /></label>
          <label>구분
            <select value={form.kind} onChange={e => setForm({ ...form, kind: e.target.value })}>
              <option value="annual">연차</option><option value="unpaid">무급</option>
            </select>
          </label>
          <label>사유<input required minLength={2} maxLength={100} value={form.reason} onChange={e => setForm({ ...form, reason: e.target.value })} /></label>
          <button disabled={action.busy}>신청</button>
        </form>
        <Table columns={['구분', '기간', '일수', '사유', '상태']}
          rows={data.leaves.map(l => [LEAVE_KIND[l.kind], `${l.start} ~ ${l.end}`, l.days, l.reason, LEAVE_STATUS[l.status]])} />
      </Card>
      <Card title="급여 명세서">
        <Table csv="급여명세" columns={['월', ...PAY_COLUMNS]} rows={data.payslips.map(p => [p.month, ...payRow(p)])} empty="확정된 명세서가 없습니다." />
      </Card>
    </>
  )
}
