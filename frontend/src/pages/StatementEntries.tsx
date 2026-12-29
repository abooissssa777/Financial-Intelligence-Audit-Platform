import { useState } from 'react'
import { api, type DetailAccount, type Entry, type Issue, type LineInfo, type Mapping } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import type { Key } from '../messages'
import { Badge, Button, Check, Field, FormModal, Input, Load, Modal, ReasonField, Select } from '../ui'

const KINDS = ['dividends', 'prior_year', 'capitalised', 'reclass', 'non_cash'] as const
const BETWEEN: string[] = ['reclass', 'non_cash']
const FIXED = ['profit_or_loss', 'equity']
const OWN_EXPLANATION = ['retained_earnings', 'statutory_reserve', 'other_reserves', 'other_comprehensive_reserve']

/** Balances shown on their own side are kept as a negative move, which makes both rows larger. */
export function useEntryText() {
  const { t, money } = useI18n()
  return (e: Pick<Entry, 'kind' | 'amount'>) => e.kind === 'reclass' && e.amount.startsWith('-') ? `${t('entry_gross')}: ${money(e.amount.slice(1))}` : `${t(`entry_${e.kind}` as Key)}: ${money(e.amount)}`
}

/** Decisions people documented: they change what is shown, never a posted balance. */
export function Entries({ onAdd, onClose }: { onAdd?: () => void; onClose: () => void }) {
  const { t, date, lang } = useI18n()
  const text = useEntryText()
  const { base, canPrepare } = useCompany()
  const q = useResource<Entry[]>('/statement-entries')
  const lines = useResource<Mapping>('/statement-lines')
  const [cancelling, setCancelling] = useState<Entry | null>(null)
  const title = (c: string | null) => lines.data?.lines.find((l) => l.code === c)?.[lang] ?? ''
  if (cancelling) {
    return (
      <FormModal title={t('entry_cancel')} submit={t('entry_cancel')} look="danger" onClose={() => setCancelling(null)} onSubmit={(f) => api('POST', `${base}/statement-entries/${cancelling.id}/cancel`, { reason: f.get('reason') })}>
        <p className="text-sm">{text(cancelling)}</p><ReasonField />
      </FormModal>
    )
  }
  return (
    <Modal title={t('entries')} open wide onClose={onClose}>
      <p className="text-muted mb-4 text-sm">{t('entries_hint')}</p>
      <Load q={q}>
        {(items) => items.length === 0 ? <p className="py-4 text-center text-sm">{t('entries_none')}</p> : (
          <ul className="divide-rule divide-y">
            {items.map((e) => (
              <li key={e.id} className={`flex flex-wrap items-start justify-between gap-3 py-3 text-sm ${e.cancelled_at ? 'text-muted' : ''}`}>
                <div>
                  <p className="font-medium">{text(e)} {e.cancelled_at && <Badge>{t('st_cancelled')}</Badge>}</p>
                  {e.from_line && e.to_line && <p>{t('entry_from_to', { source: title(e.from_line), target: title(e.to_line) })}</p>}
                  <p className="text-muted">{e.starts ? t('span', { start: date(e.starts), end: date(e.as_of) }) : date(e.as_of)}، {e.created_by}. {e.reason}</p>
                </div>
                {canPrepare && !e.cancelled_at && <Button look="quiet" onClick={() => setCancelling(e)}>{t('entry_cancel')}</Button>}
              </li>
            ))}
          </ul>
        )}
      </Load>
      {onAdd && <div className="mt-4"><Button look="main" onClick={onAdd}>{t('entry_add')}</Button></div>}
    </Modal>
  )
}

export function AddEntry({ draft, onClose }: { draft?: Partial<Entry>; onClose: () => void }) {
  const { t, lang } = useI18n()
  const { base } = useCompany()
  const [kind, setKind] = useState<(typeof KINDS)[number]>(KINDS.find((k) => k === draft?.kind) ?? 'dividends')
  const lines = useResource<Mapping>('/statement-lines')
  const movable = (lines.data?.lines ?? []).filter((l) => l.code !== 'cash' && (kind === 'non_cash' ? l.block !== 'profit_or_loss' && !OWN_EXPLANATION.includes(l.code) : !FIXED.includes(l.block)))
  const pick = (name: 'from_line' | 'to_line') => (
    <Select key={`${name}${movable.length}`} name={name} required defaultValue={draft?.[name] ?? ''}>
      <option value="">{t('choose')}</option>
      {movable.map((l: LineInfo) => <option key={l.code} value={l.code}>{l[lang]}</option>)}
    </Select>
  )
  return (
    <FormModal
      title={t('entry_add')} onClose={onClose}
      onSubmit={(f) => api('POST', `${base}/statement-entries`, {
        kind, as_of: f.get('as_of'), amount: String(f.get('amount')).replaceAll(',', ''), reason: f.get('reason'),
        ...(BETWEEN.includes(kind) && { from_line: f.get('from_line'), to_line: f.get('to_line') }),
      })}
    >
      <Field label={t('entry_kind')} hint={t(`entry_${kind}_hint` as Key)}>
        <Select value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>{KINDS.map((k) => <option key={k} value={k}>{t(`entry_${k}`)}</option>)}</Select>
      </Field>
      {BETWEEN.includes(kind) && <><Field label={t(kind === 'non_cash' ? 'non_cash_from' : 'entry_from')}>{pick('from_line')}</Field><Field label={t(kind === 'non_cash' ? 'non_cash_to' : 'entry_to')}>{pick('to_line')}</Field></>}
      <Field label={t('amount')}><Input name="amount" required inputMode="decimal" pattern="-?[0-9,]+(\.[0-9]{1,4})?" dir="ltr" defaultValue={draft?.amount ?? ''} autoComplete="off" /></Field>
      <Field label={t('date')}><Input name="as_of" type="date" required defaultValue={draft?.as_of} /></Field>
      <ReasonField />
    </FormModal>
  )
}

/** One step for balances that are hidden inside a line of the other side. */
export function ShowGross({ issue, onClose }: { issue: Issue; onClose: () => void }) {
  const { t, lang, money, date } = useI18n()
  const { base } = useCompany()
  const lines = useResource<Mapping>('/statement-lines')
  const p = issue.params as Record<'from_line' | 'to_line' | 'amount' | 'day', string>
  const title = (c: string) => lines.data?.lines.find((l) => l.code === c)?.[lang] ?? ''
  return (
    <FormModal
      title={t('show_gross')} submit={t('show_gross')} onClose={onClose}
      onSubmit={(f) => api('POST', `${base}/statement-entries`, { kind: 'reclass', gross: true, as_of: p.day, amount: p.amount, from_line: p.from_line, to_line: p.to_line, reason: f.get('reason') })}
    >
      <p className="text-sm">{t('show_gross_body', { amount: money(p.amount), source: title(p.from_line), target: title(p.to_line), day: date(p.day) })}</p>
      <ReasonField hint={t('show_gross_reason')} />
    </FormModal>
  )
}

/** Livestock confirmed as inventory, moved to the line IAS 41 has for it in one step. */
export function MoveAnimals({ issue, accounts, onClose }: { issue: Issue; accounts: DetailAccount[]; onClose: () => void }) {
  const { t, name, money } = useI18n()
  const { base } = useCompany()
  const ids = issue.params.ids as string[]
  return (
    <FormModal title={t('move_animals')} submit={t('move_animals')} wide onClose={onClose} onSubmit={(f) => api('PUT', `${base}/statement-lines`, { lines: Object.fromEntries(f.getAll('id').map((id) => [id, 'biological_current'])) })}>
      <p className="text-sm">{t('move_animals_body')}</p>
      <ul className="divide-rule divide-y text-sm">
        {accounts.filter((a) => ids.includes(a.id)).map((a) => (
          <li key={a.id} className="flex items-center justify-between gap-4 py-2"><Check name="id" value={a.id} defaultChecked label={`${a.code} ${name(a)}`} /><span className="tabular-nums">{money(a.values[0])}</span></li>
        ))}
      </ul>
    </FormModal>
  )
}
