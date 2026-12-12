import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { getProductsApi, getInventoryApi, updateInventoryApi } from '../api/inventory'
import { InventoryUpdatePayload } from '../types/inventory'

export const useProducts = () => {
  return useQuery({
    queryKey: ['products'],
    queryFn: getProductsApi,
  })
}

export const useInventory = () => {
  return useQuery({
    queryKey: ['inventory'],
    queryFn: getInventoryApi,
  })
}

export const useUpdateInventory = () => {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: InventoryUpdatePayload }) =>
      updateInventoryApi(id, payload),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['inventory'] })
      queryClient.invalidateQueries({ queryKey: ['products'] })
    },
  })
}
