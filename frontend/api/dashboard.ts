import { api } from '../services/axios'
import { DashboardOverviewResponse, Activity, UpcomingEvent, Notification } from '../types/dashboard'

export const getDashboardOverview = async (
  departmentId?: string | null
): Promise<DashboardOverviewResponse> => {
  const response = await api.get<{ success: boolean; data: DashboardOverviewResponse }>('/dashboard', {
    params: departmentId ? { department_id: departmentId } : undefined,
  })
  return response.data.data
}

export const getRecentActivities = async (
  departmentId?: string | null
): Promise<Activity[]> => {
  const response = await api.get<{ success: boolean; data: Activity[] }>('/dashboard/activities', {
    params: departmentId ? { department_id: departmentId } : undefined,
  })
  return response.data.data || []
}

export const getUpcomingEvents = async (): Promise<UpcomingEvent[]> => {
  const response = await api.get<{ success: boolean; data: UpcomingEvent[] }>('/dashboard/events')
  return response.data.data || []
}

export const getNotifications = async (): Promise<Notification[]> => {
  const response = await api.get<{ success: boolean; data: Notification[] }>('/dashboard/notifications')
  return response.data.data || []
}

export const getAIInsights = async (): Promise<any> => {
  const response = await api.get<{ success: boolean; data: any }>('/dashboard/ai-insights')
  return response.data.data
}
