import { Download, FileCode2, FileText } from 'lucide-react'
import { createContext, type ReactNode, use, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { useQuery } from '@tanstack/react-query'
import { api, ApiError } from './api'
import { useBrand } from './brand'
import { useCompany } from './company'
import { useI18n } from './i18n'
import { Button, ErrorNotice, Modal } from './ui'

/** Set while a page is drawn into a file, where nothing of the program runs. */
export const InFile = createContext<'pdf' | 'html' | null>(null)
export const useInFile = () => use(InFile)

// Pages of paper. `wide` sheets lie on their side; the numbers follow the digits the reader chose.
const paper = (digits: string, side: string) => `
@page { size: A4 ${side}; margin: 12mm 12mm 15mm; @bottom-center { content: counter(page${digits}) " / " counter(pages${digits}); font: 9px 'IBM Plex Sans Arabic', sans-serif; color: #5a6b64 } }
@page wide { size: A4 landscape }
.wide { page: wide }
.sheet { break-after: page } .sheet:last-child { break-after: auto }
tr, li, section, .whole { break-inside: avoid } thead { display: table-header-group }
.file-pdf { background: #fff; -webkit-print-color-adjust: exact; print-color-adjust: exact }
.file-pdf .statement { font-size: 12px } .file-pdf .statement th { font-size: 11px; padding-block: 4px } .file-pdf .statement td { padding: 2.5px 14px; line-height: 1.45 }
.file-pdf .statement .is-heading td { font-size: 12.5px; padding-top: 5px } .file-pdf .statement .is-line td:first-child { padding-inline-start: 28px }
.file-pdf .sheet > .relative { border-top: 3px solid var(--color-palm); padding-block: 14px 12px }
.file-pdf .signatures { margin-top: 44px }
.file-pdf .tight .statement { font-size: 11px } .file-pdf .tight .statement td { padding-block: 1.2px; line-height: 1.38; font-size: 11px } .file-pdf .tight .statement .is-heading td { font-size: 11.5px; padding-top: 3px } .file-pdf .tight > .relative { padding-block: 10px 8px } .file-pdf .many .statement { zoom: .85 } .file-pdf .tight .signatures { margin-top: 36px }
.file-pdf .dense .ledger td { padding: 3.5px 10px; line-height: 1.4 } .file-pdf .dense .ledger th { padding: 4px 10px; font-size: 11px }
.file-pdf .lying { zoom: .75 }
.file-pdf .overflow-x-auto { overflow: visible } .file-pdf .shadow-card { box-shadow: none }
@media print { .screen-only { display: none !important } }
@media (prefers-reduced-motion: no-preference) {
  .file-html [data-page]:not([hidden]) > * { animation: rise .5s both cubic-bezier(.2,.7,.2,1) }
  .file-html [data-page] > :nth-child(2) { animation-delay: .07s } .file-html [data-page] > :nth-child(3) { animation-delay: .14s } .file-html [data-page] > :nth-child(n+4) { animation-delay: .21s }
  @keyframes rise { from { opacity: 0; transform: translateY(14px) } }
}
`
// The file has to work on its own: tabs, and a chart that turns into its figures and back
const BEHAVIOUR = `
document.addEventListener('click', function (e) {
  var b = e.target.closest('[data-swap],[data-tab]'); if (!b) return
  if (b.dataset.tab) {
    document.querySelectorAll('[data-page]').forEach(function (p) { p.hidden = p.dataset.page !== b.dataset.tab })
    document.querySelectorAll('[data-tab]').forEach(function (x) { x.setAttribute('aria-pressed', x === b) })
  } else {
    var on = b.getAttribute('aria-pressed') !== 'true', card = b.closest('section')
    b.setAttribute('aria-pressed', on); b.textContent = b.dataset[on ? 'on' : 'off']
    card.querySelector('[data-chart]').hidden = on; card.querySelector('[data-figures]').hidden = !on
  }
})
window.addEventListener('beforeprint', function () { document.querySelectorAll('[data-page]').forEach(function (p) { p.dataset.was = p.hidden; p.hidden = false }) })
window.addEventListener('afterprint', function () { document.querySelectorAll('[data-page]').forEach(function (p) { p.hidden = p.dataset.was === 'true' }) })
`

const asData = (b: Blob) => new Promise<string>((ok, no) => {
  const r = new FileReader()
  r.onload = () => ok(String(r.result))
  r.onerror = () => no(r.error)
  r.readAsDataURL(b)
})

/** The program's own styles with the Arabic and Latin letters inside, so the file looks the same without a connection. */
async function styles(): Promise<string> {
  const sheets = await Promise.all([...document.styleSheets].map(async (s) => {
    const css = s.href ? await (await fetch(s.href)).text() : (s.ownerNode?.textContent ?? '')
    const faces = await Promise.all([...css.matchAll(/@font-face\s*\{[^}]*\}/g)].map(async ([face]) => {
      const url = /url\(["']?([^"')]*-(?:arabic|latin)-\d+-normal[^"')]*\.woff2[^"')]*|data:font\/woff2[^"')]*)["']?\)/.exec(face)?.[1]
      if (!url) return ''
      const font = url.startsWith('data:') ? url : await asData(await (await fetch(new URL(url, s.href ?? location.href))).blob())
      return face.replace(/src\s*:[^}]*?(?=;\s*unicode-range|;?\s*\}|;\s*font-)/, `src:url(${font}) format("woff2")`)
    }))
    return css.replace(/@font-face\s*\{[^}]*\}/g, '') + faces.join('')
  }))
  return sheets.join('\n')
}

async function standalone(node: HTMLElement, kind: 'pdf' | 'html', title: string, digits: string): Promise<string> {
  const page = node.cloneNode(true) as HTMLElement
  if (kind === 'pdf') page.querySelectorAll('.no-print').forEach((x) => x.remove())
  // Links and buttons of the program lead nowhere outside it
  page.querySelectorAll('a, button:not([data-swap]):not([data-tab])').forEach((x) => {
    const plain = document.createElement('div')
    plain.className = x.className
    plain.append(...x.childNodes)
    x.replaceWith(plain)
  })
  const head = document.createElement('title')
  head.textContent = title
  const root = document.documentElement
  return `<!doctype html><html lang="${root.lang}" dir="${root.dir}" style="${root.style.cssText.replaceAll('"', "'")}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">${head.outerHTML}<style>${await styles()}${paper(digits, page.querySelector('.lying') ? 'landscape' : 'portrait')}</style></head><body class="file-${kind}">${page.innerHTML}${kind === 'html' ? `<script>${BEHAVIOUR}</script>` : ''}</body></html>`
}

export function saveAs(content: Blob, name: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(content)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 60_000)
}

/** Where the program cannot make a PDF by itself, the browser does from its print window. */
function print(page: string) {
  const frame = document.createElement('iframe')
  frame.style.cssText = 'position:fixed;width:0;height:0;border:0'
  frame.srcdoc = page
  frame.onload = async () => {
    await frame.contentDocument!.fonts.ready
    frame.contentWindow!.addEventListener('afterprint', () => setTimeout(() => frame.remove(), 1000))
    frame.contentWindow!.print()
  }
  document.body.append(frame)
}

type Choice = { kind: 'pdf' | 'html'; names: boolean }

/**
 * Buttons that turn a report into a file. `draw` returns the report once its data is here; it is drawn out of sight with
 * the same components the program shows, then packed with its styles, letters and logo.
 */
export function ReportFiles<T>({ report, kinds, title, start, end, path, names, draw }: {
  report: 'statements' | 'dashboard' | 'zakat' | 'doubtful_debts'; kinds: ('pdf' | 'html')[]; title: string; start: string; end: string; path: string
  /** Whether the data names customers or suppliers, which not everyone who gets the file should see */
  names?: (data: T) => boolean; draw: (data: T, choice: Choice) => ReactNode
}) {
  const { t, digits } = useI18n()
  const { base, company } = useCompany()
  const brand = useBrand(company.id)
  const health = useQuery<{ pdf: boolean }>({ queryKey: ['health'], staleTime: Infinity, queryFn: () => api('GET', '/health') })
  const [asking, ask] = useState<'pdf' | 'html' | null>(null)
  const [job, setJob] = useState<(Choice & { data: T }) | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<unknown>(null)
  const place = useRef<HTMLDivElement>(null)

  const load = () => api<T>('GET', base + path)
  const begin = async (kind: 'pdf' | 'html', chosen?: boolean) => {
    setBusy(true)
    setError(null)
    try {
      const data = await load()
      if ((data as { blocked?: boolean }).blocked) throw new ApiError(409, 'statements_blocked', { count: (data as { unmapped?: unknown[] }).unmapped?.length ?? 0 })
      if (chosen === undefined && names?.(data)) { ask(kind); setBusy(false) } else setJob({ kind, names: !!chosen, data })
    } catch (e) {
      setError(e)
      setBusy(false)
    }
  }
  useEffect(() => {
    if (!job || !place.current) return
    let stale = false
    const make = async () => {
      const name = `${title} ${end}`
      const page = await standalone(place.current!, job.kind, name, digits === 'arab' ? ', arabic-indic' : '')
      if (stale) return
      const send = (format: string, body?: string) => fetch(`/api${base}/reports`, {
        method: 'POST', headers: { 'X-Requested-With': 'fin', 'Content-Type': 'application/json' }, body: JSON.stringify({ report, format, start, end, page: body }),
      }).then(async (r) => { if (!r.ok) { const d = (await r.json().catch(() => null))?.detail; throw new ApiError(r.status, d?.code ?? 'unknown', d?.params) } return r })
      if (job.kind === 'html') {
        await send('html')
        saveAs(new Blob([page], { type: 'text/html' }), `${name}.html`)
      } else if (health.data?.pdf) saveAs(await (await send('pdf', page)).blob(), `${name}.pdf`)
      else { await send('print'); print(page) }
    }
    make().catch((e) => setError(e instanceof ApiError ? e : new ApiError(0, 'network'))).finally(() => { setJob(null); setBusy(false) })
    return () => { stale = true }
    // One run for each job: everything else it reads was settled when the button was pressed
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [job])

  return (
    <>
      {kinds.map((k, i) => {
        const Icon = k === 'pdf' ? FileText : FileCode2
        return <Button key={k} look={i ? 'plain' : 'main'} disabled={busy || !health.data || !brand} onClick={() => begin(k)}><Icon className="size-4" />{busy ? t('file_preparing') : t(k === 'pdf' ? 'export_pdf' : 'export_html')}</Button>
      })}
      {error !== null && <Modal title={t('file_failed')} open onClose={() => setError(null)}><ErrorNotice error={error} /></Modal>}
      {asking && (
        <Modal title={t(asking === 'pdf' ? 'export_pdf' : 'export_html')} open onClose={() => ask(null)}>
          <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); const show = new FormData(e.currentTarget).get('names') === 'show'; ask(null); void begin(asking, show) }}>
            <fieldset className="space-y-2 text-sm">
              <legend className="mb-2">{t('names_question')}</legend>
              <label className="flex items-center gap-2"><input type="radio" name="names" value="hide" defaultChecked className="accent-palm" />{t('names_hide')}</label>
              <label className="flex items-center gap-2"><input type="radio" name="names" value="show" className="accent-palm" />{t('names_show')}</label>
            </fieldset>
            <div className="flex justify-end gap-2"><Button onClick={() => ask(null)}>{t('cancel')}</Button><Button type="submit" look="main"><Download className="size-4" />{t('download')}</Button></div>
          </form>
        </Modal>
      )}
      {job && createPortal(<div ref={place} hidden><InFile value={job.kind}>{draw(job.data, job)}</InFile></div>, document.body)}
    </>
  )
}

/** The logo on a ground it can be seen on. */
export function Logo({ className }: { className?: string }) {
  const { company } = useCompany()
  const { name } = useI18n()
  const brand = useBrand(company.id)
  if (!brand?.logo) return null
  return <img src={brand.logo} alt={name(company)} className={`object-contain ${brand.on_dark ? 'bg-palm-deep rounded-lg p-2' : ''} ${className ?? ''}`} />
}
