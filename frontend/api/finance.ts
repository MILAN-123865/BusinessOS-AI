import { api } from '../services/axios'
import { BackendInvoice, BackendExpense, InvoiceCreatePayload, ExpenseCreatePayload } from '../types/finance'

export const getInvoicesApi = async (): Promise<BackendInvoice[]> => {
  const response = await api.get<{ success: boolean; data: BackendInvoice[] }>('/invoices')
  return response.data.data || []
}

export const getInvoiceApi = async (id: string): Promise<BackendInvoice> => {
  const response = await api.get<{ success: boolean; data: BackendInvoice }>(`/invoices/${id}`)
  return response.data.data
}

export const createInvoiceApi = async (payload: InvoiceCreatePayload): Promise<BackendInvoice> => {
  const response = await api.post<{ success: boolean; data: BackendInvoice }>('/invoices', payload)
  return response.data.data
}

export const updateInvoiceApi = async (id: string, payload: Partial<InvoiceCreatePayload>): Promise<BackendInvoice> => {
  const response = await api.patch<{ success: boolean; data: BackendInvoice }>(`/invoices/${id}`, payload)
  return response.data.data
}

export const deleteInvoiceApi = async (id: string): Promise<void> => {
  await api.delete(`/invoices/${id}`)
}

export const getExpensesApi = async (): Promise<BackendExpense[]> => {
  const response = await api.get<{ success: boolean; data: BackendExpense[] }>('/expenses')
  return response.data.data || []
}

export const createExpenseApi = async (payload: ExpenseCreatePayload): Promise<BackendExpense> => {
  const response = await api.post<{ success: boolean; data: BackendExpense }>('/expenses', payload)
  return response.data.data
}
