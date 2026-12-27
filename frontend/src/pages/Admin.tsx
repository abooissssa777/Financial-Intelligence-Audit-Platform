import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Me, type Named, queryClient, type Role, ROLES } from '../api'
import { useI18n } from '../i18n'
import { Backups } from './Backups'
import { Badge, Button, Card, Check, Empty, ErrorNotice, Field, FormModal, Input, Load, Modal, Notice, Page, Select, useAction } from '../ui'

type CompanyRow = Named & { id: string; code: string; base_currency: string; balance_tolerance: string; require_separate_approver: boolean }
type UserRow = { id: string; email: string; full_name: string; is_system_admin: boolean; is_active: boolean; memberships: Record<string, Role> }

export function Admin({ me, desktop }: { me: Me; desktop?: boolean }) {
  const { t, name, money } = useI18n()
  const companies = useQuery({ queryKey: ['/admin/companies'], queryFn: () => api<CompanyRow[]>('GET', '/admin/companies') })
  const users = useQuery({ queryKey: ['/admin/users'], queryFn: () => api<UserRow[]>('GET', '/admin/users') })
  const [modal, setModal] = useState<'company' | 'user' | { company: CompanyRow } | { reset: UserRow } | { clear: CompanyRow | null } | null>(null)
  const role = useAction((x: { user: string; company: string; role: string }) => api('PUT', `/admin/users/${x.user}/companies/${x.company}`, { role: x.role || null }))
  const toggle = useAction((u: UserRow) => api('PATCH', `/admin/users/${u.id}`, { is_active: !u.is_active }))
  const close = () => setModal(null)
  return (
    <Page title={t('nav_admin')}>
      <section>
        <div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-semibold">{t('companies')}</h2><Button look="main" onClick={() => setModal('company')}>{t('add_company')}</Button></div>
        <Load q={companies}>
          {(list) => list.length === 0 ? <Empty title={t('no_company_admin')} /> : (
            <Card className="overflow-x-auto">
              <table className="ledger">
                <thead><tr><th>{t('code')}</th><th>{t('company')}</th><th>{t('currency')}</th><th>{t('tolerance')}</th><th>{t('separate_short')}</th><th /></tr></thead>
                <tbody>
                  {list.map((c) => (
                    <tr key={c.id}><td><bdi>{c.code}</bdi></td><td>{name(c)}</td><td>{c.base_currency}</td><td className="tabular-nums">{money(c.balance_tolerance)}</td><td>{t(c.require_separate_approver ? 'yes' : 'no')}</td><td className="text-end"><Button look="quiet" onClick={() => setModal({ company: c })}>{t('edit_company')}</Button>{desktop && <Button look="quiet" className="text-bad!" onClick={() => setModal({ clear: c })}>{t('clear_company')}</Button>}</td></tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </Load>
      </section>
      <section>
        <div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-semibold">{t('users')}</h2><Button look="main" onClick={() => setModal('user')}>{t('add_user')}</Button></div>
        <ErrorNotice error={role.error ?? toggle.error} />
        <Load q={users}>
          {(list) => (
            <Card className="overflow-x-auto">
              <table className="ledger">
                <thead><tr><th>{t('full_name')}</th><th>{t('roles_in')}</th><th>{t('status')}</th><th /></tr></thead>
                <tbody>
                  {list.map((u) => (
                    <tr key={u.id}>
                      <td><p className="font-medium">{u.full_name} {u.id === me.id && <Badge>{t('you')}</Badge>} {u.is_system_admin && <Badge tone="green">{t('system_admin')}</Badge>}</p><bdi className="text-muted text-xs">{u.email}</bdi></td>
                      <td className="min-w-72 space-y-1.5">
                        {companies.data?.map((c) => (
                          <label key={c.id} className="grid grid-cols-2 items-center gap-2">
                            <span className="truncate">{name(c)}</span>
                            <Select value={u.memberships[c.id] ?? ''} disabled={role.isPending} onChange={(e) => role.mutate({ user: u.id, company: c.id, role: e.target.value })}>
                              <option value="">{t('no_access')}</option>{ROLES.map((r) => <option key={r} value={r}>{t(`role_${r}`)}</option>)}
                            </Select>
                          </label>
                        ))}
                      </td>
                      <td><Badge tone={u.is_active ? 'green' : 'grey'}>{t(u.is_active ? 'active' : 'inactive')}</Badge></td>
                      <td className="text-end whitespace-nowrap">
                        {u.id !== me.id && <><Button look="quiet" onClick={() => setModal({ reset: u })}>{t('reset_password')}</Button><Button look="quiet" disabled={toggle.isPending} onClick={() => toggle.mutate(u)}>{t(u.is_active ? 'disable' : 'enable')}</Button></>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </Load>
      </section>
      {desktop && <Backups />}
      {desktop && (
        <section>
          <h2 className="mb-1 text-lg font-semibold">{t('start_over')}</h2>
          <p className="text-muted mb-3 text-sm">{t('start_over_hint')}</p>
          <Button look="danger" onClick={() => setModal({ clear: null })}>{t('clear_all')}</Button>
        </section>
      )}
      {modal && typeof modal === 'object' && 'clear' in modal && <Clear company={modal.clear} onClose={close} />}
      {(modal === 'company' || (modal && typeof modal === 'object' && 'company' in modal)) && <CompanyForm c={typeof modal === 'object' ? modal.company : null} onClose={close} />}
      {modal === 'user' && (
        <FormModal title={t('add_user')} onClose={close} onSubmit={(f) => api('POST', '/admin/users', { email: f.get('email'), full_name: f.get('full_name'), password: f.get('password'), is_system_admin: f.get('admin') === 'on' })}>
          <Field label={t('full_name')}><Input name="full_name" required maxLength={200} autoComplete="off" /></Field>
          <Field label={t('email')}><Input name="email" type="email" dir="ltr" required autoComplete="off" /></Field>
          <TempPassword />
          <Check name="admin" label={t('system_admin')} hint={t('system_admin_hint')} />
        </FormModal>
      )}
      {modal && typeof modal === 'object' && 'reset' in modal && (
        <FormModal title={`${t('reset_password')}: ${modal.reset.full_name}`} onClose={close} onSubmit={(f) => api('PATCH', `/admin/users/${modal.reset.id}`, { password: f.get('password') })}><TempPassword /></FormModal>
      )}
    </Page>
  )
}

/** Empties one company or the whole program. The server copies everything first and refuses if it cannot. */
function Clear({ company, onClose }: { company: CompanyRow | null; onClose: () => void }) {
  const { t, name } = useI18n()
  const [backup, setBackup] = useState<string | null>(null)
  const leave = () => {
    if (company) return onClose()
    localStorage.removeItem('fin.company')
    window.location.assign('/')
  }
  if (backup) {
    return (
      <Modal title={t('cleared')} open onClose={leave}>
        <p className="text-sm">{t(company ? 'cleared_company' : 'cleared_all')}</p>
        <p className="mt-3 text-sm">{t('cleared_backup')}</p>
        <p dir="ltr" className="bg-paper mt-1 rounded-md p-3 font-mono text-xs break-all select-all">{backup}</p>
        <div className="mt-5 flex justify-end"><Button look="main" onClick={leave}>{t('continue')}</Button></div>
      </Modal>
    )
  }
  return (
    <Modal title={company ? `${t('clear_company')}: ${name(company)}` : t('clear_all')} open onClose={onClose}>
      <ClearForm company={company} done={setBackup} onClose={onClose} />
    </Modal>
  )
}

function ClearForm({ company, done, onClose }: { company: CompanyRow | null; done: (backup: string) => void; onClose: () => void }) {
  const { t } = useI18n()
  const m = useMutation({
    mutationFn: (password: string) => api<{ backup: string }>('POST', '/desktop/reset', { password, company_id: company?.id ?? null }),
    // After everything is cleared nobody is signed in, so nothing is fetched again until the page reloads
    onSuccess: async (r) => { done(r.backup); if (company) await queryClient.invalidateQueries() },
  })
  return (
    <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); m.mutate(String(new FormData(e.currentTarget).get('password'))) }}>
      <Notice tone="warn">{t(company ? 'clear_company_what' : 'clear_all_what')}</Notice>
      <p className="text-sm">{t('clear_backup')}</p>
      <Field label={t('current_password')}><Input name="password" type="password" dir="ltr" required autoFocus autoComplete="current-password" /></Field>
      <ErrorNotice error={m.error} />
      <div className="flex justify-end gap-2">
        <Button onClick={onClose}>{t('cancel')}</Button>
        <Button type="submit" look="danger" disabled={m.isPending}>{t(m.isPending ? 'clearing' : 'clear_now')}</Button>
      </div>
    </form>
  )
}

function TempPassword() {
  const { t } = useI18n()
  return <Field label={t('temp_password')} hint={`${t('password_rule')}. ${t('temp_hint')}`}><Input name="password" type="password" dir="ltr" required minLength={12} autoComplete="new-password" /></Field>
}

function CompanyForm({ c, onClose }: { c: CompanyRow | null; onClose: () => void }) {
  const { t } = useI18n()
  return (
    <FormModal
      title={t(c ? 'edit_company' : 'add_company')} onClose={onClose}
      onSubmit={(f) => {
        const body = { name_ar: f.get('name_ar'), name_en: f.get('name_en'), balance_tolerance: f.get('tolerance'), require_separate_approver: f.get('separate') === 'on' }
        return c ? api('PATCH', `/admin/companies/${c.id}`, body) : api('POST', '/admin/companies', { ...body, code: f.get('code'), base_currency: String(f.get('currency')).toUpperCase() })
      }}
    >
      {!c && (
        <div className="grid grid-cols-2 gap-4">
          <Field label={t('code')}><Input name="code" required maxLength={20} dir="ltr" autoComplete="off" /></Field>
          <Field label={t('currency')}><Input name="currency" required pattern="[A-Za-z]{3}" defaultValue="SAR" dir="ltr" /></Field>
        </div>
      )}
      <Field label={t('name_ar')}><Input name="name_ar" required maxLength={200} dir="rtl" defaultValue={c?.name_ar} /></Field>
      <Field label={t('name_en')}><Input name="name_en" required maxLength={200} dir="ltr" defaultValue={c?.name_en} /></Field>
      <Field label={t('tolerance')}><Input name="tolerance" type="number" step="0.01" min="0" max="1" required defaultValue={c?.balance_tolerance ?? '0.01'} dir="ltr" /></Field>
      <Check name="separate" label={t('separate_approver')} defaultChecked={c?.require_separate_approver ?? true} />
    </FormModal>
  )
}
