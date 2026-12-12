import { api } from '../services/axios'
import { ProductItem, InventoryRecord, InventoryUpdatePayload } from '../types/inventory'

export const getProductsApi = async (): Promise<ProductItem[]> => {
  const response = await api.get<{ success: boolean; data: ProductItem[] }>('/products')
  return response.data.data || []
}

export const getInventoryApi = async (): Promise<InventoryRecord[]> => {
  const response = await api.get<{ success: boolean; data: InventoryRecord[] }>('/inventory')
  return response.data.data || []
}

export const updateInventoryApi = async (id: string, payload: InventoryUpdatePayload): Promise<InventoryRecord> => {
  const response = await api.patch<{ success: boolean; data: InventoryRecord }>(`/inventory/${id}`, payload)
  return response.data.data
}
