import { type FormEvent, useState } from 'react'
import { useNavigate } from 'react-router'
import { api, type Me, queryClient } from '../api'
import { useI18n } from '../i18n'
import { NewRecoveryCode } from './Desktop'
import { Button, Card, ErrorNotice, Field, Input } from '../ui'

function useForm(send: (f: FormData) => Promise<Me>, done?: () => void) {
  const [error, setError] = useState<unknown>(null)
  const [busy, setBusy] = useState(false)
  const submit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      queryClient.setQueryData(['me'], await send(new FormData(e.currentTarget)))
      done?.()
    } catch (err) {
      setError(err)
    } finally {
      setBusy(false)
    }
  }
  return { error, busy, submit }
}

export function Login({ forgot }: { forgot?: () => void }) {
  const { t, lang, setLang } = useI18n()
  const f = useForm((d) => api<Me>('POST', '/auth/login', { email: d.get('email'), password: d.get('password') }))
  return (
    <main className="mx-auto flex min-h-[90dvh] max-w-sm flex-col justify-center px-4 py-10">
      <img src="/icon.svg" alt="" className="mb-4 size-12" />
      <h1 className="mb-6 text-2xl leading-snug font-semibold">{t('app')}</h1>
      <Card className="p-5">
        <form onSubmit={f.submit} className="space-y-4">
          <Field label={t('email')}><Input name="email" type="email" dir="ltr" required autoFocus autoComplete="username" /></Field>
          <Field label={t('password')}><Input name="password" type="password" dir="ltr" required autoComplete="current-password" /></Field>
          <ErrorNotice error={f.error} />
          <Button type="submit" look="main" className="w-full" disabled={f.busy}>{t('sign_in')}</Button>
        </form>
      </Card>
      <div className="mt-4 flex justify-between">
        <Button look="quiet" onClick={() => setLang(lang === 'ar' ? 'en' : 'ar')}>{t('switch_language')}</Button>
        {forgot && <Button look="quiet" onClick={forgot}>{t('forgot_password')}</Button>}
      </div>
    </main>
  )
}

export function Password({ first, desktop }: { first?: boolean; desktop?: boolean }) {
  const { t } = useI18n()
  const navigate = useNavigate()
  const f = useForm((d) => api<Me>('POST', '/auth/password', { current: d.get('current'), new: d.get('new') }), () => navigate('/'))
  return (
    <div className={first ? 'mx-auto max-w-sm px-4 py-16' : 'max-w-sm'}>
      <h1 className="mb-2 text-2xl font-semibold">{t('change_password')}</h1>
      {first && <p className="text-muted mb-4 text-sm">{t('first_password')}</p>}
      <Card className="mt-4 p-5">
        <form onSubmit={f.submit} className="space-y-4">
          <Field label={t('current_password')}><Input name="current" type="password" dir="ltr" required autoComplete="current-password" /></Field>
          <Field label={t('new_password')} hint={t('password_rule')}><Input name="new" type="password" dir="ltr" required minLength={12} autoComplete="new-password" /></Field>
          <ErrorNotice error={f.error} />
          <Button type="submit" look="main" disabled={f.busy}>{t('save')}</Button>
        </form>
      </Card>
      {desktop && <NewRecoveryCode />}
    </div>
  )
}
