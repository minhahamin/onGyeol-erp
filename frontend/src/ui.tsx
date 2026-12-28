import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { api } from './api'
import { Icon } from './icons'
import { toast } from './toast'

type Cell = string | number | null
type Tone = 'gray' | 'blue' | 'green' | 'amber' | 'red' | 'violet'

export const Badge = ({ tone, children }: { tone: Tone; children: ReactNode }) =>
  <span className={`badge ${tone}`}>{children}</span>

// 이 이름의 열은 값을 색 배지로 보여준다.
const BADGE_COLUMNS = ['상태', '구분', '오늘', '작성']
const TONES: Record<string, Tone> = {
  '거래 중': 'green', 사용: 'green', 정상: 'green', 승인: 'green', 완료: 'green', '근무 중': 'green', 입고: 'green',
  대기: 'amber', '승인 대기': 'amber', 미수: 'amber', 미지급: 'amber',
  '⚠ 미달': 'red', 반려: 'red',
  출고: 'blue', 완제품: 'blue', 자동: 'blue', 연차: 'blue',
  자재: 'violet', 생산: 'violet', '자재 투입': 'violet', 무급: 'violet',
  중지: 'gray', 취소: 'gray', 퇴근: 'gray', 기초: 'gray', 조정: 'gray',
}

const PAGE_SIZE = 10

export function usePaging<T>(items: T[], size = PAGE_SIZE) {
  const [wanted, setPage] = useState(0)
  const pages = Math.max(1, Math.ceil(items.length / size))
  const page = Math.min(wanted, pages - 1) // 목록이 줄어들면 마지막 쪽으로 맞춘다.
  const start = page * size
  return {
    shown: items.slice(start, start + size),
    start,
    pager: pages > 1 ? <Pager page={page} pages={pages} total={items.length} go={setPage} /> : null,
  }
}

function Pager({ page, pages, total, go }: { page: number; pages: number; total: number; go: (p: number) => void }) {
  const first = Math.max(0, Math.min(page - 2, pages - 5))
  return (
    <nav className="pager" aria-label="페이지 이동">
      <span>총 {total.toLocaleString('ko-KR')}건</span>
      <button className="icon" aria-label="이전 쪽" disabled={page === 0} onClick={() => go(page - 1)}><Icon name="left" size={16} /></button>
      {Array.from({ length: Math.min(5, pages) }, (_, i) => first + i).map(n => (
        <button key={n} className={n === page ? 'num on' : 'num'} aria-current={n === page ? 'page' : undefined} onClick={() => go(n)}>{n + 1}</button>
      ))}
      <button className="icon" aria-label="다음 쪽" disabled={page === pages - 1} onClick={() => go(page + 1)}><Icon name="right" size={16} /></button>
    </nav>
  )
}

/** 카드 제목 옆 자리. 표의 CSV 버튼이 여기에 들어간다. */
const TitleSlot = createContext<HTMLElement | null>(null)

/** 엑셀에서 열 수 있는 CSV. =,+,-,@로 시작하는 글자는 수식으로 실행되지 않게 막는다. */
function download(name: string, columns: string[], rows: Cell[][]) {
  const escape = (v: Cell) => {
    let text = String(v ?? '')
    if (typeof v === 'string' && /^[=+\-@]/.test(text)) text = `'${text}`
    return `"${text.replaceAll('"', '""')}"`
  }
  const csv = [columns, ...rows].map(r => r.map(escape).join(',')).join('\r\n')
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob(['\uFEFF' + csv], { type: 'text/csv' }))
  link.download = `${name}.csv`
  link.click()
  URL.revokeObjectURL(link.href)
}

export function Table({ columns, rows, actions, csv, csvOnly = 0, empty = '내역이 없습니다.' }: {
  columns: string[]; rows: Cell[][]; actions?: (index: number) => ReactNode; csv?: string; csvOnly?: number; empty?: string
}) {
  const slot = useContext(TitleSlot)
  const { shown, start, pager } = usePaging(rows)
  if (!rows.length) return <p className="muted">{empty}</p>
  const visible = columns.length - csvOnly // 뒤쪽 csvOnly개 열은 파일에만 담는다.
  const cell = (v: Cell, column: string) => {
    if (typeof v === 'number') return v.toLocaleString('ko-KR')
    if (v !== null && BADGE_COLUMNS.includes(column)) return <Badge tone={TONES[v] ?? 'gray'}>{v}</Badge>
    return v ?? '-'
  }
  return (
    <>
      {csv && slot && createPortal(
        <button className="ghost small" onClick={() => download(csv, columns, rows)}><Icon name="download" size={14} />CSV</button>, slot)}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>{columns.slice(0, visible).map(c => <th key={c}>{c}</th>)}{actions && <th><span className="sr">처리</span></th>}</tr>
          </thead>
          <tbody>
            {shown.map((row, i) => (
              <tr key={start + i}>
                {row.slice(0, visible).map((v, j) => (
                  <td key={j} className={typeof v === 'number' ? 'num' : String(v ?? '').length > 14 ? 'long' : ''}>
                    {cell(v, columns[j])}
                  </td>
                ))}
                {actions && <td className="actions"><div>{actions(start + i)}</div></td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {pager}
    </>
  )
}

export function Card({ title, children, aside, className = '' }: {
  title?: string; children: ReactNode; aside?: ReactNode; className?: string
}) {
  const [slot, setSlot] = useState<HTMLElement | null>(null)
  return (
    <section className={`card ${className}`}>
      {title && (
        <div className="card-head">
          <div className="card-title"><h2>{title}</h2><span ref={setSlot} /></div>
          {aside}
        </div>
      )}
      <TitleSlot.Provider value={slot}>{children}</TitleSlot.Provider>
    </section>
  )
}

/** 저장 요청의 진행·오류를 한곳에서 처리한다. */
export function useAction(after?: () => void) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const run = async (path: string, body?: unknown, method = 'POST') => {
    setBusy(true)
    setError('')
    try {
      await api(path, method, body)
      after?.()
      return true
    } catch (e) {
      setError((e as Error).message)
      return false
    } finally {
      setBusy(false)
    }
  }
  return { busy, error, run }
}

/** 화면의 오류 상태를 toast로 알린다. */
export function ErrorText({ children }: { children: string }) {
  useEffect(() => { if (children) toast.error(children) }, [children])
  return null
}
