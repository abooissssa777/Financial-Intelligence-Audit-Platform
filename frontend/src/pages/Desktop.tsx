import { type FormEvent, type ReactNode, useState } from 'react'
import { api, type Me, queryClient } from '../api'
import { useI18n } from '../i18n'
import { RestoreDialog } from './Backups'
import { Button, Card, Check, ErrorNotice, Field, FormModal, Input, Notice } from '../ui'

type Granted = { me: Me; recovery_code: string }

/** First run and password recovery in the installed program. Both end by showing a recovery code. */
export function DesktopStart({ recover, back }: { recover?: boolean; back?: () => void }) {
  const { t, lang, setLang } = useI18n()
  const [granted, setGranted] = useState<Granted | null>(null)
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const [restore, setRestore] = useState(false)
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    const f = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>
    setBusy(true)
    setError(null)
    try {
      setGranted(await api<Granted>('POST', recover ? '/desktop/recover' : '/desktop/setup', recover ? f : { ...f, company_en: f.company_en || f.company_ar }))
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  if (granted) {
    const enter = () => {
      queryClient.setQueryData(['desktop'], { needs_setup: false })
      queryClient.setQueryData(['me'], granted.me)
    }
    return <Frame title={t('recovery_title')}><CodeCard code={granted.recovery_code} done={enter} /></Frame>
  }
  return (
    <Frame title={t(recover ? 'recover_title' : 'setup_title')} sub={t(recover ? 'recover_intro' : 'setup_intro')}>
      <Card className="p-5">
        <form onSubmit={submit} className="space-y-4">
          {!recover && (
            <>
              <Field label={t('full_name')}><Input name="full_name" required maxLength={200} autoFocus autoComplete="name" /></Field>
              <Field label={t('setup_company')}><Input name="company_ar" required maxLength={200} autoComplete="off" /></Field>
              <Field label={t('setup_company_en')}><Input name="company_en" dir="ltr" maxLength={200} autoComplete="off" /></Field>
            </>
          )}
          <Field label={t('email')} hint={recover ? undefined : t('setup_email_hint')}><Input name="email" type="email" dir="ltr" required autoFocus={recover} autoComplete="username" /></Field>
          {recover && <Field label={t('recovery_code')}><Input name="code" dir="ltr" required autoComplete="off" /></Field>}
          <Field label={t(recover ? 'new_password' : 'password')} hint={t('password_rule')}>
            <Input name={recover ? 'new' : 'password'} type="password" dir="ltr" required minLength={12} autoComplete="new-password" />
          </Field>
          <ErrorNotice error={error} />
          <Button type="submit" look="main" className="w-full" disabled={busy}>{t(recover ? 'recover_submit' : 'setup_submit')}</Button>
        </form>
      </Card>
      <div className="mt-4 flex justify-between">
        <Button look="quiet" onClick={() => setLang(lang === 'ar' ? 'en' : 'ar')}>{t('switch_language')}</Button>
        {!recover && <Button look="quiet" onClick={() => setRestore(true)}>{t('setup_restore')}</Button>}
        {back && <Button look="quiet" onClick={back}>{t('back_to_sign_in')}</Button>}
      </div>
      {restore && <RestoreDialog onClose={() => setRestore(false)} />}
    </Frame>
  )
}

function Frame({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return (
    <main className="mx-auto flex min-h-[90dvh] max-w-md flex-col justify-center px-4 py-10">
      <img src="/icon.svg" alt="" className="mb-4 size-12" />
      <h1 className="text-2xl leading-snug font-semibold">{title}</h1>
      {sub && <p className="text-muted mt-1 text-sm">{sub}</p>}
      <div className="mt-6">{children}</div>
    </main>
  )
}

function CodeCard({ code, done }: { code: string; done: () => void }) {
  const { t } = useI18n()
  const [kept, setKept] = useState(false)
  return (
    <Card className="space-y-4 p-5">
      <p className="text-sm">{t('recovery_body')}</p>
      <p dir="ltr" data-testid="recovery-code" className="bg-paper rounded-md py-3 text-center font-mono text-lg font-semibold select-all">{code}</p>
      <Notice tone="warn">{t('recovery_once')}</Notice>
      <Check label={t('recovery_kept')} checked={kept} onChange={(e) => setKept(e.target.checked)} />
      <Button look="main" className="w-full" disabled={!kept} onClick={done}>{t('continue')}</Button>
    </Card>
  )
}

/** On the password page: replace a lost or exposed code. */
export function NewRecoveryCode() {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const [code, setCode] = useState<string | null>(null)
  return (
    <section className="mt-8">
      <h2 className="mb-1 text-lg font-semibold">{t('recovery_code')}</h2>
      <p className="text-muted mb-3 text-sm">{t('recovery_replace')}</p>
      {code ? <CodeCard code={code} done={() => setCode(null)} /> : <Button onClick={() => setOpen(true)}>{t('recovery_new')}</Button>}
      {open && (
        <FormModal
          title={t('recovery_new')} onClose={() => setOpen(false)}
          onSubmit={async (f) => setCode((await api<{ recovery_code: string }>('POST', '/desktop/recovery-code', { current: f.get('current') })).recovery_code)}
        >
          <Field label={t('current_password')}><Input name="current" type="password" dir="ltr" required autoComplete="current-password" /></Field>
        </FormModal>
      )}
    </section>
  )
}
