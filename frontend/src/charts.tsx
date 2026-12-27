import { type ReactNode, useState } from 'react'
import { useI18n } from './i18n'
import { useInFile } from './report'
import { Card } from './ui'

/** Charts are plain boxes, so they follow the reading direction. Amounts arrive as decimal strings and only their heights use floats. */
const n = (v: string | null | undefined) => (v == null ? 0 : Number(v))

export type Grid = { head: string[]; rows: (string | null)[][] }

/** A chart in a card, with the same figures as a table one click away. */
export function ChartCard({ title, sub, legend, table, className, children }: {
  title: string; sub?: ReactNode; legend?: [string, string][]; table?: Grid; className?: string; children: ReactNode
}) {
  const { t, fig } = useI18n()
  const [asTable, setAsTable] = useState(false)
  const inFile = useInFile()
  const button = 'text-palm no-print shrink-0 text-[13px] hover:underline'
  const figures = table && (
    <div className="-mx-5 overflow-x-auto">
      <table className="ledger">
        <thead><tr>{table.head.map((h, i) => <th key={i} className={i ? 'amount' : ''}>{h}</th>)}</tr></thead>
        <tbody>{table.rows.map((r, i) => <tr key={i}>{r.map((v, c) => c ? <td key={c} className="amount">{v === null ? t('not_available') : fig(v)}</td> : <td key={c}>{v}</td>)}</tr>)}</tbody>
      </table>
    </div>
  )
  const chart = (
    <>
      <div className="flex-1">{children}</div>
      {legend && (
        <ul className="text-muted mt-4 flex flex-wrap gap-x-5 gap-y-1 text-[13px]">
          {legend.map(([name, colour]) => <li key={name} className="flex items-center gap-2"><i className="size-2.5 rounded-sm" style={{ background: colour }} />{name}</li>)}
        </ul>
      )}
    </>
  )
  return (
    <Card className={`flex flex-col p-5 ${className ?? ''}`}>
      <div className="mb-4 flex items-start justify-between gap-3">
        <div><h2 className="font-semibold">{title}</h2>{sub && <p className="text-muted mt-0.5 text-[13px]">{sub}</p>}</div>
        {table && (inFile
          ? <button type="button" className={button} aria-pressed={false} data-swap="" data-on={t('as_chart')} data-off={t('as_table')}>{t('as_table')}</button>
          : <button type="button" className={button} aria-pressed={asTable} onClick={() => setAsTable(!asTable)}>{t(asTable ? 'as_chart' : 'as_table')}</button>)}
      </div>
      {/* A file holds both, and its own script shows one or the other */}
      {inFile ? <><div data-chart="">{chart}</div>{figures && <div data-figures="" hidden>{figures}</div>}</> : asTable && figures ? figures : chart}
    </Card>
  )
}

/** Shown beside a mark on hover and keyboard focus. The mark is the parent, marked `group`. */
function Tip({ title, rows }: { title: string; rows: [string, string, string?][] }) {
  return (
    <span className="bg-ink pointer-events-none absolute bottom-full left-1/2 z-20 mb-1 hidden w-max max-w-60 -translate-x-1/2 rounded-lg px-3 py-2 text-start text-xs text-white shadow-lg group-hover:block group-focus-visible:block">
      <span className="mb-1 block opacity-80">{title}</span>
      {rows.map(([name, value, colour], i) => (
        <span key={i} className="flex items-center gap-2">{colour && <i className="h-0.5 w-3" style={{ background: colour }} />}<b className="font-semibold">{value}</b><span className="opacity-80">{name}</span></span>
      ))}
    </span>
  )
}

/** Round steps that cover the range, zero included. */
function scale(values: number[]): { low: number; high: number; ticks: number[] } {
  const high = Math.max(0, ...values), low = Math.min(0, ...values)
  const raw = (high - low || 1) / 4
  const unit = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((x) => x * unit).find((x) => x >= raw)!
  const from = Math.floor(low / step), to = Math.ceil(high / step)
  return { low: from * step, high: Math.max(to, from + 1) * step, ticks: Array.from({ length: Math.max(to, from + 1) - from + 1 }, (_, i) => (from + i) * step) }
}

function Plot({ ticks, y, height, children }: { ticks: number[]; y: (v: number) => number; height: number; children: ReactNode }) {
  const { compact } = useI18n()
  return (
    <div className="flex gap-3 pt-5">
      <div className="text-muted relative w-14 shrink-0 text-xs tabular-nums" style={{ height }} aria-hidden>
        {ticks.map((v) => <span key={v} className="absolute end-0 translate-y-1/2 whitespace-nowrap" style={{ bottom: `${y(v)}%` }}>{compact(String(v))}</span>)}
      </div>
      <div className="relative min-w-0 flex-1">
        <div className="absolute inset-x-0 top-0" style={{ height }} aria-hidden>
          {ticks.map((v) => <i key={v} className={`absolute inset-x-0 border-t ${v === 0 ? 'border-muted/60' : 'border-rule/80'}`} style={{ bottom: `${y(v)}%` }} />)}
        </div>
        {children}
      </div>
    </div>
  )
}

export type Series = { name: string; colour: string }
/** Side-by-side columns. A null amount leaves a gap and says so: it is not zero. */
export function Columns({ items, series, height = 220, labels }: { items: { label: string; values: (string | null)[] }[]; series: Series[]; height?: number; labels?: boolean }) {
  const { compact, fig, t } = useI18n()
  const { low, high, ticks } = scale(items.flatMap((i) => i.values.map(n)))
  const y = (v: number) => ((v - low) / (high - low)) * 100
  return (
    <Plot ticks={ticks} y={y} height={height}>
      <div className="relative flex">
        {items.map((it) => (
          <div key={it.label} className="min-w-0 flex-1">
            <div tabIndex={0} className="group hover:bg-paper/60 relative flex justify-center gap-0.5 rounded" style={{ height }} aria-label={`${it.label}: ${it.values.map((v, s) => `${series[s].name} ${v === null ? t('not_available') : fig(v)}`).join('، ')}`}>
              {it.values.map((v, s) => (
                <span key={s} className="relative h-full w-full max-w-6">
                  {v !== null && (
                    <i
                      className={`absolute inset-x-0 ${n(v) < 0 ? 'rounded-b' : 'rounded-t'}`}
                      style={{ background: series[s].colour, bottom: `${y(Math.min(0, n(v)))}%`, height: `${Math.abs(y(n(v)) - y(0))}%` }}
                    />
                  )}
                </span>
              ))}
              <Tip title={it.label} rows={it.values.map((v, s) => [series[s].name, v === null ? t('not_available') : fig(v), series[s].colour])} />
            </div>
            <p className="text-muted px-0.5 pt-2 text-center text-xs leading-snug">{it.label}{labels && it.values[0] !== null && <b className="text-ink mt-0.5 block font-semibold whitespace-nowrap">{compact(it.values[0])}</b>}</p>
          </div>
        ))}
      </div>
    </Plot>
  )
}

export type Step = { label: string; value: string; total?: boolean }
/** From one balance to another, one row a step: totals start at zero, steps start where the one before ended. */
export function Waterfall({ steps }: { steps: Step[] }) {
  const { compact, fig } = useI18n()
  const bars = steps.reduce<(Step & { from: number; to: number })[]>((done, s) => {
    const from = s.total ? 0 : (done.at(-1)?.to ?? 0)
    return [...done, { ...s, from, to: from + n(s.value) }]
  }, [])
  const ends = bars.flatMap((b) => [b.from, b.to])
  const low = Math.min(0, ...ends), wide = Math.max(0, ...ends) - low || 1
  const x = (v: number) => ((v - low) / wide) * 100
  return (
    <ul className="space-y-0.5">
      {bars.map((b) => {
        const up = n(b.value) >= 0
        return (
          <li key={b.label} tabIndex={0} aria-label={`${b.label}: ${fig(b.value)}`} className={`group hover:bg-paper/70 relative grid grid-cols-[minmax(6rem,10rem)_1fr_6.5rem] items-center gap-3 rounded px-1 py-1.5 text-[13px] ${b.total ? 'font-semibold' : ''}`}>
            <span className="leading-snug">{b.label}</span>
            <span className="relative h-4">
              <i className="border-rule absolute inset-y-[-0.4rem] border-s" style={{ insetInlineStart: `${x(0)}%` }} />
              <i className="absolute inset-y-0 rounded" style={{ background: `var(--color-${b.total ? 'muted' : up ? 'chart-1' : 'chart-down'})`, insetInlineStart: `${x(Math.min(b.from, b.to))}%`, width: `max(2px, ${x(Math.max(b.from, b.to)) - x(Math.min(b.from, b.to))}%)` }} />
            </span>
            <span className="text-right whitespace-nowrap tabular-nums">{!b.total && n(b.value) > 0 ? '+' : ''}{compact(b.value)}</span>
            <Tip title={b.label} rows={[['', fig(b.value)]]} />
          </li>
        )
      })}
    </ul>
  )
}

/** One whole split into its parts. Parts below zero cannot be drawn, so the caller shows the table instead. */
export function Split({ label, total, parts }: { label: string; total: string; parts: { name: string; value: string; colour: string }[] }) {
  const { compact, fig, share } = useI18n()
  const whole = n(total)
  return (
    <div>
      <p className="mb-2 flex items-baseline justify-between text-sm"><span className="font-medium">{label}</span><b className="font-semibold">{compact(total)}</b></p>
      {parts.every((p) => n(p.value) >= 0) && whole > 0 && (
        <div className="flex h-7 gap-0.5">
          {parts.filter((p) => n(p.value) > 0).map((p) => {
            const w = (n(p.value) / whole) * 100
            return (
              <span key={p.name} tabIndex={0} aria-label={`${p.name}: ${fig(p.value)} (${share(String(w))})`} className="group relative flex min-w-1 items-center rounded px-2 text-xs font-medium text-white" style={{ width: `${w}%`, background: p.colour }}>
                {w >= 10 && share(String(w))}
                <Tip title={p.name} rows={[['', fig(p.value)], ['', share(String(w))]]} />
              </span>
            )
          })}
        </div>
      )}
      <ul className="mt-2.5 space-y-1 text-[13px]">
        {parts.map((p) => (
          <li key={p.name} className="flex items-center gap-2"><i className="size-2.5 rounded-sm" style={{ background: p.colour }} /><span className="text-muted flex-1">{p.name}</span><span className="tabular-nums">{fig(p.value)}</span></li>
        ))}
      </ul>
    </div>
  )
}
