import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router'
import { type Account, ACCOUNT_TYPES, api } from '../api'
import { ClassSelect } from '../ClassSelect'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { Badge, Button, Card, Check, Empty, ErrorNotice, Field, FormModal, Input, Load, Page, Pager, Select, useAction } from '../ui'
import { TemplateLink, UploadModal } from './Imports'

const PAGE = 200

export function Accounts() {
  const { t, cls, name } = useI18n()
  const { base, canPrepare } = useCompany()
  const q = useResource<Account[]>('/accounts')
  const [params, setParams] = useSearchParams()
  const type = params.get('type') ?? ''
  const [search, setSearch] = useState('')
  const [picked, setPicked] = useState<Set<string>>(new Set())
  const [as, setAs] = useState('')
  const [edit, setEdit] = useState<Account | 'new' | null>(null)
  const [upload, setUpload] = useState(false)
  const [offset, setOffset] = useState(0)
  const classify = useAction(() => api('POST', `${base}/accounts/classify`, { account_ids: [...picked], class: as }), () => { setPicked(new Set()); setAs('') })
  const list = useMemo(() => {
    const s = search.trim().toLowerCase()
    return (q.data ?? []).filter((a) => (!type || (type === 'null' ? a.unclassified : a.type === type)) && (!s || a.code.toLowerCase().startsWith(s) || `${a.name_ar ?? ''} ${a.name_en ?? ''} ${a.group_name ?? ''}`.toLowerCase().includes(s)))
  }, [q.data, type, search])
  const toggle = (ids: string[], on: boolean) => setPicked((p) => { const n = new Set(p); for (const i of ids) { if (on) n.add(i); else n.delete(i) } return n })
  const every = list.length > 0 && list.every((a) => picked.has(a.id))
  return (
    <Page title={t('nav_accounts')} actions={canPrepare && <><TemplateLink kind="chart_of_accounts" /><Button onClick={() => setUpload(true)}>{t('import_chart')}</Button><Button look="main" onClick={() => setEdit('new')}>{t('add_account')}</Button></>}>
      <Load q={q}>
        {(all) => all.length === 0 ? <Empty title={t('no_accounts')} hint={t('no_accounts_hint')} /> : (
          <Card>
            <div className="flex flex-wrap items-center gap-3 p-3">
              <Input className="max-w-64" type="search" placeholder={t('search')} aria-label={t('search')} value={search} onChange={(e) => { setSearch(e.target.value); setOffset(0) }} />
              <Select className="max-w-44" aria-label={t('f_type')} value={type} onChange={(e) => { setParams(e.target.value ? { type: e.target.value } : {}, { replace: true }); setOffset(0) }}>
                <option value="">{t('all')}</option>
                {[...ACCOUNT_TYPES, 'null' as const].map((x) => <option key={x} value={x}>{t(x === 'null' ? 'needs_class' : `type_${x}`)}</option>)}
              </Select>
              {picked.size > 0 && (
                <span className="flex flex-wrap items-center gap-2 text-sm">
                  {t('classify_as', { count: picked.size })}
                  <ClassSelect className="w-60!" aria-label={t('f_type')} empty={t('choose')} value={as} onChange={(e) => setAs(e.target.value)} />
                  <Button look="main" disabled={!as || classify.isPending} onClick={() => classify.mutate(undefined)}>{t('apply')}</Button>
                </span>
              )}
            </div>
            <ErrorNotice error={classify.error} />
            {list.length === 0 ? <p className="text-muted px-4 py-8 text-center text-sm">{t('no_match')}</p> : (
              <div className="overflow-x-auto">
                <table className="ledger">
                  <thead>
                    <tr>
                      {canPrepare && <th className="w-8"><input type="checkbox" className="accent-palm size-4" aria-label={t('all')} checked={every} onChange={(e) => toggle(list.map((a) => a.id), e.target.checked)} /></th>}
                      <th>{t('f_code')}</th><th>{t('f_name')}</th><th>{t('f_type')}</th><th>{t('f_parent_code')}</th><th>{t('status')}</th>{canPrepare && <th />}
                    </tr>
                  </thead>
                  <tbody>
                    {list.slice(offset, offset + PAGE).map((a) => (
                      <tr key={a.id}>
                        {canPrepare && <td><input type="checkbox" className="accent-palm size-4" aria-label={`${t('select')} ${a.code}`} checked={picked.has(a.id)} onChange={(e) => toggle([a.id], e.target.checked)} /></td>}
                        <td className="tabular-nums"><bdi>{a.code}</bdi></td>
                        <td>{name(a)}</td>
                        <td>
                          {a.type ? cls(a.section ?? a.type) : <Badge tone="amber">{t('type_null')}</Badge>}{' '}
                          {a.type && a.unclassified && <Badge tone="amber">{t('part_missing')}</Badge>} {a.is_contra && <Badge>{t('contra')}</Badge>}
                        </td>
                        <td><bdi>{a.parent_code}</bdi></td>
                        <td>{a.is_active ? t('active') : <Badge>{t('inactive')}</Badge>}</td>
                        {canPrepare && <td><Button look="quiet" aria-label={`${t('edit_account')} ${a.code}`} onClick={() => setEdit(a)}>{t('edit_account')}</Button></td>}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <Pager offset={offset} limit={PAGE} total={list.length} go={setOffset} />
          </Card>
        )}
      </Load>
      {upload && <UploadModal start="chart_of_accounts" onClose={() => setUpload(false)} />}
      {edit && <AccountForm a={edit === 'new' ? null : edit} onClose={() => setEdit(null)} />}
    </Page>
  )
}

function AccountForm({ a, onClose }: { a: Account | null; onClose: () => void }) {
  const { t } = useI18n()
  const { base } = useCompany()
  return (
    <FormModal
      title={a ? `${t('edit_account')} ${a.code}` : t('add_account')} onClose={onClose}
      onSubmit={(f) => {
        const text = (k: string) => String(f.get(k) ?? '').trim() || null
        const body = { name_ar: text('name_ar'), name_en: text('name_en'), parent_code: text('parent_code') }
        return a
          ? api('PATCH', `${base}/accounts/${a.id}`, { ...body, is_active: f.get('is_active') === 'on' })
          : api('POST', `${base}/accounts`, { ...body, code: text('code'), class: text('class') })
      }}
    >
      {!a && <Field label={t('f_code')}><Input name="code" required maxLength={50} dir="ltr" autoComplete="off" /></Field>}
      <Field label={t('name_ar')}><Input name="name_ar" dir="rtl" maxLength={300} defaultValue={a?.name_ar ?? ''} /></Field>
      <Field label={t('name_en')}><Input name="name_en" dir="ltr" maxLength={300} defaultValue={a?.name_en ?? ''} /></Field>
      {!a && (
        <Field label={t('f_type')}>
          <ClassSelect name="class" empty={t('type_null')} />
        </Field>
      )}
      <Field label={t('f_parent_code')}><Input name="parent_code" dir="ltr" maxLength={50} defaultValue={a?.parent_code ?? ''} autoComplete="off" /></Field>
      {a && <Check name="is_active" label={t('active')} defaultChecked={a.is_active} />}
    </FormModal>
  )
}
