export interface BackendInvoice {
  id: string
  organization_id?: string
  client_id?: string
  project_id?: string
  invoice_number: string
  amount: number
  status: 'Paid' | 'Pending' | 'Overdue' | string
  issue_date?: string
  due_date: string
  created_at?: string
  client?: {
    id: string
    company_name: string
    client_code?: string
    email?: string
    phone?: string
    address?: string
    city?: string
    country?: string
  }
  project?: {
    id: string
    name: string
  }
}

export interface BackendExpense {
  id: string
  organization_id?: string
  department_id?: string
  user_id?: string
  amount: number
  category: string
  description?: string
  expense_date?: string
  created_at?: string
  department?: {
    id: string
    name: string
  }
}

export interface InvoiceCreatePayload {
  client_id?: string
  project_id?: string
  invoice_number: string
  amount: number
  status?: string
  issue_date?: string
  due_date: string
}

export interface ExpenseCreatePayload {
  department_id?: string
  amount: number
  category: string
  description?: string
  expense_date?: string
}
