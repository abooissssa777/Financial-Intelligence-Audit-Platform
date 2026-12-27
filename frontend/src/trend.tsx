import { ArrowDown, ArrowUp, Minus } from 'lucide-react'
import type { Ratio } from './api'
import { useI18n } from './i18n'
import { Badge } from './ui'

/** Growth against the comparative period. `good` says which direction helps; without it the colour stays neutral. */
export function Growth({ change, pct, good }: { change: string | null; pct: string | null; good?: 'up' | 'down' | null }) {
  const { t, share, compact } = useI18n()
  if (change === null) return <span className="text-muted text-xs">{t('no_comparison')}</span>
  const value = Number(change)
  const Icon = value > 0 ? ArrowUp : value < 0 ? ArrowDown : Minus
  const tone = !good || !value ? 'text-muted' : (value > 0) === (good === 'up') ? 'text-palm' : 'text-warn'
  // No percentage from zero or from a loss to a profit: the amount says it instead
  return <span className={`inline-flex items-center gap-1 text-[13px] font-medium whitespace-nowrap ${tone}`}><Icon className="size-3.5" aria-hidden />{pct === null ? compact(change.replace('-', '')) : share(pct.replace('-', ''))}<span className="sr-only">{t(value > 0 ? 'rose' : value < 0 ? 'fell' : 'same')}</span></span>
}

export function RatioStatus({ status }: { status: Ratio['status'] }) {
  const { t } = useI18n()
  if (status === 'neutral') return null
  const tone = ({ alarm: 'red', worse: 'amber', better: 'green', steady: 'grey', none: 'grey' } as const)[status]
  return <Badge tone={tone}>{t(`ratio_${status}`)}</Badge>
}

/** Margins move in points, everything else in per cent of the earlier figure. */
export function RatioChange({ m }: { m: Ratio }) {
  const { t, plain, share } = useI18n()
  if (m.change === null) return <span className="text-muted">-</span>
  const Icon = +m.change > 0 ? ArrowUp : +m.change < 0 ? ArrowDown : Minus
  const size = m.change.replace('-', '')
  const text = m.unit === 'percent' ? t('points', { value: plain(size, 'percent') }) : m.change_pct === null ? plain(size, m.unit) : share(m.change_pct.replace('-', ''))
  return <span className="inline-flex items-center gap-1"><Icon className="size-3.5" aria-label={t(+m.change > 0 ? 'rose' : +m.change < 0 ? 'fell' : 'same')} />{text}</span>
}
