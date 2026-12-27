import { useState } from 'react'
import { api, type Batch, type OpenGroup } from '../api'
import { ClassSelect } from '../ClassSelect'
import { useCompany, useResource } from '../company'
import { useI18n } from '../i18n'
import { Badge, Button, Card, ErrorNotice, Load, useAction } from '../ui'

/** The accounts a file does not fully classify. One answer covers a whole group; nothing counts until confirmed. */
export function Classify({ b }: { b: Batch }) {
  const q = useResource<OpenGroup[]>(`/imports/${b.id}/groups`)
  return <Load q={q}>{(groups) => groups.length > 0 && <Groups key={JSON.stringify(b.mapping)} b={b} groups={groups} />}</Load>
}

function Groups({ b, groups }: { b: Batch; groups: OpenGroup[] }) {
  const { t, name } = useI18n()
  const { base } = useCompany()
  const [edits, setEdits] = useState<Record<string, string>>({})
  const set = (key: string, v: string) => setEdits((e) => ({ ...e, [key]: v }))
  const groupValue = (g: OpenGroup) => edits[g.key] ?? g.chosen ?? (g.settled ? '' : (g.suggested ?? ''))
  // Accounts of one group that look alike follow the group; only in a mixed group does each get its own suggestion
  const accountValue = (g: OpenGroup, a: OpenGroup['accounts'][number]) => edits[a.key] ?? a.chosen ?? (g.mixed && !g.chosen && !g.settled ? (a.suggested ?? '') : '')
  const save = useAction(() => {
    const choices: Record<string, string | null> = {}
    const put = (key: string, value: string, chosen: string | null) => { if (value !== (chosen ?? '')) choices[key] = value || null }
    for (const g of groups) {
      put(g.key, groupValue(g), g.chosen)
      for (const a of g.accounts) if (a.key !== g.key) put(a.key, accountValue(g, a), a.chosen)
    }
    return Object.keys(choices).length ? api('PUT', `${base}/imports/${b.id}/choices`, { choices }) : Promise.resolve(null)
  }, () => setEdits({}))
  const left = (b.summary!.row_issue_counts.section_missing ?? 0) + (b.summary!.row_issue_counts.type_missing ?? 0) + (b.summary!.row_issue_counts.type_unrecognised ?? 0)
  const label = (g: OpenGroup) => {
    if (g.label) return g.label
    const prefix = g.key.split(':').at(-1)!
    return `${g.type ? `${t(`type_${g.type}`)}: ` : ''}${t('codes_from', { prefix })}`
  }
  return (
    <Card className="border-palm/40">
      <div className="px-4 pt-4 pb-3">
        <h2 className="font-semibold">{t('groups_title')}</h2>
        <p className="text-muted mt-1 max-w-3xl text-sm">{t(groups.every((g) => g.settled) ? 'groups_done' : 'groups_body')}</p>
      </div>
      <ul className="divide-rule border-rule divide-y border-t">
        {groups.map((g) => {
          const value = groupValue(g)
          return (
            <li key={g.key} className="px-4 py-3">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                <div className="min-w-48 flex-1 text-sm font-medium">
                  <bdi>{label(g)}</bdi>{' '}
                  {g.settled ? <Badge tone="green">{t('confirmed')}</Badge> : g.mixed && !value ? <Badge tone="amber">{t('group_mixed')}</Badge> : value && !(g.key in edits) && <Badge tone="amber">{t('suggestion')}</Badge>}
                </div>
                <ClassSelect className="w-60!" aria-label={label(g)} only={g.type} empty={t('choose')} value={value} onChange={(e) => set(g.key, e.target.value)} />
              </div>
              {g.file && <p className="text-muted text-sm">{t('file_says', { class: g.file })}</p>}
              {g.accounts.length > 0 && <details className="mt-1" open={g.mixed && !g.settled}>
                <summary className="text-palm cursor-pointer text-sm">{t('show_accounts', { count: g.count })}</summary>
                <ul className="mt-2 max-h-96 space-y-1.5 overflow-y-auto pe-1">
                  {g.accounts.map((a) => (
                    <li key={a.key} className="flex flex-wrap items-center gap-x-4 gap-y-1 text-sm">
                      <span className="min-w-48 flex-1"><bdi className="text-muted tabular-nums">{a.code}</bdi> <bdi>{name(a)}</bdi></span>
                      {a.key !== g.key && <ClassSelect className="w-60! py-1!" aria-label={`${a.code} ${name(a)}`} only={g.type} empty={t('like_group')} value={accountValue(g, a)} onChange={(e) => set(a.key, e.target.value)} />}
                    </li>
                  ))}
                  {g.count > g.accounts.length && <li className="text-muted text-xs">{t('first_accounts', { count: g.accounts.length })}</li>}
                </ul>
              </details>}
            </li>
          )
        })}
      </ul>
      <div className="border-rule flex flex-wrap items-center gap-3 border-t px-4 py-3">
        <Button look="main" disabled={save.isPending} onClick={() => save.mutate(undefined)}>{t('groups_confirm')}</Button>
        {left > 0 && <span className="text-warn text-sm">{t('groups_left', { count: left })}</span>}
      </div>
      <ErrorNotice error={save.error} />
    </Card>
  )
}
