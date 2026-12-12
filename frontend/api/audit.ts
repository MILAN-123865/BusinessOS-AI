import { api } from '../services/axios'
import { AuditLogFilter } from '../types/audit'

export interface LiveAuditEvent {
  id: string
  timestamp: string
  actor: string
  actorRole: string
  module: 'Auth' | 'AI Copilot' | 'RBAC' | 'Commerce' | 'CRM' | 'Workflows' | 'System'
  action: string
  severity: 'INFO' | 'WARNING' | 'CRITICAL'
  details: string
  ipAddress: string
  status: 'SUCCESS' | 'BLOCKED' | 'FLAGGED'
}

export const getAuditLogsApi = async (
  filters?: AuditLogFilter,
  page = 1,
  limit = 50
): Promise<{ logs: LiveAuditEvent[]; total: number }> => {
  const response = await api.get<{ success: boolean; data: { logs: LiveAuditEvent[]; total: number } }>('/audit-logs', {
    params: { ...filters, page, limit },
  })
  return response.data.data
}

export const createAuditLogApi = async (payload: {
  action: string
  title: string
  description?: string
}): Promise<LiveAuditEvent> => {
  const response = await api.post<{ success: boolean; data: LiveAuditEvent }>('/audit-logs', payload)
  return response.data.data
}

export const exportAuditLogsApi = async (filters?: AuditLogFilter): Promise<Blob> => {
  const response = await api.get('/audit-logs/export', {
    params: filters,
    responseType: 'blob',
  })
  return response.data
}
