import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import {
  getInvoicesApi,
  getInvoiceApi,
  createInvoiceApi,
  updateInvoiceApi,
  deleteInvoiceApi,
  getExpensesApi,
  createExpenseApi,
} from '../api/finance'
import { InvoiceCreatePayload, ExpenseCreatePayload } from '../types/finance'

export const useInvoices = () => {
  return useQuery({
    queryKey: ['invoices'],
    queryFn: getInvoicesApi,
  })
}

export const useInvoice = (id: string) => {
  return useQuery({
    queryKey: ['invoice', id],
    queryFn: () => getInvoiceApi(id),
    enabled: !!id,
  })
}

export const useCreateInvoice = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: InvoiceCreatePayload) => createInvoiceApi(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['invoices'] })
    },
  })
}

export const useUpdateInvoice = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<InvoiceCreatePayload> }) =>
      updateInvoiceApi(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['invoices'] })
    },
  })
}

export const useDeleteInvoice = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => deleteInvoiceApi(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['invoices'] })
    },
  })
}

export const useExpenses = () => {
  return useQuery({
    queryKey: ['expenses'],
    queryFn: getExpensesApi,
  })
}

export const useCreateExpense = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (payload: ExpenseCreatePayload) => createExpenseApi(payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['expenses'] })
    },
  })
}
