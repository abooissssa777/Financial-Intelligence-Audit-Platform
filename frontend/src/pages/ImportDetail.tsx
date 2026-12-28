import { useQuery } from '@tanstack/react-query'
import { Download, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { useLocation, useNavigate, useParams } from 'react-router'
import { ACCOUNT_TYPES, api, type Batch, type Issue, type Mapping as LineMapping, type Preview, type Row } from '../api'
import { useCompany, useResource, useYears } from '../company'
import { useI18n } from '../i18n'
import type { Key } from '../messages'
import { LinePicker } from '../LinePicker'
import { TotalsTable } from '../TotalsTable'
import {
  Badge, Button, Card, Check, ErrorNotice, Field, FormModal, Input, linkLook, Load, Notice, Page, Pager, ReasonField, Select, StatusBadge, Tabs, useAction,
} from '../ui'

const REPEATED = ['total_row', 'label_row', 'summary_account']
const FIELD_ORDER = [
  'code', 'code_name', 'name', 'name_ar', 'name_en', 'type', 'group', 'line', 'parent_code', 'level', 'opening_debit', 'opening_credit', 'opening_balance',
  'movement_debit', 'movement_credit', 'closing_debit', 'closing_credit', 'closing_balance',
  'partner', 'not_due', ...Array.from({ length: 10 }, (_, i) => `band${i + 1}`), 'total', 'balance', 'balance_debit', 'balance_credit',
]
const AMOUNT = /^(opening|movement|closing)_|^balance|^not_due$|^band|^total$/

function useIssueText() {
  const { t, coded } = useI18n()
  return (i: Issue) => {
    const key = i.field && (`${['opening', 'movement', 'closing'].includes(i.field) ? 'g' : 'f'}_${i.field}` as Key)
    return coded('i', i.code, { ...i.params, field: key ? t(key) : '' })
  }
}

/** A column of days overdue is called what the file calls it. */
function useFieldTitle(b: Batch) {
  const { t, band } = useI18n()
  return (f: string) => {
    const found = f === 'not_due' ? undefined : b.bands?.find((x) => x.field === f)
    return found ? band(found) : t(`f_${f}` as Key)
  }
}

export function ImportDetail() {
  const { id } = useParams()
  const { t, time } = useI18n()
  const { base, canPrepare, canApprove } = useCompany()
  const q = useResource<Batch>(`/imports/${id}`)
  const [remap, setRemap] = useState(false)
  const [undoing, setUndoing] = useState(false)
  const repeated = (useLocation().state as { repeated?: boolean } | null)?.repeated
  return (
    <Load q={q}>
      {(b) => {
        const mapping = canPrepare && (b.status === 'uploaded' || (b.status === 'draft' && remap))
        const step = b.status === 'uploaded' || mapping ? 0 : b.status === 'draft' ? 1 : 2
        const people = ([['prepared_by', b.created_by, b.created_at], ['submitted_by', b.submitted_by, b.submitted_at], ['decided_by', b.decided_by, b.decided_at]] as const).filter((p) => p[1])
        return (
          <Page
            title={b.filename}
            sub={<span className="flex flex-wrap items-center gap-2">{t(`kind_${b.kind}`)} <StatusBadge status={b.status} /></span>}
            actions={
              <>
                {canApprove && b.status === 'posted' && b.kind !== 'chart_of_accounts' && <Button look="danger" onClick={() => setUndoing(true)}><Undo2 className="size-4" />{t('undo_approval')}</Button>}
                <a className={linkLook.plain} href={`/api${base}/imports/${b.id}/file`}><Download className="size-4" />{t('download_original')}</a>
              </>
            }
          >
            {(b.status === 'uploaded' || b.status === 'draft' || b.status === 'submitted') && (
              <ol className="flex flex-wrap gap-x-6 gap-y-1 text-sm">
                {(['step_map', 'step_review', 'step_approve'] as const).map((s, i) => (
                  <li key={s} aria-current={i === step ? 'step' : undefined} className={i === step ? 'text-palm border-palm border-b-2 pb-1 font-semibold' : 'text-muted pb-1'}>{t(s)}</li>
                ))}
              </ol>
            )}
            {repeated && b.status === 'uploaded' && <Notice tone="warn">{t('uploaded_before')}</Notice>}
            {b.decision_note && <Notice tone={b.status === 'draft' ? 'warn' : 'info'}>{t('note')}: {b.decision_note}</Notice>}
            {mapping ? <Mapping b={b} done={() => setRemap(false)} /> : b.summary && <Review b={b} remap={() => setRemap(true)} />}
            {undoing && <UndoImport id={b.id} onClose={() => setUndoing(false)} />}
            <dl className="text-muted flex flex-wrap gap-x-8 gap-y-1 text-xs">
              {people.map(([k, who, at]) => <div key={k}><dt className="inline">{t(k)}: </dt><dd className="inline">{who}، {time(at!)}</dd></div>)}
              <div title={b.sha256}><dt className="inline">{t('fingerprint')}: </dt><dd className="inline" dir="ltr">{b.sha256.slice(0, 16)}</dd></div>
            </dl>
          </Page>
        )
      }}
    </Load>
  )
}

/** Takes approved balances out of the reports and opens a draft with the same rows, to correct or cancel. */
export function UndoImport({ id, onClose }: { id: string; onClose: () => void }) {
  const { t } = useI18n()
  const { base } = useCompany()
  const navigate = useNavigate()
  return (
    <FormModal
      title={t('undo_approval')} submit={t('undo_approval')} look="danger" onClose={onClose}
      onSubmit={async (f) => {
        const draft = await api<Batch>('POST', `${base}/imports/${id}/undo`, { reason: f.get('reason') })
        navigate(`/imports/${draft.id}`)
      }}
    >
      <p className="text-sm">{t('undo_import_body')}</p><ReasonField />
    </FormModal>
  )
}

/** Step 1: which sheet, which header, what each column means. */
function Mapping({ b, done }: { b: Batch; done: () => void }) {
  const { t } = useI18n()
  const { base } = useCompany()
  const [view, setView] = useState<{ sheet?: string; header_row?: number; header_rows?: number }>(
    b.sheet ? { sheet: b.sheet, header_row: b.header_row!, header_rows: b.header_rows } : {},
  )
  const query = new URLSearchParams(Object.entries(view).map(([k, v]) => [k, String(v)])).toString()
  const url = `${base}/imports/${b.id}/preview?${query}`
  const q = useQuery({ queryKey: [url], queryFn: () => api<Preview>('GET', url), placeholderData: (p) => p })
  return (
    <>
      {b.status === 'draft' && <Notice tone="warn">{t('remap_warning')}</Notice>}
      <Load q={q}>
        {(p) => (
          <>
            <Card className="grid gap-4 p-4 sm:grid-cols-3">
              <Field label={t('sheet')}>
                <Select value={p.sheet} onChange={(e) => setView({ sheet: e.target.value })}>{p.sheets.map((s) => <option key={s}>{s}</option>)}</Select>
              </Field>
              <Field label={t('header_row')}>
                <Input type="number" min={1} max={p.row_count} value={p.header_row} onChange={(e) => +e.target.value >= 1 && setView({ sheet: p.sheet, header_row: +e.target.value, header_rows: p.header_rows })} />
              </Field>
              <Field label={t('header_rows')}>
                <Select value={p.header_rows} onChange={(e) => setView({ sheet: p.sheet, header_row: p.header_row, header_rows: +e.target.value })}>
                  <option value={0}>{t('no_header')}</option><option value={1}>{t('one_row')}</option><option value={2}>{t('two_rows')}</option><option value={3}>{t('three_rows')}</option>
                </Select>
              </Field>
            </Card>
            <Columns
              key={`${p.sheet}/${p.header_row}/${p.header_rows}`} b={b} p={p} done={done}
              initial={b.mapping && b.sheet === p.sheet && b.header_row === p.header_row && b.header_rows === p.header_rows ? b.mapping : p.suggested}
            />
          </>
        )}
      </Load>
    </>
  )
}

function Columns({ b, p, initial, done }: { b: Batch; p: Preview; initial: Record<string, number>; done: () => void }) {
  const { t, date, count } = useI18n()
  const { base } = useCompany()
  const years = useYears()
  const isTb = b.kind === 'trial_balance'
  const dated = b.kind !== 'chart_of_accounts'
  const [map, setMap] = useState(initial)
  const [period, setPeriod] = useState(b.period_id ?? '')
  const [scope, setScope] = useState(b.movement_scope ?? '')
  const [create, setCreate] = useState(b.create_missing_accounts)
  const hasMovement = 'movement_debit' in map
  const save = useAction(
    () => api('PUT', `${base}/imports/${b.id}/mapping`, {
      sheet: p.sheet, header_row: p.header_row, header_rows: p.header_rows, mapping: map,
      ...(dated && { period_id: period || null }),
      ...(isTb && { movement_scope: hasMovement ? scope || null : 'ytd', create_missing_accounts: create }),
    }),
    done,
  )
  const fieldOf = (c: number) => Object.keys(map).find((f) => map[f] === c) ?? ''
  const assign = (c: number, f: string) => {
    const next = Object.fromEntries(Object.entries(map).filter(([k, v]) => v !== c && k !== f))
    setMap(f ? { ...next, [f]: c } : next)
  }
  const open = years.data?.map((y) => ({ ...y, periods: y.periods.filter((x) => !x.is_closed) })).filter((y) => y.periods.length)
  const unclear = p.ambiguous.filter((f) => map[f] === p.suggested[f])
  const first = p.header_row + p.header_rows - 1
  return (
    <>
      <Card>
        <p className="text-muted px-4 pt-4 pb-3 text-sm">{t('map_intro')} {b.kind === 'customer_ageing' ? t('ageing_hint') : dated && t('signed_hint')}</p>
        {!!unclear.length && <div className="px-4 pb-3"><Notice tone="warn">{t('ambiguous')}</Notice></div>}
        <div className="overflow-x-auto">
          <table className="ledger">
            <thead>
              <tr>
                <th>{t('row')}</th>
                {p.columns.map((title, c) => (
                  <th key={c} className="min-w-36 align-bottom">
                    <span className="text-ink block pb-1.5 font-semibold">{title || '—'}</span>
                    <Select
                      aria-label={title || t('field')} value={fieldOf(c)} onChange={(e) => assign(c, e.target.value)}
                      className={unclear.includes(fieldOf(c)) ? 'border-warn! bg-warn-soft!' : fieldOf(c) ? 'border-palm! text-palm' : ''}
                      title={unclear.includes(fieldOf(c)) ? t('confirm_this') : undefined}
                    >
                      <option value="">{t('ignore_column')}</option>
                      {p.fields.map((f) => <option key={f} value={f}>{t(`f_${f}` as Key)}</option>)}
                    </Select>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {p.rows.slice(first).map((r, i) => (
                <tr key={i}>
                  <td className="text-muted">{count(first + i + 1)}</td>
                  {r.map((c, j) => <td key={j} className="max-w-60 truncate"><bdi>{c}</bdi></td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      {dated && (
        <Card className="space-y-4 p-4">
          {open?.length === 0 && <Notice tone="warn">{t('no_periods')}</Notice>}
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t(isTb ? 'period_end' : 'partners_end')}>
              <Select value={period} onChange={(e) => setPeriod(e.target.value)}>
                <option value="">{t('choose')}</option>
                {open?.map((y) => (
                  <optgroup key={y.id} label={y.name}>{y.periods.map((x) => <option key={x.id} value={x.id}>{date(x.end_date)}</option>)}</optgroup>
                ))}
              </Select>
            </Field>
            {hasMovement && (
              <Field label={t('movement_scope')}>
                <Select value={scope} onChange={(e) => setScope(e.target.value as 'month' | 'ytd')}>
                  <option value="">{t('choose')}</option><option value="ytd">{t('scope_ytd')}</option><option value="month">{t('scope_month')}</option>
                </Select>
              </Field>
            )}
          </div>
          {isTb && <Check label={t('create_missing')} hint={t('create_missing_hint')} checked={create} onChange={(e) => setCreate(e.target.checked)} />}
        </Card>
      )}
      <ErrorNotice error={save.error} />
      <div className="flex gap-2">
        <Button look="main" disabled={save.isPending} onClick={() => save.mutate(undefined)}>{t('apply_mapping')}</Button>
        {b.status === 'draft' && <Button onClick={done}>{t('cancel')}</Button>}
      </div>
    </>
  )
}

/** The statement line of each account, settled while its chart is imported so nothing is left to link afterwards. */
function ChartLines({ b, canEdit }: { b: Batch; canEdit: boolean }) {
  const { t } = useI18n()
  const { base } = useCompany()
  const q = useResource<LineMapping>(`/imports/${b.id}/lines`)
  const save = useAction((lines: Record<string, string>) => api('PUT', `${base}/imports/${b.id}/choices`, { choices: Object.fromEntries(Object.entries(lines).map(([code, line]) => [`l:${code}`, line])) }))
  return (
    <section className="space-y-4">
      <div><h2 className="text-lg font-semibold">{t('nav_lines')}</h2><p className="text-muted max-w-3xl text-sm">{t('lines_import')}</p></div>
      <Load q={q}>{(m) => m.accounts.length > 0 && <LinePicker m={m} canEdit={canEdit} save={save} />}</Load>
    </section>
  )
}

type Show = 'all' | 'errors' | 'warnings' | 'excluded' | 'corrected'
const PAGE = 100

/** Steps 2 and 3: findings, corrections, then the approval decision. */
function Review({ b, remap }: { b: Batch; remap: () => void }) {
  const { t, money, count } = useI18n()
  const text = useIssueText()
  const { base, canPrepare } = useCompany()
  const title = useFieldTitle(b)
  const s = b.summary!
  const editable = canPrepare && b.status === 'draft'
  const [show, setShow] = useState<Show>(s.errors ? 'errors' : 'all')
  const [offset, setOffset] = useState(0)
  const [modal, setModal] = useState<{ kind: 'correct' | 'exclude' | 'include'; row: Row } | 'repeated' | 'cancel' | null>(null)
  const rows = useResource<{ total: number; rows: Row[] }>(`/imports/${b.id}/rows?show=${show}&offset=${offset}&limit=${PAGE}`)
  const submit = useAction(() => api('POST', `${base}/imports/${b.id}/submit`))
  const repeated = REPEATED.reduce((n, c) => n + (s.row_issue_counts[c] ?? 0), 0)
  const fields = FIELD_ORDER.filter((f) => f in b.mapping!)
  const exclude = (body: object) => (f: FormData) => api('POST', `${base}/imports/${b.id}/exclude`, { ...body, reason: f.get('reason') })
  const close = () => setModal(null)
  return (
    <>
      {b.status === 'submitted' && <Approval b={b} />}
      {s.totals.closing && /^(customer|supplier)_/.test(b.kind) && (
        <Card className="flex flex-wrap gap-x-10 gap-y-2 px-4 py-3 text-sm">
          {([['debit_balances', s.totals.closing.debit], ['credit_balances', s.totals.closing.credit], ['net_balance', s.totals.closing.difference]] as const).map(([k, v]) => <span key={k}>{t(k)}: <strong className="tabular-nums">{money(v)}</strong></span>)}
        </Card>
      )}
      {Object.keys(s.totals).length > 0 && b.kind === 'trial_balance' && <Card className="pt-1"><TotalsTable totals={s.totals} failed={s.issues.filter((i) => i.code === 'unbalanced').map((i) => i.field)} /></Card>}
      {s.closing_derived && <Notice>{t('closing_derived')}</Notice>}
      {s.issues.map((i, n) => <Notice key={n} tone={i.severity === 'error' ? 'bad' : i.severity === 'info' ? 'info' : 'warn'}>{text(i)}</Notice>)}
      {s.types && Object.keys(s.types).length > 0 && (
        <Card className="flex flex-wrap gap-x-8 gap-y-1 px-4 py-3 text-sm">
          {[...ACCOUNT_TYPES, 'null' as const].map((k) => s.types![k] && <span key={k} className={k === 'null' ? 'text-warn' : ''}>{t(`type_${k}`)}: <strong className="tabular-nums">{count(s.types![k])}</strong></span>)}
        </Card>
      )}
      {b.kind === 'chart_of_accounts' && (editable || b.status === 'submitted') && <ChartLines b={b} canEdit={editable} />}
      {editable && repeated > 0 && (
        <Notice tone="warn">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="max-w-2xl"><p className="font-semibold">{t('repeated_title')}</p><p>{t('repeated_body')}</p></div>
            <Button onClick={() => setModal('repeated')}>{t('exclude_repeated', { count: repeated })}</Button>
          </div>
        </Notice>
      )}
      <Card>
        <div className="flex flex-wrap items-center justify-between gap-2 p-3">
          <Tabs<Show>
            value={show} onChange={(v) => { setShow(v); setOffset(0) }}
            items={[['all', `${t('all')} (${count(s.rows)})`], ['errors', t('errors')], ['warnings', t('warnings')], ['excluded', `${t('excluded')} (${count(s.excluded)})`], ['corrected', t('corrected')]]}
          />
          {editable && <Button look="quiet" onClick={remap}>{t('remap')}</Button>}
        </div>
        <Load q={rows}>
          {(d) => d.rows.length === 0 ? <p className="text-muted px-4 py-8 text-center text-sm">{t('no_rows_filter')}</p> : (
            <>
              <div className="overflow-x-auto">
                <table className="ledger">
                  <thead><tr><th>{t('row')}</th>{fields.map((f) => <th key={f} className={AMOUNT.test(f) ? 'amount' : ''}>{title(f)}</th>)}<th>{t('issues')}</th>{editable && <th />}</tr></thead>
                  <tbody>
                    {d.rows.map((r) => (
                      <tr key={r.id} className={r.excluded ? 'text-muted' : ''}>
                        <td>{count(r.row_no)}</td>
                        {fields.map((f) => (
                          <td key={f} className={`${AMOUNT.test(f) ? 'amount' : ''} ${r.excluded ? 'line-through' : ''} ${f in r.corrections ? 'bg-palm-soft' : ''}`} title={f in r.corrections ? `${t('source_value')}: ${r.source[f]}` : undefined}>
                            <bdi>{AMOUNT.test(f) && /^-?\d+(\.\d{1,4})?$/.test(r.values[f]) ? money(r.values[f]) : r.values[f]}</bdi>
                          </td>
                        ))}
                        <td className="min-w-52">
                          {r.excluded && <><Badge>{t('excluded')}</Badge> <span className="text-xs">{r.exclusion_reason}</span></>}
                          {r.issues.map((i, n) => <p key={n} className={{ error: 'text-bad', warning: 'text-warn', info: 'text-muted' }[i.severity]}>{text(i)}</p>)}
                        </td>
                        {editable && (
                          <td className="whitespace-nowrap">
                            {!r.excluded && <Button look="quiet" onClick={() => setModal({ kind: 'correct', row: r })}>{t('correct_value')}</Button>}
                            <Button look="quiet" onClick={() => setModal({ kind: r.excluded ? 'include' : 'exclude', row: r })}>{t(r.excluded ? 'include' : 'exclude')}</Button>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pager offset={offset} limit={PAGE} total={d.total} go={setOffset} />
            </>
          )}
        </Load>
      </Card>
      {editable && (
        <>
          <ErrorNotice error={submit.error} />
          <div className="flex flex-wrap items-center gap-3">
            <Button look="main" disabled={!!s.errors || submit.isPending} onClick={() => submit.mutate(undefined)}>{t('submit')}</Button>
            <Button look="danger" onClick={() => setModal('cancel')}>{t('cancel_import')}</Button>
            {!!s.errors && <span className="text-bad text-sm">{t('submit_blocked', { count: s.errors })}</span>}
          </div>
        </>
      )}
      {modal === 'repeated' && (
        <FormModal title={t('repeated_title')} submit={t('exclude_repeated', { count: repeated })} onClose={close} onSubmit={exclude({ issue_codes: REPEATED, excluded: true })}>
          <p className="text-sm">{t('repeated_body')}</p><ReasonField />
        </FormModal>
      )}
      {modal === 'cancel' && (
        <FormModal title={t('cancel_import')} submit={t('cancel_import')} look="danger" onClose={close} onSubmit={(f) => api('POST', `${base}/imports/${b.id}/cancel`, { reason: f.get('reason') })}><ReasonField /></FormModal>
      )}
      {modal && typeof modal === 'object' && (modal.kind === 'correct' ? <Correct b={b} row={modal.row} fields={fields} onClose={close} /> : (
        <FormModal title={`${t(modal.kind)}: ${t('row')} ${count(modal.row.row_no)}`} submit={t(modal.kind)} onClose={close} onSubmit={exclude({ row_ids: [modal.row.id], excluded: modal.kind === 'exclude' })}><ReasonField /></FormModal>
      ))}
    </>
  )
}

function Correct({ b, row, fields, onClose }: { b: Batch; row: Row; fields: string[]; onClose: () => void }) {
  const { t, count } = useI18n()
  const { base } = useCompany()
  const title = useFieldTitle(b)
  const [field, setField] = useState(() => row.issues.find((i) => i.field && fields.includes(i.field))?.field ?? fields[0])
  return (
    <FormModal
      title={`${t('correct_value')}: ${t('row')} ${count(row.row_no)}`} onClose={onClose}
      onSubmit={(f) => api('PATCH', `${base}/imports/${b.id}/rows/${row.id}`, { field, value: f.get('value'), reason: f.get('reason') })}
    >
      <Field label={t('field')}><Select value={field} onChange={(e) => setField(e.target.value)}>{fields.map((f) => <option key={f} value={f}>{title(f)}</option>)}</Select></Field>
      <p className="text-sm">{t('source_value')}: <bdi className="font-medium">{(row.source[field] ?? row.values[field]) || '—'}</bdi></p>
      <Field label={t('new_value')}><Input key={field} name="value" defaultValue={row.values[field]} maxLength={500} dir="auto" autoComplete="off" /></Field>
      <ReasonField />
    </FormModal>
  )
}

function Approval({ b }: { b: Batch }) {
  const { t } = useI18n()
  const { base, canApprove, company, me } = useCompany()
  const [replace, setReplace] = useState(false)
  const [reason, setReason] = useState('')
  const [back, setBack] = useState(false)
  const changes = b.summary!.row_issue_counts.account_changes ?? 0
  const needs = b.kind === 'chart_of_accounts' ? changes > 0 : !!b.replaces
  const own = company.require_separate_approver && (me.id === b.created_by_id || me.id === b.submitted_by_id)
  const approve = useAction(() => api('POST', `${base}/imports/${b.id}/approve`, { replace, reason: reason || null }))
  if (!canApprove) return <Notice>{t('only_manager')}</Notice>
  return (
    <Card className="border-palm/40 space-y-4 p-4">
      {own ? <Notice tone="warn">{t('own_import')}</Notice> : <p className="text-sm">{t('approve_intro')}</p>}
      {!own && needs && (
        <>
          <Check checked={replace} onChange={(e) => setReplace(e.target.checked)} label={b.kind === 'chart_of_accounts' ? t('replace_accounts', { count: changes }) : t(b.kind === 'trial_balance' ? 'replace_tb' : 'replace_partners')} />
          {replace && <Field label={t('reason')} hint={t('reason_hint')}><Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={500} /></Field>}
        </>
      )}
      <ErrorNotice error={approve.error} />
      <div className="flex flex-wrap gap-2">
        {!own && <Button look="main" disabled={approve.isPending || (needs && (!replace || reason.trim().length < 3))} onClick={() => approve.mutate(undefined)}>{t('approve')}</Button>}
        <Button onClick={() => setBack(true)}>{t('send_back')}</Button>
      </div>
      {back && <FormModal title={t('send_back')} submit={t('send_back')} onClose={() => setBack(false)} onSubmit={(f) => api('POST', `${base}/imports/${b.id}/send-back`, { reason: f.get('reason') })}><ReasonField /></FormModal>}
    </Card>
  )
}
