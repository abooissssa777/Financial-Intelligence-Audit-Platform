import { useState } from 'react'
import { api, type Entry, type LineInfo, type Mapping } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import type { Key } from '../messages'
import { Badge, Button, Field, FormModal, Input, Load, Modal, ReasonField, Select } from '../ui'

const KINDS = ['dividends', 'prior_year', 'capitalised', 'reclass'] as const
const FIXED = ['profit_or_loss', 'equity']

/** Decisions people documented: they change what is shown, never a posted balance. */
export function Entries({ onAdd, onClose }: { onAdd?: () => void; onClose: () => void }) {
  const { t, money, date, lang } = useI18n()
  const { base, canPrepare } = useCompany()
  const q = useResource<Entry[]>('/statement-entries')
  const lines = useResource<Mapping>('/statement-lines')
  const [cancelling, setCancelling] = useState<Entry | null>(null)
  const title = (c: string | null) => lines.data?.lines.find((l) => l.code === c)?.[lang] ?? ''
  if (cancelling) {
    return (
      <FormModal title={t('entry_cancel')} submit={t('entry_cancel')} look="danger" onClose={() => setCancelling(null)} onSubmit={(f) => api('POST', `${base}/statement-entries/${cancelling.id}/cancel`, { reason: f.get('reason') })}>
        <p className="text-sm">{t(`entry_${cancelling.kind}`)}: {money(cancelling.amount)}</p><ReasonField />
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
                  <p className="font-medium">{t(`entry_${e.kind}`)}: {money(e.amount)} {e.cancelled_at && <Badge>{t('st_cancelled')}</Badge>}</p>
                  {e.from_line && <p>{t('entry_from_to', { source: title(e.from_line), target: title(e.to_line) })}</p>}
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
  const movable = (lines.data?.lines ?? []).filter((l) => !FIXED.includes(l.block) && l.code !== 'cash')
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
        ...(kind === 'reclass' && { from_line: f.get('from_line'), to_line: f.get('to_line') }),
      })}
    >
      <Field label={t('entry_kind')} hint={t(`entry_${kind}_hint` as Key)}>
        <Select value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>{KINDS.map((k) => <option key={k} value={k}>{t(`entry_${k}`)}</option>)}</Select>
      </Field>
      {kind === 'reclass' && <><Field label={t('entry_from')}>{pick('from_line')}</Field><Field label={t('entry_to')}>{pick('to_line')}</Field></>}
      <Field label={t('amount')}><Input name="amount" required inputMode="decimal" pattern="-?[0-9,]+(\.[0-9]{1,4})?" dir="ltr" defaultValue={draft?.amount ?? ''} autoComplete="off" /></Field>
      <Field label={t('date')}><Input name="as_of" type="date" required defaultValue={draft?.as_of} /></Field>
      <ReasonField />
    </FormModal>
  )
}
