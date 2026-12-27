import { createContext, type ReactNode, use, useEffect, useMemo, useState } from 'react'
import { type Key, messages } from './messages'

export type Lang = 'ar' | 'en'
type Params = Record<string, unknown>

function build(lang: Lang, arabicDigits: boolean) {
  const digits = arabicDigits ? 'arab' : 'latn'
  const base = lang === 'ar' ? 'ar-SA' : 'en-GB'
  const amount = new Intl.NumberFormat(`${base}-u-nu-${digits}`, { minimumFractionDigits: 2, maximumFractionDigits: 4 })
  const count = new Intl.NumberFormat(`${base}-u-nu-${digits}`)
  const greg = new Intl.DateTimeFormat(`${base}-u-ca-gregory-nu-${digits}`, { dateStyle: 'medium', timeZone: 'UTC' })
  const hijri = new Intl.DateTimeFormat(`${base}-u-ca-islamic-umalqura-nu-${digits}`, { dateStyle: 'medium', timeZone: 'UTC' })
  const stamp = new Intl.DateTimeFormat(`${base}-u-ca-gregory-nu-${digits}`, { dateStyle: 'medium', timeStyle: 'short' })
  const has = (k: string): k is Key => k in messages.ar

  /** Decimal strings are formatted digit for digit, never through floating point. Negatives use parentheses. */
  const money = (v: string | null | undefined) => {
    if (v == null) return ''
    const negative = v.startsWith('-') && /[1-9]/.test(v)
    const s = amount.format(v.replace('-', '') as `${number}`)
    return negative ? `(${s})` : s
  }
  const show = (name: string, v: unknown): string => {
    if (name === 'fields' && Array.isArray(v)) return v.map((f) => (has(`f_${f}`) ? t(`f_${f}` as Key) : f)).join('، ')
    if (typeof v === 'number') return count.format(v)
    if (name === 'class') return cls(String(v))
    if (name === 'type' && has(`type_${v}`)) return t(`type_${v}` as Key)
    if (typeof v === 'string' && /^-?\d+\.\d{2,4}$/.test(v) && !['value', 'from', 'to'].includes(name)) return money(v)
    return String(v ?? '')
  }
  /** Name of a class such as "asset", "asset_current" or "asset_current_contra" */
  const cls = (key: string): string => {
    if (has(`c_${key}`)) return t(`c_${key}` as Key)
    const base = key.replace(/_contra$/, '')
    const name = has(`c_${base}`) ? t(`c_${base}` as Key) : has(`type_${base}`) ? t(`type_${base}` as Key) : base
    return base === key ? name : `${name} (${t('contra')})`
  }
  const t = (key: Key, params?: Params): string =>
    messages[lang][key].replace(/\{(\w+)\}/g, (_, p: string) => show(p, params?.[p]))
  return {
    lang, t, cls, money, count: (n: number) => count.format(n),
    date: (d: string) => greg.format(new Date(d)),
    hijri: (d: string) => hijri.format(new Date(d)),
    time: (d: string) => stamp.format(new Date(d)),
    /** Text for a server code such as an error or a finding */
    coded: (prefix: 'e' | 'i', code: string, params?: Params) => {
      const k = `${prefix}_${code}`
      return has(k) ? t(k, params) : t('e_unknown')
    },
    name: (x: { name_ar: string | null; name_en: string | null }) =>
      (lang === 'ar' ? x.name_ar || x.name_en : x.name_en || x.name_ar) ?? '',
  }
}

type I18n = ReturnType<typeof build> & { setLang: (l: Lang) => void; toggleDigits: () => void }
const Context = createContext<I18n>(null!)
export const useI18n = () => use(Context)

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Lang>(() => (localStorage.getItem('fin.lang') === 'en' ? 'en' : 'ar'))
  const [digits, setDigits] = useState<Record<Lang, boolean>>(() => ({
    ar: localStorage.getItem('fin.digits.ar') !== 'latn',
    en: false,
  }))
  useEffect(() => {
    localStorage.setItem('fin.lang', lang)
    localStorage.setItem('fin.digits.ar', digits.ar ? 'arab' : 'latn')
    document.documentElement.lang = lang
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr'
    document.title = messages[lang].app
  }, [lang, digits])
  const value = useMemo(
    () => ({ ...build(lang, digits[lang]), setLang, toggleDigits: () => setDigits((d) => ({ ...d, [lang]: !d[lang] })) }),
    [lang, digits],
  )
  return <Context value={value}>{children}</Context>
}
