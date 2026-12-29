import { Download, LockKeyhole } from 'lucide-react'
import { Fragment, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { type Approval, type DetailAccount, type Entry, type Issue, ROLES, type Statements as Report, type StatementRow, type Unmapped } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { type PeriodOption, PeriodPage } from '../period'
import { Logo, ReportFiles } from '../report'
import { Badge, Button, Card, Empty, linkLook, Load, Modal, Notice, Select, Tabs } from '../ui'
import { ApproveStatements, ApprovedBar } from './StatementApproval'
import { AddEntry, Entries, MoveAnimals, ShowGross, useEntryText } from './StatementEntries'
import { Answers } from './StatementAnswers'
import { Placements } from './Placements'
import { Trace } from './TrialBalances'

const TABS = ['position', 'profit', 'comprehensive', 'equity', 'cash_flows'] as const
type Tab = (typeof TABS)[number]
export type PartnerKind = 'customer_balances' | 'supplier_balances'
export type Ready = Extract<Report, { blocked: false }>
type Open = { modal: 'row'; row: StatementRow } | { modal: 'partners'; kind: PartnerKind } | { modal: 'entries' } | { modal: 'answers' } | { modal: 'add'; draft?: Partial<Entry> } | { modal: 'gross' | 'animals'; issue: Issue }

export function Statements() {
  const { t, lang } = useI18n()
  const { base } = useCompany()
  const [params, setParams] = useSearchParams()
  const compare = params.get('compare') === 'last_year' ? 'last_year' : 'year_end'
  return (
    <PeriodPage
      title={t('nav_statements')} none={<Empty title={t('st_none')} hint={t('st_none_hint')} />}
      actions={(p) => (
        <>
          <ReportFiles<Report>
            report="statements" kinds={['pdf']} title={t('nav_statements')} start={p.start} end={p.end}
            path={`/statements?start=${p.start}&end=${p.end}&compare=${compare}`} draw={(r) => !r.blocked && <StatementsFile r={r} />}
          />
          <a className={linkLook.plain} href={`/api${base}/statements/file?start=${p.start}&end=${p.end}&lang=${lang}&compare=${compare}`}><Download className="size-4" />{t('export_excel')}</a>
        </>
      )}
    >
      {(p) => <Period key={p.start + p.end} period={p} compare={compare} setCompare={(c) => setParams((old) => { old.set('compare', c); return old }, { replace: true })} />}
    </PeriodPage>
  )
}

/** Every statement on its own sheet, then what still needs review. */
function StatementsFile({ r }: { r: Ready }) {
  const { t, time } = useI18n()
  const issue = useIssueText()
  const approvedLine = useApprovedLine()
  const tabs = TABS.filter((x) => (x === 'equity' ? r.statements.equity.tables.some(Boolean) : r.statements[x].available.some(Boolean)) && !(x === 'comprehensive' && r.statements.comprehensive.no_other))
  const main = r.issues.filter((i) => i.severity !== 'info')
  return (
    <div className="text-ink">
      {tabs.map((tab) => (
        <article key={tab} className={`sheet ${tab === 'equity' ? 'wide' : r.statements[tab].rows.length > 38 ? 'tight many' : r.statements[tab].rows.length > 28 ? 'tight' : ''}`}>
          <Heading report={r} tab={tab} />
          {tab === 'equity' ? <Equity report={r} /> : <Table report={r} tab={tab} open={() => {}} />}
          <Signatures />
        </article>
      ))}
      <article className="sheet">
        <h2 className="text-palm border-palm mb-4 border-b-2 pb-2 text-lg font-semibold">{t('st_notes')}</h2>
        {r.approval && <p className="mb-4 font-semibold">{approvedLine(r.approval)}</p>}
        {r.issues.length === 0 && <p>{t('st_done')}</p>}
        {main.length > 0 && <><p className="text-warn mb-2 font-semibold">{t(r.approval ? 'approved_points' : 'st_points')}</p><ul className="mb-5 list-disc space-y-1.5 ps-5">{main.map((i, n) => <li key={n}>{issue(i)}</li>)}</ul></>}
        {main.length < r.issues.length && <ul className="text-muted list-disc space-y-1.5 ps-5">{r.issues.filter((i) => i.severity === 'info').map((i, n) => <li key={n}>{issue(i)}</li>)}</ul>}
        <p className="text-muted mt-6 text-xs">{t('made_at', { time: time(new Date().toISOString()) })}</p>
      </article>
    </div>
  )
}

/** Room to sign by hand under each statement. */
function Signatures() {
  const { t } = useI18n()
  return (
    <div className="whole signatures text-muted grid grid-cols-3 gap-10 px-4 text-center text-xs">
      {(['sign_prepared', 'sign_finance', 'sign_management'] as const).map((k) => <p key={k} className="border-ink/40 border-t pt-1.5">{t(k)}</p>)}
    </div>
  )
}

export function useApprovedLine() {
  const { t, time } = useI18n()
  return (a: Approval) => t('approved_by', { by: a.by, at: time(a.at) })
}

export function useIssueText() {
  const { coded, date } = useI18n()
  return (i: Issue) => coded('i', i.code, i.params.day ? { ...i.params, day: date(String(i.params.day)) } : i.params)
}

/** Accounts that still need a line hold every report up. */
export function Blocked({ unmapped }: { unmapped: Unmapped[] }) {
  const { t, name } = useI18n()
  return (
    <Card className="space-y-3 p-5">
      <p className="font-semibold">{t('st_blocked', { count: unmapped.length })}</p>
      <p className="text-sm">{t('st_blocked_hint')}</p>
      <ul className="text-muted text-sm">{unmapped.slice(0, 5).map((a) => <li key={a.code}><bdi>{a.code}</bdi> <bdi>{name(a)}</bdi></li>)}</ul>
      <Link className={linkLook.main} to="/statement-lines">{t('map_accounts')}</Link>
    </Card>
  )
}

type Compare = 'year_end' | 'last_year'
function Period({ period, compare, setCompare }: { period: PeriodOption; compare: Compare; setCompare: (c: Compare) => void }) {
  const { t } = useI18n()
  const { canPrepare, canApprove, company } = useCompany()
  const q = useResource<Report>(`/statements?start=${period.start}&end=${period.end}&compare=${compare}`)
  const [tab, setTab] = useState<Tab>('position')
  const [open, setOpen] = useState<Open | null>(null)
  const close = () => setOpen(null)
  return (
    <Load q={q}>
      {(r) => r.blocked ? <Blocked unmapped={r.unmapped} /> : (
        <>
          {r.approval && <ApprovedBar approval={r.approval} />}
          <Points report={r} canEdit={canPrepare && !r.approval} open={setOpen} />
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2 p-3">
              <Tabs value={tab} onChange={setTab} items={TABS.filter((x) => x !== 'comprehensive' || !r.statements.comprehensive.no_other).map((x) => [x, t(`st_${x}`)])} />
              <span className="flex flex-wrap items-center gap-2">
                {r.partner_splits.length > 0 && ROLES.indexOf(company.role) < 3 && r.partner_splits.map((s) => (
                  <Button key={s.kind} look="quiet" onClick={() => setOpen({ modal: 'partners', kind: s.kind })}>{t(`opposite_${s.kind}`)}</Button>
                ))}
                {r.questions.length > 0 && <Button look="quiet" onClick={() => setOpen({ modal: 'answers' })}>{t('answers')}</Button>}
                <Button look="quiet" onClick={() => setOpen({ modal: 'entries' })}>{t('entries')} {r.entries.length > 0 && `(${r.entries.length})`}</Button>
              </span>
            </div>
            <div className="border-rule no-print flex flex-wrap items-center gap-3 border-t px-4 py-2 text-sm">
              {r.approval ? <Badge tone="green"><LockKeyhole className="me-1 inline size-3" />{t('approved')}</Badge> : r.final ? <Badge tone="green">{t('st_done')}</Badge> : <Badge tone="amber">{t('st_open')}</Badge>}
              <CentsButton />
              {canApprove && !r.approval && <ApproveStatements report={r} />}
              {tab === 'position' && period.kind !== 'annual' && (
                <label className="ms-auto flex items-center gap-2">
                  {t('compare_with')}
                  <Select className="w-64! py-1!" value={r.compare} disabled={!!r.approval} onChange={(e) => setCompare(e.target.value as Compare)}>
                    <option value="year_end">{t('compare_year_end')}</option><option value="last_year">{t('compare_last_year')}</option>
                  </Select>
                </label>
              )}
            </div>
          </Card>
          <article className={`a4 ${tab === 'equity' ? 'a4-wide' : ''}`}>
            <Heading report={r} tab={tab} />
            {tab === 'equity' ? <Equity report={r} /> : <Table report={r} tab={tab} open={(row) => setOpen({ modal: 'row', row })} />}
          </article>
          {open?.modal === 'row' && <Behind report={r} row={open.row} tab={tab} onClose={close} />}
          {open?.modal === 'partners' && <Placements kind={open.kind} end={r.end} canPlace={canPrepare && !r.approval} onClose={close} />}
          {open?.modal === 'entries' && <Entries onAdd={canPrepare && !r.approval ? () => setOpen({ modal: 'add', draft: { as_of: r.end } }) : undefined} onClose={close} />}
          {open?.modal === 'answers' && <Answers questions={r.questions} canEdit={canPrepare && !r.approval} onClose={close} />}
          {open?.modal === 'gross' && <ShowGross issue={open.issue} onClose={close} />}
          {open?.modal === 'animals' && <MoveAnimals issue={open.issue} accounts={r.accounts} onClose={close} />}
          {open?.modal === 'add' && <AddEntry draft={open.draft} onClose={close} />}
        </>
      )}
    </Load>
  )
}

/** The top of a printed statement: whose it is, which one, and for when. */
function Heading({ report: r, tab }: { report: Ready; tab: Tab }) {
  const { t, name, date, hijri } = useI18n()
  const { company } = useCompany()
  const approvedLine = useApprovedLine()
  return (
    <div className="relative px-4 pt-4 pb-6 text-center">
      <Logo className="mx-auto mb-3 h-16 max-w-44 sm:absolute sm:start-6 sm:top-4 sm:mb-0" />
      <p className="text-muted text-sm">{name(company)}</p>
      <h2 className="mt-1 text-xl font-semibold">{t(`title_${tab}`)}</h2>
      <p className="mt-1 text-sm">{tab === 'position' ? <>{t('as_at', { date: date(r.end) })} · {hijri(r.end)}</> : t('span', { start: date(r.start), end: date(r.end) })}</p>
      <p className="text-muted mt-1 text-xs">{t('st_currency', { currency: r.currency })} {tab === 'cash_flows' && t('st_indirect')}</p>
      {r.approval ? <p className="text-palm mt-1 text-xs font-semibold">{approvedLine(r.approval)}</p> : !r.final && <p className="text-warn mt-1 text-xs font-semibold">{t('st_open')}</p>}
    </div>
  )
}

export function CentsButton() {
  const { t, cents, toggleCents } = useI18n()
  return <Button look="quiet" aria-pressed={cents} onClick={toggleCents}>{t(cents ? 'cents_hide' : 'cents_show')}</Button>
}

/** What stands between a draft and finished statements, each with the step that settles it. */
function Points({ report, canEdit, open }: { report: Ready; canEdit: boolean; open: (o: Open) => void }) {
  const { t } = useI18n()
  const text = useIssueText()
  const action = (i: Issue) => {
    if (!canEdit) return null
    if (i.code === 'st_unexplained') {
      const credit = String(i.params.dividends)
      return <Button look="quiet" onClick={() => open({ modal: 'add', draft: { kind: 'dividends', as_of: String(i.params.day), amount: /[1-9]/.test(credit) ? credit : '' } })}>{t('explain')}</Button>
    }
    if (i.code === 'st_tax_partner') return <Button look="quiet" onClick={() => open({ modal: 'partners', kind: 'supplier_balances' })}>{t('confirm_line')}</Button>
    if (i.code === 'st_opposite') return i.params.to_line ? <Button look="quiet" onClick={() => open({ modal: 'gross', issue: i })}>{t('show_gross')}</Button> : null
    if (i.code === 'st_animals') return <Button look="quiet" onClick={() => open({ modal: 'animals', issue: i })}>{t('move_animals')}</Button>
    if (i.code === 'st_ask_non_cash') return <Button look="quiet" onClick={() => open({ modal: 'add', draft: { kind: 'non_cash', as_of: String(i.params.day), from_line: 'investments' } })}>{t('record_it')}</Button>
    if (/^st_(ask|over|loans)_/.test(i.code)) return <Button look="quiet" onClick={() => open({ modal: 'answers' })}>{t('answer')}</Button>
    if (/^st_(no|gap)_(customer|supplier)_balances$/.test(i.code)) return <Link className="text-palm underline" to="/imports">{t('nav_imports')}</Link>
    return null
  }
  if (!report.issues.length) return null
  const main = report.issues.filter((i) => i.severity !== 'info')
  const minor = report.issues.filter((i) => i.severity === 'info')
  const list = (items: Issue[]) => <ul className="space-y-1">{items.map((i, n) => <li key={n} className="flex flex-wrap items-center justify-between gap-x-4"><span>{text(i)}</span>{action(i)}</li>)}</ul>
  return (
    <>
      {main.length > 0 && <Notice tone={report.approval ? 'info' : main.some((i) => i.severity === 'error') ? 'bad' : 'warn'}><p className="mb-1 font-semibold">{t(report.approval ? 'approved_points' : 'st_points')}</p>{list(main)}</Notice>}
      {minor.length > 0 && <Notice>{list(minor)}</Notice>}
    </>
  )
}

function Table({ report, tab, open }: { report: Ready; tab: Exclude<Tab, 'equity'>; open: (r: StatementRow) => void }) {
  const { t, fig, money, date, lang, share } = useI18n()
  const s = report.statements[tab]
  // The change stands right after the two columns it compares; the year to date, if any, follows it
  const compared = s.available[0] && s.available[1]
  return (
    <div className="overflow-x-auto">
      <table className="ledger statement">
        <thead>
          <tr>
            <th>{t('line')}</th>
            {s.columns.map((c, i) => (
              <Fragment key={i}>
                <th className="amount align-bottom">
                  {c.kind === 'date' ? t('as_at', { date: date(c.end) }) : <>{c.kind === 'ytd' && <span className="block">{t('kind_ytd')}</span>}<span className="block">{date(c.start!)}</span><span className="block">{t('until', { date: date(c.end) })}</span></>}
                </th>
                {i === 1 && compared && <th className="amount align-bottom">{t('change_pct')}</th>}
              </Fragment>
            ))}
          </tr>
        </thead>
        <tbody>
          {s.rows.map((r) => (
            <tr key={r.key} className={`is-${r.kind}`}>
              <td>{r.lines.length ? <button type="button" className="hover:text-palm text-start decoration-dotted underline-offset-4 hover:underline" onClick={() => open(r)}>{r[lang]}</button> : r[lang]}</td>
              {r.values.map((v, i) => (
                <Fragment key={i}>
                  <td className="amount" title={v ? money(v) : undefined}>
                    <span>{r.kind === 'heading' ? '' : s.available[i] ? fig(v) : r.kind === 'total' ? t('not_available') : ''}</span>
                  </td>
                  {i === 1 && compared && <td className="amount text-muted text-[13px]">{r.change_pct ? share(r.change_pct) : ''}</td>}
                </Fragment>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Equity({ report }: { report: Ready }) {
  const { t, fig, date, lang } = useI18n()
  const s = report.statements.equity
  return s.tables.map((table, i) => (
    <div key={i} className="overflow-x-auto pb-4">
      <h3 className="px-4 pt-3 font-semibold">{t('span', { start: date(s.columns[i].start!), end: date(s.columns[i].end) })}</h3>
      {!table ? <p className="text-muted px-4 py-3 text-sm">{t('not_available')}</p> : (
        <table className="ledger statement">
          <thead><tr><th>{t('line')}</th>{table.columns.map((c) => <th key={c.key} className="amount">{c[lang]}</th>)}<th className="amount">{t('total')}</th></tr></thead>
          <tbody>
            {table.rows.map((r) => (
              <tr key={r.key} className={`is-${r.kind}`}>
                <td className="min-w-52">{r[lang]}</td>
                {[...table.columns.map((c) => r.cells[c.key]), r.value].map((v, n) => <td key={n} className="amount"><span>{fig(v)}</span></td>)}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  ))
}

/** Adds decimal strings exactly. Unknown when every part is unknown. */
export function sum(values: (string | null)[]): string | null {
  const known = values.filter((v) => v !== null)
  if (!known.length) return null
  const total = known.reduce((s, v) => {
    const [whole, part = ''] = v.replace('-', '').split('.')
    const x = BigInt(whole + part.padEnd(4, '0'))
    return v.startsWith('-') ? s - x : s + x
  }, 0n)
  const s = String(total < 0n ? -total : total).padStart(5, '0')
  return `${total < 0n ? '-' : ''}${s.slice(0, -4)}.${s.slice(-4).replace(/00$/, '')}`
}

/** The accounts and decisions a figure is made of, down to the cell each came from. */
export function Behind({ report, row, tab, onClose }: { report: Ready; row: Pick<StatementRow, 'ar' | 'en' | 'lines' | 'entries'>; tab: Tab; onClose: () => void }) {
  const { t, money, name, lang, date } = useI18n()
  const entryText = useEntryText()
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
          {accounts.length > 1 && (
            <tfoot><tr><td colSpan={2}>{t('total')}</td>{(flows ? [accounts.map((a) => a.values[0]), accounts.map((a) => a.start)] : [0, 1].map((i) => accounts.map((a) => a.values[i]))).map((v, i) => <td key={i} className="amount">{cell(sum(v))}</td>)}<td /></tr></tfoot>
          )}
        </table>
      </div>
      {tab === 'position' && splits.map((s) => (
        <p key={s.kind} className="mt-3 text-sm">{t(`split_${s.kind}`, { amount: s.moved.map((m) => money(m.amount)).join(' + ') })}</p>
      ))}
      {entries.map((e) => <p key={e.id} className="mt-3 text-sm">{entryText(e)}، {date(e.as_of)}. {e.reason}</p>)}
    </Modal>
  )
}
