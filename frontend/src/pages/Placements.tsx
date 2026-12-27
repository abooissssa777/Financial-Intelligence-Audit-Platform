import { useState } from 'react'
import { api, type LineInfo } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { Badge, Button, ErrorNotice, Load, Modal, Select, useAction } from '../ui'
import type { PartnerKind } from './Statements'
import { Trace } from './TrialBalances'

type Opposite = { name: string; balance: string; line: string; confirmed: boolean; suggested: string | null; batch_id: string; source_row_id: string }
type Detail = { available: boolean; count: number; opposite: Opposite[]; choices: Pick<LineInfo, 'code' | 'ar' | 'en'>[] }

/** Customers in credit or suppliers in debit, and the line each one is shown on. */
export function Placements({ kind, end, canPlace, onClose }: { kind: PartnerKind; end: string; canPlace: boolean; onClose: () => void }) {
  const { t, money, lang } = useI18n()
  const { base } = useCompany()
  const q = useResource<Detail>(`/partner-balances?kind=${kind}&end=${end}`)
  const [trace, setTrace] = useState<Opposite | null>(null)
  const place = useAction((x: { name: string; line: string }) => api('PUT', `${base}/partner-balances/placement`, { kind, names: [x.name], line: x.line }))
  if (trace) return <Trace batch={trace.batch_id} line={{ code: trace.name, source_row_id: trace.source_row_id }} onClose={() => setTrace(null)} />
  return (
    <Modal title={t(`opposite_${kind}`)} open wide onClose={onClose}>
      <p className="text-muted mb-3 text-sm">{t(`opposite_hint_${kind}`)}</p>
      <ErrorNotice error={place.error} />
      <Load q={q}>
        {(d) => (
          <div className="overflow-x-auto">
            <table className="ledger">
              <thead><tr><th>{t('f_partner')}</th><th className="amount">{t('g_closing')}</th><th>{t('shown_in')}</th><th /></tr></thead>
              <tbody>
                {d.opposite.toSorted((a, b) => Number(!!b.suggested) - Number(!!a.suggested) || Math.abs(+b.balance) - Math.abs(+a.balance)).map((x) => (
                  <tr key={x.source_row_id}>
                    <td><bdi>{x.name}</bdi></td><td className="amount">{money(x.balance)}</td>
                    <td>
                      <div className="flex flex-wrap items-center gap-2">
                        <Select className="w-60! py-1!" aria-label={x.name} disabled={!canPlace || place.isPending} value={x.suggested ?? x.line} onChange={(e) => place.mutate({ name: x.name, line: e.target.value })}>
                          {d.choices.map((c) => <option key={c.code} value={c.code}>{c[lang]}</option>)}
                        </Select>
                        {x.suggested && <Badge tone="amber">{t('suggestion')}</Badge>}
                        {x.suggested && canPlace && <Button look="quiet" disabled={place.isPending} onClick={() => place.mutate({ name: x.name, line: x.suggested! })}>{t('confirm_line')}</Button>}
                      </div>
                    </td>
                    <td><Button look="quiet" onClick={() => setTrace(x)}>{t('trace')}</Button></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Load>
    </Modal>
  )
}
