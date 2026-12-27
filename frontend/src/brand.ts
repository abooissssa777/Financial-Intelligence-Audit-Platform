import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api } from './api'

export type Shades = Record<'main' | 'deep' | 'soft' | 'accent' | 'chart_1' | 'chart_2' | 'chart_3' | 'down', string>
export type Brand = {
  logo: string | null; small: boolean; on_dark: boolean; primary: string | null; accent: string | null; suggested: string[]; shades: Shades
}
const VARIABLES: Record<keyof Shades, string> = {
  main: '--color-palm', deep: '--color-palm-deep', soft: '--color-palm-soft', accent: '--color-accent',
  chart_1: '--color-chart-1', chart_2: '--color-chart-2', chart_3: '--color-chart-3', down: '--color-chart-down',
}
export const asStyle = (s: Shades) => Object.fromEntries(Object.entries(VARIABLES).map(([k, v]) => [v, s[k as keyof Shades]]))

/** The logo and colours of a company. The key starts like every resource of the company, so saving them refreshes this too. */
export const useBrand = (company?: string) =>
  useQuery({ queryKey: [`/companies/${company}/brand`], queryFn: () => api<Brand>('GET', `/companies/${company}/brand`), enabled: !!company, staleTime: 60_000 }).data

/** Puts the company's colours on the whole program, and takes them off again. */
export function useBrandColours(brand?: Brand) {
  const shades = brand?.shades
  useEffect(() => {
    if (!shades) return
    const style = document.documentElement.style, set = asStyle(shades)
    for (const [k, v] of Object.entries(set)) style.setProperty(k, v)
    return () => { for (const k of Object.keys(set)) style.removeProperty(k) }
  }, [shades])
}
