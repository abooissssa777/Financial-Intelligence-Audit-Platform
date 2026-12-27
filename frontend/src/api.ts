import { QueryClient } from '@tanstack/react-query'

export class ApiError extends Error {
  status: number
  code: string
  params: Record<string, unknown>
  constructor(status: number, code: string, params: Record<string, unknown> = {}) {
    super(code)
    this.status = status
    this.code = code
    this.params = params
  }
}

export async function api<T>(method: string, path: string, body?: unknown): Promise<T> {
  const form = body instanceof FormData
  let r: Response
  try {
    r = await fetch(`/api${path}`, {
      method,
      headers: { 'X-Requested-With': 'fin', ...(body && !form ? { 'Content-Type': 'application/json' } : {}) },
      body: form ? body : body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'network')
  }
  if (r.status === 204) return undefined as T
  const data = await r.json().catch(() => null)
  if (!r.ok) {
    if (r.status === 401 && !path.startsWith('/auth/')) queryClient.setQueryData(['me'], null)
    throw new ApiError(r.status, data?.detail?.code ?? 'unknown', data?.detail?.params)
  }
  return data as T
}

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: (n, e) => n < 1 && e instanceof ApiError && (e.status === 0 || e.status >= 500), staleTime: 5_000 },
  },
})

export type Role = 'accountant' | 'financial_manager' | 'internal_auditor' | 'executive'
export type AccountType = 'asset' | 'liability' | 'equity' | 'income' | 'expense'
export const ACCOUNT_TYPES: AccountType[] = ['asset', 'liability', 'equity', 'income', 'expense']
/** A type, or the part of a statement inside it. "_contra" marks an account that reduces that part. */
export const CLASSES: Record<AccountType, string[]> = {
  asset: ['asset_current', 'asset_current_contra', 'asset_non_current', 'asset_non_current_contra'],
  liability: ['liability_current', 'liability_non_current'],
  equity: ['equity'],
  income: ['income_revenue', 'income_revenue_contra', 'income_other'],
  expense: ['expense_cost_of_sales', 'expense_selling', 'expense_admin', 'expense_finance', 'expense_zakat_tax', 'expense_other'],
}
export const ROLES: Role[] = ['accountant', 'financial_manager', 'internal_auditor', 'executive']
export type Named = { name_ar: string; name_en: string }
export type Company = Named & { id: string; code: string; currency: string; require_separate_approver: boolean; role: Role }
export type Me = {
  id: string; email: string; full_name: string; is_system_admin: boolean; must_change_password: boolean; companies: Company[]
}
export type Period = { id: string; number: number; start_date: string; end_date: string; is_closed: boolean }
export type FiscalYear = { id: string; name: string; start_date: string; end_date: string; periods: Period[] }
export type Account = {
  id: string; code: string; name_ar: string | null; name_en: string | null; type: AccountType | null
  section: string | null; is_contra: boolean; group_name: string | null; unclassified: boolean; parent_code: string | null; is_active: boolean
}
export type Issue = { code: string; severity: 'error' | 'warning' | 'info'; field: string | null; params: Record<string, unknown> }
export type Kind = 'trial_balance' | 'chart_of_accounts'
export type Status = 'uploaded' | 'draft' | 'submitted' | 'posted' | 'superseded' | 'cancelled'
export type Totals = Partial<Record<'opening' | 'movement' | 'closing', { debit: string; credit: string; difference: string }>>
export type Summary = {
  rows: number; excluded: number; accounts: number; errors: number; warnings: number; issues: Issue[]
  row_issue_counts: Record<string, number>; totals: Totals; closing_derived: boolean
  types?: Record<string, number>
}
export type OpenAccount = { key: string; code: string; name_ar: string | null; name_en: string | null; suggested: string | null; chosen: string | null }
export type OpenGroup = {
  key: string; label: string; type: AccountType | null; count: number; settled: boolean; mixed: boolean
  chosen: string | null; suggested: string | null; file: string | null; accounts: OpenAccount[]
}
export type Batch = {
  id: string; kind: Kind; status: Status; filename: string; sha256: string; sheet: string | null; header_row: number | null
  header_rows: number; mapping: Record<string, number> | null; period_id: string | null; movement_scope: 'month' | 'ytd' | null
  create_missing_accounts: boolean; summary: Summary | null; created_by: string; created_by_id: string; created_at: string
  submitted_by: string | null; submitted_by_id: string | null; submitted_at: string | null; decided_by: string | null
  decided_at: string | null; decision_note: string | null; replaces: string | null; uploaded_before?: boolean
}
export type BatchItem = {
  id: string; kind: Kind; status: Status; filename: string; created_at: string; created_by: string
  period_end: string | null; errors: number | null; warnings: number | null
}
export type Row = {
  id: string; row_no: number; values: Record<string, string>; corrections: Record<string, string>; source: Record<string, string>
  excluded: boolean; exclusion_reason: string | null; issues: Issue[]
}
export type Preview = {
  sheets: string[]; sheet: string; header_row: number; header_rows: number; columns: string[]
  suggested: Record<string, number>; ambiguous: string[]; rows: string[][]; row_count: number; fields: string[]
}
export type TrialBalance = {
  id: string; is_active: boolean; posted_at: string; currency: string; movement_scope: 'month' | 'ytd'; batch_id: string
  filename: string; sheet: string; period: Period; accounts: number; totals: Totals
}
export type TbLine = {
  code: string; name_ar: string | null; name_en: string | null; type: AccountType | null; source_row_id: string; closing_derived: boolean
  opening_debit: string | null; opening_credit: string | null; movement_debit: string | null; movement_credit: string | null
  closing_debit: string; closing_credit: string
}
