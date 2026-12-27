import type { ComponentProps } from 'react'
import { ACCOUNT_TYPES, type AccountType, CLASSES } from './api'
import { useI18n } from './i18n'
import { Select } from './ui'

/** Where an account belongs in the statements, limited to one type when that is already known. */
export function ClassSelect({ only, empty, ...p }: ComponentProps<'select'> & { only?: AccountType | null; empty: string }) {
  const { t, cls } = useI18n()
  return (
    <Select {...p}>
      <option value="">{empty}</option>
      {(only ? [only] : ACCOUNT_TYPES).map((k) => (
        <optgroup key={k} label={t(`type_${k}`)}>{CLASSES[k].map((c) => <option key={c} value={c}>{cls(c)}</option>)}</optgroup>
      ))}
    </Select>
  )
}
