from datetime import datetime, timezone
from typing import Type, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.dependencies.auth import get_current_active_user
from app.dependencies.database import get_db_session
from app.models.client import Client
from app.models.commerce import Inventory, Order, Product
from app.models.user import User
from app.schemas.commerce import (
    InventoryCreate,
    InventoryEnvelope,
    InventoryListEnvelope,
    InventoryUpdate,
    OrderCreate,
    OrderEnvelope,
    OrderListEnvelope,
    OrderUpdate,
    ProductCreate,
    ProductEnvelope,
    ProductListEnvelope,
    ProductUpdate,
)

router = APIRouter(tags=["Commerce"])
ModelT = TypeVar("ModelT", Product, Order, Inventory, Client)


async def _get_org_record_or_404(
    db: AsyncSession,
    model: Type[ModelT],
    record_id: UUID,
    organization_id: UUID,
    label: str,
) -> ModelT:
    """Fetch a tenant-scoped commerce record or raise HTTP 404."""
    result = await db.execute(
        select(model).where(
            model.id == record_id,
            model.organization_id == organization_id,
        )
    )
    record = result.scalar_one_or_none()
    if not record:
        raise HTTPException(status_code=404, detail=f"{label} not found.")
    return record


# --- Products ---
@router.get("/products", response_model=ProductListEnvelope)
async def list_products(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    result = await db.execute(
        select(Product).where(Product.organization_id == current_user.organization_id)
    )
    products = result.scalars().all()
    return {
        "success": True,
        "message": "Products retrieved successfully.",
        "data": products,
        "errors": None,
    }


@router.get("/products/{product_id}", response_model=ProductEnvelope)
async def get_product(
    product_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    product = await _get_org_record_or_404(
        db, Product, product_id, current_user.organization_id, "Product"
    )
    return {
        "success": True,
        "message": "Product retrieved successfully.",
        "data": product,
        "errors": None,
    }


@router.post("/products", response_model=ProductEnvelope, status_code=status.HTTP_201_CREATED)
async def create_product(
    payload: ProductCreate,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    data = payload.model_dump()
    data["organization_id"] = current_user.organization_id
    product = Product(**data)
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return {
        "success": True,
        "message": "Product created successfully.",
        "data": product,
        "errors": None,
    }


@router.patch("/products/{product_id}", response_model=ProductEnvelope)
async def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    product = await _get_org_record_or_404(
        db, Product, product_id, current_user.organization_id, "Product"
    )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(product, field, value)

    await db.commit()
    await db.refresh(product)
    return {
        "success": True,
        "message": "Product updated successfully.",
        "data": product,
        "errors": None,
    }


@router.delete("/products/{product_id}")
async def delete_product(
    product_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    product = await _get_org_record_or_404(
        db, Product, product_id, current_user.organization_id, "Product"
    )
    await db.delete(product)
    await db.commit()
    return {"success": True, "message": "Product deleted successfully."}


# --- Orders ---
@router.get("/orders", response_model=OrderListEnvelope)
async def list_orders(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    result = await db.execute(
        select(Order).where(Order.organization_id == current_user.organization_id)
    )
    orders = result.scalars().all()
    return {
        "success": True,
        "message": "Orders retrieved successfully.",
        "data": orders,
        "errors": None,
    }


@router.get("/orders/{order_id}", response_model=OrderEnvelope)
async def get_order(
    order_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    order = await _get_org_record_or_404(
        db, Order, order_id, current_user.organization_id, "Order"
    )
    return {
        "success": True,
        "message": "Order retrieved successfully.",
        "data": order,
        "errors": None,
    }


@router.post("/orders", response_model=OrderEnvelope, status_code=status.HTTP_201_CREATED)
async def create_order(
    payload: OrderCreate,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    data = payload.model_dump()
    data["organization_id"] = current_user.organization_id
    if data.get("customer_id"):
        await _get_org_record_or_404(
            db, Client, data["customer_id"], current_user.organization_id, "Customer"
        )
    order = Order(**data)
    db.add(order)
    await db.commit()
    await db.refresh(order)
    return {
        "success": True,
        "message": "Order created successfully.",
        "data": order,
        "errors": None,
    }


@router.patch("/orders/{order_id}", response_model=OrderEnvelope)
async def update_order(
    order_id: UUID,
    payload: OrderUpdate,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    order = await _get_org_record_or_404(
        db, Order, order_id, current_user.organization_id, "Order"
    )
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(order, field, value)

    await db.commit()
    await db.refresh(order)
    return {
        "success": True,
        "message": "Order updated successfully.",
        "data": order,
        "errors": None,
    }


@router.delete("/orders/{order_id}")
async def delete_order(
    order_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    order = await _get_org_record_or_404(
        db, Order, order_id, current_user.organization_id, "Order"
    )
    await db.delete(order)
    await db.commit()
    return {"success": True, "message": "Order deleted successfully."}


# --- Inventory ---
@router.get("/inventory", response_model=InventoryListEnvelope)
async def list_inventory(
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    result = await db.execute(
        select(Inventory).where(Inventory.organization_id == current_user.organization_id)
    )
    inventory = result.scalars().all()
    return {
        "success": True,
        "message": "Inventory retrieved successfully.",
        "data": inventory,
        "errors": None,
    }


@router.get("/inventory/{inventory_id}", response_model=InventoryEnvelope)
async def get_inventory(
    inventory_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    inventory = await _get_org_record_or_404(
        db, Inventory, inventory_id, current_user.organization_id, "Inventory"
    )
    return {
        "success": True,
        "message": "Inventory retrieved successfully.",
        "data": inventory,
        "errors": None,
    }


@router.post("/inventory", response_model=InventoryEnvelope, status_code=status.HTTP_201_CREATED)
async def create_inventory(
    payload: InventoryCreate,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    data = payload.model_dump()
    data["organization_id"] = current_user.organization_id
    await _get_org_record_or_404(
        db, Product, data["product_id"], current_user.organization_id, "Product"
    )
    inventory = Inventory(**data)
    db.add(inventory)
    await db.commit()
    await db.refresh(inventory)
    return {
        "success": True,
        "message": "Inventory created successfully.",
        "data": inventory,
        "errors": None,
    }


@router.patch("/inventory/{inventory_id}", response_model=InventoryEnvelope)
async def update_inventory(
    inventory_id: UUID,
    payload: InventoryUpdate,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    inventory = await _get_org_record_or_404(
        db, Inventory, inventory_id, current_user.organization_id, "Inventory"
    )
    updates = payload.model_dump(exclude_unset=True)
    if "quantity" in updates and updates["quantity"] is not None:
        inventory.last_restocked = datetime.now(timezone.utc)
    for field, value in updates.items():
        setattr(inventory, field, value)

    await db.commit()
    await db.refresh(inventory)
    return {
        "success": True,
        "message": "Inventory updated successfully.",
        "data": inventory,
        "errors": None,
    }


@router.delete("/inventory/{inventory_id}")
async def delete_inventory(
    inventory_id: UUID,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_active_user),
) -> dict:
    inventory = await _get_org_record_or_404(
        db, Inventory, inventory_id, current_user.organization_id, "Inventory"
    )
    await db.delete(inventory)
    await db.commit()
    return {"success": True, "message": "Inventory deleted successfully."}
