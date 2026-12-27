import { Link } from 'react-router'
import { api, type Mapping } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { LinePicker } from '../LinePicker'
import { Empty, Load, Page, useAction } from '../ui'

export function StatementLines() {
  const { t } = useI18n()
  const { base, canPrepare } = useCompany()
  const q = useResource<Mapping>('/statement-lines')
  const save = useAction((lines: Record<string, string>) => api('PUT', `${base}/statement-lines`, { lines }))
  return (
    <Page title={t('nav_lines')} sub={t('lines_intro')}>
      <Load q={q}>
        {(m) => !m.accounts.length ? <Empty title={t('no_accounts')} hint={t('no_accounts_hint')} />
          : <LinePicker m={m} canEdit={canPrepare} save={save} done={m.trial_balance ? <Link className="underline" to="/statements">{t('nav_statements')}</Link> : <>{t('lines_no_tb')} <Link className="underline" to="/imports">{t('nav_imports')}</Link></>} />}
      </Load>
    </Page>
  )
}
