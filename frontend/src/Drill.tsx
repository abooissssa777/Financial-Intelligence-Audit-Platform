import type { Basis, Statements as Report } from './api'
import { useResource } from './company'
import { Behind } from './pages/Statements'
import { Load } from './ui'

export type Drilled = { ar: string; en: string; lines: string[]; basis: Basis }

/** The accounts a figure of the analysis is made of, from the statements of the same period, down to the cell in the file. */
export function Drill({ start, end, of, onClose }: { start: string; end: string; of: Drilled; onClose: () => void }) {
  const q = useResource<Report>(`/statements?start=${start}&end=${end}&compare=last_year&live=true`)
  const tab = ({ flow: 'profit', end: 'position', average: 'cash_flows' } as const)[of.basis]
  return <Load q={q}>{(r) => !r.blocked && <Behind report={r} row={{ ...of, entries: [] }} tab={tab} onClose={onClose} />}</Load>
}
