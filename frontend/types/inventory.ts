export interface ProductItem {
  id: string
  organization_id?: string
  name: string
  description?: string
  sku: string
  price: number
  category: string
  is_active: boolean
  created_at?: string
}

export interface InventoryRecord {
  id: string
  organization_id?: string
  product_id: string
  quantity: number
  location?: string
  last_restocked?: string
  created_at?: string
  product?: ProductItem
}

export interface InventoryUpdatePayload {
  quantity?: number
  location?: string
}
