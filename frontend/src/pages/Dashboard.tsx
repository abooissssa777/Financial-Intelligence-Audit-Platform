import { AlertTriangle, ArrowLeft, ArrowRight, Check, GripVertical, LayoutDashboard, LockKeyhole, RotateCcw } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import { type Analysis, type AnalysisData, api, type Headline, queryClient } from '../api'
import { ChartCard, Columns, type Series, Split, Waterfall } from '../charts'
import { useCompany, useResource, useYears } from '../company'
import { Drill, type Drilled } from '../Drill'
import { useI18n } from '../i18n'
import type { Key } from '../messages'
import { type PeriodOption, PeriodPage } from '../period'
import { Growth, RatioStatus } from '../trend'
import { Button, Card, ErrorNotice, linkLook, Load, Notice } from '../ui'
import { Logo, ReportFiles, useInFile } from '../report'
import { Metric } from './Analysis'
import type { Status } from './Overview'
import { Blocked } from './Statements'

type Data = Extract<Analysis, { blocked: false }>
const LEAD = ['revenue', 'gross_profit', 'operating_expenses', 'net_profit']
const REST = ['cost_of_sales', 'ebitda', 'cash', 'working_capital', 'assets', 'liabilities', 'equity']
const GOOD: Record<string, 'up' | 'down'> = {
  revenue: 'up', gross_profit: 'up', operating_expenses: 'down', net_profit: 'up', ebitda: 'up', cash: 'up', working_capital: 'up', equity: 'up',
}
const RATIOS = ['current_ratio', 'quick_ratio', 'gross_margin', 'operating_margin', 'net_margin', 'roa', 'roe', 'dio', 'dso', 'dpo', 'debt_ratio', 'interest_coverage']
const NOW = 'var(--color-chart-1)', PAST = 'var(--color-chart-past)'

export function Dashboard() {
  const { t } = useI18n()
  return (
    <PeriodPage
      title={t('nav_dashboard')} none={<FirstSteps />}
      actions={(p) => (
        <>
          <Link className={linkLook.plain} to="/statements">{t('nav_statements')}</Link><Link className={linkLook.plain} to="/analysis">{t('nav_analysis')}</Link>
          <ReportFiles<Analysis>
            report="dashboard" kinds={['pdf', 'html']} title={t('nav_dashboard')} start={p.start} end={p.end} path={`/analysis?start=${p.start}&end=${p.end}`}
            names={(d) => !d.blocked && d.partners.length > 0} draw={(d, { names }) => !d.blocked && <DashboardFile d={d} names={names} />}
          />
        </>
      )}
    >
      {(p) => <Period key={p.start + p.end} period={p} />}
    </PeriodPage>
  )
}

/** Before the first figures: what is done and what comes next. */
function FirstSteps() {
  const { t } = useI18n()
  const q = useResource<Status>('/overview')
  const years = useYears()
  return (
    <Load q={q}>
      {(d) => {
        const steps: [Key, Key, string, boolean][] = [
          ['step_year', 'step_year_hint', '/periods', !!years.data?.length],
          ['step_chart', 'step_chart_hint', '/accounts', d.accounts > 0],
          ['step_tb', 'step_tb_hint', '/imports', !!d.latest],
        ]
        const next = steps.findIndex((s) => !s[3])
        return (
          <Card className="mx-auto max-w-2xl p-6">
            <h2 className="text-lg font-semibold">{t('start_title')}</h2>
            <p className="text-muted mt-1 text-sm">{t('start_hint')}</p>
            <ol className="mt-5 space-y-3">
              {steps.map(([title, hint, to, done], i) => (
                <li key={title} className={`flex items-center gap-4 rounded-xl border p-4 ${i === next ? 'border-palm/40 bg-palm-soft/40' : 'border-rule'}`}>
                  <Number n={i + 1} done={done} />
                  <div className="flex-1"><p className="font-medium">{t(title)}</p><p className="text-muted text-sm">{t(hint)}</p></div>
                  {i === next && <Link className={linkLook.main} to={to}>{t('go')}</Link>}
                </li>
              ))}
            </ol>
          </Card>
        )
      }}
    </Load>
  )
}

function Number({ n, done }: { n: number; done: boolean }) {
  const { count, t } = useI18n()
  return <span className={`grid size-8 shrink-0 place-items-center rounded-full text-sm font-semibold ${done ? 'bg-palm text-white' : 'border-rule bg-white border'}`}>{done ? <Check className="size-4" aria-label={t('step_done')} /> : count(n)}</span>
}

function Period({ period }: { period: PeriodOption }) {
  const q = useResource<Analysis>(`/analysis?start=${period.start}&end=${period.end}`)
  return <Load q={q}>{(r) => (r.blocked ? <Blocked unmapped={r.unmapped} /> : <Figures d={r} />)}</Load>
}

/** The dashboard on its own: two sheets of paper, or a page with tabs where every ratio opens to how it was made. */
function DashboardFile({ d, names }: { d: Data; names: boolean }) {
  const { t, name, date, time, lang } = useI18n()
  const { company } = useCompany()
  const html = useInFile() === 'html'
  const tab = 'text-muted aria-pressed:bg-palm aria-pressed:text-white hover:text-ink cursor-pointer rounded-md px-4 py-1.5 text-sm font-medium'
  return (
    <div className={`lying text-ink mx-auto ${html ? 'max-w-[84rem] p-4 lg:p-8' : ''}`}>
      <header className={`mb-5 flex flex-wrap items-center gap-x-6 gap-y-3 ${html ? 'border-palm rounded-xl border-t-4 bg-white p-5 shadow-card' : 'border-palm border-b-2 pb-4'}`}>
        <Logo className="h-16 max-w-48" />
        <div className="flex-1"><h1 className="text-2xl font-semibold">{name(company)}</h1><p className="text-muted">{t('nav_dashboard')} · {t('span', { start: date(d.start), end: date(d.end) })} · {t('made_at', { time: time(new Date().toISOString()) })}</p></div>
        {html && (
          <div className="bg-paper no-print screen-only flex gap-1 rounded-lg p-1">
            <button type="button" data-tab="summary" aria-pressed className={tab}>{t('summary')}</button>
            <button type="button" data-tab="ratios" aria-pressed={false} className={tab}>{t('an_ratios')}</button>
          </div>
        )}
      </header>
      <div data-page="summary" className="space-y-4"><Figures d={d} names={names} /></div>
      {html && (
        <div data-page="ratios" hidden className="space-y-4">
          <p className="text-muted text-sm">{t('ratios_open')} {t('status_rule')}</p>
          {d.groups.map((g) => (
            <Card key={g.key} className="overflow-hidden"><h2 className="text-palm bg-paper/70 border-rule border-b px-5 py-2.5 font-semibold">{g[lang]}</h2>{d.ratios.filter((m) => m.group === g.key).map((m) => <Metric key={m.key} m={m} open={() => {}} />)}</Card>
          ))}
        </div>
      )}
    </div>
  )
}

function Figures({ d, names = true }: { d: Data; names?: boolean }) {
  const { t, lang, date, count, share } = useI18n()
  const [open, setOpen] = useState<Drilled | null>(null)
  const head = (k: string) => d.headline.find((h) => h.key === k)!
  const inFile = useInFile()
  // Paper has one width. A page in a browser has no menu beside it, so it turns to columns earlier than the program
  const grid = inFile === 'pdf' ? { lead: 'grid-cols-4', rest: 'grid-cols-7' }
    : inFile ? { lead: 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-4', rest: 'grid-cols-2 sm:grid-cols-4 lg:grid-cols-7' }
      : { lead: 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-4', rest: 'grid-cols-2 sm:grid-cols-4 xl:grid-cols-7' }
  const points = d.approval === 'approved' ? 0 : d.issues.filter((i) => i.severity !== 'info').length
  const now: Series = { name: t('current'), colour: NOW }, past: Series = { name: t('last_year'), colour: PAST }
  const series = d.compared ? [now, past] : [now]
  const legend = d.compared ? series.map((s): [string, string] => [s.name, s.colour]) : undefined
  const results = ['revenue', 'cost_of_sales', 'gross_profit', 'operating_expenses', 'net_profit'].map(head)
  const table = { head: [t('line'), t('current'), t('last_year')], rows: results.map((h) => [h[lang], h.values[0], h.values[1]]) }
  const cards: DashCard[] = [
    ...LEAD.map((k): DashCard => ({ key: k, title: head(k)[lang], size: 1, body: <Lead h={head(k)} open={setOpen} /> })),
    {
      key: 'figures', title: t('card_figures'), size: 4, body: (
        <Card className={`grid overflow-hidden ${grid.rest}`}>
          {REST.map((k) => {
            const h = head(k)
            return (
              <button key={k} type="button" className="border-rule/70 hover:bg-palm-soft/40 -me-px -mb-px border-e border-b px-4 py-3.5 text-start" onClick={() => setOpen(h)}>
                <span className="text-muted block min-h-10 text-[13px] leading-snug">{h[lang]}</span>
                <Amount h={h} className="my-0.5 block text-lg font-semibold" />
                <Growth change={h.change} pct={h.change_pct} good={GOOD[k]} />
              </button>
            )
          })}
        </Card>
      ),
    },
    {
      key: 'results', title: t('chart_results'), size: 2, body: (
        <ChartCard title={t('chart_results')} sub={t(d.compared ? 'chart_results_sub' : 'no_comparative_long')} legend={legend} table={table}>
          <Columns labels height={280} series={series} items={results.map((h) => ({ label: h[lang], values: h.values.slice(0, series.length) }))} />
        </ChartCard>
      ),
    },
    { key: 'moved', title: t('chart_moved'), size: 2, body: <Moved d={d} /> },
    { key: 'structure', title: t('chart_structure'), size: 2, body: <Structure d={d} /> },
    { key: 'cash', title: t('chart_cash'), size: 2, body: <Cash d={d} /> },
    ...(!inFile || d.trend.known > 1 ? [{ key: 'trend', title: t('chart_trend'), size: 4 as const, body: <Trend d={d} /> }] : []),
    { key: 'ratios', title: t('key_ratios'), size: d.partners.length ? 2 : 4, body: <KeyRatios d={d} /> },
    ...(d.partners.length ? [{
      key: 'partners', title: t('card_partners'), size: 2 as const, body: (
        <div className="space-y-4">{d.partners.map((p) => (
          <Card key={p.kind} className="p-5">
            <h2 className="font-semibold">{t(`top_${p.kind}`)}</h2>
            <p className="text-muted mt-0.5 text-[13px]">{t('top_share', { top: count(p.top.length), count: p.count, share: share(p.top_share) })}</p>
            <Ranked rows={p.top.map((x, i) => ({ name: names ? x.name : t(`one_${p.kind}`, { n: i + 1 }), amount: x.amount, share: x.share }))} />
          </Card>
        ))}</div>
      ),
    }] : []),
  ]
  return (
    <>
      <p className="text-muted text-sm">{t('span', { start: date(d.start), end: date(d.end) })}{d.compared && <> · {t('against', { start: date(d.compare_start), end: date(d.compare_end) })}</>} · {t('st_currency', { currency: d.currency })}</p>
      {points > 0 && (
        <Link to="/statements" className="border-warn/20 bg-warn-soft text-warn flex items-center gap-3 rounded-xl border px-4 py-3 text-sm hover:underline">
          <AlertTriangle className="size-4.5 shrink-0" aria-hidden /><span className="flex-1">{t(inFile ? 'draft_file' : 'draft_points', { count: points })}</span>{!inFile && <ArrowLeft className="size-4 ltr:rotate-180" aria-hidden />}
        </Link>
      )}
      {d.approval === 'approved' && <p className="text-palm flex items-center gap-2 text-sm font-medium"><LockKeyhole className="size-4" aria-hidden />{t('dash_approved')}</p>}
      {d.approval === 'changed' && <Notice tone="warn">{t('dash_changed')}</Notice>}
      <Cards cards={cards} grid={grid.lead} />
      {open && <Drill start={d.start} end={d.end} of={open} onClose={() => setOpen(null)} />}
    </>
  )
}

type DashCard = { key: string; title: string; size: 1 | 2 | 4; body: ReactNode }
// The first class is for paper, which has one width
const SPAN = { 1: ['', ''], 2: ['col-span-2', 'sm:col-span-2'], 4: ['col-span-4', 'sm:col-span-full'] }

/** The saved order first. A card that is new since then, or had no data that day, stays by its original neighbour. */
function arranged(cards: DashCard[], saved: string[]): DashCard[] {
  const out = saved.flatMap((k) => cards.find((c) => c.key === k) ?? [])
  cards.forEach((c, i) => {
    if (out.includes(c)) return
    const before = cards.slice(0, i).findLast((x) => out.includes(x))
    out.splice(before ? out.indexOf(before) + 1 : 0, 0, c)
  })
  return out
}

/** The cards in the order this user gave them, and a way to change it: by dragging, or with the arrows of each card. */
function Cards({ cards, grid }: { cards: DashCard[]; grid: string }) {
  const { t } = useI18n()
  const { base } = useCompany()
  const inFile = useInFile()
  const saved = useResource<{ cards: string[] }>('/dashboard-layout')
  const [draft, setDraft] = useState<string[] | null>(null)
  const [drag, setDrag] = useState<string | null>(null)
  const [error, setError] = useState<unknown>(null)
  if (!saved.data && !saved.error) return null
  const shown = arranged(cards, draft ?? saved.data?.cards ?? [])
  const place = (key: string, to: number) => {
    const next = shown.map((c) => c.key).filter((k) => k !== key)
    next.splice(to, 0, key)
    setDraft(next)
  }
  const save = async (order: string[]) => {
    setError(null)
    try {
      queryClient.setQueryData([`${base}/dashboard-layout`], await api('PUT', `${base}/dashboard-layout`, { cards: order }))
      setDraft(null)
    } catch (e) { setError(e) }
  }
  const arrow = 'border-rule hover:bg-palm-soft rounded-md border bg-white p-1.5 disabled:opacity-40'
  return (
    <>
      {!inFile && (draft ? (
        <div className="border-palm/40 bg-palm-soft sticky top-2 z-20 flex flex-wrap items-center gap-3 rounded-xl border px-4 py-3 text-sm shadow-card">
          <p className="min-w-60 flex-1">{t('arrange_hint')}</p>
          <Button onClick={() => save([])}><RotateCcw className="size-4" />{t('arrange_reset')}</Button>
          <Button onClick={() => { setDraft(null); setError(null) }}>{t('cancel')}</Button>
          <Button look="main" onClick={() => save(draft)}><Check className="size-4" />{t('arrange_done')}</Button>
        </div>
      ) : <div className="-mt-2 flex justify-end"><Button look="quiet" onClick={() => setDraft(shown.map((c) => c.key))}><LayoutDashboard className="size-4" />{t('arrange')}</Button></div>)}
      <ErrorNotice error={error} />
      <div className={`grid grid-flow-dense gap-4 ${grid}`}>
        {shown.map((c, i) => (
          <div
            key={c.key} data-card={c.key} draggable={!!draft}
            onDragStart={(e) => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', c.key); setDrag(c.key) }}
            onDragOver={(e) => { if (drag) e.preventDefault() }}
            onDrop={(e) => { e.preventDefault(); if (drag && drag !== c.key) place(drag, i); setDrag(null) }}
            onDragEnd={() => setDrag(null)}
            className={`whole relative grid min-w-0 grid-cols-[minmax(0,1fr)] ${SPAN[c.size][inFile === 'pdf' ? 0 : 1]} ${draft ? 'cursor-grab' : ''} ${drag === c.key ? 'opacity-40' : ''}`}
          >
            {c.body}
            {draft && (
              <div className="border-palm/50 hover:border-palm absolute inset-0 z-10 rounded-xl border-2 border-dashed bg-white/60">
                <div className="bg-palm absolute start-2 top-2 flex max-w-[calc(100%-1rem)] items-center gap-1.5 rounded-lg p-1.5 text-sm text-white shadow">
                  <GripVertical className="size-4 shrink-0" aria-hidden /><span className="truncate pe-1 font-medium">{c.title}</span>
                  <span className="text-ink flex gap-1">
                    <button type="button" className={arrow} disabled={!i} aria-label={`${t('move_earlier')}: ${c.title}`} title={t('move_earlier')} onClick={() => place(c.key, i - 1)}><ArrowRight className="size-3.5 ltr:rotate-180" /></button>
                    <button type="button" className={arrow} disabled={i === shown.length - 1} aria-label={`${t('move_later')}: ${c.title}`} title={t('move_later')} onClick={() => place(c.key, i + 1)}><ArrowLeft className="size-3.5 ltr:rotate-180" /></button>
                  </span>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>
    </>
  )
}

function Amount({ h, className }: { h: Headline; className?: string }) {
  const { t, compact, fig } = useI18n()
  const v = h.values[0]
  return <span className={className} title={v ? fig(v) : undefined}>{v === null ? t('not_available') : compact(v)}</span>
}

/** A headline figure over two bars: this period and the same one last year. */
function Lead({ h, open }: { h: Headline; open: (d: Drilled) => void }) {
  const { t, lang, compact } = useI18n()
  const [now, past] = h.values.map((v) => Math.abs(+(v ?? 0)))
  const widest = Math.max(now, past) || 1
  return (
    <button type="button" onClick={() => open(h)} className="border-rule/80 shadow-card hover:border-palm/40 rounded-xl border bg-white p-5 text-start transition-colors">
      <span className="flex items-center justify-between gap-2"><span className="text-muted text-sm">{h[lang]}</span><Growth change={h.change} pct={h.change_pct} good={GOOD[h.key]} /></span>
      <Amount h={h} className={`mt-2 mb-4 block text-[28px] leading-none font-semibold ${h.values[0]?.startsWith('-') ? 'text-bad' : ''}`} />
      <span className="block space-y-1.5" aria-hidden>
        <i className="block h-1.5 rounded-full" style={{ width: `${(now / widest) * 100}%`, background: NOW }} />
        {h.values[1] !== null && <i className="block h-1.5 rounded-full" style={{ width: `${(past / widest) * 100}%`, background: PAST }} />}
      </span>
      {h.values[1] !== null && <span className="text-muted mt-2 block text-xs">{t('last_year')}: {compact(h.values[1])}</span>}
    </button>
  )
}

export function Moved({ d }: { d: AnalysisData }) {
  const { t, lang } = useI18n()
  const b = d.bridge
  const steps = b && [{ label: t('profit_before'), value: b.before, total: true }, ...b.steps.map((s) => ({ label: s[lang], value: s.effect })), { label: t('profit_now'), value: b.now, total: true }]
  return (
    <ChartCard
      title={t('chart_moved')} sub={t('chart_moved_sub')}
      legend={steps ? [[t('raised_profit'), 'var(--color-chart-1)'], [t('lowered_profit'), 'var(--color-chart-down)'], [t('net_profit'), 'var(--color-muted)']] : undefined}
      table={steps ? { head: [t('line'), t('effect')], rows: steps.map((s) => [s.label, s.value]) } : undefined}
    >
      {steps ? <Waterfall steps={steps} /> : <Missing text={t('no_comparative_long')} />}
    </ChartCard>
  )
}

const Missing = ({ text }: { text: string }) => <p className="text-muted grid h-full min-h-32 place-items-center text-center text-sm">{text}</p>

function Structure({ d }: { d: Data }) {
  const { t, date } = useI18n()
  const get = (k: string) => d.tables.position.find((r) => r.key === k)?.values[0] ?? '0'
  const part = (key: string, name: Key, n: number) => ({ name: t(name), value: get(`total_${key}`), colour: `var(--color-chart-${n})` })
  return (
    <ChartCard title={t('chart_structure')} sub={t('as_at', { date: date(d.end) })}>
      <div className="space-y-6">
        <Split label={t('total_assets')} total={get('total_assets')} parts={[part('current_assets', 'block_current_assets', 1), part('non_current_assets', 'block_non_current_assets', 2)]} />
        <Split label={t('funding')} total={get('total_equity_liabilities')} parts={[part('equity', 'block_equity', 1), part('non_current_liabilities', 'block_non_current_liabilities', 2), part('current_liabilities', 'block_current_liabilities', 3)]} />
      </div>
    </ChartCard>
  )
}

function Cash({ d }: { d: Data }) {
  const { t } = useI18n()
  const c = d.cash
  const steps = c && (['cash_start', 'net_operating', 'net_investing', 'net_financing', 'cash_end'] as const).map((k) => ({ label: t(k), value: c[k], total: k.startsWith('cash') }))
  const open = d.issues.some((i) => i.code === 'st_unexplained' && i.params.day === d.end)
  return (
    <ChartCard
      title={t('chart_cash')} sub={t(open ? 'chart_cash_open' : 'chart_cash_sub')}
      legend={steps ? [[t('cash_in'), 'var(--color-chart-1)'], [t('cash_out'), 'var(--color-chart-down)'], [t('cash_balance'), 'var(--color-muted)']] : undefined}
      table={steps ? { head: [t('line'), t('amount')], rows: steps.map((s) => [s.label, s.value]) } : undefined}
    >
      {steps ? <Waterfall steps={steps} /> : <Missing text={t('i_st_no_start')} />}
    </ChartCard>
  )
}

/** Months need their own trial balances. Until there are two, the card says what is missing instead of guessing. */
function Trend({ d }: { d: Data }) {
  const { t, monthName } = useI18n()
  const tr = d.trend
  const series = [{ name: t('revenue'), colour: 'var(--color-chart-1)' }, { name: t('net_profit'), colour: 'var(--color-chart-3)' }]
  const items = tr.months.map((m) => ({ label: monthName(m.end), values: [m.values?.revenue ?? null, m.values?.net_profit ?? null] }))
  if (tr.known < 2) return (
    <Card className="flex flex-wrap items-center justify-between gap-4 p-5">
      <div><h2 className="font-semibold">{t('chart_trend')}</h2><p className="text-muted mt-0.5 max-w-3xl text-sm">{t('trend_missing')}</p></div>
      <Link className={linkLook.plain} to="/imports">{t('nav_imports')}</Link>
    </Card>
  )
  return (
    <ChartCard title={t('chart_trend')} sub={t('trend_sub', { year: tr.year, count: tr.known })} legend={series.map((s) => [s.name, s.colour])} table={{ head: [t('kind_month'), ...series.map((s) => s.name)], rows: items.map((i) => [i.label, ...i.values]) }}>
      <Columns series={series} items={items} />
    </ChartCard>
  )
}

function KeyRatios({ d }: { d: Data }) {
  const inFile = useInFile()
  const { t, lang, measure } = useI18n()
  return (
    <Card className="overflow-hidden">
      <div className="flex items-baseline justify-between px-5 pt-5 pb-3"><h2 className="font-semibold">{t('key_ratios')}</h2>{!inFile && <Link className="text-palm text-[13px] hover:underline" to="/analysis">{t('all_ratios')}</Link>}</div>
      <div className="overflow-x-auto">
        <table className="ledger">
          <thead><tr><th>{t('ratio')}</th><th className="amount">{t('current')}</th><th className="amount">{t('last_year')}</th><th>{t('status')}</th></tr></thead>
          <tbody>
            {RATIOS.map((k) => d.ratios.find((r) => r.key === k)!).map((m) => (
              <tr key={m.key}>
                <td>{m[lang]}</td>
                {m.values.map((v, i) => <td key={i} className={`amount ${i ? 'text-muted' : 'font-semibold'}`}>{v === null ? '-' : measure(v, m.unit)}</td>)}
                <td><RatioStatus status={m.status} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Ranked({ rows }: { rows: { name: string; amount: string; share: string }[] }) {
  const { fig, share } = useI18n()
  const widest = Math.max(...rows.map((r) => +r.share))
  return (
    <ul className="mt-4 space-y-3.5">
      {rows.map((r) => (
        <li key={r.name} className="text-sm">
          <span className="mb-1.5 flex justify-between gap-3"><bdi className="truncate" title={r.name}>{r.name}</bdi><span className="shrink-0 tabular-nums">{fig(r.amount)} <span className="text-muted inline-block min-w-14 text-end text-[13px]">{share(r.share)}</span></span></span>
          <i className="block h-2 rounded-e" style={{ width: `${(+r.share / widest) * 100}%`, background: 'var(--color-chart-1)' }} aria-hidden />
        </li>
      ))}
    </ul>
  )
}
