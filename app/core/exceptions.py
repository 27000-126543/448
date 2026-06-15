from typing import Any, Dict, Optional
from fastapi import HTTPException, status


class LogisticsException(Exception):
    def __init__(self, message: str, code: int = 400, data: Optional[Dict[str, Any]] = None):
        self.message = message
        self.code = code
        self.data = data or {}
        super().__init__(message)


class OrderNotFoundException(LogisticsException):
    def __init__(self, order_id: str):
        super().__init__(f"订单 {order_id} 不存在", code=404)


class ResourceNotAvailableException(LogisticsException):
    def __init__(self, resource_id: str, resource_type: str):
        super().__init__(f"{resource_type}资源 {resource_id} 当前不可用", code=409)


class DispatchConflictException(LogisticsException):
    def __init__(self, message: str = "运输计划存在冲突"):
        super().__init__(message, code=409)


class CustomsLockException(LogisticsException):
    def __init__(self, order_id: str):
        super().__init__(f"订单 {order_id} 因海关通关未完成已锁定", code=423)


class ValidationException(LogisticsException):
    def __init__(self, message: str, errors: Optional[Dict[str, Any]] = None):
        super().__init__(message, code=400, data=errors or {})


class SettlementException(LogisticsException):
    def __init__(self, message: str):
        super().__init__(message, code=400)


class NotificationException(LogisticsException):
    def __init__(self, message: str):
        super().__init__(message, code=500)


class UnauthorizedException(HTTPException):
    def __init__(self, detail: str = "未授权访问"):
        super().__init__(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=detail,
            headers={"WWW-Authenticate": "Bearer"},
        )


class ForbiddenException(HTTPException):
    def __init__(self, detail: str = "无权限执行此操作"):
        super().__init__(status_code=status.HTTP_403_FORBIDDEN, detail=detail)
