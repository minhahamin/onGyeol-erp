import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import { BrowserRouter, NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import 'pretendard/dist/web/variable/pretendardvariable-dynamic-subset.css'
import { api, type Role, type User } from './api'
import { Icon, Logo, type IconName } from './icons'
import Accounting from './pages/Accounting'
import Calendar from './pages/Calendar'
import Boms from './pages/Boms'
import Chat from './pages/Chat'
import { Dashboard } from './pages/Home'
import Items from './pages/Items'
import Partners from './pages/Partners'
import Hr from './pages/Hr'
import Inventory from './pages/Inventory'
import Me from './pages/Me'
import Orders from './pages/Orders'
import Production from './pages/Production'
import Reorder from './pages/Reorder'
import './styles.css'
import { dismissConfirms, Toaster } from './toast'
import { ErrorText } from './ui'

const ROLE_LABEL: Record<Role, string> = { admin: '관리자', sales: '영업', scm: '구매·생산', hr: '인사', acct: '회계', staff: '직원' }
const DEMO: Role[] = ['admin', 'sales', 'scm', 'acct', 'hr', 'staff']
const OFFICE: Role[] = ['admin', 'sales', 'scm', 'hr', 'acct']
const EVERYONE: Role[] = [...OFFICE, 'staff']

type Menu = { path: string; label: string; icon: IconName; group: string; desc: string; roles: Role[] }
const MENU: Menu[] = [
  { path: '/', label: 'AI 도우미', icon: 'spark', group: '홈', desc: '말로 조회하고 초안을 만듭니다', roles: OFFICE },
  { path: '/dashboard', label: '대시보드', icon: 'grid', group: '홈', desc: '오늘의 경영 현황', roles: OFFICE },
  { path: '/calendar', label: '일정관리', icon: 'calendar', group: '홈', desc: '회의, 납품, 휴가, 생산 일정', roles: EVERYONE },
  { path: '/partners', label: '거래처관리', icon: 'building', group: '기준정보', desc: '판매 거래처와 공급처', roles: ['admin', 'sales', 'scm'] },
  { path: '/items', label: '품목관리', icon: 'tag', group: '기준정보', desc: '자재와 완제품, 단가와 안전재고', roles: ['admin', 'scm'] },
  { path: '/boms', label: 'BOM 관리', icon: 'tree', group: '기준정보', desc: '제품별 자재 구성과 원가', roles: ['admin', 'scm'] },
  { path: '/sales', label: '수주·출고', icon: 'out', group: '유통', desc: '주문을 받고 출고와 수금을 처리합니다', roles: ['admin', 'sales'] },
  { path: '/purchases', label: '발주·입고', icon: 'cart', group: '유통', desc: '자재를 발주하고 입고합니다', roles: ['admin', 'scm'] },
  { path: '/reorder', label: '발주 추천', icon: 'bulb', group: '유통', desc: '재고 이력으로 계산한 발주 제안', roles: ['admin', 'scm'] },
  { path: '/production', label: '생산', icon: 'factory', group: '제조', desc: '작업지시와 생산 완료', roles: ['admin', 'scm'] },
  { path: '/inventory', label: '재고', icon: 'box', group: '제조', desc: '현재고와 입출고 이력', roles: ['admin', 'sales', 'scm'] },
  { path: '/accounting', label: '회계관리', icon: 'ledger', group: '경영지원', desc: '전표, 손익계산서, 재무상태표, 마감', roles: ['admin', 'acct'] },
  { path: '/hr', label: '인사·급여', icon: 'people', group: '경영지원', desc: '직원, 휴가 결재, 급여', roles: ['admin', 'hr'] },
  { path: '/me', label: '내 근무', icon: 'clock', group: '경영지원', desc: '출퇴근, 휴가 신청, 급여 명세', roles: EVERYONE },
]

function Login({ onLogin }: { onLogin: (token: string, user: User) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const login = async (name: string, pw: string) => {
    try {
      const result = await api<{ token: string; user: User }>('/login', 'POST', { username: name, password: pw })
      onLogin(result.token, result.user)
    } catch (e) {
      setError((e as Error).message)
    }
  }
  const submit = (e: FormEvent) => { e.preventDefault(); login(username, password) }
  return (
    <div className="login">
      <div className="login-art">
        <Logo />
        <div>
          <h2>주문부터 결산까지,<br />한 흐름으로.</h2>
          <p>원목 캠핑가구 공방 ‘온결공방’의 업무 시스템</p>
          <ul>
            {['말로 조회하고 발주하는 AI 도우미', '출고·입고와 함께 자동 분개되는 회계', '휴가·생산·납품이 모이는 일정'].map(t => <li key={t}><Icon name="check" size={16} />{t}</li>)}
          </ul>
        </div>
        <small>포트폴리오용 데모 · 모든 데이터는 가상입니다</small>
      </div>
      <div className="login-form">
        <div>
          <h1>로그인</h1>
          <p className="muted">계정 정보를 입력해 주세요.</p>
          <form onSubmit={submit}>
            <label>아이디<input value={username} autoComplete="username" required onChange={e => setUsername(e.target.value)} /></label>
            <label>비밀번호<input type="password" value={password} autoComplete="current-password" required onChange={e => setPassword(e.target.value)} /></label>
            <button>로그인</button>
          </form>
          <ErrorText>{error}</ErrorText>
          <p className="divider"><span>데모 계정으로 둘러보기</span></p>
          <div className="demo">
            {DEMO.map(role => <button key={role} className="ghost" onClick={() => login(role, 'demo1234!')}>{ROLE_LABEL[role]}</button>)}
          </div>
        </div>
      </div>
    </div>
  )
}

function Shell({ user, onLogout }: { user: User; onLogout: () => void }) {
  const allowed = MENU.filter(m => m.roles.includes(user.role))
  const path = useLocation().pathname
  const current = allowed.find(m => m.path === path)
  useEffect(() => dismissConfirms, [path]) // 화면을 옮기거나 로그아웃하면 확인 물음을 닫는다.
  // AI 도우미는 접힌 상태가 기본이고, 화면 종류별로 마지막 선택을 기억한다.
  const mode = path === '/' ? 'chat' : 'work'
  const [choice, setChoice] = useState<{ chat?: boolean; work?: boolean }>({})
  const collapsed = choice[mode] ?? mode === 'chat'
  const pages: Record<string, ReactNode> = {
    '/': <Chat user={user} />,
    '/partners': <Partners role={user.role} />,
    '/items': <Items />,
    '/boms': <Boms />,
    '/dashboard': <Dashboard />,
    '/calendar': <Calendar />,
    '/reorder': <Reorder />,
    '/sales': <Orders key="sale" kind="sale" role={user.role} />,
    '/purchases': <Orders key="purchase" kind="purchase" role={user.role} />,
    '/production': <Production />,
    '/inventory': <Inventory role={user.role} />,
    '/accounting': <Accounting role={user.role} />,
    '/hr': <Hr />,
    '/me': <Me />,
  }
  return (
    <div className={collapsed ? 'shell collapsed' : 'shell'}>
      <aside>
        <div className="brand">
          <Logo />
          <button className="icon" aria-expanded={!collapsed} aria-label={collapsed ? '사이드바 펼치기' : '사이드바 접기'}
            title={collapsed ? '사이드바 펼치기' : '사이드바 접기'} onClick={() => setChoice({ ...choice, [mode]: !collapsed })}>
            <Icon name="panel" />
          </button>
        </div>
        <div className="who">
          <span className="avatar" title={`${user.name} ${ROLE_LABEL[user.role]}`}><Icon name="person" size={17} /></span>
          <span className="who-name">{user.name}<small>{ROLE_LABEL[user.role]}</small></span>
          <button className="icon" aria-label="로그아웃" title="로그아웃" onClick={onLogout}><Icon name="logout" /></button>
        </div>
        <nav>
          {[...new Set(allowed.map(m => m.group))].map(group => (
            <div key={group} className="nav-group">
              <p>{group}</p>
              {allowed.filter(m => m.group === group).map(m => (
                <NavLink key={m.path} to={m.path} end title={collapsed ? m.label : undefined}><Icon name={m.icon} /><span>{m.label}</span></NavLink>
              ))}
            </div>
          ))}
        </nav>
      </aside>
      <main className={path === '/' ? 'full' : ''}>
        {current && current.path !== '/' && (
          <header className="page-head">
            <div><h1>{current.label}</h1><p>{current.desc}</p></div>
            <time>{new Date().toLocaleDateString('ko-KR', { month: 'long', day: 'numeric', weekday: 'long' })}</time>
          </header>
        )}
        <Routes>
          {allowed.map(m => <Route key={m.path} path={m.path} element={pages[m.path]} />)}
          <Route path="*" element={<Navigate to={allowed[0].path} replace />} />
        </Routes>
      </main>
    </div>
  )
}

function App() {
  const [user, setUser] = useState<User | null>(() => JSON.parse(sessionStorage.getItem('user') ?? 'null'))
  if (!user)
    return <Login onLogin={(token, u) => {
      sessionStorage.setItem('token', token)
      sessionStorage.setItem('user', JSON.stringify(u))
      history.replaceState(null, '', '/')
      setUser(u)
    }} />
  return (
    <BrowserRouter>
      <Shell user={user} onLogout={async () => {
        await api('/logout', 'POST').catch(() => {})
        sessionStorage.clear()
        setUser(null)
      }} />
    </BrowserRouter>
  )
}

createRoot(document.getElementById('root')!).render(<><App /><Toaster /></>)
