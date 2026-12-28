import { useSyncExternalStore } from 'react'

type Toast = { id: number; tone: 'success' | 'error' | 'confirm'; text: string; answer?: (ok: boolean) => void }

let toasts: Toast[] = []
let nextId = 0
const listeners = new Set<() => void>()
const emit = (next: Toast[]) => { toasts = next; listeners.forEach(l => l()) }
const subscribe = (listener: () => void) => { listeners.add(listener); return () => { listeners.delete(listener) } }
const close = (id: number) => emit(toasts.filter(t => t.id !== id))

function show(tone: 'success' | 'error', text: string) {
  if (toasts.some(t => t.tone === tone && t.text === text)) return // 같은 알림은 겹쳐 쌓지 않는다.
  const id = ++nextId
  emit([...toasts, { id, tone, text }])
  setTimeout(() => close(id), tone === 'error' ? 6000 : 3000)
}

export const toast = { success: (text: string) => show('success', text), error: (text: string) => show('error', text) }

/** 화면을 옮길 때처럼 물음이 의미를 잃으면 '취소'로 닫는다. */
export function dismissConfirms() {
  const open = toasts.filter(t => t.answer)
  open.forEach(t => t.answer!(false))
}

/** window.confirm 대신 쓴다. 답할 때까지 사라지지 않는다. */
export function confirmToast(text: string) {
  dismissConfirms()
  return new Promise<boolean>(resolve => {
    const id = ++nextId
    emit([...toasts, { id, tone: 'confirm', text, answer: ok => { close(id); resolve(ok) } }])
  })
}

export function Toaster() {
  const list = useSyncExternalStore(subscribe, () => toasts)
  return (
    <div className="toaster" aria-live="polite">
      {list.map(t => t.answer ? (
        <div key={t.id} className="toast confirm" role="alertdialog" aria-label={t.text}
          onKeyDown={e => e.key === 'Escape' && t.answer!(false)}>
          <p>{t.text}</p>
          <div>
            <button className="ghost small" autoFocus onClick={() => t.answer!(false)}>취소</button>
            <button className="small" onClick={() => t.answer!(true)}>확인</button>
          </div>
        </div>
      ) : (
        <div key={t.id} className={`toast ${t.tone}`} role={t.tone === 'error' ? 'alert' : 'status'}>
          <p>{t.text}</p>
          <button className="close" aria-label="알림 닫기" onClick={() => close(t.id)}>×</button>
        </div>
      ))}
    </div>
  )
}
