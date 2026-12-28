import { CalendarRange } from 'lucide-react'
import { type ReactNode, useEffect } from 'react'
import { Link, useSearchParams } from 'react-router'
import type { YearOptions } from './api'
import { useCompany, useResource } from './company'
import { useI18n } from './i18n'
import { Card, Empty, Load, Page, Select, Tabs } from './ui'

const KINDS = ['annual', 'half', 'quarter', 'month', 'ytd'] as const
export type PeriodOption = YearOptions['periods'][number]

/** The chosen period is the address of the page, and stays chosen when moving between statements, analysis and dashboard. */
function usePeriod(years: YearOptions[]) {
  const { company } = useCompany()
  const store = `fin.period.${company.id}`
  const [params, setParams] = useSearchParams()
  const chosen = params.has('kind') ? params : new URLSearchParams(sessionStorage.getItem(store) ?? '')
  // Until the user chooses, show the latest period that can be prepared, the longest one first
  const ready = years.flatMap((y) => y.periods.filter((p) => !p.missing.length).map((p) => ({ y, p })))
  const latest = ready.toSorted((a, b) => b.p.end.localeCompare(a.p.end) || a.p.start.localeCompare(b.p.start))[0]
  const year = years.find((y) => y.year === chosen.get('year')) ?? latest?.y ?? years[0]
  const kind = KINDS.find((k) => k === chosen.get('kind')) ?? latest?.p.kind ?? 'annual'
  const list = year?.periods.filter((p) => p.kind === kind) ?? []
  const period: PeriodOption | undefined = list.find((p) => String(p.number) === chosen.get('n')) ?? list.findLast((p) => !p.missing.length) ?? list[0]
  const choose = (next: { year?: string; kind?: string; n?: string }) => {
    const p = new URLSearchParams({ year: year.year, kind, ...next })
    sessionStorage.setItem(store, p.toString())
    setParams((old) => { for (const k of ['year', 'kind', 'n']) old.delete(k); p.forEach((v, k) => old.set(k, v)); return old }, { replace: true })
  }
  useEffect(() => { if (params.has('kind')) sessionStorage.setItem(store, new URLSearchParams([...params].filter(([k]) => ['year', 'kind', 'n'].includes(k))).toString()) }, [params, store])
  return { years, year, kind, list, period, choose }
}

export function usePeriodLabel() {
  const { t, date } = useI18n()
  return (p: PeriodOption) => p.kind === 'half' ? t(p.number === 1 ? 'half_1' : 'half_2') : p.kind === 'quarter' ? t('quarter_n', { n: p.number }) : p.kind === 'month' ? date(p.end) : t('until', { date: date(p.end) })
}

function PeriodBar({ at }: { at: ReturnType<typeof usePeriod> }) {
  const { t } = useI18n()
  const label = usePeriodLabel()
  return (
    <Card className="no-print flex flex-wrap items-center gap-3 p-3">
      <CalendarRange className="text-palm ms-1 size-5" aria-hidden />
      <Select className="w-28!" aria-label={t('fiscal_year')} value={at.year.year} onChange={(e) => at.choose({ year: e.target.value })}>
        {at.years.map((y) => <option key={y.year}>{y.year}</option>)}
      </Select>
      <Tabs value={at.kind} onChange={(k) => at.choose({ kind: k })} items={KINDS.map((k) => [k, t(`kind_${k}`)])} />
      {at.list.length > 1 && (
        <Select className="w-52!" aria-label={t('period')} value={at.period?.number} onChange={(e) => at.choose({ n: e.target.value })}>
          {at.list.map((p) => <option key={p.number} value={p.number}>{label(p)}{p.missing.length ? ` (${t('no_data')})` : p.approved ? ` (${t('approved')})` : ''}</option>)}
        </Select>
      )}
    </Card>
  )
}

/** A page about one period: the picker above, then the content once the period has its trial balances. */
export function PeriodPage({ title, sub, actions, none, children }: {
  title: string; sub?: ReactNode; actions?: (p: PeriodOption) => ReactNode; none: ReactNode; children: (p: PeriodOption) => ReactNode
}) {
  const q = useResource<YearOptions[]>('/statements/periods')
  return (
    <Load q={q}>
      {(years) => years.some((y) => y.periods.some((p) => !p.missing.length))
        ? <Chosen {...{ years, title, sub, actions }}>{children}</Chosen> : <Page title={title} sub={sub}>{none}</Page>}
    </Load>
  )
}

function Chosen({ years, title, sub, actions, children }: {
  years: YearOptions[]; title: string; sub?: ReactNode; actions?: (p: PeriodOption) => ReactNode; children: (p: PeriodOption) => ReactNode
}) {
  const { t, date } = useI18n()
  const at = usePeriod(years)
  const p = at.period
  return (
    <Page title={title} sub={sub} actions={p && !p.missing.length && actions?.(p)}>
      <PeriodBar at={at} />
      {!p ? <Empty title={t('st_no_ytd')} /> : p.missing.length ? (
        <Empty title={t('st_missing')} hint={t('st_missing_hint', { dates: p.missing.map(date).join('، ') })}>
          <Link className="text-palm underline" to="/imports">{t('nav_imports')}</Link>
        </Empty>
      ) : children(p)}
    </Page>
  )
}
