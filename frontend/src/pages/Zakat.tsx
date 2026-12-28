import { Check as Tick, Download, Pencil, Trash2 } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { type Adjustment, api, type Treatment, type Zakat, type ZakatItem, type ZakatPartner, type ZakatReady } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { Logo, ReportFiles } from '../report'
import {
  Badge, Button, Card, Empty, ErrorNotice, Field, FormModal, Input, linkLook, Load, Modal, Notice, Page, Select, useAction,
} from '../ui'
import { Trace } from './TrialBalances'

type DateOption = { start: string; end: string; year: string; whole: boolean }
type Change = { items?: Record<string, { treatment: Treatment; amount: string; part?: string | null; note?: string | null } | null>; adjustments?: Adjustment[]; no_adjustments?: boolean; partners?: 'saudi' | ZakatPartner[] }
const BLOCKS = ['non_current_assets', 'current_assets', 'equity', 'allowance', 'non_current_liabilities', 'current_liabilities'] as const
const STRONG = ['base', 'final', 'zakat']
export const AMOUNT = '[0-9,]+(\\.[0-9]{1,4})?'
export const plain = (v: FormDataEntryValue | string | null) => String(v ?? '').replaceAll(',', '').trim()

export function ZakatPage() {
  const { t, date, lang } = useI18n()
  const { base } = useCompany()
  const dates = useResource<DateOption[]>('/zakat/dates')
  const [params, setParams] = useSearchParams()
  return (
    <Load q={dates}>
      {(list) => {
        const chosen = list.find((d) => d.end === params.get('end')) ?? list[0]
        if (!chosen) return <Page title={t('nav_zakat')}><Empty title={t('no_tb')} hint={t('zakat_none')} /></Page>
        const query = `end=${chosen.end}`
        return (
          <Chosen
            key={chosen.end} end={chosen.end}
            head={(d) => (
              <Page
                title={t('nav_zakat')} sub={t('zakat_sub')}
                actions={d && !d.blocked && d.final && (
                  <>
                    <ReportFiles<Zakat> report="zakat" kinds={['pdf']} title={t('nav_zakat')} start={d.start} end={d.end} path={`/zakat?${query}`} draw={(x) => !x.blocked && x.final && <ZakatFile d={x as ZakatReady} />} />
                    <a className={linkLook.plain} href={`/api${base}/zakat/file?${query}&lang=${lang}`}><Download className="size-4" />{t('export_excel')}</a>
                  </>
                )}
              >
                <Card className="flex flex-wrap items-center gap-3 p-3 text-sm">
                  <Select className="w-64!" aria-label={t('date')} value={chosen.end} onChange={(e) => setParams({ end: e.target.value }, { replace: true })}>
                    {list.map((x) => <option key={x.end} value={x.end}>{x.year}: {t('until', { date: date(x.end) })}</option>)}
                  </Select>
                  {!chosen.whole && <span className="text-warn">{t('zakat_estimate')}</span>}
                </Card>
                {d && (d.blocked ? <Blocked count={d.blocked} /> : <Calculation d={d as ZakatReady} />)}
              </Page>
            )}
          />
        )
      }}
    </Load>
  )
}

function Chosen({ end, head }: { end: string; head: (d: Zakat | undefined) => ReactNode }) {
  const q = useResource<Zakat>(`/zakat?end=${end}`)
  return <>{head(q.data)}{q.data === undefined && <Load q={q}>{() => null}</Load>}</>
}

function Blocked({ count }: { count: number }) {
  const { t } = useI18n()
  return <Empty title={t('st_blocked', { count })} hint={t('zakat_blocked')}><Link className={linkLook.main} to="/statement-lines">{t('map_accounts')}</Link></Empty>
}

function Calculation({ d }: { d: ZakatReady }) {
  const { t, money, count, time, lang } = useI18n()
  const { base, canPrepare } = useCompany()
  const save = useAction((x: Change) => api('PUT', `${base}/zakat`, { end: d.end, ...x }))
  const send = (x: Change) => save.mutate(x)
  const ready = d.items.filter((i) => !i.confirmed && i.proposed && i.treatment === i.proposed)
  return (
    <>
      {d.result ? (
        <Card className="overflow-hidden">
          <div className="grid gap-px sm:grid-cols-3">
            <Figure label={t('zakat_due')} value={money(d.result.zakat)} main />
            <Figure label={t('zakat_base')} value={money(d.result.final)} />
            <Figure label={t('zakat_recorded')} value={money(d.recorded.payable)} hint={t('zakat_recorded_hint', { expense: money(d.recorded.expense) })} />
          </div>
          {!d.whole && <p className="text-warn border-rule border-t px-5 py-3 text-sm">{t('zakat_estimate_long', { days: d.days })}</p>}
        </Card>
      ) : (
        <Notice tone="warn">
          <p className="mb-1 font-semibold">{t('zakat_waiting')}</p>
          <ul className="list-disc space-y-0.5 ps-5">
            {d.open.items > 0 && <li>{t('zakat_open_items', { count: d.open.items })}</li>}
            {d.open.adjustments && <li>{t('zakat_open_adjustments')}</li>}
            {d.open.partners && <li>{t('zakat_open_partners')}</li>}
          </ul>
        </Notice>
      )}
      {d.notes.map((n, i) => <Notice key={i} tone="warn">{n[lang]}</Notice>)}
      <ErrorNotice error={save.error} />
      <Card>
        <Title title={t('zakat_items')} sub={t('zakat_items_sub')}>
          {canPrepare && ready.length > 0 && (
            <Button look="main" disabled={save.isPending} onClick={() => send({ items: Object.fromEntries(ready.map((i) => [i.key, { treatment: i.proposed!, amount: i.amount, note: i.note }])) })}>
              <Tick className="size-4" />{t('zakat_confirm_all', { count: ready.length })}
            </Button>
          )}
        </Title>
        <Items d={d} send={send} busy={save.isPending} />
      </Card>
      <div className="grid gap-5 xl:grid-cols-2">
        <Adjustments d={d} send={send} busy={save.isPending} />
        <Partners d={d} send={send} busy={save.isPending} />
      </div>
      {d.steps.length > 0 && <Card className="overflow-hidden"><Title title={t('zakat_steps')} sub={t('zakat_steps_sub')} /><Steps d={d} /></Card>}
      <Rules d={d} />
      {d.updated_by && <p className="text-muted text-xs">{t('last_change', { by: d.updated_by, at: time(d.updated_at!) })} {d.result && t('zakat_items_count', { count: count(d.items.length) })}</p>}
    </>
  )
}

export function Figure({ label, value, hint, main, bad }: { label: string; value: string; hint?: string; main?: boolean; bad?: boolean }) {
  return (
    <div className={`px-5 py-4 ${main ? 'bg-palm text-white' : ''}`}>
      <p className={`text-sm ${main ? 'text-white/80' : 'text-muted'}`}>{label}</p>
      <p className={`mt-1 text-2xl font-semibold tabular-nums ${bad ? 'text-bad' : ''}`}>{value}</p>
      {hint && <p className={`mt-1 text-xs ${main ? 'text-white/80' : 'text-muted'}`}>{hint}</p>}
    </div>
  )
}

export function Title({ title, sub, children }: { title: string; sub?: string; children?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 p-5 pb-4">
      <div><h2 className="font-semibold">{title}</h2>{sub && <p className="text-muted mt-0.5 max-w-3xl text-[13px]">{sub}</p>}</div>
      {children && <div className="no-print flex flex-wrap gap-2">{children}</div>}
    </div>
  )
}

/** What each amount of the financial position is treated as. A proposal counts only once someone confirms it. */
function Items({ d, send, busy }: { d: ZakatReady; send: (x: Change) => void; busy: boolean }) {
  const { t, money, lang } = useI18n()
  const { canPrepare } = useCompany()
  const [open, setOpen] = useState<ZakatItem | null>(null)
  const [part, setPart] = useState<ZakatItem | null>(null)
  const set = (i: ZakatItem, treatment: Treatment) => send({ items: { [i.key]: { treatment, amount: i.amount, note: i.note } } })
  return (
    <div className="overflow-x-auto">
      <table className="ledger">
        <thead><tr><th>{t('line')}</th><th className="amount">{t('amount')}</th><th>{t('treatment')}</th><th>{t('article')}</th><th>{t('status')}</th></tr></thead>
        <tbody>
          {BLOCKS.flatMap((block) => {
            const rows = d.items.filter((i) => i.block === block)
            return rows.length === 0 ? [] : [
              <tr key={block}><td colSpan={5} className="text-palm bg-palm-soft/50 font-semibold">{t(`block_${block}`)}</td></tr>,
              ...rows.map((i) => (
                <tr key={i.key}>
                  <td>
                    <button type="button" className="hover:text-palm text-start decoration-dotted underline-offset-4 hover:underline" onClick={() => setOpen(i)}>{i[lang]}</button>
                    {i.note && <span className="text-muted block text-xs">{i.note}</span>}
                  </td>
                  <td className="amount">{money(i.amount)}</td>
                  <td>
                    {i.options.length === 1 || !canPrepare ? (i.treatment ? t(`treat_${i.treatment}`) : '-') : (
                      <Select className="w-68! py-1!" aria-label={`${t('treatment')}: ${i[lang]}`} disabled={busy} value={i.treatment ?? ''} onChange={(e) => e.target.value && set(i, e.target.value as Treatment)}>
                        {!i.treatment && <option value="">{t('choose')}</option>}
                        {i.options.map((o) => <option key={o} value={o}>{t(`treat_${o}`)}</option>)}
                      </Select>
                    )}
                    {i.part && <span className="text-muted mt-1 block text-xs">{t('zakat_part_of', { part: money(i.part), rest: t(`treat_${i.nature}`) })}</span>}
                    {canPrepare && i.treatment && i.treatment !== i.nature && <Button look="quiet" className="ms-2 py-1" onClick={() => setPart(i)}>{t('zakat_part_button')}</Button>}
                  </td>
                  <td className="text-muted whitespace-nowrap">{i.article}</td>
                  <td className="whitespace-nowrap">
                    {i.confirmed ? <Badge tone="green">{t('confirmed')}</Badge> : i.changed ? <Badge tone="amber">{t('amount_changed')}</Badge> : <Badge tone="amber">{t(i.treatment ? 'suggestion' : 'needs_choice')}</Badge>}
                    {canPrepare && !i.confirmed && i.treatment && <Button look="quiet" disabled={busy} onClick={() => set(i, i.treatment!)}>{t('confirm')}</Button>}
                  </td>
                </tr>
              )),
            ]
          })}
        </tbody>
      </table>
      {open && <AccountsBehind item={open} onClose={() => setOpen(null)} />}
      {part && <Part d={d} item={part} onClose={() => setPart(null)} />}
    </div>
  )
}

function AccountsBehind({ item, onClose }: { item: ZakatItem; onClose: () => void }) {
  const { t, money, name, lang } = useI18n()
  const [trace, setTrace] = useState<ZakatItem['accounts'][number] | null>(null)
  if (trace) return <Trace batch={trace.batch_id!} line={{ code: trace.code!, source_row_id: trace.source_row_id! }} onClose={() => setTrace(null)} />
  return (
    <Modal title={item[lang]} open wide onClose={onClose}>
      <div className="overflow-x-auto">
        <table className="ledger">
          <thead><tr><th>{t('f_code')}</th><th>{t('f_name')}</th><th className="amount">{t('amount')}</th><th /></tr></thead>
          <tbody>
            {item.accounts.map((a, n) => (
              <tr key={n}><td className="tabular-nums"><bdi>{a.code}</bdi></td><td>{name(a)}</td><td className="amount">{money(a.amount)}</td><td>{a.source_row_id && <Button look="quiet" aria-label={`${t('trace')} ${a.code}`} onClick={() => setTrace(a)}>{t('trace')}</Button>}</td></tr>
            ))}
          </tbody>
          {item.accounts.length > 1 && <tfoot><tr><td colSpan={2}>{t('total')}</td><td className="amount">{money(item.amount)}</td><td /></tr></tfoot>}
        </table>
      </div>
    </Modal>
  )
}

/** Only some of an amount has the treatment, such as land held for sale inside a larger asset. */
function Part({ d, item, onClose }: { d: ZakatReady; item: ZakatItem; onClose: () => void }) {
  const { t, money, lang } = useI18n()
  const { base } = useCompany()
  return (
    <FormModal
      title={item[lang]} onClose={onClose}
      onSubmit={(f) => api('PUT', `${base}/zakat`, { end: d.end, items: { [item.key]: { treatment: item.treatment, amount: item.amount, part: plain(f.get('part')) || null, note: f.get('note') || null } } })}
    >
      <p className="text-sm">{t('zakat_part_body', { amount: money(item.amount), treatment: t(`treat_${item.treatment!}`), rest: t(`treat_${item.nature}`) })}</p>
      <Field label={t('zakat_part_amount')} hint={t('zakat_part_empty')}><Input name="part" inputMode="decimal" pattern={AMOUNT} dir="ltr" autoComplete="off" defaultValue={item.part ?? ''} /></Field>
      <Field label={t('note_optional')}><Input name="note" maxLength={500} autoComplete="off" defaultValue={item.note ?? ''} /></Field>
    </FormModal>
  )
}

function Adjustments({ d, send, busy }: { d: ZakatReady; send: (x: Change) => void; busy: boolean }) {
  const { t, money } = useI18n()
  const { canPrepare } = useCompany()
  const [editing, setEditing] = useState<number | null>(null)
  return (
    <Card>
      <Title title={t('zakat_adjustments')} sub={t('zakat_adjustments_sub')} />
      <table className="ledger">
        <tbody>
          <tr><td>{t('zakat_book_profit')}</td><td className="amount">{money(d.profit)}</td>{canPrepare && <td />}</tr>
          {d.adjustments.map((a, n) => (
            <tr key={n}>
              <td>{a.label}{a.account && <span className="text-muted text-xs"> (<bdi>{a.account}</bdi>)</span>}<span className="text-muted block text-xs">{t(`adjust_${a.effect}`)}</span></td>
              <td className="amount">{money(a.effect === 'add' ? a.amount : `-${a.amount}`)}</td>
              {canPrepare && (
                <td className="text-end whitespace-nowrap">
                  <Button look="quiet" aria-label={`${t('edit')} ${a.label}`} onClick={() => setEditing(n)}><Pencil className="size-4" /></Button>
                  <Button look="quiet" aria-label={`${t('remove')} ${a.label}`} disabled={busy} onClick={() => send({ adjustments: d.adjustments.filter((_, i) => i !== n) })}><Trash2 className="size-4" /></Button>
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="flex flex-wrap items-center gap-2 p-4">
        {canPrepare && <Button onClick={() => setEditing(d.adjustments.length)}>{t('adjust_new')}</Button>}
        {d.adjustments.length === 0 && (d.no_adjustments ? <Badge tone="green">{t('adjust_none')}</Badge> : canPrepare && <Button disabled={busy} onClick={() => send({ adjustments: [], no_adjustments: true })}>{t('adjust_none')}</Button>)}
      </div>
      {editing !== null && <AdjustmentForm d={d} at={editing} onClose={() => setEditing(null)} />}
    </Card>
  )
}

function AdjustmentForm({ d, at, onClose }: { d: ZakatReady; at: number; onClose: () => void }) {
  const { t, money, name } = useI18n()
  const { base } = useCompany()
  const old = d.adjustments[at] as Adjustment | undefined
  const [label, setLabel] = useState(old?.label ?? '')
  const [account, setAccount] = useState(old?.account ?? '')
  const chosen = d.expenses.find((e) => e.code === account)
  return (
    <FormModal
      title={t(old ? 'adjust_edit' : 'adjust_new')} onClose={onClose}
      onSubmit={(f) => {
        const next: Adjustment = { label, account: account || null, effect: f.get('effect') as 'add' | 'less', amount: plain(f.get('amount')) }
        return api('PUT', `${base}/zakat`, { end: d.end, adjustments: old ? d.adjustments.map((a, i) => (i === at ? next : a)) : [...d.adjustments, next] })
      }}
    >
      <Field label={t('adjust_account')} hint={chosen && t('adjust_balance', { amount: money(chosen.amount) })}>
        <Select value={account} onChange={(e) => { const x = d.expenses.find((a) => a.code === e.target.value); setAccount(e.target.value); if (x && !label) setLabel(name(x)) }}>
          <option value="">{t('none')}</option>
          {d.expenses.map((e) => <option key={e.code} value={e.code}>{e.code} {name(e)}</option>)}
        </Select>
      </Field>
      <Field label={t('adjust_label')}><Input value={label} onChange={(e) => setLabel(e.target.value)} required minLength={2} maxLength={300} autoComplete="off" /></Field>
      <Field label={t('adjust_effect')}><Select name="effect" defaultValue={old?.effect ?? 'add'}><option value="add">{t('adjust_add')}</option><option value="less">{t('adjust_less')}</option></Select></Field>
      <Field label={t('amount')}><Input name="amount" required inputMode="decimal" pattern={AMOUNT} dir="ltr" autoComplete="off" defaultValue={old?.amount ?? ''} /></Field>
    </FormModal>
  )
}

function Partners({ d, send, busy }: { d: ZakatReady; send: (x: Change) => void; busy: boolean }) {
  const { t } = useI18n()
  const { canPrepare } = useCompany()
  const [editing, setEditing] = useState(false)
  return (
    <Card>
      <Title title={t('zakat_partners')} sub={t('zakat_partners_sub')} />
      <PartnerList d={d} />
      {canPrepare && (
        <div className="flex flex-wrap items-center gap-2 p-4">
          {d.partners !== 'saudi' && <Button disabled={busy} onClick={() => send({ partners: 'saudi' })}>{t('partners_saudi')}</Button>}
          <Button onClick={() => setEditing(true)}>{t(Array.isArray(d.partners) ? 'partners_edit' : 'partners_list')}</Button>
        </div>
      )}
      {editing && <PartnersForm d={d} onClose={() => setEditing(false)} />}
    </Card>
  )
}

function PartnerList({ d }: { d: ZakatReady }) {
  const { t, plain: number } = useI18n()
  if (d.partners === 'saudi') return <p className="px-5 pb-2"><Badge tone="green">{t('partners_saudi')}</Badge></p>
  if (!d.partners) return null
  return (
    <table className="ledger">
      <thead><tr><th>{t('partner')}</th><th>{t('nationality')}</th><th className="amount">{t('partner_share')}</th></tr></thead>
      <tbody>{d.partners.map((p, n) => <tr key={n}><td><bdi>{p.name}</bdi></td><td>{t(p.saudi ? 'saudi' : 'not_saudi')}</td><td className="amount">{number(p.share, 'times')}%</td></tr>)}</tbody>
    </table>
  )
}

function PartnersForm({ d, onClose }: { d: ZakatReady; onClose: () => void }) {
  const { t, plain: number } = useI18n()
  const { base } = useCompany()
  const [rows, setRows] = useState<ZakatPartner[]>(Array.isArray(d.partners) ? d.partners : [{ name: '', share: '', saudi: true }])
  const change = (n: number, x: Partial<ZakatPartner>) => setRows(rows.map((r, i) => (i === n ? { ...r, ...x } : r)))
  const total = Math.round(rows.reduce((s, r) => s + (+r.share || 0), 0) * 1e4) / 1e4
  return (
    <FormModal title={t('zakat_partners')} wide onClose={onClose} onSubmit={() => api('PUT', `${base}/zakat`, { end: d.end, partners: rows })}>
      <p className="text-muted text-sm">{t('partners_form_hint')}</p>
      {rows.map((r, n) => (
        <div key={n} className="grid items-end gap-3 sm:grid-cols-[1fr_12rem_7rem_auto]">
          <Field label={t('partner')}><Input value={r.name} required maxLength={200} autoComplete="off" onChange={(e) => change(n, { name: e.target.value })} /></Field>
          <Field label={t('nationality')}><Select value={r.saudi ? 'yes' : 'no'} onChange={(e) => change(n, { saudi: e.target.value === 'yes' })}><option value="yes">{t('saudi')}</option><option value="no">{t('not_saudi')}</option></Select></Field>
          <Field label={t('partner_share')}><Input value={r.share} required inputMode="decimal" pattern="[0-9]{1,3}(\.[0-9]{1,4})?" dir="ltr" autoComplete="off" onChange={(e) => change(n, { share: e.target.value })} /></Field>
          <Button look="quiet" className="mb-1.5" aria-label={`${t('remove')} ${r.name}`} disabled={rows.length === 1} onClick={() => setRows(rows.filter((_, i) => i !== n))}><Trash2 className="size-4" /></Button>
        </div>
      ))}
      <div className="flex items-center justify-between text-sm">
        <Button onClick={() => setRows([...rows, { name: '', share: '', saudi: true }])}>{t('partner_add')}</Button>
        <span className={total === 100 ? 'text-palm font-semibold' : 'text-warn font-semibold'}>{t('partners_total', { total: number(String(total), 'times') })}</span>
      </div>
    </FormModal>
  )
}

function Steps({ d }: { d: ZakatReady }) {
  const { t, money, count, lang, plain: number } = useI18n()
  const show = (key: string, v: string | null) => v === null ? t('step_not_applied') : key === 'days' ? count(+v) : key === 'share' ? `${number(v, 'times')}%` : money(v)
  return (
    <div className="overflow-x-auto">
      <table className="ledger">
        <thead><tr><th>{t('step')}</th><th>{t('step_how')}</th><th>{t('article')}</th><th className="amount">{t('amount')}</th></tr></thead>
        <tbody>
          {d.steps.map((s) => (
            <tr key={s.key} className={STRONG.includes(s.key) ? 'bg-palm-soft/50 font-semibold' : ''}>
              <td className="min-w-56">{s[lang]}</td><td className="text-muted min-w-64 text-[13px] font-normal">{lang === 'ar' ? s.why_ar : s.why_en}</td><td className="text-muted font-normal whitespace-nowrap">{s.article}</td><td className="amount">{show(s.key, s.value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Rules({ d }: { d: ZakatReady }) {
  const { t, lang } = useI18n()
  return (
    <Card className="p-5 text-sm">
      <h2 className="mb-2 font-semibold">{t('zakat_rules')}</h2>
      <ul className="list-disc space-y-1.5 ps-5">{d.rules.map((r, n) => <li key={n}>{r[lang]}</li>)}</ul>
      <p className="mt-4 mb-1 font-semibold">{t('sources')}</p>
      <ul className="space-y-1">{d.sources.map((s) => <li key={s.url}><a className="text-palm underline" href={s.url} target="_blank" rel="noreferrer">{s[lang]}</a></li>)}</ul>
    </Card>
  )
}

/** The top of a calculation made into a file. */
export function FileHead({ title, sub }: { title: string; sub: string }) {
  const { name } = useI18n()
  const { company } = useCompany()
  return (
    <div className="border-rule relative mb-5 border-b px-4 pt-6 pb-5 text-center">
      <Logo className="mx-auto mb-3 h-16 max-w-44 sm:absolute sm:start-6 sm:top-6 sm:mb-0" />
      <p className="text-muted text-sm">{name(company)}</p><h2 className="mt-1 text-xl font-semibold">{title}</h2><p className="mt-1 text-sm">{sub}</p>
    </div>
  )
}

/** The calculation for whoever asks how it was made: the steps first, then every item, then the rules. */
function ZakatFile({ d }: { d: ZakatReady }) {
  const { t, money, date, time, lang } = useI18n()
  const title = 'text-palm mt-5 mb-2 text-base font-semibold'
  return (
    <div className="dense text-ink text-[12.5px]">
      <article className="sheet">
        <FileHead title={t('nav_zakat')} sub={`${t('span', { start: date(d.start), end: date(d.end) })} · ${t('st_currency', { currency: d.currency })}`} />
        <Steps d={d} />
        {!d.whole && <p className="text-warn mt-3">{t('zakat_estimate_long', { days: d.days })}</p>}
        {d.notes.map((n, i) => <p key={i} className="text-warn mt-3">{n[lang]}</p>)}
      </article>
      <article className="sheet">
        <h2 className={title}>{t('zakat_items')}</h2>
        <table className="ledger">
          <thead><tr><th>{t('line')}</th><th className="amount">{t('amount')}</th><th>{t('treatment')}</th><th>{t('article')}</th></tr></thead>
          <tbody>
            {BLOCKS.flatMap((block) => {
              const rows = d.items.filter((i) => i.block === block)
              return rows.length === 0 ? [] : [
                <tr key={block}><td colSpan={4} className="text-palm bg-palm-soft/50 font-semibold">{t(`block_${block}`)}</td></tr>,
                ...rows.map((i) => (
                  <tr key={i.key}>
                    <td>{i[lang]}{i.note && <span className="text-muted block text-xs">{i.note}</span>}</td><td className="amount">{money(i.amount)}</td>
                    <td>{t(`treat_${i.treatment!}`)}{i.part && <span className="text-muted block text-xs">{t('zakat_part_of', { part: money(i.part), rest: t(`treat_${i.nature}`) })}</span>}</td><td>{i.article}</td>
                  </tr>
                )),
              ]
            })}
          </tbody>
        </table>
        <div className="whole">
          <h2 className={title}>{t('zakat_adjustments')}</h2>
          <table className="ledger">
            <tbody>
              <tr><td>{t('zakat_book_profit')}</td><td className="amount">{money(d.profit)}</td></tr>
              {d.adjustments.map((a, n) => <tr key={n}><td>{a.label}{a.account && ` (${a.account})`}</td><td className="amount">{money(a.effect === 'add' ? a.amount : `-${a.amount}`)}</td></tr>)}
              {!d.adjustments.length && <tr><td colSpan={2}>{t('adjust_none')}</td></tr>}
            </tbody>
          </table>
        </div>
        <div className="whole"><h2 className={title}>{t('zakat_partners')}</h2><PartnerList d={d} /></div>
      </article>
      <article className="sheet">
        <h2 className={title}>{t('zakat_rules')}</h2>
        <ul className="list-disc space-y-1.5 ps-5">{d.rules.map((r, n) => <li key={n}>{r[lang]}</li>)}</ul>
        <h2 className={title}>{t('sources')}</h2>
        <ul className="space-y-2">{d.sources.map((s) => <li key={s.url}>{s[lang]}<span className="text-muted block text-xs break-all" dir="ltr">{s.url}</span></li>)}</ul>
        <p className="text-muted mt-6 text-xs">{d.updated_by && t('last_change', { by: d.updated_by, at: time(d.updated_at!) })} {t('made_at', { time: time(new Date().toISOString()) })}</p>
      </article>
    </div>
  )
}
