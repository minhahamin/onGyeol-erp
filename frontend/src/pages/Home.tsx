import { Link } from 'react-router-dom'
import { CATEGORY, num, useLoad, won, type CalendarEvent } from '../api'
import { BarChart, type Point } from '../charts'
import { Icon, type IconName } from '../icons'
import { Badge, Card, ErrorText, Table, usePaging } from '../ui'

type Summary = {
  cards: { label: string; value: number; money?: boolean; previous?: number }[]
  months: Point[]
  low_stock: { name: string; stock: number; safety: number; unit: string }[]
  alerts: { level: 'warn' | 'info'; title: string; text: string }[]
  upcoming: CalendarEvent[]
}

const STAT_ICON: Record<string, IconName> = {
  '이번 달 매출': 'won', '이번 달 손익': 'ledger', '미수금': 'wallet', '미지급금': 'wallet', '출고 대기 수주': 'truck',
  '승인 대기 발주': 'check', '발주 추천 자재': 'bulb', '결재 대기 휴가': 'people',
}

export function Dashboard() {
  const { data, error } = useLoad<Summary | null>('/dashboard', null)
  const alerts = usePaging(data?.alerts ?? [], 5)
  const upcoming = usePaging(data?.upcoming ?? [], 5)
  if (!data) return <ErrorText>{error}</ErrorText>
  return (
    <>
      <div className="stats">
        {data.cards.map(c => {
          const change = c.previous ? Math.round((c.value / c.previous - 1) * 100) : null
          return (
            <div className="stat" key={c.label}>
              <span className="stat-icon"><Icon name={STAT_ICON[c.label] ?? 'grid'} /></span>
              <span className="stat-label">{c.label}</span>
              <b>{c.money ? won(c.value) : <>{num(c.value)}<em>건</em></>}</b>
              {change !== null && <small className={change >= 0 ? 'up' : 'down'}>{change >= 0 ? '▲' : '▼'} {Math.abs(change)}% <i>지난달 전체 대비</i></small>}
            </div>
          )
        })}
      </div>
      <div className="dash">
        <div>
          {data.months.length > 0 && (
            <Card title="월별 매출" aside={<span className="muted">최근 6개월 · 출고 기준</span>}>
              <BarChart data={data.months.map(m => ({ ...m, label: `${Number(m.label.slice(5))}월` }))} label="월별 매출" />
              <details><summary>표로 보기</summary><Table columns={['월', '매출']} rows={data.months.map(m => [m.label, m.value])} csv="월별매출" /></details>
            </Card>
          )}
          {data.alerts.length > 0 && (
            <Card title="확인이 필요한 징후">
              <ul className="list">
                {alerts.shown.map((a, i) => (
                  <li key={i}><Badge tone={a.level === 'warn' ? 'amber' : 'blue'}>{a.title}</Badge><span>{a.text}</span></li>
                ))}
              </ul>
              {alerts.pager}
            </Card>
          )}
        </div>
        <div>
          <Card title="다가오는 일정" aside={<Link to="/calendar">전체 보기</Link>}>
            {data.upcoming.length ? (
              <ul className="list">
                {upcoming.shown.map((e, i) => (
                  <li key={i} className="agenda">
                    <time><b>{Number(e.start.slice(8))}</b>{Number(e.start.slice(5, 7))}월</time>
                    <span>{e.title}<small><i className={`dot ${e.category}`} />{CATEGORY[e.category]} {e.time}</small></span>
                  </li>
                ))}
              </ul>
            ) : <p className="muted">2주 안에 일정이 없습니다.</p>}
            {upcoming.pager}
          </Card>
          {data.low_stock.length > 0 && (
            <Card title="안전재고 미달">
              <Table columns={['품목', '재고', '안전재고']} rows={data.low_stock.map(i => [i.name, i.stock, i.safety])} />
            </Card>
          )}
        </div>
      </div>
    </>
  )
}
