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
    // On its own computer nothing is wrong with a network: the program was closed
    throw new ApiError(0, location.hostname === '127.0.0.1' ? 'closed' : 'network')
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
export type Kind = 'trial_balance' | 'chart_of_accounts' | 'customer_balances' | 'supplier_balances' | 'customer_ageing'
export const IMPORT_KINDS: Kind[] = ['trial_balance', 'chart_of_accounts', 'customer_balances', 'supplier_balances', 'customer_ageing']
export type Status = 'uploaded' | 'draft' | 'submitted' | 'posted' | 'superseded' | 'undone' | 'cancelled'
export type Totals = Partial<Record<'opening' | 'movement' | 'closing', { debit: string; credit: string; difference: string }>>
export type Summary = {
  rows: number; excluded: number; accounts: number; errors: number; warnings: number; issues: Issue[]
  row_issue_counts: Record<string, number>; totals: Totals; closing_derived: boolean
  types?: Record<string, number>
}
export type Batch = {
  id: string; kind: Kind; status: Status; filename: string; sha256: string; sheet: string | null; header_row: number | null
  header_rows: number; mapping: Record<string, number> | null; period_id: string | null; movement_scope: 'month' | 'ytd' | null
  create_missing_accounts: boolean; summary: Summary | null; created_by: string; created_by_id: string; created_at: string
  submitted_by: string | null; submitted_by_id: string | null; submitted_at: string | null; decided_by: string | null
  decided_at: string | null; decision_note: string | null; replaces: string | null; uploaded_before?: boolean
  bands: (Band & { field: string; label: string })[] | null
}
/** Days overdue. `first` of null is not due yet; `last` of null has no end. */
export type Band = { first: number | null; last: number | null }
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

export type LineInfo = { code: string; block: string; ar: string; en: string }
export type MappedAccount = {
  id: string; code: string; name_ar: string | null; name_en: string | null; type: AccountType | null; section: string | null
  group: string; line: string | null; suggested: string | null; used: boolean; differs: boolean
}
/** `trial_balance` is false before the first approved one, when it is not known which accounts carry balances. */
export type Mapping = { lines: LineInfo[]; accounts: MappedAccount[]; trial_balance?: boolean }
export type YearOptions = { year: string; periods: { kind: 'annual' | 'half' | 'quarter' | 'ytd' | 'month'; number: number; start: string; end: string; missing: string[]; approved: boolean }[] }
/** `values` has one amount per column; null means the source cannot support it, which is not zero. */
export type StatementRow = { key: string; ar: string; en: string; kind: 'heading' | 'line' | 'subtotal' | 'total' | 'warning'; lines: string[]; entries: string[]; values: (string | null)[]; change_pct?: string | null }
type Column = { kind: 'date' | 'period' | 'ytd'; start?: string; end: string }
export type StatementTable = { columns: Column[]; rows: StatementRow[]; available: boolean[]; no_other?: boolean }
export type EquityTable = { columns: { key: string; ar: string; en: string }[]; rows: (Omit<StatementRow, 'values'> & { value: string; cells: Record<string, string> })[] }
export type DetailAccount = {
  id: string; code: string; name_ar: string | null; name_en: string | null; line: string; values: (string | null)[]; start: string | null
  batch_id: string | null; source_row_id: string | null; differs: boolean
}
type Text = { ar: string; en: string }
export type Unit = 'times' | 'percent' | 'days' | 'amount'
export type Basis = 'flow' | 'end' | 'average'
export type Measured = Text & { key: string; basis: Basis; lines: string[]; values: (string | null)[] }
export type Headline = Measured & { change: string | null; change_pct: string | null }
export type Ratio = Text & {
  key: string; group: string; unit: Unit; formula: Text; values: (string | null)[]; change: string | null; change_pct: string | null
  status: 'alarm' | 'worse' | 'better' | 'steady' | 'neutral' | 'none'; reading: (Text & { value: string }) | null; risk: Text
  limits: (Text & { code: string })[]; parts: Measured[]
}
export type ComparedRow = Text & {
  key: string; kind: StatementRow['kind']; lines: string[]; values: (string | null)[]; change: string | null; change_pct: string | null; shares: (string | null)[]
}
type TrendValues = Record<'revenue' | 'gross_profit' | 'operating_profit' | 'net_profit', string> | null
type AnalysisHead = {
  start: string; end: string; compare_start: string; compare_end: string; currency: string; final: boolean; issues: Issue[]; average: boolean; annualise: boolean
  approval: 'approved' | 'changed' | null
}
export type AnalysisData = {
  blocked: false; compared: boolean; months: number; groups: (Text & { key: string })[]; headline: Headline[]; ratios: Ratio[]
  tables: { profit: ComparedRow[]; position: ComparedRow[] }
  bridge: { before: string; now: string; steps: (Text & { key: string; effect: string; lines: string[] })[] } | null
  movers: { id: string; code: string; name_ar: string | null; name_en: string | null; line: string; values: string[]; effect: string }[]
  cash: Record<'cash_start' | 'net_operating' | 'net_investing' | 'net_financing' | 'cash_end', string> | null
  partners: { kind: 'customer_balances' | 'supplier_balances'; count: number; total: string; top_share: string; top: { name: string; amount: string; share: string }[] }[]
  trend: { year: string; earlier_year: string | null; known: number; months: { number: number; end: string; values: TrendValues; earlier: TrendValues }[] }
}
export type Analysis = AnalysisHead & (AnalysisData | { blocked: true; unmapped: Unmapped[] })
export type Unmapped = { code: string } & Pick<Account, 'name_ar' | 'name_en'>
export type AnswerKind = 'interest_payables' | 'asset_payables' | 'asset_receivables' | 'asset_financed' | 'loans_received' | 'lease_due' | 'loans_due'
/** Something balances cannot say. An amount of null is not answered yet, which is not zero. `column` 1 is the comparative. */
export type Question = {
  kind: AnswerKind; column: 0 | 1; needed: boolean; hint: string | null; lines: Pick<LineInfo, 'code' | 'ar' | 'en'>[]
  fields: { starts: string | null; as_of: string; line: string | null; amount: string | null }[]
}
export type Entry = {
  id: string; kind: 'reclass' | 'non_cash' | 'dividends' | 'prior_year' | 'capitalised' | AnswerKind; starts: string | null; as_of: string; amount: string; from_line: string | null; to_line: string | null
  reason: string; created_by?: string; created_at?: string; cancelled_at?: string | null
}
type ReportHead = { start: string; end: string; year_start: string; currency: string; compare: 'year_end' | 'last_year'; compare_day: string; final: boolean; issues: Issue[] }
export type Statements = ReportHead & ({ blocked: true; unmapped: Unmapped[] } | {
  blocked: false
  statements: Record<'position' | 'profit' | 'comprehensive' | 'cash_flows', StatementTable> & { equity: { columns: Column[]; tables: (EquityTable | null)[] } }
  accounts: DetailAccount[]; entries: Entry[]; questions: Question[]
  partner_splits: { kind: 'customer_balances' | 'supplier_balances'; net: string; moved: { line: string; amount: string }[] }[]
  /** Present once approved: the figures are then those of that day. `changed` says the books give something else now. */
  approval?: Approval
})
export type Approval = { id: string; by: string; at: string; note: string | null; compare: 'year_end' | 'last_year'; changed: boolean }

type Edited = { updated_by: string | null; updated_at: string | null }
export type Treatment = 'deduct' | 'keep' | 'equity' | 'long' | 'current'
export type ZakatItem = Text & {
  key: string; block: 'non_current_assets' | 'current_assets' | 'equity' | 'allowance' | 'non_current_liabilities' | 'current_liabilities'; amount: string
  accounts: { code: string | null; name_ar: string | null; name_en: string | null; batch_id: string | null; source_row_id: string | null; amount: string }[]
  options: Treatment[]; proposed: Treatment | null; article: string; treatment: Treatment | null; part: string | null; note: string | null
  /** `changed`: a decision exists, about another amount */
  confirmed: boolean; changed: boolean; nature: Treatment
}
export type Adjustment = { label: string; account: string | null; effect: 'add' | 'less'; amount: string }
export type ZakatPartner = { name: string; share: string; saudi: boolean }
type ZakatHead = { start: string; end: string; whole: boolean; days: number; currency: string }
export type ZakatReady = ZakatHead & Edited & {
  blocked: 0; final: boolean; open: { items: number; adjustments: boolean; partners: boolean }; items: ZakatItem[]; profit: string
  adjustments: Adjustment[]; no_adjustments: boolean; adjustments_total: string; partners: 'saudi' | ZakatPartner[] | null; saudi_share: string | null
  result: { zakat: string; final: string; saudi_base: string; limit: string } | null
  steps: (Text & { key: string; article: string; why_ar: string; why_en: string; value: string | null })[]; notes: Text[]; rules: Text[]; sources: (Text & { url: string })[]
  recorded: { payable: string; expense: string }; expenses: { code: string; name_ar: string | null; name_en: string | null; amount: string }[]
}
export type Zakat = ZakatReady | (ZakatHead & { blocked: number; final: false })
export type DoubtfulDebts = Edited & {
  end: string; currency: string; final: boolean; issues: Issue[]; method: 'experience' | 'history' | null
  bands: (Band & { label: string; key: string; amount: string; rate: string | null; allowance: string | null })[]
  specific: { name: string; balance: string; rate: string; note: string; allowance: string }[]; open: string[]; after_default: string | null; forward: string | null
  history: {
    tables: string[]; months: { from: string; to: string; steps: { owed: string; moved: string }[] }[]
    steps: { owed: string; moved: string; rate: string | null }[]; missing: number[]
  } | null
  customers: { name: string; balance: string; amounts: string[]; batch_id: string; source_row_id: string }[]
  total: string; credits: string; owed: string; control: string | null; recorded: string | null
  result: { needed: string; recorded: string; difference: string } | null; source: string | null; rules: Text[]
}
