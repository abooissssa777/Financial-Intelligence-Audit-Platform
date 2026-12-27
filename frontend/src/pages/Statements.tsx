import { Download } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { type DetailAccount, type Entry, type Issue, ROLES, type Statements as Report, type StatementRow, type YearOptions } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import type { Key } from '../messages'
import { Badge, Button, Card, Empty, Load, Modal, Notice, Page, Select, Tabs } from '../ui'
import { AddEntry, Entries } from './StatementEntries'
import { Placements } from './Placements'
import { Trace } from './TrialBalances'

const KINDS = ['annual', 'half', 'quarter', 'month', 'ytd'] as const
const TABS = ['position', 'profit', 'comprehensive', 'equity', 'cash_flows'] as const
type Tab = (typeof TABS)[number]
type Option = YearOptions['periods'][number]
export type PartnerKind = 'customer_balances' | 'supplier_balances'
type Open = { modal: 'row'; row: StatementRow } | { modal: 'partners'; kind: PartnerKind } | { modal: 'entries' } | { modal: 'add'; draft?: Partial<Entry> }

export function Statements() {
  const { t } = useI18n()
  const q = useResource<YearOptions[]>('/statements/periods')
  return (
    <Load q={q}>
      {(years) => years.some((y) => y.periods.some((p) => !p.missing.length)) ? <Chosen years={years} />
        : <Page title={t('nav_statements')}><Empty title={t('st_none')} hint={t('st_none_hint')} /></Page>}
    </Load>
  )
}

function Chosen({ years }: { years: YearOptions[] }) {
  const { t, date, lang } = useI18n()
  const { base } = useCompany()
  const [params, setParams] = useSearchParams()
  // Until the user chooses, show the latest period that can be prepared, the longest one first
  const ready = years.flatMap((y) => y.periods.filter((p) => !p.missing.length).map((p) => ({ y, p })))
  const latest = ready.toSorted((a, b) => b.p.end.localeCompare(a.p.end) || a.p.start.localeCompare(b.p.start))[0]
  const year = years.find((y) => y.year === params.get('year')) ?? latest.y
  const kind = KINDS.find((k) => k === params.get('kind')) ?? latest.p.kind
  const list = year.periods.filter((p) => p.kind === kind)
  const period = list.find((p) => String(p.number) === params.get('n')) ?? list.findLast((p) => !p.missing.length) ?? list[0]
  const go = (next: Record<string, string>) => setParams({ year: year.year, kind, ...next }, { replace: true })
  const label = (p: Option) => p.kind === 'half' ? t(p.number === 1 ? 'half_1' : 'half_2') : p.kind === 'quarter' ? t('quarter_n', { n: p.number }) : p.kind === 'month' ? date(p.end) : t('until', { date: date(p.end) })
  const compare = params.get('compare') === 'last_year' ? 'last_year' : 'year_end'
  const exportable = period && !period.missing.length
  return (
    <Page
      title={t('nav_statements')}
      actions={exportable && (
        <a className="bg-palm hover:bg-palm/90 inline-flex items-center gap-2 rounded-md px-4 py-2 text-sm font-medium text-white" href={`/api${base}/statements/file?start=${period.start}&end=${period.end}&lang=${lang}&compare=${compare}`}>
          <Download className="size-4" />{t('export_excel')}
        </a>
      )}
    >
      <Card className="flex flex-wrap items-center gap-3 p-3">
        <Select className="w-32!" aria-label={t('fiscal_year')} value={year.year} onChange={(e) => setParams({ year: e.target.value, kind }, { replace: true })}>
          {years.map((y) => <option key={y.year}>{y.year}</option>)}
        </Select>
        <Tabs value={kind} onChange={(k) => setParams({ year: year.year, kind: k }, { replace: true })} items={KINDS.map((k) => [k, t(`kind_${k}`)])} />
        {list.length > 1 && (
          <Select className="w-52!" aria-label={t('period')} value={period?.number} onChange={(e) => go({ n: e.target.value })}>
            {list.map((p) => <option key={p.number} value={p.number}>{label(p)}{p.missing.length ? ` (${t('no_data')})` : ''}</option>)}
          </Select>
        )}
      </Card>
      {!period ? <Empty title={t('st_no_ytd')} /> : period.missing.length ? (
        <Empty title={t('st_missing')} hint={t('st_missing_hint', { dates: period.missing.map(date).join('، ') })}>
          <Link className="text-palm underline" to="/imports">{t('nav_imports')}</Link>
        </Empty>
      ) : <Period key={period.start + period.end} period={period} compare={compare} setCompare={(c) => setParams((p) => { p.set('compare', c); return p }, { replace: true })} />}
    </Page>
  )
}

type Compare = 'year_end' | 'last_year'
function Period({ period, compare, setCompare }: { period: Option; compare: Compare; setCompare: (c: Compare) => void }) {
  const { t, name } = useI18n()
  const { canPrepare, company } = useCompany()
  const q = useResource<Report>(`/statements?start=${period.start}&end=${period.end}&compare=${compare}`)
  const [tab, setTab] = useState<Tab>('position')
  const [open, setOpen] = useState<Open | null>(null)
  const close = () => setOpen(null)
  return (
    <Load q={q}>
      {(r) => r.blocked ? (
        <Card className="space-y-3 p-5">
          <p className="font-semibold">{t('st_blocked', { count: r.unmapped.length })}</p>
          <p className="text-sm">{t('st_blocked_hint')}</p>
          <ul className="text-muted text-sm">{r.unmapped.slice(0, 5).map((a) => <li key={a.code}><bdi>{a.code}</bdi> <bdi>{name(a)}</bdi></li>)}</ul>
          <Link className="bg-palm hover:bg-palm/90 inline-flex rounded-md px-4 py-2 text-sm font-medium text-white" to="/statement-lines">{t('map_accounts')}</Link>
        </Card>
      ) : (
        <>
          <Points report={r} open={setOpen} />
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2 p-3">
              <Tabs value={tab} onChange={setTab} items={TABS.filter((x) => x !== 'comprehensive' || !r.statements.comprehensive.no_other).map((x) => [x, t(`st_${x}`)])} />
              <span className="flex flex-wrap items-center gap-2">
                {r.partner_splits.length > 0 && ROLES.indexOf(company.role) < 3 && r.partner_splits.map((s) => (
                  <Button key={s.kind} look="quiet" onClick={() => setOpen({ modal: 'partners', kind: s.kind })}>{t(`opposite_${s.kind}`)}</Button>
                ))}
                <Button look="quiet" onClick={() => setOpen({ modal: 'entries' })}>{t('entries')} {r.entries.length > 0 && `(${r.entries.length})`}</Button>
              </span>
            </div>
            <div className="border-rule flex flex-wrap items-center gap-3 border-t px-4 py-2 text-sm">
              {r.final ? <Badge tone="green">{t('st_done')}</Badge> : <Badge tone="amber">{t('st_open')}</Badge>}
              <span className="text-muted">{t('st_currency', { currency: r.currency })} {tab === 'cash_flows' && t('st_indirect')}</span>
              {tab === 'position' && period.kind !== 'annual' && (
                <label className="ms-auto flex items-center gap-2">
                  {t('compare_with')}
                  <Select className="w-64! py-1!" value={compare} onChange={(e) => setCompare(e.target.value as Compare)}>
                    <option value="year_end">{t('compare_year_end')}</option><option value="last_year">{t('compare_last_year')}</option>
                  </Select>
                </label>
              )}
            </div>
            {tab === 'equity' ? <Equity report={r} /> : <Table report={r} tab={tab} open={(row) => setOpen({ modal: 'row', row })} />}
          </Card>
          {open?.modal === 'row' && <Behind report={r} row={open.row} tab={tab} onClose={close} />}
          {open?.modal === 'partners' && <Placements kind={open.kind} end={r.end} canPlace={canPrepare} onClose={close} />}
          {open?.modal === 'entries' && <Entries onAdd={canPrepare ? () => setOpen({ modal: 'add', draft: { as_of: r.end } }) : undefined} onClose={close} />}
          {open?.modal === 'add' && <AddEntry draft={open.draft} onClose={close} />}
        </>
      )}
    </Load>
  )
}

/** What stands between a draft and finished statements, each with the step that settles it. */
function Points({ report, open }: { report: Extract<Report, { blocked: false }>; open: (o: Open) => void }) {
  const { t, coded, date } = useI18n()
  const { canPrepare } = useCompany()
  const text = (i: Issue) => coded('i', i.code, i.params.day ? { ...i.params, day: date(String(i.params.day)) } : i.params)
  const action = (i: Issue) => {
    if (!canPrepare) return null
    if (i.code === 'st_unexplained') {
      const credit = String(i.params.dividends)
      return <Button look="quiet" onClick={() => open({ modal: 'add', draft: { kind: 'dividends', as_of: String(i.params.day), amount: /[1-9]/.test(credit) ? credit : '' } })}>{t('explain')}</Button>
    }
    if (i.code === 'st_tax_partner') return <Button look="quiet" onClick={() => open({ modal: 'partners', kind: 'supplier_balances' })}>{t('confirm_line')}</Button>
    if (i.code === 'st_lease_split') return <Button look="quiet" onClick={() => open({ modal: 'add', draft: { kind: 'reclass', as_of: report.end, from_line: 'lease_non_current', to_line: 'lease_current' } })}>{t('explain')}</Button>
    if (/^st_(no|gap)_(customer|supplier)_balances$/.test(i.code)) return <Link className="text-palm underline" to="/imports">{t('nav_imports')}</Link>
    return null
  }
  if (!report.issues.length) return null
  const main = report.issues.filter((i) => i.severity !== 'info')
  const minor = report.issues.filter((i) => i.severity === 'info')
  const list = (items: Issue[]) => <ul className="space-y-1">{items.map((i, n) => <li key={n} className="flex flex-wrap items-center justify-between gap-x-4"><span>{text(i)}</span>{action(i)}</li>)}</ul>
  return (
    <>
      {main.length > 0 && <Notice tone={main.some((i) => i.severity === 'error') ? 'bad' : 'warn'}><p className="mb-1 font-semibold">{t('st_points')}</p>{list(main)}</Notice>}
      {minor.length > 0 && <Notice>{list(minor)}</Notice>}
    </>
  )
}

const tone = (kind: string) => ({ heading: 'font-semibold text-palm', subtotal: 'font-semibold', total: 'font-semibold', warning: 'text-warn' })[kind] ?? ''
const rule = (kind: string) => kind === 'total' ? 'border-ink! border-t border-b-3! [border-bottom-style:double]!' : kind === 'subtotal' ? 'border-ink! border-t' : ''

function Table({ report, tab, open }: { report: Extract<Report, { blocked: false }>; tab: Exclude<Tab, 'equity'>; open: (r: StatementRow) => void }) {
  const { t, money, date, lang } = useI18n()
  const s = report.statements[tab]
  return (
    <div className="overflow-x-auto">
      <table className="ledger">
        <thead>
          <tr>
            <th />
            {s.columns.map((c, i) => (
              <th key={i} className="amount align-bottom">
                {c.kind === 'date' ? t('as_at', { date: date(c.end) }) : <>{c.kind === 'ytd' && <span className="block">{t('kind_ytd')}</span>}<span className="block">{date(c.start!)}</span><span className="block">{t('until', { date: date(c.end) })}</span></>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {s.rows.map((r) => (
            <tr key={r.key}>
              <td className={tone(r.kind)}>
                {r.lines.length ? <button type="button" className="hover:text-palm text-start underline decoration-dotted underline-offset-4" onClick={() => open(r)}>{r[lang]}</button> : r[lang]}
              </td>
              {r.values.map((v, i) => (
                <td key={i} className={`amount ${tone(r.kind)} ${rule(r.kind)}`}>
                  {r.kind === 'heading' ? '' : !s.available[i] ? <span className="text-muted">{r.kind === 'total' ? t('not_available') : ''}</span> : v && /[1-9]/.test(v) ? money(v) : <span className="text-muted">-</span>}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Equity({ report }: { report: Extract<Report, { blocked: false }> }) {
  const { t, money, date, lang } = useI18n()
  const s = report.statements.equity
  return s.tables.map((table, i) => (
    <div key={i} className="overflow-x-auto pb-4">
      <h3 className="px-4 pt-3 font-semibold">{t('span', { start: date(s.columns[i].start!), end: date(s.columns[i].end) })}</h3>
      {!table ? <p className="text-muted px-4 py-3 text-sm">{t('not_available')}</p> : (
        <table className="ledger">
          <thead><tr><th />{table.columns.map((c) => <th key={c.key} className="amount">{c[lang]}</th>)}<th className="amount">{t('total')}</th></tr></thead>
          <tbody>
            {table.rows.map((r) => (
              <tr key={r.key}>
                <td className={`min-w-52 ${tone(r.kind)}`}>{r[lang]}</td>
                {[...table.columns.map((c) => r.cells[c.key]), r.value].map((v, n) => <td key={n} className={`amount ${tone(r.kind)} ${rule(r.kind)}`}>{/[1-9]/.test(v) ? money(v) : <span className="text-muted">-</span>}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  ))
}

/** The accounts and decisions a figure is made of, down to the cell each came from. */
function Behind({ report, row, tab, onClose }: { report: Extract<Report, { blocked: false }>; row: StatementRow; tab: Tab; onClose: () => void }) {
  const { t, money, name, lang, date } = useI18n()
  const [trace, setTrace] = useState<DetailAccount | null>(null)
  const accounts = report.accounts.filter((a) => row.lines.includes(a.line))
  const entries = report.entries.filter((e) => row.entries.includes(e.id))
  const splits = report.partner_splits.filter((s) => row.entries.some((e) => e.startsWith(`${s.kind}:`)))
  if (trace) return <Trace batch={trace.batch_id!} line={{ code: trace.code, source_row_id: trace.source_row_id! }} onClose={() => setTrace(null)} />
  const cell = (v: string | null) => v === null ? t('not_available') : /[1-9]/.test(v) ? money(v) : '-'
  // Behind a cash flow stand the balances at both ends of the period; elsewhere, the same columns as the statement
  const flows = tab === 'cash_flows'
  const heads = flows ? [t('end_or_movement'), t('start_balance')] : tab === 'position' ? [date(report.end), date(report.compare_day)] : [t('current'), t('comparative')]
  return (
    <Modal title={row[lang]} open wide onClose={onClose}>
      <p className="text-muted mb-3 text-sm">{t('behind_hint')}</p>
      <div className="overflow-x-auto">
        <table className="ledger">
          <thead>
            <tr><th>{t('f_code')}</th><th>{t('f_name')}</th>{heads.map((h) => <th key={h} className="amount">{h}</th>)}<th /></tr>
          </thead>
          <tbody>
            {accounts.map((a) => (
              <tr key={a.id}>
                <td className="tabular-nums"><bdi>{a.code}</bdi></td><td>{name(a)}</td>
                {(flows ? [a.values[0], a.start ?? '0'] : a.values).map((v, i) => <td key={i} className="amount">{cell(v)}</td>)}
                <td>{a.source_row_id && <Button look="quiet" aria-label={`${t('trace')} ${a.code}`} onClick={() => setTrace(a)}>{t('trace')}</Button>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {tab === 'position' && splits.map((s) => (
        <p key={s.kind} className="mt-3 text-sm">{t(`split_${s.kind}`, { amount: s.moved.map((m) => money(m.amount)).join(' + ') })}</p>
      ))}
      {entries.map((e) => <p key={e.id} className="mt-3 text-sm">{t(`entry_${e.kind}` as Key)}: {money(e.amount)}، {date(e.as_of)}. {e.reason}</p>)}
    </Modal>
  )
}
