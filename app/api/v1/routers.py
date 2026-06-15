from fastapi import APIRouter

from app.api.v1.endpoints import (
    orders,
    dispatch,
    customs,
    exceptions,
    handover,
    settlement,
    reports,
    notifications,
    websocket,
)

api_router = APIRouter()

api_router.include_router(orders.router, prefix="/orders", tags=["订单管理"])
api_router.include_router(dispatch.router, prefix="/dispatch", tags=["调度管理"])
api_router.include_router(customs.router, prefix="/customs", tags=["通关管理"])
api_router.include_router(exceptions.router, prefix="/exceptions", tags=["异常管理"])
api_router.include_router(handover.router, prefix="/handover", tags=["交接管理"])
api_router.include_router(settlement.router, prefix="/settlement", tags=["结算管理"])
api_router.include_router(reports.router, prefix="/reports", tags=["报表管理"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["通知管理"])
api_router.include_router(websocket.router, prefix="/ws", tags=["WebSocket"])
