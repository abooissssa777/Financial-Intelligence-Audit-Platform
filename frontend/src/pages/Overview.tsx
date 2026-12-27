import { Link } from 'react-router'
import type { TrialBalance } from '../api'
import { useCompany, useResource, useYears } from '../company'
import { useI18n } from '../i18n'
import { TotalsTable } from '../TotalsTable'
import { Card, Empty, Load, Page } from '../ui'

export type Status = { accounts: number; unclassified: number; waiting: number; drafts: number; latest: TrialBalance | null; covered_periods: string[] }

export function Overview() {
  const { t, name, count, date, hijri } = useI18n()
  const { company } = useCompany()
  const q = useResource<Status>('/overview')
  const years = useYears()
  const seesImports = company.role !== 'executive'
  return (
    <Page title={t('nav_overview')} sub={`${name(company)} · ${company.currency}`}>
      <Load q={q}>
        {(d) => (
          <>
            {d.latest ? (
              <Card>
                <div className="flex flex-wrap items-baseline justify-between gap-2 px-4 pt-4 pb-2">
                  <div>
                    <h2 className="font-semibold">{t('latest_tb')}</h2>
                    <p className="text-muted text-sm">{t('as_at', { date: date(d.latest.period.end_date) })} · {hijri(d.latest.period.end_date)}</p>
                  </div>
                  <Link className="text-palm text-sm font-medium underline" to={`/trial-balances/${d.latest.id}`}>{t('open')}</Link>
                </div>
                <TotalsTable totals={d.latest.totals} />
              </Card>
            ) : <Empty title={t('no_tb')} hint={t('no_tb_hint')} />}
            <Card>
              <dl className="divide-rule divide-y text-sm">
                {([
                  ['waiting_approval', d.waiting, seesImports && '/imports'], ['drafts', d.drafts, seesImports && '/imports'],
                  ['accounts_count', d.accounts, '/accounts'], ['unclassified', d.unclassified, '/accounts?type=null'],
                ] as const).map(([k, n, to]) => (
                  <div key={k} className="flex justify-between px-4 py-2.5">
                    <dt>{to ? <Link to={to} className="hover:underline">{t(k)}</Link> : t(k)}</dt>
                    <dd className={`font-semibold tabular-nums ${n && k !== 'accounts_count' && k !== 'drafts' ? 'text-warn' : ''}`}>{count(n)}</dd>
                  </div>
                ))}
              </dl>
            </Card>
            {!!years.data?.length && (
              <Card className="p-4">
                <h2 className="mb-3 font-semibold">{t('coverage')}</h2>
                <div className="space-y-4">
                  {years.data.map((y) => (
                    <div key={y.id}>
                      <p className="text-muted mb-1.5 text-sm">{y.name}</p>
                      <ol className="grid grid-cols-6 gap-1.5 sm:grid-cols-12">
                        {y.periods.map((p) => {
                          const covered = d.covered_periods.includes(p.id)
                          return (
                            <li
                              key={p.id} title={`${date(p.end_date)}: ${t(covered ? 'covered' : 'not_covered')}`}
                              className={`rounded py-1.5 text-center text-xs ${covered ? 'bg-palm font-semibold text-white' : 'border-rule text-muted border border-dashed'}`}
                            >
                              {count(p.number)}<span className="sr-only">: {t(covered ? 'covered' : 'not_covered')}</span>
                            </li>
                          )
                        })}
                      </ol>
                    </div>
                  ))}
                </div>
              </Card>
            )}
          </>
        )}
      </Load>
    </Page>
  )
}
