import { LockKeyhole, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { api, type Approval } from '../api'
import { useCompany } from '../company'
import { useI18n } from '../i18n'
import { Button, Card, Check, Field, FormModal, Input, Modal, Notice, ReasonField } from '../ui'
import { type Ready, useApprovedLine, useIssueText } from './Statements'

/** Fixes the figures under the manager's name. Errors stop it; remaining points have to be accepted by hand. */
export function ApproveStatements({ report: r }: { report: Ready }) {
  const { t, date, count } = useI18n()
  const { base } = useCompany()
  const text = useIssueText()
  const [open, setOpen] = useState(false)
  const close = () => setOpen(false)
  const errors = r.issues.filter((i) => i.severity === 'error')
  const points = r.issues.filter((i) => i.severity === 'warning')
  const list = (items: typeof errors) => <ul className="list-disc space-y-1 ps-5 text-sm">{items.map((i, n) => <li key={n}>{text(i)}</li>)}</ul>
  return (
    <>
      <Button look="main" onClick={() => setOpen(true)}><LockKeyhole className="size-4" />{t('approve_statements')}</Button>
      {open && (errors.length ? (
        <Modal title={t('approve_statements')} open onClose={close}><Notice tone="bad"><p className="mb-1 font-semibold">{t('e_approval_errors')}</p>{list(errors)}</Notice></Modal>
      ) : (
        <FormModal
          title={t('approve_statements')} submit={t('approve_statements')} onClose={close}
          onSubmit={(f) => api('POST', `${base}/statements/approval`, { start: r.start, end: r.end, compare: r.compare, accept_points: f.get('accept') === 'on', note: f.get('note') || null })}
        >
          <p className="text-sm font-medium">{t('span', { start: date(r.start), end: date(r.end) })}</p>
          <p className="text-sm">{t('approve_statements_body')}</p>
          {points.length > 0 && <Notice tone="warn"><p className="mb-1 font-semibold">{t('approve_points', { count: points.length })}</p>{list(points)}</Notice>}
          {points.length > 0 && <Check name="accept" required label={t('approve_accept', { count: count(points.length) })} />}
          <Field label={t('note_optional')}><Input name="note" maxLength={500} autoComplete="off" /></Field>
        </FormModal>
      ))}
    </>
  )
}

export function ApprovedBar({ approval: a }: { approval: Approval }) {
  const { t } = useI18n()
  const { base, canApprove } = useCompany()
  const line = useApprovedLine()
  const [undoing, setUndoing] = useState(false)
  return (
    <>
      <Card className="border-palm/30! flex flex-wrap items-center gap-x-4 gap-y-2 p-4">
        <LockKeyhole className="text-palm size-5 shrink-0" aria-hidden />
        <div className="min-w-0 flex-1 text-sm"><p className="font-semibold">{line(a)}</p><p className="text-muted">{t('approved_fixed')}{a.note && <> {t('note')}: {a.note}</>}</p></div>
        {canApprove && <Button look="danger" onClick={() => setUndoing(true)}><Undo2 className="size-4" />{t('undo_statements')}</Button>}
      </Card>
      {a.changed && <Notice tone="warn">{t('approved_changed')}</Notice>}
      {undoing && (
        <FormModal title={t('undo_statements')} submit={t('undo_statements')} look="danger" onClose={() => setUndoing(false)} onSubmit={(f) => api('POST', `${base}/statements/approval/${a.id}/undo`, { reason: f.get('reason') })}>
          <p className="text-sm">{t('undo_statements_body')}</p><ReasonField />
        </FormModal>
      )}
    </>
  )
}
