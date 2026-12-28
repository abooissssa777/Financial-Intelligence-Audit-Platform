import { Undo2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import type { Row, TbLine, TrialBalance } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import type { Key } from '../messages'
import { UndoImport } from './ImportDetail'
import { Badge, Card, Empty, Input, Load, Modal, Page, Button } from '../ui'

const GROUPS = ['opening', 'movement', 'closing'] as const

export function TrialBalances() {
  const { t, date, hijri, time, count, money } = useI18n()
  const q = useResource<TrialBalance[]>('/trial-balances')
  return (
    <Page title={t('nav_tb')}>
      <Load q={q}>
        {(items) => items.length === 0 ? <Empty title={t('no_tb')} hint={t('no_tb_hint')} /> : (
          <Card className="overflow-x-auto">
            <table className="ledger">
              <thead><tr><th>{t('period')}</th><th>{t('status')}</th><th className="amount">{t('g_closing')}</th><th>{t('accounts_count')}</th><th>{t('file')}</th><th>{t('posted_at')}</th></tr></thead>
              <tbody>
                {items.map((b) => (
                  <tr key={b.id}>
                    <td className="whitespace-nowrap"><Link className="text-palm font-medium underline" to={`/trial-balances/${b.id}`}>{date(b.period.end_date)}</Link><span className="text-muted block text-xs">{hijri(b.period.end_date)}</span></td>
                    <td>{b.is_active ? <Badge tone="green">{t('version_active')}</Badge> : <Badge>{t('version_old')}</Badge>}</td>
                    <td className="amount">{money(b.totals.closing?.debit)}</td>
                    <td>{count(b.accounts)}</td><td><bdi>{b.filename}</bdi></td><td className="whitespace-nowrap">{time(b.posted_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
      </Load>
    </Page>
  )
}

export function TrialBalanceDetail() {
  const { id } = useParams()
  const { t, date, hijri, money, name } = useI18n()
  const { company, canApprove } = useCompany()
  const [undoing, setUndoing] = useState(false)
  const q = useResource<TrialBalance & { lines: TbLine[] }>(`/trial-balances/${id}`)
  const [search, setSearch] = useState('')
  const [trace, setTrace] = useState<TbLine | null>(null)
  return (
    <Load q={q}>
      {(b) => {
        const s = search.trim().toLowerCase()
        const lines = s ? b.lines.filter((l) => l.code.toLowerCase().startsWith(s) || `${l.name_ar ?? ''} ${l.name_en ?? ''}`.toLowerCase().includes(s)) : b.lines
        const groups = GROUPS.filter((g) => b.totals[g])
        return (
          <Page
            title={t('kind_trial_balance')}
            sub={<span className="flex flex-wrap items-center gap-2">{name(company)} · {t('as_at', { date: date(b.period.end_date) })} · {hijri(b.period.end_date)} · {b.currency} {b.is_active ? <Badge tone="green">{t('version_active')}</Badge> : <Badge>{t('version_old')}</Badge>}</span>}
            actions={canApprove && b.is_active && <Button look="danger" onClick={() => setUndoing(true)}><Undo2 className="size-4" />{t('undo_approval')}</Button>}
          >
            <Card>
              <div className="flex flex-wrap items-center justify-between gap-3 p-3">
                <Input className="max-w-64" type="search" placeholder={t('search')} aria-label={t('search')} value={search} onChange={(e) => setSearch(e.target.value)} />
                {b.totals.movement && <span className="text-muted text-sm">{t('g_movement')}: {t(`scope_${b.movement_scope}`)}</span>}
              </div>
              {lines.length === 0 ? <p className="text-muted px-4 py-8 text-center text-sm">{t('no_match')}</p> : (
                <div className="overflow-x-auto">
                  <table className="ledger">
                    <thead>
                      <tr><th rowSpan={2}>{t('f_code')}</th><th rowSpan={2}>{t('f_name')}</th><th rowSpan={2}>{t('f_type')}</th>{groups.map((g) => <th key={g} colSpan={2} className="border-s text-center!">{t(`g_${g}`)}</th>)}<th rowSpan={2} /></tr>
                      <tr>{groups.flatMap((g) => [<th key={`${g}d`} className="amount border-s">{t('debit')}</th>, <th key={`${g}c`} className="amount">{t('credit')}</th>])}</tr>
                    </thead>
                    <tbody>
                      {lines.map((l) => (
                        <tr key={l.code}>
                          <td className="tabular-nums"><bdi>{l.code}</bdi></td><td className="min-w-44">{name(l)}</td>
                          <td>{l.type ? t(`type_${l.type}`) : <Badge tone="amber">{t('type_null')}</Badge>}</td>
                          {groups.flatMap((g) => (['debit', 'credit'] as const).map((side) => {
                            const v = l[`${g}_${side}`]
                            return <td key={g + side} className={`amount ${side === 'debit' ? 'border-s' : ''}`}>{v && /[1-9]/.test(v) ? money(v) : <span className="text-muted">-</span>}</td>
                          }))}
                          <td><Button look="quiet" aria-label={`${t('trace')} ${l.code}`} onClick={() => setTrace(l)}>{t('trace')}</Button></td>
                        </tr>
                      ))}
                    </tbody>
                    {!s && (
                      <tfoot><tr><td colSpan={3}>{t('total')}</td>{groups.flatMap((g) => [<td key={`${g}d`} className="amount">{money(b.totals[g]!.debit)}</td>, <td key={`${g}c`} className="amount">{money(b.totals[g]!.credit)}</td>])}<td /></tr></tfoot>
                    )}
                  </table>
                </div>
              )}
            </Card>
            {undoing && <UndoImport id={b.batch_id} onClose={() => setUndoing(false)} />}
            {trace && <Trace batch={b.batch_id} line={trace} onClose={() => setTrace(null)} />}
          </Page>
        )
      }}
    </Load>
  )
}

type Source = Row & { raw: string[]; mapping: Record<string, number>; filename: string; sheet: string; sha256: string }

/** From a posted figure back to the cell it came from. */
export function Trace({ batch, line, onClose }: { batch: string; line: Pick<TbLine, 'code' | 'source_row_id'> & Partial<TbLine>; onClose: () => void }) {
  const { t } = useI18n()
  const q = useResource<Source>(`/imports/${batch}/rows/${line.source_row_id}`)
  return (
    <Modal title={t('trace_title', { code: line.code })} open wide onClose={onClose}>
      <Load q={q}>
        {(s) => (
          <div className="space-y-4 text-sm">
            <p><bdi className="font-medium">{s.filename}</bdi> · {t('sheet')}: <bdi>{s.sheet}</bdi></p>
            <h3 className="font-semibold">{t('trace_cell', { row: s.row_no })}</h3>
            <table className="ledger">
              <tbody>
                {Object.entries(s.mapping).sort((a, b) => a[1] - b[1]).map(([f, c]) => (
                  <tr key={f}>
                    <td className="text-muted tabular-nums" dir="ltr">{column(c)}{s.row_no}</td><td>{t(`f_${f}` as Key)}</td><td><bdi className="font-medium">{s.raw[c] || '—'}</bdi></td>
                    <td>{f in s.corrections && <Badge tone="amber">{t('trace_corrected', { from: s.raw[c], to: s.corrections[f] })}</Badge>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {line.closing_derived && <p className="text-muted">{t('closing_derived')}</p>}
            <p className="text-muted text-xs break-all" dir="ltr">SHA-256 {s.sha256}</p>
          </div>
        )}
      </Load>
    </Modal>
  )
}

function column(i: number): string {
  return (i >= 26 ? column(Math.floor(i / 26) - 1) : '') + String.fromCharCode(65 + (i % 26))
}
