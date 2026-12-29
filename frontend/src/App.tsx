import { useQuery } from '@tanstack/react-query'
import { BookOpen, CalendarDays, Calculator, ChartNoAxesCombined, ChevronDown, Database, FileSpreadsheet, FileUp, HandCoins, KeyRound, Languages, LayoutDashboard, Link2, ListTree, LogOut, Menu, Palette, Power, ScrollText, Settings } from 'lucide-react'
import { type ReactNode, useEffect, useRef, useState } from 'react'
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router'
import { api, ApiError, type Company, type Me, queryClient } from './api'
import { useBrand, useBrandColours } from './brand'
import { CompanyContext } from './company'
import { useI18n } from './i18n'
import type { Key } from './messages'
import { Accounts } from './pages/Accounts'
import { Admin } from './pages/Admin'
import { Analysis } from './pages/Analysis'
import { AuditLog } from './pages/AuditLog'
import { Dashboard } from './pages/Dashboard'
import { BrandPage } from './pages/BrandPage'
import { DesktopStart } from './pages/Desktop'
import { DoubtfulDebtsPage } from './pages/DoubtfulDebts'
import { ImportDetail } from './pages/ImportDetail'
import { Imports } from './pages/Imports'
import { Login, Password } from './pages/Login'
import { Overview } from './pages/Overview'
import { Periods } from './pages/Periods'
import { StatementLines } from './pages/StatementLines'
import { Statements } from './pages/Statements'
import { TrialBalanceDetail, TrialBalances } from './pages/TrialBalances'
import { ZakatPage } from './pages/Zakat'
import { Empty, ErrorNotice, Select } from './ui'

export default function App() {
  const { t } = useI18n()
  const me = useQuery({
    queryKey: ['me'],
    staleTime: Infinity,
    queryFn: () => api<Me>('GET', '/auth/me').catch((e) => { if (e instanceof ApiError && e.status === 401) return null; throw e }),
  })
  const health = useQuery({ queryKey: ['health'], staleTime: Infinity, queryFn: () => api<{ environment: string; desktop: boolean }>('GET', '/health') })
  return (
    <>
      {health.data?.environment === 'demo' && <p className="bg-warn px-4 py-1.5 text-center text-sm font-medium text-white">{t('demo')}</p>}
      {me.data === undefined
        ? <div className="p-10 text-center">{me.error ? <ErrorNotice error={me.error} retry={() => me.refetch()} /> : t('loading')}</div>
        : me.data === null ? <SignIn desktop={health.error ? false : health.data?.desktop} /> : me.data.must_change_password ? <Password first /> : <Shell me={me.data} desktop={health.data?.desktop} />}
    </>
  )
}

function SignIn({ desktop }: { desktop: boolean | undefined }) {
  const { t } = useI18n()
  const [recover, setRecover] = useState(false)
  const status = useQuery({ queryKey: ['desktop'], enabled: !!desktop, staleTime: Infinity, queryFn: () => api<{ needs_setup: boolean }>('GET', '/desktop/status') })
  if (!desktop) return desktop === undefined ? <div className="p-10 text-center">{t('loading')}</div> : <Login />
  if (!status.data) return <div className="p-10 text-center">{status.error ? <ErrorNotice error={status.error} retry={() => status.refetch()} /> : t('loading')}</div>
  if (status.data.needs_setup) return <DesktopStart />
  return recover ? <DesktopStart recover back={() => setRecover(false)} /> : <Login forgot={() => setRecover(true)} />
}

type NavItem = [to: string, label: string, icon: typeof Menu]

function Shell({ me, desktop }: { me: Me; desktop?: boolean }) {
  const { t, name, lang, setLang, toggleDigits } = useI18n()
  const [open, setOpen] = useState(false)
  const [closed, setClosed] = useState(false)
  const [quitError, setQuitError] = useState<unknown>(null)
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [picked, pick] = useState(() => localStorage.getItem('fin.company'))
  const company: Company | undefined = me.companies.find((c) => c.id === picked) ?? me.companies[0]
  const role = company?.role
  const brand = useBrand(company?.id)
  useBrandColours(brand)
  const sees = !!role && role !== 'executive'
  const groups = ([
    ['group_reports', [
      company && ['/', t('nav_dashboard'), LayoutDashboard],
      company && ['/statements', t('nav_statements'), FileSpreadsheet],
      company && ['/analysis', t('nav_analysis'), ChartNoAxesCombined],
      company && ['/zakat', t('nav_zakat'), Calculator],
      sees && ['/doubtful-debts', t('nav_doubtful'), HandCoins],
    ]],
    ['group_data', [
      sees && ['/imports', t('nav_imports'), FileUp],
      company && ['/trial-balances', t('nav_tb'), BookOpen],
      company && ['/accounts', t('nav_accounts'), ListTree],
      sees && ['/statement-lines', t('nav_lines'), Link2],
      company && ['/periods', t('nav_periods'), CalendarDays],
      company && ['/overview', t('nav_overview'), Database],
    ]],
    ['group_admin', [
      role === 'financial_manager' && ['/brand', t('nav_brand'), Palette],
      (role === 'financial_manager' || role === 'internal_auditor') && ['/audit-log', t('nav_audit'), ScrollText],
      me.is_system_admin && ['/admin', t('nav_admin'), Settings],
    ]],
  ] as [Key, (NavItem | false | undefined)[]][]).map(([title, items]) => [title, items.filter((x) => !!x)] as const).filter(([, items]) => items.length)
  const signOut = async () => {
    await api('POST', '/auth/logout').catch(() => null)
    // The page watches these two, so they are updated in place: removing them would leave the old screen showing
    queryClient.setQueryData(['me'], null)
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== 'me' && q.queryKey[0] !== 'health' })
    navigate('/')
  }
  const quit = () => api('POST', '/desktop/quit').then(() => setClosed(true), setQuitError)
  if (closed) return <main className="mx-auto max-w-lg px-4 py-24"><Empty title={t('quit_done')} hint={t('quit_done_hint')} /></main>
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[16.5rem_1fr]">
      <aside className="bg-palm-deep text-white lg:sticky lg:top-0 lg:h-dvh">
        <div className="flex items-center justify-between gap-2 px-5 py-3 lg:pt-6 lg:pb-5 lg:short:pt-4 lg:short:pb-3">
          <span className="flex items-center gap-3 text-sm leading-snug font-semibold">{brand?.logo ? <img src={brand.logo} alt="" className={`h-11 max-w-24 rounded-lg object-contain p-1.5 ${brand.on_dark ? '' : 'bg-white'}`} /> : <img src="/icon.svg" alt="" className="size-9 rounded-lg ring-1 ring-white/20" />}{t('app')}</span>
          <button type="button" className="rounded p-1 hover:bg-white/10 lg:hidden" aria-expanded={open} aria-label={t('menu')} onClick={() => setOpen(!open)}><Menu className="size-5" /></button>
        </div>
        <div className={`${open ? 'flex' : 'hidden'} flex-col gap-4 px-3 pb-4 lg:flex lg:h-[calc(100%-5.5rem)] lg:short:h-[calc(100%-4.5rem)] lg:short:gap-2.5`}>
          {company && (
            <div className="px-1">
              <Select
                aria-label={t('company')} value={company.id} className="border-white/15! bg-white/10! font-medium text-white! [&>option]:text-black"
                onChange={(e) => { localStorage.setItem('fin.company', e.target.value); pick(e.target.value); navigate(pathname.startsWith('/admin') ? pathname : '/') }}
              >
                {me.companies.map((c) => <option key={c.id} value={c.id}>{name(c)}</option>)}
              </Select>
              <p className="mt-1.5 px-1 text-xs text-white/70">{t(`role_${company.role}`)}</p>
            </div>
          )}
          <Nav>
            {groups.map(([title, items]) => (
              <div key={title}>
                <p className="mb-1 px-3 text-xs text-white/60">{t(title)}</p>
                {items.map(([to, label, Icon]) => (
                  <NavLink
                    key={to} to={to} end={to === '/'} onClick={() => setOpen(false)}
                    className={({ isActive }) => `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors lg:short:py-1.5 ${isActive ? 'text-palm-deep bg-white font-semibold' : 'text-white/85 hover:bg-white/10 hover:text-white'}`}
                  >
                    <Icon className="size-4.5" />{label}
                  </NavLink>
                ))}
              </div>
            ))}
          </Nav>
          <div className="space-y-0.5 border-t border-white/15 pt-3 text-sm lg:short:grid lg:short:grid-cols-2 lg:short:space-y-0 lg:short:pt-2 lg:short:text-xs">
            <p className="truncate px-3 pb-1 font-medium lg:short:col-span-2">{me.full_name}</p>
            <FootButton icon={Languages} onClick={() => setLang(lang === 'ar' ? 'en' : 'ar')}>{t('switch_language')}</FootButton>
            <FootButton onClick={toggleDigits}>{t('numerals')}</FootButton>
            <FootButton icon={KeyRound} onClick={() => { setOpen(false); navigate('/password') }}>{t('change_password')}</FootButton>
            <FootButton icon={LogOut} onClick={signOut}>{t('sign_out')}</FootButton>
            {desktop && <FootButton icon={Power} onClick={quit}>{t('quit')}</FootButton>}
            <ErrorNotice error={quitError} />
          </div>
        </div>
      </aside>
      <main className="min-w-0 px-4 py-6 lg:px-8 lg:py-8"><div className="mx-auto max-w-[90rem]">
        <Routes>
          <Route path="/password" element={<Password desktop={desktop} />} />
          {me.is_system_admin && <Route path="/admin" element={<Admin me={me} desktop={desktop} />} />}
          <Route
            path="*"
            element={company
              ? <CompanyContext key={company.id} value={{ company, me }}><CompanyRoutes role={company.role} /></CompanyContext>
              : <Empty title={t('no_company')} hint={t(me.is_system_admin ? 'no_company_admin' : 'no_company_user')} />}
          />
        </Routes>
      </div></main>
    </div>
  )
}

/** The menu, with a button to the rest of it whenever some of its pages are below the edge. */
function Nav({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  const list = useRef<HTMLElement>(null)
  const [more, setMore] = useState(false)
  const look = () => { const x = list.current; setMore(!!x && x.scrollHeight - x.scrollTop - x.clientHeight > 8) }
  useEffect(() => {
    const seen = new ResizeObserver(look)
    seen.observe(list.current!)
    for (const x of list.current!.children) seen.observe(x)
    return () => seen.disconnect()
  }, [])
  return (
    <div className="relative flex min-h-0 flex-1 flex-col">
      <nav ref={list} onScroll={look} className="min-h-0 flex-1 space-y-4 overflow-y-auto lg:short:space-y-2">{children}</nav>
      {more && (
        <button
          type="button" onClick={() => list.current!.scrollTo({ top: list.current!.scrollHeight, behavior: 'smooth' })}
          className="from-palm-deep via-palm-deep absolute inset-x-0 bottom-0 flex items-center justify-center gap-1.5 bg-linear-to-t to-transparent pt-6 pb-1 text-xs font-medium text-white"
        >
          <ChevronDown className="size-4" aria-hidden />{t('menu_more')}
        </button>
      )}
    </div>
  )
}

function FootButton({ icon: Icon, ...p }: { icon?: typeof Menu; onClick: () => void; children: string }) {
  return (
    <button type="button" onClick={p.onClick} className="flex w-full items-center gap-3 rounded-lg px-3 py-1.5 text-start text-white/85 lg:short:gap-2 lg:short:px-2 hover:bg-white/10 hover:text-white">
      {Icon ? <Icon className="size-4" /> : <span className="w-4 text-center text-xs" aria-hidden>#</span>}{p.children}
    </button>
  )
}

function CompanyRoutes({ role }: { role: Company['role'] }) {
  return (
    <Routes>
      <Route path="/" element={<Dashboard />} />
      <Route path="/analysis" element={<Analysis />} />
      <Route path="/zakat" element={<ZakatPage />} />
      {role !== 'executive' && <Route path="/doubtful-debts" element={<DoubtfulDebtsPage />} />}
      <Route path="/overview" element={<Overview />} />
      <Route path="/trial-balances" element={<TrialBalances />} />
      <Route path="/trial-balances/:id" element={<TrialBalanceDetail />} />
      <Route path="/accounts" element={<Accounts />} />
      <Route path="/statements" element={<Statements />} />
      {role !== 'executive' && <Route path="/statement-lines" element={<StatementLines />} />}
      <Route path="/periods" element={<Periods />} />
      {role !== 'executive' && <Route path="/imports" element={<Imports />} />}
      {role !== 'executive' && <Route path="/imports/:id" element={<ImportDetail />} />}
      {role === 'financial_manager' && <Route path="/brand" element={<BrandPage />} />}
      {(role === 'financial_manager' || role === 'internal_auditor') && <Route path="/audit-log" element={<AuditLog />} />}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
