import { useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, useLoad, ymd, type Role, type User } from '../api'
import { BarChart, type Point } from '../charts'
import { Icon } from '../icons'
import { confirmToast, toast } from '../toast'
import { Badge, Card, ErrorText, Table, useAction, usePaging } from '../ui'

type Answer = {
  title: string; answer: string; columns: string[]; rows: (string | number)[][]; parser: 'rules' | 'claude'
  chart?: Point[]; link?: string; draft?: { kind: 'sale' | 'purchase' }
}
type Turn = { id: number | null; question: string; used?: boolean; answer?: Answer; error?: string }
type Session = { id: number; title: string; updated_at: string }

const SUGGEST: Record<Role, string[]> = {
  admin: ['이번 달 거래처별 매출 상위 5곳', '지난달 손익 어때?', '뭐 발주해야 해?', '원목 상판 100개 발주해줘'],
  sales: ['이번 달 거래처별 매출', '아직 못 받은 미수금', '캠핑 테이블 재고 몇 개야', '한강레저에 접이식 의자 10개 수주 등록해줘'],
  scm: ['뭐 발주해야 해?', '올해 공급처별 매입액', '원목 다리 재고', '캔버스 원단 60m 발주 넣어줘'],
  hr: ['이번 달 야근 많은 사람', '결재할 휴가 있어?', '다음 주 일정 알려줘'],
  acct: ['지난달 손익 어때?', '아직 못 받은 미수금', '지급해야 할 돈 알려줘', '다음 주 일정 알려줘'],
  staff: [],
}

function Reply({ turn, onUsed }: { turn: Turn & { answer: Answer }; onUsed: () => void }) {
  const { answer } = turn
  const create = useAction(onUsed)
  return (
    <div className="reply">
      <span className="reply-mark"><Icon name="spark" size={16} /></span>
      <div className="reply-body">
        <p className="say">{answer.answer}</p>
        {answer.chart && answer.chart.length > 1 && <BarChart data={answer.chart} label={answer.title} />}
        {answer.columns.length > 0 && (
          <Card title={answer.title} className="result" aside={<Badge tone="gray">{answer.parser === 'claude' ? 'Claude 해석' : '규칙 해석'}</Badge>}>
            <Table columns={answer.columns} rows={answer.rows} csv={answer.title} />
          </Card>
        )}
        {answer.draft && (turn.used
          ? <p className="ok">이 초안은 등록했습니다. <Link to={answer.draft.kind === 'sale' ? '/sales' : '/purchases'}>목록에서 보기</Link></p>
          : <button disabled={create.busy} onClick={async () => { if (await create.run(`/chats/messages/${turn.id}/confirm`)) toast.success('등록했습니다.') }}>이 내용으로 만들기</button>)}
        <ErrorText>{create.error}</ErrorText>
        {answer.link && <p><Link to={answer.link}>자세히 보기 →</Link></p>}
      </div>
    </div>
  )
}

export default function Chat({ user }: { user: User }) {
  const sessions = useLoad<Session[]>('/chats', [])
  const [chatId, setChatId] = useState<number | null>(null)
  const [turns, setTurns] = useState<Turn[]>([])
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [open, setOpen] = useState(false) // 좁은 화면에서 대화 목록 펼치기
  const view = useRef(0) // 다른 대화로 옮긴 뒤 늦게 도착한 응답은 버린다.
  const last = useRef<HTMLDivElement>(null)
  useEffect(() => { last.current?.scrollIntoView({ block: 'nearest' }) }, [turns])

  const reset = (id: number | null) => {
    view.current += 1
    setChatId(id); setTurns([]); setText(''); setError(''); setBusy(false); setOpen(false)
    return view.current
  }
  const load = async (id: number) => {
    const mine = reset(id)
    try {
      const chat = await api<{ messages: (Turn & { answer: Answer })[] }>(`/chats/${id}`)
      if (view.current === mine) setTurns(chat.messages)
    } catch (e) {
      if (view.current === mine) setError((e as Error).message)
    }
  }
  const remove = async (session: Session) => {
    if (!await confirmToast(`'${session.title}' 대화를 삭제할까요?`)) return
    try {
      setError('')
      await api(`/chats/${session.id}`, 'DELETE')
      toast.success('대화를 삭제했습니다.')
      if (session.id === chatId) reset(null)
      sessions.reload()
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const ask = async (question: string) => {
    if (question.trim().length < 2 || busy) return
    const mine = view.current
    const index = turns.length
    setBusy(true); setText(''); setError('')
    setTurns(t => [...t, { id: null, question }])
    const done = (patch: Partial<Turn>) => setTurns(t => t.map((x, i) => i === index ? { ...x, ...patch } : x))
    try {
      const result = await api<Answer & { chat_id: number; message_id: number }>('/assistant', 'POST', { text: question, chat_id: chatId })
      sessions.reload()
      if (view.current !== mine) return
      setChatId(result.chat_id)
      done({ id: result.message_id, answer: result })
    } catch (e) {
      if (view.current === mine) done({ error: (e as Error).message })
    }
    if (view.current === mine) setBusy(false)
  }
  const submit = (e: FormEvent) => { e.preventDefault(); ask(text) }
  const keys = (e: KeyboardEvent) => {
    // 한글 조합 중의 Enter는 전송하지 않는다.
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); ask(text) }
  }

  const history = usePaging(sessions.data, 15)
  const today = ymd()
  const groups: [string, Session[]][] = [
    ['오늘', history.shown.filter(s => s.updated_at.slice(0, 10) === today)],
    ['이전', history.shown.filter(s => s.updated_at.slice(0, 10) !== today)],
  ]
  const empty = !turns.length && !chatId
  return (
    <div className="chat-layout">
      <div className={`history ${open ? 'open' : ''}`}>
        <div className="history-top">
          <button className="ghost" onClick={() => reset(null)}><Icon name="plus" size={16} />새 대화</button>
          <button className="link history-toggle" aria-expanded={open} onClick={() => setOpen(!open)}>대화 목록</button>
        </div>
        <div className="history-list">
          {groups.map(([label, list]) => list.length > 0 && (
            <div key={label}>
              <p>{label}</p>
              {list.map(s => (
                <div key={s.id} className={`history-item ${s.id === chatId ? 'active' : ''}`}>
                  <button className="open-chat" onClick={() => load(s.id)}>{s.title}</button>
                  <button className="icon" aria-label={`${s.title} 삭제`} onClick={() => remove(s)}><Icon name="trash" size={15} /></button>
                </div>
              ))}
            </div>
          ))}
          {!sessions.data.length && <p>저장된 대화가 없습니다.</p>}
          {history.pager}
        </div>
      </div>

      <div className={`conversation ${empty ? 'empty' : ''}`}>
        {empty && (
          <div className="greeting">
            <span className="orb"><Icon name="spark" size={24} /></span>
            <h1>{user.name}님, 무엇을 도와드릴까요?</h1>
          </div>
        )}
        {!empty && (
          <div className="messages" aria-live="polite">
            <div className="column">
              {turns.map((t, i) => (
                <div key={t.id ?? `new-${i}`} ref={i === turns.length - 1 ? last : undefined} className="turn">
                  <p className="bubble-me">{t.question}</p>
                  {t.answer ? <Reply turn={{ ...t, answer: t.answer }} onUsed={() => setTurns(all => all.map((x, j) => j === i ? { ...x, used: true } : x))} />
                    : t.error ? <p className="error">{t.error}</p> : <p className="muted">확인하는 중…</p>}
                </div>
              ))}
            </div>
          </div>
        )}
        <div className="composer column">
          <ErrorText>{error || sessions.error}</ErrorText>
          <form onSubmit={submit}>
            <textarea aria-label="AI 도우미에게 요청" rows={2} value={text} maxLength={300} placeholder="매출, 손익, 재고, 일정을 물어보거나 발주를 요청해 보세요"
              onChange={e => setText(e.target.value)} onKeyDown={keys} />
            <div className="composer-bar">
              <small>저장은 확인 버튼을 누른 뒤에만 합니다</small>
              <button aria-label="보내기" disabled={busy || text.trim().length < 2}><Icon name="send" size={17} /></button>
            </div>
          </form>
          {empty && (
            <div className="chips">
              {SUGGEST[user.role].map(q => <button key={q} className="chip" onClick={() => ask(q)}>{q}</button>)}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
