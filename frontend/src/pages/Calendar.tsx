import { useState, type FormEvent } from 'react'
import { api, CATEGORY, useLoad, ymd, type CalendarEvent } from '../api'
import { Icon } from '../icons'
import { confirmToast, toast } from '../toast'
import { Badge, Card, ErrorText, useAction, usePaging } from '../ui'

const DAYS = ['일', '월', '화', '수', '목', '금', '토']
const blank = (day: string) => ({ title: '', start: day, end: day, time: '', category: 'meeting', shared: true })

export default function Calendar() {
  const today = ymd()
  const [month, setMonth] = useState(today.slice(0, 7))
  const [selected, setSelected] = useState(today)
  const [form, setForm] = useState(blank(today))
  const events = useLoad<CalendarEvent[]>(`/events?month=${month}`, [])
  const action = useAction(events.reload)
  const [removeError, setRemoveError] = useState('')

  const [year, number] = month.split('-').map(Number)
  const offset = new Date(year, number - 1, 1).getDay()
  const length = new Date(year, number, 0).getDate()
  const cells = Array.from({ length: Math.ceil((offset + length) / 7) * 7 }, (_, i) => ymd(new Date(year, number - 1, i - offset + 1)))
  const on = (day: string) => events.data.filter(e => e.start <= day && e.end >= day)

  const list = usePaging(on(selected), 5)
  const pick = (day: string) => {
    setSelected(day)
    setForm(f => ({ ...f, start: day, end: day }))
    if (day.slice(0, 7) !== month) setMonth(day.slice(0, 7))
  }
  const move = (delta: number) => pick(delta ? ymd(new Date(year, number - 1 + delta, 1)) : today)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (await action.run('/events', form)) setForm(blank(selected))
  }
  const remove = async (event: CalendarEvent) => {
    if (!await confirmToast(`'${event.title}' 일정을 삭제할까요?`)) return
    try {
      setRemoveError('')
      await api(`/events/${event.id}`, 'DELETE')
      toast.success('일정을 삭제했습니다.')
      events.reload()
    } catch (e) {
      setRemoveError((e as Error).message)
    }
  }

  return (
    <div className="cal-layout">
      <Card>
        <div className="cal-bar">
          <h2>{year}년 {number}월</h2>
          <button className="ghost small" onClick={() => move(0)}>오늘</button>
          <button className="icon" aria-label="이전 달" onClick={() => move(-1)}><Icon name="left" /></button>
          <button className="icon" aria-label="다음 달" onClick={() => move(1)}><Icon name="right" /></button>
          <div className="legend">{Object.entries(CATEGORY).map(([k, v]) => <span key={k}><i className={`dot ${k}`} />{v}</span>)}</div>
        </div>
        <ErrorText>{events.error}</ErrorText>
        <div className="cal">
          {DAYS.map(d => <b key={d}>{d}</b>)}
          {cells.map(day => (
            <button key={day} onClick={() => pick(day)} aria-pressed={day === selected}
              aria-label={`${day}, 일정 ${on(day).length}건`}
              className={[day.slice(0, 7) !== month && 'out', day === today && 'today'].filter(Boolean).join(' ')}>
              <span>{Number(day.slice(8))}</span>
              {on(day).slice(0, 3).map((e, i) => <em key={i} className={e.category}>{e.title}</em>)}
              {on(day).length > 3 && <small>+{on(day).length - 3}</small>}
            </button>
          ))}
        </div>
      </Card>
      <div>
        <Card title={`${Number(selected.slice(5, 7))}월 ${Number(selected.slice(8))}일`}>
          <ErrorText>{removeError}</ErrorText>
          {on(selected).length ? (
            <ul className="list">
              {list.shown.map((e, i) => (
                <li key={i}>
                  <i className={`dot ${e.category}`} />
                  <span>{e.title}<small>{CATEGORY[e.category]} {e.time} · {e.owner}{e.shared ? '' : ' · 나만 보기'}</small></span>
                  {e.editable && <button className="link danger" onClick={() => remove(e)}>삭제</button>}
                </li>
              ))}
            </ul>
          ) : <p className="muted">일정이 없습니다.</p>}
          {list.pager}
        </Card>
        <Card title="일정 추가" aside={!form.shared && <Badge tone="gray">나만 보기</Badge>}>
          <form className="stack" onSubmit={submit}>
            <label>제목<input required maxLength={60} value={form.title} onChange={e => setForm({ ...form, title: e.target.value })} /></label>
            <div className="pair">
              <label>시작<input type="date" required value={form.start} onChange={e => setForm({ ...form, start: e.target.value, end: form.end < e.target.value ? e.target.value : form.end })} /></label>
              <label>종료<input type="date" required min={form.start} value={form.end} onChange={e => setForm({ ...form, end: e.target.value })} /></label>
            </div>
            <div className="pair">
              <label>시간<input type="time" value={form.time} onChange={e => setForm({ ...form, time: e.target.value })} /></label>
              <label>분류
                <select value={form.category} onChange={e => setForm({ ...form, category: e.target.value })}>
                  {(['meeting', 'delivery', 'production', 'etc'] as const).map(k => <option key={k} value={k}>{CATEGORY[k]}</option>)}
                </select>
              </label>
            </div>
            <label className="check"><input type="checkbox" checked={form.shared} onChange={e => setForm({ ...form, shared: e.target.checked })} />회사 전체에 공유</label>
            <button disabled={action.busy}><Icon name="plus" size={16} />추가</button>
            <ErrorText>{action.error}</ErrorText>
          </form>
        </Card>
      </div>
    </div>
  )
}
