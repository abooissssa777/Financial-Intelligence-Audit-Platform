import { useMutation } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { Dialog as RDialog } from 'radix-ui'
import { type ComponentProps, type FormEvent, type ReactNode, useId, useState } from 'react'
import { ApiError, queryClient, type Status } from './api'
import { useI18n } from './i18n'
import type { Key } from './messages'

const cx = (...c: (string | false | undefined)[]) => c.filter(Boolean).join(' ')

export function Button({ look = 'plain', className, ...p }: ComponentProps<'button'> & { look?: 'main' | 'plain' | 'quiet' | 'danger' }) {
  const looks = {
    main: 'bg-palm text-white shadow-sm hover:bg-palm-deep px-4 py-2',
    plain: 'border border-rule bg-white shadow-xs hover:border-palm/40 hover:bg-palm-soft/50 px-4 py-2',
    danger: 'border border-bad/40 text-bad bg-white hover:bg-bad-soft px-4 py-2',
    quiet: 'text-palm hover:bg-palm-soft px-2 py-1',
  }
  return (
    <button
      type="button" {...p}
      className={cx('inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium whitespace-nowrap transition-colors disabled:opacity-50', looks[look], className)}
    />
  )
}

const control = 'w-full rounded-lg border border-rule bg-white px-3 py-2 text-sm hover:border-palm/40 disabled:bg-paper'
export const Input = ({ className, ...p }: ComponentProps<'input'>) => <input {...p} className={cx(control, className)} />
export const Select = ({ className, ...p }: ComponentProps<'select'>) => <select {...p} className={cx(control, className)} />

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block text-sm font-medium">{label}</span>
      {children}
      {hint && <span className="text-muted mt-1 block text-xs">{hint}</span>}
    </label>
  )
}

export function Check({ label, hint, ...p }: ComponentProps<'input'> & { label: string; hint?: string }) {
  const id = useId()
  return (
    <div className="flex items-start gap-2">
      <input id={id} type="checkbox" {...p} className="accent-palm mt-1 size-4 shrink-0" />
      <label htmlFor={id} className="text-sm">
        {label}
        {hint && <span className="text-muted block text-xs">{hint}</span>}
      </label>
    </div>
  )
}

export const Card = ({ className, ...p }: ComponentProps<'section'>) => (
  <section {...p} className={cx('border-rule/80 shadow-card rounded-xl border bg-white', className)} />
)

export function Page({ title, sub, actions, children }: { title: string; sub?: ReactNode; actions?: ReactNode; children: ReactNode }) {
  return (
    <>
      <header className="mb-6 flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-[26px] leading-tight font-semibold break-words">{title}</h1>
          {sub && <div className="text-muted mt-1 text-sm">{sub}</div>}
        </div>
        {actions && <div className="no-print flex flex-wrap gap-2">{actions}</div>}
      </header>
      <div className="space-y-5">{children}</div>
    </>
  )
}

export function Notice({ tone = 'info', children }: { tone?: 'info' | 'warn' | 'bad'; children: ReactNode }) {
  const tones = { info: 'bg-palm-soft/70 border-palm/20 text-palm', warn: 'bg-warn-soft border-warn/20 text-warn', bad: 'bg-bad-soft border-bad/20 text-bad' }
  return (
    <div role={tone === 'bad' ? 'alert' : undefined} className={cx('rounded-xl border px-4 py-3 text-sm', tones[tone])}>
      {children}
    </div>
  )
}

export function ErrorNotice({ error, retry }: { error: unknown; retry?: () => void }) {
  const { t, coded } = useI18n()
  if (!error) return null
  return (
    <Notice tone="bad">
      {error instanceof ApiError ? coded('e', error.code, error.params) : t('e_unknown')}
      {retry && <button type="button" className="ms-3 underline" onClick={retry}>{t('retry')}</button>}
    </Notice>
  )
}

/** Shows loading and failure for a query, then its data. */
export function Load<T>({ q, children }: { q: { data: T | undefined; error: unknown; refetch: () => void }; children: (data: T) => ReactNode }) {
  const { t } = useI18n()
  if (q.data !== undefined) return <>{children(q.data)}</>
  if (q.error) return <ErrorNotice error={q.error} retry={() => q.refetch()} />
  return <p className="text-muted py-8 text-center text-sm" role="status">{t('loading')}</p>
}

export const Empty = ({ title, hint, children }: { title: string; hint?: string; children?: ReactNode }) => (
  <Card className="px-6 py-12 text-center">
    <p className="font-medium">{title}</p>
    {hint && <p className="text-muted mt-1 text-sm">{hint}</p>}
    {children && <div className="mt-4">{children}</div>}
  </Card>
)

const TONES = {
  green: 'bg-good-soft text-good', amber: 'bg-warn-soft text-warn', red: 'bg-bad-soft text-bad', grey: 'bg-paper text-muted border border-rule',
}
export const Badge = ({ tone = 'grey', children }: { tone?: keyof typeof TONES; children: ReactNode }) => (
  <span className={cx('inline-block rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap', TONES[tone])}>{children}</span>
)
export function StatusBadge({ status }: { status: Status }) {
  const { t } = useI18n()
  const tone = ({ posted: 'green', submitted: 'amber', draft: 'grey', uploaded: 'grey', superseded: 'grey', undone: 'amber', cancelled: 'grey' } as const)[status]
  return <Badge tone={tone}>{t(`st_${status}` as Key)}</Badge>
}

export function Modal({ title, open, onClose, wide, children }: { title: string; open: boolean; onClose: () => void; wide?: boolean; children: ReactNode }) {
  const { t } = useI18n()
  return (
    <RDialog.Root open={open} onOpenChange={(o) => !o && onClose()}>
      <RDialog.Portal>
        <RDialog.Overlay className="fixed inset-0 z-40 bg-palm-deep/50 backdrop-blur-[2px]" />
        <RDialog.Content
          aria-describedby={undefined}
          className={cx('fixed top-1/2 left-1/2 z-50 max-h-[90dvh] w-[calc(100vw-2rem)] -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl bg-white p-6 shadow-2xl', wide ? 'max-w-3xl' : 'max-w-lg')}
        >
          <div className="mb-4 flex items-start justify-between gap-4">
            <RDialog.Title className="text-lg font-semibold">{title}</RDialog.Title>
            <RDialog.Close aria-label={t('close')} className="hover:bg-paper rounded p-1"><X className="size-5" /></RDialog.Close>
          </div>
          {children}
        </RDialog.Content>
      </RDialog.Portal>
    </RDialog.Root>
  )
}

/** A form in a dialog: submits once, shows the server's error, closes and refreshes data on success. */
export function FormModal({
  title, onClose, onSubmit, submit, children, look = 'main', wide, readOnly,
}: {
  title: string; onClose: () => void; onSubmit: (f: FormData) => Promise<unknown>; submit?: string; children: ReactNode; look?: 'main' | 'danger'; wide?: boolean; readOnly?: boolean
}) {
  const { t } = useI18n()
  const m = useAction(onSubmit, onClose)
  return (
    <Modal title={title} open wide={wide} onClose={onClose}>
      <form
        className="space-y-4"
        onSubmit={(e: FormEvent<HTMLFormElement>) => { e.preventDefault(); m.mutate(new FormData(e.currentTarget)) }}
      >
        {children}
        <ErrorNotice error={m.error} />
        <div className="flex justify-end gap-2">
          <Button onClick={onClose}>{t(readOnly ? 'close' : look === 'danger' ? 'go_back' : 'cancel')}</Button>
          {!readOnly && <Button type="submit" look={look} disabled={m.isPending}>{submit ?? t('save')}</Button>}
        </div>
      </form>
    </Modal>
  )
}

export const ReasonField = ({ hint }: { hint?: string }) => {
  const { t } = useI18n()
  return <Field label={t('reason')} hint={hint ?? t('reason_hint')}><Input name="reason" required minLength={3} maxLength={500} autoComplete="off" /></Field>
}

export function useAction<A, R>(fn: (a: A) => Promise<R>, done?: (r: R) => void) {
  return useMutation({
    mutationFn: fn,
    onSuccess: async (r) => { await queryClient.invalidateQueries(); done?.(r) },
  })
}

/** A link that looks like a button */
export const linkLook = {
  main: 'bg-palm hover:bg-palm-deep inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium text-white shadow-sm transition-colors',
  plain: 'border-rule text-ink hover:border-palm/40 hover:bg-palm-soft/50 inline-flex items-center gap-2 rounded-lg border bg-white px-4 py-2 text-sm font-medium shadow-xs transition-colors',
}

export function Pager({ offset, limit, total, go }: { offset: number; limit: number; total: number; go: (o: number) => void }) {
  const { t } = useI18n()
  if (total <= limit) return null
  return (
    <div className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
      <span className="text-muted">{t('of_total', { from: offset + 1, to: Math.min(offset + limit, total), total })}</span>
      <span className="flex gap-2">
        <Button disabled={!offset} onClick={() => go(Math.max(0, offset - limit))}>{t('previous')}</Button>
        <Button disabled={offset + limit >= total} onClick={() => go(offset + limit)}>{t('next')}</Button>
      </span>
    </div>
  )
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: [T, string][] }) {
  return (
    <div className="bg-paper inline-flex flex-wrap gap-1 rounded-lg p-1" role="group">
      {items.map(([v, label]) => (
        <button
          key={v} type="button" aria-pressed={v === value} onClick={() => onChange(v)}
          className={cx('rounded-md px-3.5 py-1.5 text-sm transition-colors', v === value ? 'text-palm bg-white font-semibold shadow-sm' : 'text-muted hover:text-ink')}
        >
          {label}
        </button>
      ))}
    </div>
  )
}

export function useToggle(): [boolean, () => void, () => void] {
  const [on, set] = useState(false)
  return [on, () => set(true), () => set(false)]
}
