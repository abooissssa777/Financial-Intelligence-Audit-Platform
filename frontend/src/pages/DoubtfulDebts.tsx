import { Download, Trash2 } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { api, type DoubtfulDebts } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { ReportFiles } from '../report'
import { Badge, Button, Card, Empty, ErrorNotice, Field, FormModal, Input, linkLook, Load, Notice, Page, Pager, Select, useAction } from '../ui'
import { sum } from './Statements'
import { Trace } from './TrialBalances'
import { FileHead, Figure, plain, Title } from './Zakat'

type Method = 'experience' | 'history'
type Change = Partial<Pick<DoubtfulDebts, 'after_default' | 'forward' | 'source'>> & { method?: Method; rates?: Record<string, string | null>; specific?: { name: string; rate: string; note: string }[] }
const RATE = '[0-9]{1,3}(\\.[0-9]{1,4})?'
const PAGE = 50
const owes = (v: string) => /[1-9]/.test(v) && !v.startsWith('-')

export function DoubtfulDebtsPage() {
  const { t, date } = useI18n()
  const dates = useResource<{ end: string; has_tb: boolean }[]>('/doubtful-debts/dates')
  const [params, setParams] = useSearchParams()
  return (
    <Load q={dates}>
      {(list) => {
        const end = (list.find((d) => d.end === params.get('end')) ?? list[0])?.end
        if (!end) return <Page title={t('nav_doubtful')}><Empty title={t('dd_none')} hint={t('dd_none_hint')}><Link className={linkLook.main} to="/imports">{t('nav_imports')}</Link></Empty></Page>
        return (
          <Chosen key={end} end={end}>
            <Card className="p-3">
              <Select className="w-64!" aria-label={t('date')} value={end} onChange={(e) => setParams({ end: e.target.value }, { replace: true })}>
                {list.map((x) => <option key={x.end} value={x.end}>{t('as_at', { date: date(x.end) })}</option>)}
              </Select>
            </Card>
          </Chosen>
        )
      }}
    </Load>
  )
}

function Chosen({ end, children }: { end: string; children: ReactNode }) {
  const { t, lang } = useI18n()
  const { base } = useCompany()
  const q = useResource<DoubtfulDebts>(`/doubtful-debts?end=${end}`)
  const files = q.data?.final && (
    <>
      <ReportFiles<DoubtfulDebts> report="doubtful_debts" kinds={['pdf']} title={t('nav_doubtful')} start={end} end={end} path={`/doubtful-debts?end=${end}`} draw={(d) => d.final && <DoubtfulFile d={d} />} />
      <a className={linkLook.plain} href={`/api${base}/doubtful-debts/file?end=${end}&lang=${lang}`}><Download className="size-4" />{t('export_excel')}</a>
    </>
  )
  return (
    <Page title={t('nav_doubtful')} sub={t('dd_sub')} actions={files}>
      {children}
      <Load q={q}>{(d) => <Calculation d={d} />}</Load>
    </Page>
  )
}

function useIssue() {
  const { coded } = useI18n()
  return (i: DoubtfulDebts['issues'][number]) => coded('i', i.code, i.params)
}

function Calculation({ d }: { d: DoubtfulDebts }) {
  const { t, money, time, band } = useI18n()
  const { base, canPrepare } = useCompany()
  const issue = useIssue()
  const save = useAction((x: Change) => api('PUT', `${base}/doubtful-debts`, body(d, x)))
  return (
    <>
      {d.result ? (
        <Card className="grid gap-px overflow-hidden sm:grid-cols-3">
          <Figure label={t('dd_needed')} value={money(d.result.needed)} main />
          <Figure label={t('dd_recorded')} value={money(d.result.recorded)} />
          <Figure label={t('dd_difference')} value={money(d.result.difference)} bad={owes(d.result.difference)} hint={t(owes(d.result.difference) ? 'dd_more' : 'dd_enough')} />
        </Card>
      ) : (
        <Notice tone="warn">
          <p className="font-semibold">{t(d.method ? 'dd_waiting' : 'dd_choose_method')}</p>
          {d.method === 'experience' && d.open.length > 0 && <p>{t('dd_rates_missing')} {d.bands.filter((b) => d.open.includes(b.key)).map(band).join('، ')}</p>}
          {d.method === 'history' && (d.after_default === null || d.forward === null) && <p>{t('dd_inputs_missing')}</p>}
        </Notice>
      )}
      {d.issues.map((i, n) => <Notice key={n} tone={i.severity === 'error' ? 'bad' : i.severity === 'info' ? 'info' : 'warn'}>{issue(i)}</Notice>)}
      <ErrorNotice error={save.error} />
      <Card>
        <Title title={t('dd_method')} />
        <div className="grid gap-3 px-5 pb-5 md:grid-cols-2" role="group" aria-label={t('dd_method')}>
          {(['experience', 'history'] as const).map((m) => (
            <button
              key={m} type="button" aria-pressed={d.method === m} disabled={!canPrepare || save.isPending} onClick={() => d.method !== m && save.mutate({ method: m, source: null })}
              className={`rounded-xl border p-4 text-start transition-colors ${d.method === m ? 'border-palm bg-palm-soft/60' : 'border-rule hover:border-palm/40'}`}
            >
              <span className="block font-semibold">{t(`dd_${m}`)}</span><span className="text-muted mt-1 block text-sm">{t(`dd_${m}_hint`)}</span>
            </button>
          ))}
        </div>
      </Card>
      <Rates key={d.method} d={d} save={(x) => save.mutate(x)} busy={save.isPending} />
      {d.method === 'history' && d.history && d.history.months.length > 0 && <History d={d} />}
      <Specific d={d} />
      <Customers d={d} />
      {d.rules.length > 0 && <Card className="p-5 text-sm"><Rules d={d} /></Card>}
      {d.updated_by && <p className="text-muted text-xs">{t('last_change', { by: d.updated_by, at: time(d.updated_at!) })}</p>}
    </>
  )
}

/** The whole set of inputs, with what changed on top. The other method's inputs stay on the server. */
function body(d: DoubtfulDebts, x: Change) {
  return {
    end: d.end, method: d.method, after_default: d.after_default, forward: d.forward, source: d.source,
    rates: d.method === 'experience' ? Object.fromEntries(d.bands.map((b) => [b.key, b.rate])) : undefined,
    specific: d.specific.map((s) => ({ name: s.name, rate: s.rate, note: s.note })), ...x,
  }
}

function Rates({ d, save, busy }: { d: DoubtfulDebts; save: (x: Change) => void; busy: boolean }) {
  const { t, money, band, plain: number } = useI18n()
  const { canPrepare } = useCompany()
  const typed = d.method === 'experience' && canPrepare
  const value = (f: FormData, k: string) => plain(f.get(k)) || null
  return (
    <Card>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const f = new FormData(e.currentTarget)
          save(d.method === 'experience'
            ? { rates: Object.fromEntries(d.bands.map((b) => [b.key, value(f, b.key)])), source: String(f.get('source')) || null }
            : { after_default: value(f, 'after_default'), forward: value(f, 'forward'), source: String(f.get('source')) || null })
        }}
      >
        <Title title={t('dd_bands')} sub={t('dd_bands_sub')} />
        {d.method === 'history' && (
          <div className="grid gap-4 px-5 pb-5 sm:grid-cols-2">
            <Field label={t('dd_after_default')} hint={t('dd_after_default_hint')}><Input name="after_default" disabled={!canPrepare} inputMode="decimal" pattern={RATE} dir="ltr" autoComplete="off" defaultValue={d.after_default ?? ''} /></Field>
            <Field label={t('dd_forward')} hint={t('dd_forward_hint')}><Input name="forward" disabled={!canPrepare} inputMode="decimal" pattern="-?[0-9]{1,4}(\.[0-9]{1,4})?" dir="ltr" autoComplete="off" defaultValue={d.forward ?? ''} /></Field>
          </div>
        )}
        <div className="overflow-x-auto">
          <table className="ledger">
            <thead><tr><th>{t('dd_band')}</th><th className="amount">{t('dd_owed')}</th><th className="amount">{t('dd_rate')}</th><th className="amount">{t('dd_allowance')}</th></tr></thead>
            <tbody>
              {d.bands.map((b) => (
                <tr key={b.key}>
                  <td>{band(b)}</td><td className="amount">{money(b.amount)}</td>
                  <td className="amount">
                    {typed ? <Input name={b.key} className="w-24! py-1! text-right" aria-label={`${t('dd_rate')}: ${band(b)}`} inputMode="decimal" pattern={RATE} dir="ltr" autoComplete="off" defaultValue={b.rate ?? ''} />
                      : b.rate === null ? '-' : `${number(b.rate, 'times')}%`}
                  </td>
                  <td className="amount">{b.allowance === null ? '-' : money(b.allowance)}</td>
                </tr>
              ))}
              {d.specific.length > 0 && <tr><td>{t('dd_specific')}</td><td className="amount">{money(sum(d.specific.map((x) => x.balance)))}</td><td /><td className="amount">{money(sum(d.specific.map((x) => x.allowance)))}</td></tr>}
            </tbody>
            <tfoot><tr><td>{t('total')}</td><td className="amount">{money(d.owed)}</td><td /><td className="amount">{d.result ? money(d.result.needed) : '-'}</td></tr></tfoot>
          </table>
        </div>
        {d.method && canPrepare && (
          <div className="flex flex-wrap items-end gap-3 p-5">
            <div className="min-w-64 flex-1"><Field label={t('dd_source')} hint={t('dd_source_hint')}><Input name="source" maxLength={500} autoComplete="off" defaultValue={d.source ?? ''} /></Field></div>
            <Button type="submit" look="main" className="mb-5" disabled={busy}>{t('dd_calculate')}</Button>
          </div>
        )}
        {!canPrepare && d.source && <p className="p-5 text-sm">{t('dd_source')}: {d.source}</p>}
      </form>
    </Card>
  )
}

function History({ d }: { d: DoubtfulDebts }) {
  const { t, money, date, band, plain: number, count } = useI18n()
  const h = d.history!
  return (
    <Card>
      <Title title={t('dd_moves')} sub={t('dd_moves_sub', { count: count(h.months.length) })} />
      <div className="overflow-x-auto">
        <table className="ledger">
          <thead><tr><th>{t('dd_month')}</th>{d.bands.slice(0, h.steps.length).map((b) => <th key={b.key} className="amount">{band(b)}</th>)}</tr></thead>
          <tbody>
            {h.months.map((m) => (
              <tr key={m.to}><td className="whitespace-nowrap">{date(m.to)}</td>{m.steps.map((s, n) => <td key={n} className="amount">{money(s.moved)}<span className="text-muted block text-xs">{t('dd_of', { amount: money(s.owed) })}</span></td>)}</tr>
            ))}
          </tbody>
          <tfoot><tr><td>{t('dd_roll')}</td>{h.steps.map((s, n) => <td key={n} className="amount">{s.rate === null ? '-' : `${number(s.rate, 'times')}%`}</td>)}</tr></tfoot>
        </table>
      </div>
    </Card>
  )
}

/** Customers judged one by one, such as a dispute or a bankruptcy. */
function Specific({ d }: { d: DoubtfulDebts }) {
  const { t, money, plain: number } = useI18n()
  const { base, canPrepare } = useCompany()
  const [adding, setAdding] = useState(false)
  const kept = d.specific.map((s) => ({ name: s.name, rate: s.rate, note: s.note }))
  const save = useAction((specific: typeof kept) => api('PUT', `${base}/doubtful-debts`, body(d, { specific })))
  if (!d.method) return null
  return (
    <Card>
      <Title title={t('dd_specific')} sub={t('dd_specific_sub')}>{canPrepare && <Button onClick={() => setAdding(true)}>{t('dd_specific_add')}</Button>}</Title>
      <ErrorNotice error={save.error} />
      {d.specific.length > 0 && (
        <div className="overflow-x-auto">
          <table className="ledger">
            <thead><tr><th>{t('f_partner')}</th><th className="amount">{t('f_balance')}</th><th className="amount">{t('dd_rate')}</th><th className="amount">{t('dd_allowance')}</th><th>{t('reason')}</th>{canPrepare && <th />}</tr></thead>
            <tbody>
              {d.specific.map((s) => (
                <tr key={s.name}>
                  <td><bdi>{s.name}</bdi></td><td className="amount">{money(s.balance)}</td><td className="amount">{number(s.rate, 'times')}%</td><td className="amount">{money(s.allowance)}</td><td>{s.note}</td>
                  {canPrepare && <td><Button look="quiet" aria-label={`${t('remove')} ${s.name}`} disabled={save.isPending} onClick={() => save.mutate(kept.filter((x) => x.name !== s.name))}><Trash2 className="size-4" /></Button></td>}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {adding && (
        <FormModal
          title={t('dd_specific_add')} onClose={() => setAdding(false)}
          onSubmit={(f) => api('PUT', `${base}/doubtful-debts`, body(d, { specific: [...kept, { name: String(f.get('name')), rate: plain(f.get('rate')), note: String(f.get('note')) }] }))}
        >
          <Field label={t('f_partner')}>
            <Select name="name" required defaultValue=""><option value="">{t('choose')}</option>{d.customers.filter((c) => owes(c.balance) && !kept.some((k) => k.name === c.name)).map((c) => <option key={c.name} value={c.name}>{c.name} ({money(c.balance)})</option>)}</Select>
          </Field>
          <Field label={t('dd_rate')}><Input name="rate" required inputMode="decimal" pattern={RATE} dir="ltr" autoComplete="off" /></Field>
          <Field label={t('reason')} hint={t('dd_specific_reason')}><Input name="note" required minLength={3} maxLength={500} autoComplete="off" /></Field>
        </FormModal>
      )}
    </Card>
  )
}

function Customers({ d }: { d: DoubtfulDebts }) {
  const { t, money, band, count } = useI18n()
  const [offset, setOffset] = useState(0)
  const [trace, setTrace] = useState<DoubtfulDebts['customers'][number] | null>(null)
  return (
    <Card>
      <details>
        <summary className="flex items-center justify-between gap-3 p-5"><span className="font-semibold">{t('dd_customers', { count: count(d.customers.length) })}</span><Badge tone={d.issues.some((i) => i.code === 'dd_gap') ? 'amber' : 'green'}>{t('net_balance')}: {money(d.total)}</Badge></summary>
        <div className="overflow-x-auto">
          <table className="ledger">
            <thead><tr><th>{t('f_partner')}</th>{d.bands.map((b) => <th key={b.key} className="amount">{band(b)}</th>)}<th className="amount">{t('f_balance')}</th><th /></tr></thead>
            <tbody>
              {d.customers.slice(offset, offset + PAGE).map((c) => (
                <tr key={c.source_row_id}><td><bdi>{c.name}</bdi></td>{c.amounts.map((a, n) => <td key={n} className="amount">{/[1-9]/.test(a) ? money(a) : '-'}</td>)}<td className="amount font-semibold">{money(c.balance)}</td><td><Button look="quiet" aria-label={`${t('trace')} ${c.name}`} onClick={() => setTrace(c)}>{t('trace')}</Button></td></tr>
              ))}
            </tbody>
          </table>
        </div>
        <Pager offset={offset} limit={PAGE} total={d.customers.length} go={setOffset} />
      </details>
      {trace && <Trace batch={trace.batch_id} line={{ code: trace.name, source_row_id: trace.source_row_id }} onClose={() => setTrace(null)} />}
    </Card>
  )
}

function Rules({ d }: { d: DoubtfulDebts }) {
  const { t, lang } = useI18n()
  return <><h2 className="mb-2 font-semibold">{t('dd_how')}</h2><ul className="list-disc space-y-1.5 ps-5">{d.rules.map((r, n) => <li key={n}>{r[lang]}</li>)}</ul></>
}

/** For whoever asks how the allowance was made: the result, the rates, the customers judged alone, then the method. */
function DoubtfulFile({ d }: { d: DoubtfulDebts }) {
  const { t, money, date, time, band, plain: number, count } = useI18n()
  const title = 'text-palm mt-5 mb-2 text-base font-semibold'
  const made = <p className="text-muted mt-6 text-xs">{d.updated_by && t('last_change', { by: d.updated_by, at: time(d.updated_at!) })} {t('made_at', { time: time(new Date().toISOString()) })}</p>
  const moves = d.method === 'history' && d.history
  const percent = (v: string | null) => (v === null ? '-' : `${number(v, 'times')}%`)
  return (
    <div className="dense text-ink text-[12.5px]">
      <article className="sheet">
        <FileHead title={t('nav_doubtful')} sub={`${t('as_at', { date: date(d.end) })} · ${t('st_currency', { currency: d.currency })}`} />
        <table className="ledger">
          <thead><tr><th>{t('dd_band')}</th><th className="amount">{t('dd_owed')}</th><th className="amount">{t('dd_rate')}</th><th className="amount">{t('dd_allowance')}</th></tr></thead>
          <tbody>
            {d.bands.map((b) => <tr key={b.key}><td>{band(b)}</td><td className="amount">{money(b.amount)}</td><td className="amount">{percent(b.rate)}</td><td className="amount">{money(b.allowance)}</td></tr>)}
            {d.specific.map((s) => <tr key={s.name}><td><bdi>{s.name}</bdi><span className="text-muted block text-xs">{s.note}</span></td><td className="amount">{money(s.balance)}</td><td className="amount">{percent(s.rate)}</td><td className="amount">{money(s.allowance)}</td></tr>)}
            <tr className="font-semibold"><td>{t('dd_needed')}</td><td className="amount">{money(d.owed)}</td><td /><td className="amount">{money(d.result!.needed)}</td></tr>
            <tr><td colSpan={3}>{t('dd_recorded')}</td><td className="amount">{money(d.result!.recorded)}</td></tr>
            <tr className="font-semibold"><td colSpan={3}>{t('dd_difference')}</td><td className="amount">{money(d.result!.difference)}</td></tr>
          </tbody>
        </table>
        <div className="whole">
          <h2 className={title}>{t('dd_agree')}</h2>
          <table className="ledger"><tbody>
            <tr><td>{t('dd_owed')}</td><td className="amount">{money(d.owed)}</td></tr>
            <tr><td>{t('dd_credits')}</td><td className="amount">{money(d.credits)}</td></tr>
            <tr><td>{t('dd_listed')}</td><td className="amount">{money(d.total)}</td></tr>
            <tr><td>{t('dd_control')}</td><td className="amount">{money(d.control)}</td></tr>
          </tbody></table>
        </div>
        <div className="whole">
          <h2 className={title}>{t(`dd_${d.method!}`)}</h2>
          {d.method === 'history' && <p>{t('dd_after_default')}: {percent(d.after_default)} · {t('dd_forward')}: {percent(d.forward)}</p>}
          {d.source && <p>{t('dd_source')}: {d.source}</p>}
          <div className="mt-3"><Rules d={d} /></div>
        </div>
        {!moves && made}
      </article>
      {moves && (
        <article className="sheet">
          <h2 className={title}>{t('dd_moves')}</h2>
          <p className="text-muted mb-2">{t('dd_moves_sub', { count: count(moves.months.length) })}</p>
          <table className="ledger">
            <thead><tr><th>{t('dd_month')}</th>{d.bands.slice(0, moves.steps.length).map((b) => <th key={b.key} className="amount whitespace-normal!">{band(b)}</th>)}</tr></thead>
            <tbody>
              {moves.months.map((m) => <tr key={m.to}><td>{date(m.to)}</td>{m.steps.map((s, n) => <td key={n} className="amount">{money(s.moved)}<span className="text-muted block text-xs">{t('dd_of', { amount: money(s.owed) })}</span></td>)}</tr>)}
              <tr className="font-semibold"><td>{t('dd_roll')}</td>{moves.steps.map((s, n) => <td key={n} className="amount">{percent(s.rate)}</td>)}</tr>
            </tbody>
          </table>
          {made}
        </article>
      )}
    </div>
  )
}
