import { ChevronDown, Download } from 'lucide-react'
import { useState } from 'react'
import type { Analysis as Result, ComparedRow, Ratio } from '../api'
import { useCompany, useResource } from '../company'
import { Drill, type Drilled } from '../Drill'
import { useI18n } from '../i18n'
import { type PeriodOption, PeriodPage } from '../period'
import { RatioChange, RatioStatus } from '../trend'
import { Card, Check, Empty, linkLook, Load, Notice, Select, Tabs } from '../ui'
import { Moved } from './Dashboard'
import { Blocked, CentsButton } from './Statements'

const TABS = ['ratios', 'profit', 'position', 'moved'] as const
type Data = Extract<Result, { blocked: false }>
type Method = { average: boolean; annualise: boolean }
const STORE = 'fin.method'

export function Analysis() {
  const { t, lang } = useI18n()
  const { base } = useCompany()
  const [method, setMethod] = useState<Method>(() => ({ average: true, annualise: true, ...JSON.parse(localStorage.getItem(STORE) ?? '{}') }))
  const choose = (m: Method) => { localStorage.setItem(STORE, JSON.stringify(m)); setMethod(m) }
  const query = (p: PeriodOption) => `start=${p.start}&end=${p.end}&average=${method.average}&annualise=${method.annualise}`
  return (
    <PeriodPage
      title={t('nav_analysis')} none={<Empty title={t('an_none')} hint={t('st_none_hint')} />}
      actions={(p) => <a className={linkLook.main} href={`/api${base}/analysis/file?${query(p)}&lang=${lang}`}><Download className="size-4" />{t('export_excel')}</a>}
    >
      {(p) => <Period path={`/analysis?${query(p)}`} method={method} choose={choose} />}
    </PeriodPage>
  )
}

function Period({ path, method, choose }: { path: string; method: Method; choose: (m: Method) => void }) {
  const { t } = useI18n()
  const q = useResource<Result>(path)
  const [tab, setTab] = useState<(typeof TABS)[number]>('ratios')
  const [open, setOpen] = useState<Drilled | null>(null)
  return (
    <Load q={q}>
      {(d) => d.blocked ? <Blocked unmapped={d.unmapped} /> : (
        <>
          <Tabs value={tab} onChange={setTab} items={TABS.map((k) => [k, t(`an_${k}`)])} />
          {!d.compared && <Notice>{t('no_comparative_long')}</Notice>}
          {tab === 'ratios' && <Ratios d={d} method={method} choose={choose} open={setOpen} />}
          {tab === 'profit' && <Compared d={d} rows={d.tables.profit} of="of_revenue" title="title_profit" open={(r) => setOpen({ ...r, basis: 'flow' })} />}
          {tab === 'position' && <Compared d={d} rows={d.tables.position} of="of_assets" title="title_position" open={(r) => setOpen({ ...r, basis: 'end' })} />}
          {tab === 'moved' && <><Moved d={d} /><Movers d={d} /></>}
          {open && <Drill start={d.start} end={d.end} of={open} onClose={() => setOpen(null)} />}
        </>
      )}
    </Load>
  )
}

function Ratios({ d, method, choose, open }: { d: Data; method: Method; choose: (m: Method) => void; open: (x: Drilled) => void }) {
  const { t, lang, local } = useI18n()
  return (
    <>
      <Card className="flex flex-wrap items-center gap-x-8 gap-y-3 px-5 py-3.5 text-sm">
        <label className="flex items-center gap-2.5">{t('balances_used')}
          <Select className="w-60! py-1.5!" value={method.average ? 'average' : 'closing'} onChange={(e) => choose({ ...method, average: e.target.value === 'average' })}>
            <option value="average">{t('use_average')}</option><option value="closing">{t('use_closing')}</option>
          </Select>
        </label>
        {d.months < 12 && <Check label={t('annualise')} checked={method.annualise} onChange={(e) => choose({ ...method, annualise: e.target.checked })} />}
        <p className="text-muted w-full text-[13px]">{local(t('status_rule'))}</p>
      </Card>
      {d.groups.map((g) => (
        <Card key={g.key} className="overflow-hidden">
          <div className="text-muted bg-paper/70 border-rule grid grid-cols-[1fr_auto] items-center gap-x-4 border-b px-5 py-2.5 text-[13px] md:grid-cols-[1fr_8.5rem_8.5rem_7rem_8rem_1.25rem]">
            <h2 className="text-palm text-base font-semibold">{g[lang]}</h2>
            <span className="text-right max-md:hidden">{t('current')}</span><span className="text-right max-md:hidden">{t('last_year')}</span><span className="text-right max-md:hidden">{t('change')}</span><span className="max-md:hidden">{t('status')}</span>
          </div>
          {d.ratios.filter((m) => m.group === g.key).map((m) => <Metric key={m.key} m={m} open={open} />)}
        </Card>
      ))}
    </>
  )
}

export function Metric({ m, open }: { m: Ratio; open: (x: Drilled) => void }) {
  const { t, lang, measure, plain, fig, local } = useI18n()
  const [now, before] = m.values.map((v) => (v === null ? '-' : measure(v, m.unit)))
  const reading = m.reading && local(m.reading[lang]).replace('{value}', plain(m.reading.value, m.unit))
  return (
    <details className="group border-rule/60 border-b last:border-b-0">
      <summary className="hover:bg-palm-soft/30 grid list-none grid-cols-[1fr_auto] items-center gap-x-4 gap-y-1 px-5 py-3.5 md:grid-cols-[1fr_8.5rem_8.5rem_7rem_8rem_1.25rem]">
        <span className="min-w-0"><span className="block font-medium">{m[lang]}</span><span className="text-muted block text-[13px]">{reading ?? m.limits[0]?.[lang]}</span></span>
        <b className="text-right text-base font-semibold whitespace-nowrap tabular-nums">{now}</b>
        <span className="text-muted text-right text-sm whitespace-nowrap tabular-nums max-md:hidden">{before}</span>
        <span className="text-right text-sm whitespace-nowrap tabular-nums max-md:hidden"><RatioChange m={m} /></span>
        <span className="max-md:hidden"><RatioStatus status={m.status} /></span>
        <ChevronDown className="text-muted size-5 transition-transform group-open:rotate-180 max-md:hidden" aria-hidden />
      </summary>
      <div className="bg-paper/50 grid gap-x-10 gap-y-4 px-5 pt-2 pb-5 text-sm lg:grid-cols-2">
        <div>
          <h3 className="text-muted mb-1 text-[13px]">{t('formula')}</h3>
          <p className="mb-3 font-medium">{local(m.formula[lang])}</p>
          <table className="ledger rounded-lg bg-white">
            <thead><tr><th>{t('made_of')}</th><th className="amount">{t('current')}</th><th className="amount">{t('last_year')}</th></tr></thead>
            <tbody>
              {m.parts.map((p) => (
                <tr key={p.key}>
                  <td><button type="button" className="hover:text-palm text-start underline decoration-dotted underline-offset-4" onClick={() => open(p)}>{p[lang]}</button>{p.basis === 'average' && <span className="text-muted"> ({t('average')})</span>}</td>
                  {p.values.map((v, i) => <td key={i} className="amount">{v === null ? '-' : fig(v)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="space-y-3">
          <div><h3 className="text-muted mb-1 text-[13px]">{t('to_watch')}</h3><p>{local(m.risk[lang])}</p></div>
          {m.limits.length > 0 && <div><h3 className="text-muted mb-1 text-[13px]">{t('data_limits')}</h3><ul className="list-disc space-y-1 ps-5">{m.limits.map((l) => <li key={l.code}>{local(l[lang])}</li>)}</ul></div>}
        </div>
      </div>
    </details>
  )
}

/** Horizontal and vertical analysis of one statement: the change, and each line as a share of the whole. */
function Compared({ d, rows, of, title, open }: { d: Data; rows: ComparedRow[]; of: 'of_revenue' | 'of_assets'; title: 'title_profit' | 'title_position'; open: (r: ComparedRow) => void }) {
  const { t, lang, fig, money, share, date } = useI18n()
  const pct = (v: string | null) => (v === null ? '' : share(v))
  return (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-4">
        <div><h2 className="font-semibold">{t(title)}</h2><p className="text-muted text-[13px]">{t('compared_sub')} {t('st_currency', { currency: d.currency })}</p></div>
        <CentsButton />
      </div>
      <div className="overflow-x-auto">
        <table className="ledger statement">
          <thead><tr><th>{t('line')}</th><th className="amount">{date(d.end)}</th><th className="amount">{date(d.compare_end)}</th><th className="amount">{t('change')}</th><th className="amount">{t('change_pct')}</th><th className="amount">{t(of)}</th><th className="amount">{t(of)} ({t('last_year')})</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.key} className={`is-${r.kind}`}>
                <td className="min-w-60">{r.lines.length ? <button type="button" className="hover:text-palm text-start decoration-dotted underline-offset-4 hover:underline" onClick={() => open(r)}>{r[lang]}</button> : r[lang]}</td>
                {[...r.values, r.change].map((v, i) => <td key={i} className="amount" title={v ? money(v) : undefined}><span>{fig(v)}</span></td>)}
                {[r.change_pct, ...r.shares].map((v, i) => <td key={i} className="amount text-muted">{pct(v)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}

function Movers({ d }: { d: Data }) {
  const { t, name, fig } = useI18n()
  if (!d.movers.length) return null
  return (
    <Card className="overflow-hidden">
      <div className="px-5 py-4"><h2 className="font-semibold">{t('movers')}</h2><p className="text-muted text-[13px]">{t('movers_sub')}</p></div>
      <div className="overflow-x-auto">
        <table className="ledger">
          <thead><tr><th>{t('f_code')}</th><th>{t('f_name')}</th><th className="amount">{t('current')}</th><th className="amount">{t('last_year')}</th><th className="amount">{t('effect')}</th></tr></thead>
          <tbody>
            {d.movers.map((m) => (
              <tr key={m.id}>
                <td className="tabular-nums"><bdi>{m.code}</bdi></td><td>{name(m)}</td>
                {m.values.map((v, i) => <td key={i} className="amount">{fig(v)}</td>)}
                <td className={`amount font-semibold ${m.effect.startsWith('-') ? 'text-warn' : 'text-good'}`}>{fig(m.effect)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  )
}
