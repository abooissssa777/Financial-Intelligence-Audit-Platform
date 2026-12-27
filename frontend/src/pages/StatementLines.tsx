import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { api, type LineInfo, type MappedAccount, type Mapping } from '../api'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import type { Key } from '../messages'
import { Badge, Button, Card, Check, Empty, ErrorNotice, Input, Load, Notice, Page, Select, useAction } from '../ui'

const BLOCKS = ['non_current_assets', 'current_assets', 'equity', 'non_current_liabilities', 'current_liabilities', 'profit_or_loss']
const inProfit = (a: MappedAccount) => a.type === 'income' || a.type === 'expense'

export function StatementLines() {
  const { t } = useI18n()
  const q = useResource<Mapping>('/statement-lines')
  return (
    <Page title={t('nav_lines')} sub={t('lines_intro')}>
      <Load q={q}>{(m) => m.accounts.length ? <Lines m={m} /> : <Empty title={t('no_accounts')} hint={t('no_accounts_hint')} />}</Load>
    </Page>
  )
}

/** Accounts gathered under the line each one has, or is suggested for. Nothing counts until confirmed. */
function Lines({ m }: { m: Mapping }) {
  const { t, lang, name } = useI18n()
  const { base, canPrepare } = useCompany()
  const [all, setAll] = useState(false)
  const [search, setSearch] = useState('')
  const [edits, setEdits] = useState<Record<string, string>>({})
  const save = useAction((lines: Record<string, string | null>) => api('PUT', `${base}/statement-lines`, { lines }).then(() => lines), (lines) => setEdits((e) => Object.fromEntries(Object.entries(e).filter(([id]) => !(id in lines)))))
  const shown = useMemo(() => {
    const s = search.trim().toLowerCase()
    return m.accounts.filter((a) => (all || a.used || a.line) && (!s || a.code.startsWith(s) || `${a.name_ar ?? ''} ${a.name_en ?? ''}`.toLowerCase().includes(s)))
  }, [m, all, search])
  const used = m.accounts.filter((a) => a.used)
  const left = used.filter((a) => !a.line).length
  const safe = shown.filter((a) => !a.line && a.suggested && !a.differs && !(a.id in edits))
  const at = (a: MappedAccount) => a.line ?? a.suggested ?? ''
  const groups: [LineInfo | null, MappedAccount[]][] = [null, ...m.lines]
    .map((l): [LineInfo | null, MappedAccount[]] => [l, shown.filter((a) => at(a) === (l?.code ?? ''))]).filter(([, list]) => list.length)
  const confirm = (list: MappedAccount[]) => save.mutate(Object.fromEntries(list.flatMap((a) => { const v = edits[a.id] ?? at(a); return v && a.type && v !== a.line ? [[a.id, v]] : [] })))
  return (
    <>
      {left > 0 ? <Notice tone="warn">{t('lines_left', { count: left })}</Notice> : <Notice>{t('lines_done')} <Link className="underline" to="/statements">{t('nav_statements')}</Link></Notice>}
      <Card className="flex flex-wrap items-center gap-4 p-3">
        <Input className="max-w-64" type="search" placeholder={t('search')} aria-label={t('search')} value={search} onChange={(e) => setSearch(e.target.value)} />
        <Check label={t('lines_all')} checked={all} onChange={(e) => setAll(e.target.checked)} />
        {canPrepare && safe.length > 0 && <Button look="main" disabled={save.isPending} onClick={() => confirm(safe)}>{t('lines_confirm_all', { count: safe.length })}</Button>}
      </Card>
      <ErrorNotice error={save.error} />
      {groups.map(([line, list]) => {
        const waiting = list.filter((a) => a.type && ((a.id in edits && edits[a.id] !== a.line) || (!a.line && a.suggested)))
        const attention = !line || list.some((a) => !a.line && a.differs)
        return (
          <Card key={line?.code ?? 'none'} className={attention ? 'border-warn/50' : ''}>
            <details open={attention || !!search}>
              <summary className="flex cursor-pointer flex-wrap items-center gap-3 px-4 py-3">
                <span className="flex-1 font-medium">
                  {line ? line[lang] : t('lines_none')} <span className="text-muted text-sm font-normal">{line && `${t(`block_${line.block}` as Key)}، `}{t('accounts_n', { count: list.length })}</span>
                </span>
                {list.every((a) => a.line) ? <Badge tone="green">{t('confirmed')}</Badge> : <Badge tone="amber">{line ? t('suggestion') : t('needs_choice')}</Badge>}
                {canPrepare && waiting.length > 0 && <Button disabled={save.isPending} onClick={(e) => { e.preventDefault(); confirm(waiting) }}>{t('lines_confirm', { count: waiting.length })}</Button>}
              </summary>
              <ul className="border-rule divide-rule divide-y border-t">
                {list.map((a) => (
                  <li key={a.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 text-sm">
                    <span className="min-w-52 flex-1"><bdi className="text-muted tabular-nums">{a.code}</bdi> <bdi>{name(a)}</bdi></span>
                    {a.differs && <Badge tone="amber">{t('line_differs', { class: a.section ?? a.type ?? '' })}</Badge>}
                    {!a.type ? <Link className="text-warn underline" to="/accounts?type=null">{t('needs_class')}</Link> : (
                      <Select className="w-72! py-1!" aria-label={`${a.code} ${name(a)}`} disabled={!canPrepare} value={edits[a.id] ?? at(a)} onChange={(e) => setEdits((x) => ({ ...x, [a.id]: e.target.value }))}>
                        <option value="" disabled>{t('choose')}</option>
                        {BLOCKS.filter((b) => (b === 'profit_or_loss') === inProfit(a)).map((b) => (
                          <optgroup key={b} label={t(`block_${b}` as Key)}>{m.lines.filter((l) => l.block === b).map((l) => <option key={l.code} value={l.code}>{l[lang]}</option>)}</optgroup>
                        ))}
                      </Select>
                    )}
                  </li>
                ))}
              </ul>
            </details>
          </Card>
        )
      })}
    </>
  )
}
