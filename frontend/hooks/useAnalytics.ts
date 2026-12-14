import { useQuery, useMutation } from '@tanstack/react-query'
import { getAnalyticsDataApi, exportAnalyticsReportApi } from '../api/analytics'
import { AnalyticsFilterParams } from '../types/analytics'

export const useAnalyticsData = (params?: AnalyticsFilterParams) => {
  return useQuery({
    queryKey: ['analytics', params],
    queryFn: () => getAnalyticsDataApi(params),
    staleTime: 60000, // 1 minute
  })
}

export const useExportAnalytics = () => {
  return useMutation({
    mutationFn: ({ format, params }: { format: 'pdf' | 'csv' | 'excel', params?: AnalyticsFilterParams }) => 
      exportAnalyticsReportApi(format, params),
    onSuccess: (blob, variables) => {
      // Trigger download
      const url = window.URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      const ext = variables.format === 'excel' ? 'csv' : variables.format
      a.download = `analytics_report_${new Date().getTime()}.${ext}`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      window.URL.revokeObjectURL(url)
    }
  })
}
