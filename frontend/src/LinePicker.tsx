import { useMemo, useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import type { MappedAccount, Mapping } from './api'
import { useI18n } from './i18n'
import type { Key } from './messages'
import { Badge, Button, Card, Check, ErrorNotice, Input, Notice, Select } from './ui'

const BLOCKS = ['non_current_assets', 'current_assets', 'equity', 'non_current_liabilities', 'current_liabilities', 'profit_or_loss']
const at = (a: MappedAccount) => a.line ?? a.suggested ?? ''
type Choice = Record<string, string>
type Row = { key: string; label: string; line: string; accounts: MappedAccount[] }

/**
 * Where accounts are shown in the statements. Accounts of one group with the same suggestion are one row, settled by one
 * click; the few whose place is unclear come first, one by one. Nothing counts until confirmed.
 */
export function LinePicker({ m, canEdit, save, done }: { m: Mapping; canEdit: boolean; save: ReturnType<typeof useMutation<unknown, Error, Choice>>; done?: React.ReactNode }) {
  const { t, lang, name } = useI18n()
  const [all, setAll] = useState(false)
  const [search, setSearch] = useState('')
  const [edits, setEdits] = useState<Choice>({})
  const titles = useMemo(() => new Map(m.lines.map((l) => [l.code, l[lang]])), [m, lang])
  const shown = useMemo(() => {
    const s = search.trim().toLowerCase()
    return m.accounts.filter((a) => (all || a.used) && (!s || a.code.toLowerCase().startsWith(s) || `${a.name_ar ?? ''} ${a.name_en ?? ''} ${a.group ?? ''}`.toLowerCase().includes(s)))
  }, [m, all, search])
  const value = (a: MappedAccount) => edits[a.id] ?? at(a)
  const waits = (a: MappedAccount) => value(a) !== (a.line ?? '')
  const unclear = shown.filter((a) => !a.line && (a.differs || !a.suggested))
  const rows = useMemo(() => {
    const found = new Map<string, Row>()
    for (const a of shown) {
      if (!a.line && (a.differs || !a.suggested)) continue
      const line = at(a)
      const label = a.group || (titles.get(line) ?? '')
      const key = `${a.line ? 1 : 0}|${line}|${label}`
      if (!found.has(key)) found.set(key, { key, label, line, accounts: [] })
      found.get(key)!.accounts.push(a)
    }
    const order = new Map(m.lines.map((l, i) => [l.code, i]))
    return [...found.values()].toSorted((a, b) => order.get(a.line)! - order.get(b.line)!)
  }, [shown, titles, m])
  const open = rows.filter((r) => !r.accounts[0].line)
  const settled = rows.filter((r) => r.accounts[0].line)
  const clear = open.flatMap((r) => r.accounts).filter((a) => a.type)
  const left = m.accounts.filter((a) => a.used && !a.line).length
  const unused = m.accounts.filter((a) => !a.used).length
  const pick = (list: MappedAccount[], v: string) => setEdits((e) => ({ ...e, ...Object.fromEntries(list.map((a) => [a.id, v])) }))
  const confirm = (list: MappedAccount[]) => {
    const lines = Object.fromEntries(list.filter((a) => value(a) && waits(a)).map((a) => [a.id, value(a)]))
    save.mutate(lines, { onSuccess: () => setEdits((e) => Object.fromEntries(Object.entries(e).filter(([id]) => !(id in lines)))) })
  }
  const picker = (list: MappedAccount[], label: string) => {
    const values = new Set(list.map(value))
    const profit = new Set(list.map((a) => a.type && (a.type === 'income' || a.type === 'expense')))
    return (
      <Select className="w-96! max-w-full py-1.5!" aria-label={label} disabled={!canEdit} value={values.size === 1 ? [...values][0] : ''} onChange={(e) => pick(list, e.target.value)}>
        <option value="" disabled>{t(values.size > 1 ? 'lines_several' : 'choose')}</option>
        {BLOCKS.filter((b) => [...profit].every((p) => p === null || p === (b === 'profit_or_loss'))).map((b) => (
          <optgroup key={b} label={t(`block_${b}` as Key)}>{m.lines.filter((l) => l.block === b).map((l) => <option key={l.code} value={l.code}>{l[lang]}</option>)}</optgroup>
        ))}
      </Select>
    )
  }
  const account = (a: MappedAccount) => (
    <li key={a.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 px-4 py-2 text-sm">
      <span className="min-w-52 flex-1"><bdi className="text-muted tabular-nums">{a.code}</bdi> <bdi>{name(a)}</bdi></span>
      {!a.line && a.differs && <Badge tone="amber">{t('line_differs', { class: a.section ?? a.type ?? '' })}</Badge>}
      {picker([a], `${a.code} ${name(a)}`)}
    </li>
  )
  const list = (items: Row[]) => (
    <ul className="divide-rule border-rule divide-y border-t">
      {items.map((r) => (
        <li key={r.key} className="px-4 py-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <span className="min-w-48 flex-1 text-sm font-medium"><bdi>{r.label}</bdi> <span className="text-muted font-normal">{t('accounts_n', { count: r.accounts.length })}</span></span>
            {picker(r.accounts, r.label)}
            {canEdit && r.accounts.some(waits) && <Button disabled={save.isPending} onClick={() => confirm(r.accounts)}>{t('lines_confirm', { count: r.accounts.filter(waits).length })}</Button>}
          </div>
          <details className="mt-1">
            <summary className="text-palm cursor-pointer text-sm">{t('show_accounts', { count: r.accounts.length })}</summary>
            <ul className="divide-rule mt-2 max-h-96 divide-y overflow-y-auto">{r.accounts.map(account)}</ul>
          </details>
        </li>
      ))}
    </ul>
  )
  const card = (title: string, body: React.ReactNode, action?: React.ReactNode) => (
    <Card>
      <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"><h2 className="font-semibold">{title}</h2>{action}</div>
      {body}
    </Card>
  )
  const ready = unclear.filter((a) => value(a))
  return (
    <>
      {left > 0 ? <Notice tone="warn">{t('lines_left', { count: left })}</Notice> : <Notice>{t('lines_done')} {done}</Notice>}
      <Card className="flex flex-wrap items-center gap-4 p-3">
        <Input className="max-w-64" type="search" placeholder={t('search')} aria-label={t('search')} value={search} onChange={(e) => setSearch(e.target.value)} />
        {unused > 0 && <Check label={t('lines_all', { count: unused })} checked={all} onChange={(e) => setAll(e.target.checked)} />}
        {canEdit && clear.length > 0 && <Button look="main" disabled={save.isPending} onClick={() => confirm(clear)}>{t('lines_confirm_all', { count: clear.length })}</Button>}
      </Card>
      <ErrorNotice error={save.error} />
      {unclear.length > 0 && card(
        t('lines_unclear', { count: unclear.length }), <ul className="divide-rule border-rule divide-y border-t">{unclear.map(account)}</ul>,
        canEdit && ready.length > 0 && <Button disabled={save.isPending} onClick={() => confirm(ready)}>{t('lines_confirm', { count: ready.length })}</Button>,
      )}
      {open.length > 0 && card(t('lines_groups'), list(open))}
      {settled.length > 0 && <Card><details open={!!search || !(unclear.length || open.length)}><summary className="cursor-pointer px-4 py-3"><span className="font-semibold">{t('lines_settled', { count: settled.reduce((n, r) => n + r.accounts.length, 0) })}</span>{canEdit && <span className="text-muted block text-sm">{t('lines_settled_hint')}</span>}</summary>{list(settled)}</details></Card>}
    </>
  )
}
