from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.notification_service import NotificationService

router = APIRouter(prefix="/notifications", tags=["通知推送"])


@router.get("", response_model=APIResponse)
async def get_user_notifications(
    user_id: int,
    unread_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    notifications, total = await NotificationService.get_user_notifications(
        db, user_id, unread_only, page, page_size
    )
    return success_response({
        "items": notifications,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.post("/{notification_id}/read", response_model=APIResponse)
async def mark_notification_read(
    notification_id: int,
    db: AsyncSession = Depends(get_db),
):
    notification = await NotificationService.mark_notification_read(db, notification_id)
    return success_response(notification, "已标记为已读")


@router.post("/users/{user_id}/read-all", response_model=APIResponse)
async def mark_all_notifications_read(
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import update
    from app.models.exception import Notification

    await db.execute(
        update(Notification)
        .where(Notification.recipient_id == user_id, Notification.is_read == False)
        .values(is_read=True, read_at=__import__("datetime").datetime.utcnow())
    )
    await db.commit()
    return success_response({"user_id": user_id}, "全部已标记为已读")


@router.post("/push/shipper", response_model=APIResponse)
async def push_to_shipper(
    order_id: str,
    event_type: str,
    title: str,
    content: str,
    data: Optional[dict] = None,
):
    result = await NotificationService.push_to_shipper(order_id, event_type, {"title": title, "content": content, **(data or {})})
    return success_response(result, "推送成功")


@router.post("/push/carrier", response_model=APIResponse)
async def push_to_carrier(
    order_id: str,
    event_type: str,
    title: str,
    content: str,
    data: Optional[dict] = None,
):
    result = await NotificationService.push_to_carrier(order_id, event_type, {"title": title, "content": content, **(data or {})})
    return success_response(result, "推送成功")


@router.post("/push/dispatch-center", response_model=APIResponse)
async def push_to_dispatch_center(
    order_id: str,
    event_type: str,
    title: str,
    content: str,
    data: Optional[dict] = None,
):
    result = await NotificationService.push_to_dispatch_center(order_id, event_type, {"title": title, "content": content, **(data or {})})
    return success_response(result, "推送成功")
