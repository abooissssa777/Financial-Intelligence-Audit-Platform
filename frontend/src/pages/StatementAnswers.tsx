import { useState } from 'react'
import { api, type Question } from '../api'
import { useCompany } from '../company'
import { useI18n } from '../i18n'
import { Badge, Button, Field, FormModal, Input, ReasonField, Select } from '../ui'

type Shown = Question['fields'][number]
// One date can stand in both columns, so an answer is kept by what it is about
const about = (q: Question, f: Shown) => `${q.kind} ${f.starts ?? ''} ${f.as_of}`
const plain = (amount: string | null) => amount?.replace(/\.0+$/, '') ?? ''

/** What the statements cannot take from balances: assets on credit, loans received, and parts due within a year. */
export function Answers({ questions, canEdit, onClose }: { questions: Question[]; canEdit: boolean; onClose: () => void }) {
  const { t, money, date, lang } = useI18n()
  const { base } = useCompany()
  const all = questions.flatMap((q) => q.fields.map((f) => ({ q, f, key: about(q, f) })))
  const [amounts, setAmounts] = useState(() => Object.fromEntries(all.map((x) => [x.key, plain(x.f.amount)])))
  const [lines, setLines] = useState(() => Object.fromEntries(all.filter((x) => x.q.lines.length).map((x) => [x.key, x.f.line ?? x.q.lines[0].code])))
  const save = (f: FormData) => {
    const answers = [...new Map(all.map((x) => [x.key, x])).values()].flatMap(({ q, f: old, key }) => {
      const amount = amounts[key].replaceAll(',', '').trim()
      const line = q.lines.length ? lines[key] : null
      if (amount === plain(old.amount) && (!amount || (old.line ?? line) === line)) return []
      return [{ kind: q.kind, starts: old.starts, as_of: old.as_of, amount: amount || null, line: amount ? line : null }]
    })
    return answers.length ? api('PUT', `${base}/statement-answers`, { answers, reason: f.get('reason') }) : Promise.resolve()
  }
  const ask = (q: Question) => (
    <fieldset key={q.kind + q.column} disabled={!canEdit} className="border-rule space-y-3 rounded-xl border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">{t(`entry_${q.kind}`)} {q.needed && <Badge tone="amber">{t('answer_missing')}</Badge>}</p>
        <Button look="quiet" onClick={() => setAmounts({ ...amounts, ...Object.fromEntries(q.fields.map((f) => [about(q, f), '0'])) })}>{t('answer_none')}</Button>
      </div>
      <p className="text-muted text-sm">{t(`answer_${q.kind}`)} {q.hint && t(`hint_${q.kind as Exclude<Question['kind'], 'asset_financed'>}`, { amount: money(q.hint) })}</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {q.fields.map((f) => (
          <Field key={about(q, f)} label={f.starts ? t('span', { start: date(f.starts), end: date(f.as_of) }) : t('as_at', { date: date(f.as_of) })}>
            <Input
              name={`${q.kind}-${f.as_of}`} inputMode="decimal" pattern="[0-9,]+(\.[0-9]{1,4})?" dir="ltr" autoComplete="off" value={amounts[about(q, f)]}
              onChange={(e) => setAmounts({ ...amounts, [about(q, f)]: e.target.value })}
            />
            {q.lines.length > 0 && !/^0*$/.test(amounts[about(q, f)]) && (
              <Select className="mt-2" aria-label={t('answer_line')} value={lines[about(q, f)]} onChange={(e) => setLines({ ...lines, [about(q, f)]: e.target.value })}>
                {q.lines.map((l) => <option key={l.code} value={l.code}>{t('answer_within', { line: l[lang] })}</option>)}
              </Select>
            )}
          </Field>
        ))}
      </div>
    </fieldset>
  )
  const comparative = questions.filter((q) => q.column === 1)
  return (
    <FormModal title={t('answers')} wide onClose={onClose} onSubmit={save} readOnly={!canEdit}>
      <p className="text-muted text-sm">{t('answers_hint')}</p>
      {questions.filter((q) => q.column === 0).map(ask)}
      {comparative.length > 0 && (
        <details open={comparative.some((q) => q.fields.some((f) => f.amount !== null))}>
          <summary className="text-palm cursor-pointer py-1 text-sm font-medium">{t('answers_comparative')}</summary>
          <div className="mt-3 space-y-4">{comparative.map(ask)}</div>
        </details>
      )}
      {canEdit && <ReasonField hint={t('answer_source')} />}
    </FormModal>
  )
}
