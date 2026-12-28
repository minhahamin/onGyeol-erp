import { useState } from 'react'
import { useLoad, type Leave, type Payslip } from '../api'
import { Badge, Card, ErrorText, Table, useAction } from '../ui'

type Employee = { id: number; name: string; team: string; position: string; joined_on: string; base_salary: number; leave_left: number; overtime: number; today: string }
export const LEAVE_KIND = { annual: '연차', unpaid: '무급' }
export const LEAVE_STATUS = { pending: '대기', approved: '승인', rejected: '반려' }
export const PAY_COLUMNS = ['기본급', '연장(h)', '연장수당', '무급공제', '국민연금', '건강', '장기요양', '고용', '소득세', '실수령']
export const payRow = (p: Payslip) => [p.base, p.overtime_hours, p.overtime_pay, p.unpaid_deduction, p.pension, p.health, p.care, p.employment, p.tax, p.net]

const thisMonth = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
}

export default function Hr() {
  const employees = useLoad<Employee[]>('/employees', [])
  const leaves = useLoad<Leave[]>('/leaves', [])
  const [month, setMonth] = useState(thisMonth)
  const slips = useLoad<Payslip[]>(`/payroll?month=${month}`, [])
  const action = useAction(() => { leaves.reload(); slips.reload(); employees.reload() })
  const confirmed = slips.data.some(s => s.confirmed)
  return (
    <>
      <ErrorText>{action.error || employees.error}</ErrorText>
      <Card title="직원">
        <Table csv="직원" columns={['이름', '부서', '직급', '입사일', '기본급', '남은 연차', '이번 달 연장(h)', '오늘']}
          rows={employees.data.map(e => [e.name, e.team, e.position, e.joined_on, e.base_salary, e.leave_left, e.overtime, e.today])} />
      </Card>
      <Card title="휴가 결재">
        <Table columns={['이름', '구분', '기간', '일수', '사유', '상태']}
          rows={leaves.data.map(l => [l.name, LEAVE_KIND[l.kind], `${l.start} ~ ${l.end}`, l.days, l.reason, LEAVE_STATUS[l.status]])}
          actions={i => {
            const l = leaves.data[i]
            return l.status === 'pending' ? (
              <span className="btns">
                <button className="small" disabled={action.busy} onClick={() => action.run(`/leaves/${l.id}/approve`)}>승인</button>
                <button className="small ghost" disabled={action.busy} onClick={() => action.run(`/leaves/${l.id}/reject`)}>반려</button>
              </span>
            ) : null
          }} />
      </Card>
      <Card title="급여" aside={confirmed ? <Badge tone="green">확정</Badge> : slips.data.length ? <Badge tone="amber">미확정</Badge> : null}>
        <div className="row">
          <label>귀속 월<input type="month" value={month} max={thisMonth()} onChange={e => e.target.value && setMonth(e.target.value)} /></label>
          <button disabled={action.busy || confirmed} onClick={() => action.run(`/payroll/calculate?month=${month}`)}>급여 계산</button>
          <button className="ghost" disabled={action.busy || confirmed || !slips.data.length} onClick={() => action.run(`/payroll/confirm?month=${month}`)}>확정(수정 불가)</button>
        </div>
        <p className="muted">공제율은 데모용 간이 계산입니다. 확정하면 직원이 명세서를 볼 수 있고 다시 계산할 수 없습니다.</p>
        <Table key={month} csv={`급여_${month}`} columns={['이름', ...PAY_COLUMNS]} rows={slips.data.map(p => [p.name, ...payRow(p)])} empty="계산한 급여가 없습니다." />
      </Card>
    </>
  )
}
