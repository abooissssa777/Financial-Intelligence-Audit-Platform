import { Download } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api, IMPORT_KINDS, type Batch, type BatchItem, type Kind } from '../api'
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

export function UploadModal({ onClose, start = 'trial_balance' }: { onClose: () => void; start?: Kind }) {
  const { t } = useI18n()
  const { base } = useCompany()
  const navigate = useNavigate()
  const [kind, setKind] = useState<Kind>(start)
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
          {IMPORT_KINDS.map((k) => <option key={k} value={k}>{t(`kind_${k}`)}</option>)}
        </Select>
      </Field>
      <Field label={t('choose_file')} hint={`${t('file_hint')}${kind === 'chart_of_accounts' ? `. ${t('chart_any')}` : kind === 'trial_balance' ? '' : `. ${t('partners_any')}`}`}>
        <Input name="file" type="file" required accept=".xlsx,.xlsm,.xls,.csv,.txt,.tsv,.xml,.html,.htm" />
      </Field>
      <div className="bg-palm-soft space-y-2 rounded-md px-4 py-3 text-sm">
        <p className="font-medium">{t('template_title')}</p>
        <p>{t(kind === 'chart_of_accounts' ? 'template_chart' : kind === 'trial_balance' ? 'template_tb' : 'template_partners')}</p>
        <TemplateLink kind={kind} />
      </div>
    </FormModal>
  )
}

/** An Excel file to fill in, for the import of the same kind. */
export function TemplateLink({ kind }: { kind: Kind }) {
  const { t, lang } = useI18n()
  const { base } = useCompany()
  return (
    <a className="border-rule hover:bg-paper text-ink inline-flex items-center gap-2 rounded-md border bg-white px-4 py-2 text-sm font-medium" href={`/api${base}/imports/templates/${kind}?lang=${lang}`}>
      <Download className="size-4" />{t('template')}
    </a>
  )
}
