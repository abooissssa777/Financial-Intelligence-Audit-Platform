import { useQuery } from '@tanstack/react-query'
import { ImageUp } from 'lucide-react'
import { useRef, useState } from 'react'
import { api } from '../api'
import { asStyle, type Brand, type Shades, useBrand } from '../brand'
import { useCompany } from '../company'
import { useI18n } from '../i18n'
import { Logo } from '../report'
import { Button, Card, ErrorNotice, Notice, Page, useAction } from '../ui'

/** Drawings such as SVG become a picture here, large enough to print. The server takes the common picture formats itself. */
async function asPicture(file: File): Promise<Blob> {
  if (/^image\/(png|jpeg|webp|gif|bmp)$/.test(file.type)) return file
  const image = new Image()
  image.src = await new Promise<string>((ok) => { const r = new FileReader(); r.onload = () => ok(String(r.result)); r.readAsDataURL(file) })
  try { await image.decode() } catch { return file } // the server then says that it cannot read it
  const side = 1200 / Math.max(image.naturalWidth || 300, image.naturalHeight || 150)
  const canvas = document.createElement('canvas')
  canvas.width = (image.naturalWidth || 300) * side
  canvas.height = (image.naturalHeight || 150) * side
  canvas.getContext('2d')!.drawImage(image, 0, 0, canvas.width, canvas.height)
  return new Promise((ok) => canvas.toBlob((b) => ok(b ?? file), 'image/png'))
}

export function BrandPage() {
  const { t } = useI18n()
  const { company } = useCompany()
  const brand = useBrand(company.id)
  return (
    <Page title={t('nav_brand')} sub={t('brand_intro')}>
      {brand && <Editor key={`${brand.primary}${brand.accent}${brand.logo?.length}`} brand={brand} />}
    </Page>
  )
}

function Editor({ brand }: { brand: Brand }) {
  const { t } = useI18n()
  const { base } = useCompany()
  const [primary, setPrimary] = useState(brand.primary)
  const [accent, setAccent] = useState(brand.accent)
  const picker = useRef<HTMLInputElement>(null)
  const upload = useAction(async (file: File) => { const f = new FormData(); f.set('file', await asPicture(file), 'logo'); return api('PUT', `${base}/brand/logo`, f) })
  const save = useAction((c: { primary: string | null; accent: string | null }) => api('PUT', `${base}/brand/colours`, c))
  const remove = useAction(() => api('DELETE', `${base}/brand`))
  const preview = useQuery({
    queryKey: ['shades', primary, accent], staleTime: Infinity, placeholderData: (old: Shades | undefined) => old,
    queryFn: () => api<Shades>('POST', `${base}/brand/preview`, { primary, accent }),
  })
  const changed = primary !== brand.primary || accent !== brand.accent
  return (
    <>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card className="space-y-4 p-5">
          <h2 className="font-semibold">{t('logo')}</h2>
          <div className="border-rule grid h-44 place-items-center rounded-xl border border-dashed bg-white p-4">
            {brand.logo ? <Logo className="max-h-36 max-w-full" /> : <p className="text-muted text-sm">{t('logo_none')}</p>}
          </div>
          <input ref={picker} type="file" name="logo" accept="image/*" hidden onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ''; if (f) upload.mutate(f) }} />
          <div className="flex flex-wrap gap-2">
            <Button look="main" disabled={upload.isPending} onClick={() => picker.current?.click()}><ImageUp className="size-4" />{t(brand.logo ? 'logo_replace' : 'logo_choose')}</Button>
            {(brand.logo || brand.primary) && <Button look="danger" disabled={remove.isPending} onClick={() => remove.mutate(undefined)}>{t('brand_remove')}</Button>}
          </div>
          <p className="text-muted text-xs">{t('logo_hint')}</p>
          {brand.small && <Notice tone="warn">{t('logo_small')}</Notice>}
          <ErrorNotice error={upload.error ?? remove.error} />
        </Card>
        <Card className="space-y-5 p-5">
          <h2 className="font-semibold">{t('colours')}</h2>
          <Colour label={t('colour_main')} value={primary} fallback="#0b6a51" suggested={brand.suggested} set={setPrimary} />
          <Colour label={t('colour_accent')} value={accent} fallback={primary ?? '#0b6a51'} suggested={brand.suggested} set={setAccent} />
          {preview.data && <Preview shades={preview.data} />}
          <ErrorNotice error={save.error} />
          <div className="flex gap-2">
            <Button look="main" disabled={!changed || save.isPending} onClick={() => save.mutate({ primary, accent })}>{t('colours_save')}</Button>
            {brand.suggested.length > 0 && <Button onClick={() => { setPrimary(brand.suggested[0]); setAccent(brand.suggested[1] ?? null) }}>{t('colours_from_logo')}</Button>}
          </div>
        </Card>
      </div>
      <p className="text-muted text-sm">{t('brand_where')}</p>
    </>
  )
}

function Colour({ label, value, fallback, suggested, set }: { label: string; value: string | null; fallback: string; suggested: string[]; set: (c: string) => void }) {
  return (
    <div className="flex flex-wrap items-center gap-3">
      <label className="flex min-w-56 items-center gap-3 text-sm font-medium">
        <input type="color" value={value ?? fallback} onChange={(e) => set(e.target.value)} className="border-rule size-10 shrink-0 cursor-pointer rounded-lg border bg-white p-1" />{label}
      </label>
      <span className="flex gap-1.5">
        {suggested.map((c) => <button key={c} type="button" aria-label={`${label} ${c}`} aria-pressed={c === value} onClick={() => set(c)} className="aria-pressed:ring-ink size-7 rounded-full ring-offset-2 aria-pressed:ring-2" style={{ background: c }} />)}
      </span>
    </div>
  )
}

/** How the colours look once made readable: a light colour is darkened wherever text needs it. */
function Preview({ shades }: { shades: Shades }) {
  const { t } = useI18n()
  return (
    <div style={asStyle(shades)} className="border-rule overflow-hidden rounded-xl border text-sm">
      <p className="bg-palm-deep px-4 py-2 text-white">{t('app')}</p>
      <div className="space-y-3 p-4">
        <p className="text-palm bg-palm-soft/60 border-s-4 px-3 py-1.5 font-semibold" style={{ borderColor: shades.accent }}>{t('title_position')}</p>
        <div className="flex h-16 items-end gap-2" aria-hidden>{(['chart_1', 'chart_2', 'chart_3', 'down'] as const).map((k, i) => <i key={k} className="w-10 rounded-t" style={{ background: shades[k], height: `${100 - i * 20}%` }} />)}<span className="bg-palm ms-auto rounded-lg px-4 py-2 text-white">{t('save')}</span></div>
      </div>
    </div>
  )
}
