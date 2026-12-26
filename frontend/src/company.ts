import { useQuery } from '@tanstack/react-query'
import { createContext, use } from 'react'
import { api, type Company, type FiscalYear, type Me } from './api'

export const CompanyContext = createContext<{ company: Company; me: Me }>(null!)

export function useCompany() {
  const { company, me } = use(CompanyContext)
  return {
    company, me, base: `/companies/${company.id}`,
    canPrepare: company.role === 'accountant' || company.role === 'financial_manager',
    canApprove: company.role === 'financial_manager',
  }
}

/** Reads a resource of the current company. The URL is the cache key. */
export function useResource<T>(path: string, enabled = true) {
  const { base } = useCompany()
  return useQuery({ queryKey: [base + path], queryFn: () => api<T>('GET', base + path), enabled })
}

export const useYears = () => useResource<FiscalYear[]>('/fiscal-years')
