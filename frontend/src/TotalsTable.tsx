import type { Totals } from './api'
import { useI18n } from './i18n'
import { Badge } from './ui'

/** `failed` names the groups whose difference is beyond the company's allowed limit. */
export function TotalsTable({ totals, failed = [] }: { totals: Totals; failed?: (string | null)[] }) {
  const { t, money } = useI18n()
  return (
    <div className="overflow-x-auto">
      <table className="ledger">
        <thead>
          <tr><th /><th className="amount">{t('debit')}</th><th className="amount">{t('credit')}</th><th className="amount">{t('difference')}</th><th /></tr>
        </thead>
        <tbody>
          {(['opening', 'movement', 'closing'] as const).map((g) => {
            const x = totals[g]
            return x && (
              <tr key={g}>
                <td className="font-medium">{t(`g_${g}`)}</td>
                <td className="amount">{money(x.debit)}</td>
                <td className="amount">{money(x.credit)}</td>
                <td className="amount">{money(x.difference)}</td>
                <td>
                  {failed.includes(g) ? <Badge tone="red">{t('not_balanced')}</Badge>
                    : /[1-9]/.test(x.difference) ? <Badge tone="amber">{t('in_limit')}</Badge> : <Badge tone="green">{t('balanced')}</Badge>}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
