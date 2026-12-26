import { useState } from 'react'
import { api, type Period } from '../api'
import { useCompany, useYears } from '../company'
import { useI18n } from '../i18n'
import { Badge, Button, Card, Empty, Field, FormModal, Input, Load, Page, ReasonField, useToggle } from '../ui'

export function Periods() {
  const { t, date, hijri, count } = useI18n()
  const { base, canApprove } = useCompany()
  const q = useYears()
  const [adding, add, stop] = useToggle()
  const [period, setPeriod] = useState<Period | null>(null)
  return (
    <Page title={t('nav_periods')} actions={canApprove && <Button look="main" onClick={add}>{t('add_year')}</Button>}>
      <Load q={q}>
        {(years) => years.length === 0 ? <Empty title={t('no_years')} /> : years.map((y) => (
          <Card key={y.id} className="overflow-x-auto">
            <h2 className="px-4 pt-4 pb-2 font-semibold">{y.name}</h2>
            <table className="ledger">
              <tbody>
                {y.periods.map((p) => (
                  <tr key={p.id}>
                    <td>{count(p.number)}</td><td className="whitespace-nowrap">{date(p.start_date)}</td>
                    <td className="whitespace-nowrap">{date(p.end_date)}<span className="text-muted block text-xs">{hijri(p.end_date)}</span></td>
                    <td><Badge tone={p.is_closed ? 'grey' : 'green'}>{t(p.is_closed ? 'closed' : 'opened')}</Badge></td>
                    {canApprove && <td className="text-end"><Button look="quiet" onClick={() => setPeriod(p)}>{t(p.is_closed ? 'reopen_period' : 'close_period')}</Button></td>}
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        ))}
      </Load>
      {adding && (
        <FormModal title={t('add_year')} onClose={stop} onSubmit={(f) => api('POST', `${base}/fiscal-years`, { name: f.get('name'), start_date: f.get('start_date') })}>
          <Field label={t('year_name')}><Input name="name" required maxLength={50} defaultValue={String(new Date().getFullYear())} /></Field>
          <Field label={t('year_start')} hint={t('year_hint')}><Input name="start_date" type="date" required defaultValue={`${new Date().getFullYear()}-01-01`} /></Field>
        </FormModal>
      )}
      {period && (
        <FormModal
          title={`${t(period.is_closed ? 'reopen_period' : 'close_period')}: ${date(period.end_date)}`} submit={t(period.is_closed ? 'reopen_period' : 'close_period')}
          onClose={() => setPeriod(null)} onSubmit={(f) => api('PATCH', `${base}/periods/${period.id}`, { is_closed: !period.is_closed, reason: f.get('reason') })}
        ><ReasonField /></FormModal>
      )}
    </Page>
  )
}
