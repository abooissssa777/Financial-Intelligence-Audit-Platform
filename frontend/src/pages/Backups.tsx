import { useMutation, useQuery } from '@tanstack/react-query'
import { Download, RotateCcw } from 'lucide-react'
import { useState } from 'react'
import { api, ApiError } from '../api'
import { useI18n } from '../i18n'
import { saveAs } from '../report'
import { Button, Card, ErrorNotice, Field, Input, Load, Modal, Notice } from '../ui'

type Copy = { name: string; kind: 'daily' | 'before_reset' | 'before_restore'; at: string; size: number }

async function download(): Promise<string> {
  const r = await fetch('/api/desktop/backups/save', { method: 'POST', headers: { 'X-Requested-With': 'fin' } }).catch(() => { throw new ApiError(0, 'closed') })
  if (!r.ok) throw new ApiError(r.status, (await r.json().catch(() => null))?.detail?.code ?? 'unknown')
  const name = /filename="([^"]+)"/.exec(r.headers.get('content-disposition') ?? '')?.[1] ?? 'FinPlatform-backup.dump'
  saveAs(await r.blob(), name)
  return name
}

/** Save a copy anywhere, and bring one back. Only in the installed program. */
export function Backups() {
  const { t } = useI18n()
  const [open, setOpen] = useState(false)
  const save = useMutation({ mutationFn: download })
  return (
    <section>
      <h2 className="mb-1 text-lg font-semibold">{t('backups')}</h2>
      <p className="text-muted mb-3 max-w-3xl text-sm">{t('backups_hint')}</p>
      <div className="flex flex-wrap gap-2">
        <Button look="main" disabled={save.isPending} onClick={() => save.mutate()}><Download className="size-4" />{t(save.isPending ? 'backup_saving' : 'backup_save')}</Button>
        <Button onClick={() => setOpen(true)}><RotateCcw className="size-4" />{t('backup_restore')}</Button>
      </div>
      {save.data && <div className="mt-3"><Notice>{t('backup_saved')} <bdi dir="ltr" className="font-mono text-xs break-all select-all">{save.data}</bdi></Notice></div>}
      {save.error && <div className="mt-3"><ErrorNotice error={save.error} /></div>}
      {open && <RestoreDialog protect onClose={() => setOpen(false)} />}
    </section>
  )
}

/** `protect`: there are books now, so the password is asked for and they are copied first. */
export function RestoreDialog({ protect, onClose }: { protect?: boolean; onClose: () => void }) {
  const { t, time, count } = useI18n()
  const list = useQuery({ queryKey: ['desktop-backups'], queryFn: () => api<Copy[]>('GET', '/desktop/backups'), staleTime: 0 })
  const [from, setFrom] = useState('file')
  const m = useMutation({ mutationFn: (f: FormData) => api<{ backup: string | null; emails: string[] }>('POST', '/desktop/restore', f) })
  const leave = () => {
    if (!m.data) return onClose()
    localStorage.removeItem('fin.company')
    window.location.assign('/')
  }
  if (m.data) {
    return (
      <Modal title={t('restored')} open onClose={leave}>
        <p className="text-sm">{t('restored_sign_in')}</p>
        <ul className="mt-2 text-sm font-medium">{m.data.emails.map((e) => <li key={e}><bdi>{e}</bdi></li>)}</ul>
        {m.data.backup && <><p className="mt-4 text-sm">{t('restored_before')}</p><p dir="ltr" className="bg-paper mt-1 rounded-md p-3 font-mono text-xs break-all select-all">{m.data.backup}</p></>}
        <div className="mt-5 flex justify-end"><Button look="main" onClick={leave}>{t('continue')}</Button></div>
      </Modal>
    )
  }
  const size = (n: number) => t('megabytes', { size: count(Math.max(0.1, Math.round(n / 104_857.6) / 10)) })
  return (
    <Modal title={t('backup_restore')} open onClose={() => !m.isPending && onClose()}>
      <form className="space-y-4" onSubmit={(e) => {
        e.preventDefault()
        const f = new FormData(e.currentTarget)
        if (from !== 'file') f.set('name', from)
        f.delete('from')
        m.mutate(f)
      }}>
        {protect && <Notice tone="warn">{t('restore_what')}</Notice>}
        <fieldset className="space-y-2">
          <legend className="mb-2 text-sm font-medium">{t('restore_which')}</legend>
          <label className="flex items-center gap-2 text-sm"><input type="radio" name="from" className="accent-palm" checked={from === 'file'} onChange={() => setFrom('file')} />{t('restore_file')}</label>
          {from === 'file' && <Input name="file" type="file" accept=".dump" required aria-label={t('restore_file')} />}
          <Load q={list}>
            {(copies) => copies.length === 0 ? null : (
              <Card className="max-h-56 overflow-y-auto shadow-none">
                {copies.map((c) => (
                  <label key={c.name} className="border-rule/60 hover:bg-palm-soft/40 flex items-center gap-2 border-b px-3 py-2 text-sm last:border-b-0">
                    <input type="radio" name="from" className="accent-palm" checked={from === c.name} onChange={() => setFrom(c.name)} />
                    <span className="flex-1">{time(c.at)}<span className="text-muted block text-xs">{t(`backup_${c.kind}`)}</span></span>
                    <span className="text-muted text-xs">{size(c.size)}</span>
                  </label>
                ))}
              </Card>
            )}
          </Load>
        </fieldset>
        {protect && <Field label={t('current_password')}><Input name="password" type="password" dir="ltr" required autoComplete="current-password" /></Field>}
        <ErrorNotice error={m.error} />
        <div className="flex justify-end gap-2">
          <Button disabled={m.isPending} onClick={onClose}>{t('cancel')}</Button>
          <Button type="submit" look={protect ? 'danger' : 'main'} disabled={m.isPending}>{t(m.isPending ? 'restoring' : 'restore_now')}</Button>
        </div>
      </form>
    </Modal>
  )
}
