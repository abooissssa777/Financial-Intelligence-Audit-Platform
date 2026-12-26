import { useInfiniteQuery } from '@tanstack/react-query'
import { api } from '../api'
import { useCompany } from '../company'
import { useI18n } from '../i18n'
import { type Key, messages } from '../messages'
import { Button, Card, Empty, Load, Page } from '../ui'

type Entry = {
  id: number; at: string; user: string | null; action: string; entity: string; entity_id: string | null
  before: object | null; after: object | null; reason: string | null
}
const PAGE = 50

export function AuditLog() {
  const { t, time } = useI18n()
  const { base } = useCompany()
  const actionName = (a: string) => { const k = `a_${a.replace('.', '_')}`; return k in messages.ar ? t(k as Key) : a }
  const q = useInfiniteQuery({
    queryKey: [`${base}/audit-log`],
    queryFn: ({ pageParam }) => api<Entry[]>('GET', `${base}/audit-log?limit=${PAGE}${pageParam ? `&before_id=${pageParam}` : ''}`),
    initialPageParam: 0,
    getNextPageParam: (last) => (last.length === PAGE ? last[last.length - 1].id : undefined),
  })
  return (
    <Page title={t('nav_audit')}>
      <Load q={{ ...q, data: q.data?.pages.flat() }}>
        {(items) => items.length === 0 ? <Empty title={t('no_log')} /> : (
          <Card className="overflow-x-auto">
            <table className="ledger">
              <thead><tr><th>{t('date')}</th><th>{t('user')}</th><th>{t('action')}</th><th>{t('reason')}</th><th>{t('details')}</th></tr></thead>
              <tbody>
                {items.map((e) => (
                  <tr key={e.id}>
                    <td className="whitespace-nowrap">{time(e.at)}</td><td>{e.user ?? t('system')}</td><td title={e.action}>{actionName(e.action)}</td><td>{e.reason}</td>
                    <td>
                      {(e.before || e.after) && (
                        <details>
                          <summary className="text-palm cursor-pointer">{t('details')}</summary>
                          {(['before', 'after'] as const).map((k) => e[k] && <div key={k} className="mt-2"><p className="text-muted text-xs">{t(k)}</p><pre dir="ltr" className="bg-paper max-h-60 max-w-xl overflow-auto rounded p-2 text-xs">{JSON.stringify(e[k], null, 2)}</pre></div>)}
                        </details>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {q.hasNextPage && <div className="p-3 text-center"><Button disabled={q.isFetchingNextPage} onClick={() => q.fetchNextPage()}>{t('older')}</Button></div>}
          </Card>
        )}
      </Load>
    </Page>
  )
}
