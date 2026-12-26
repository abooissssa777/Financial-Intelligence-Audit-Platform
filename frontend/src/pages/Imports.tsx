import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, type Batch, type BatchItem, type Kind } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { Badge, Button, Card, Empty, Field, FormModal, Input, Load, Page, Select, StatusBadge, useToggle } from '../ui'

export function Imports() {
  const { t, date, time, count } = useI18n()
  const { canPrepare } = useCompany()
  const q = useResource<BatchItem[]>('/imports')
  const [open, show, hide] = useToggle()
  const button = canPrepare && <Button look="main" onClick={show}>{t('new_import')}</Button>
  return (
    <Page title={t('nav_imports')} actions={button}>
      <Load q={q}>
        {(items) => items.length === 0 ? <Empty title={t('no_imports')} hint={t('no_imports_hint')} /> : (
          <Card className="overflow-x-auto">
            <table className="ledger">
              <thead><tr><th>{t('file')}</th><th>{t('import_kind')}</th><th>{t('period')}</th><th>{t('status')}</th><th>{t('issues')}</th><th>{t('imported_by')}</th><th>{t('date')}</th></tr></thead>
              <tbody>
                {items.map((b) => (
                  <tr key={b.id}>
                    <td><Link className="text-palm font-medium underline" to={`/imports/${b.id}`}><bdi>{b.filename}</bdi></Link></td>
                    <td className="whitespace-nowrap">{t(`kind_${b.kind}`)}</td>
                    <td className="whitespace-nowrap">{b.period_end && date(b.period_end)}</td>
                    <td><StatusBadge status={b.status} /></td>
                    <td className="space-x-1 whitespace-nowrap">
                      {!!b.errors && <Badge tone="red">{t('errors')} {count(b.errors)}</Badge>}{' '}
                      {!!b.warnings && <Badge tone="amber">{t('warnings')} {count(b.warnings)}</Badge>}
                    </td>
                    <td>{b.created_by}</td>
                    <td className="whitespace-nowrap">{time(b.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </Load>
      {open && <UploadModal onClose={hide} />}
    </Page>
  )
}

function UploadModal({ onClose }: { onClose: () => void }) {
  const { t } = useI18n()
  const { base } = useCompany()
  const navigate = useNavigate()
  const [kind, setKind] = useState<Kind>('trial_balance')
  return (
    <FormModal
      title={t('new_import')} submit={t('upload')} onClose={onClose}
      onSubmit={async (f) => {
        const b = await api<Batch>('POST', `${base}/imports`, f)
        navigate(`/imports/${b.id}`, { state: { repeated: b.uploaded_before } })
      }}
    >
      <Field label={t('import_kind')}>
        <Select name="kind" value={kind} onChange={(e) => setKind(e.target.value as Kind)}>
          <option value="trial_balance">{t('kind_trial_balance')}</option>
          <option value="chart_of_accounts">{t('kind_chart_of_accounts')}</option>
        </Select>
      </Field>
      <Field label={t('choose_file')} hint={t('file_hint')}><Input name="file" type="file" required accept=".xlsx,.xlsm,.csv" /></Field>
    </FormModal>
  )
}
