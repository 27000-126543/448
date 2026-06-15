import uuid
from typing import Optional, List, Dict, Any, Tuple
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.customs import CustomsDeclaration, CustomsReviewTask, HSCode, TradeAgreement
from app.models.order import Order
from app.schemas.customs import (
    CustomsDeclarationCreate,
    CustomsDeclarationUpdate,
    DocumentCheckResult,
)
from app.schemas.common import CustomsStatus, OrderStatus
from app.core.exceptions import ValidationException, CustomsLockException
from app.core.events import event_bus, EventMessage, EventType, EventRecipientType


def generate_declaration_no() -> str:
    now = datetime.now()
    prefix = "CUS" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


class CustomsService:

    @staticmethod
    async def create_declaration(
        db: AsyncSession,
        order: Order,
        declaration_data: CustomsDeclarationCreate,
    ) -> CustomsDeclaration:
        existing = await db.execute(
            select(CustomsDeclaration).where(CustomsDeclaration.order_id == order.id)
        )
        if existing.scalar_one_or_none():
            raise ValidationException(f"订单 {order.id} 已存在海关申报单")

        declaration = CustomsDeclaration(
            id=uuid.uuid4().hex,
            declaration_no=generate_declaration_no(),
            order_id=order.id,
            status=CustomsStatus.PENDING_SUBMISSION.value,
            is_locked=False,
            **declaration_data.model_dump(exclude_none=True),
        )

        if declaration.hs_code:
            hs_info = await CustomsService.validate_hs_code(
                db, declaration.hs_code, declaration.destination_country or ""
            )
            if hs_info:
                declaration.hs_code_name = hs_info.name

        db.add(declaration)

        order.status = OrderStatus.IN_CUSTOMS.value
        order.is_customs_required = True

        await db.commit()
        await db.refresh(declaration)

        await event_bus.publish(EventMessage(
            event_type=EventType.CUSTOMS_SUBMITTED,
            order_id=order.id,
            data={
                "declaration_id": declaration.id,
                "declaration_no": declaration.declaration_no,
                "order_id": order.id,
            },
            recipients=[EventRecipientType.CUSTOMS_OFFICER, EventRecipientType.SHIPPER],
        ))

        return declaration

    @staticmethod
    async def validate_hs_code(
        db: AsyncSession,
        hs_code: str,
        country: str,
    ) -> Optional[HSCode]:
        stmt = select(HSCode).where(
            HSCode.code == hs_code,
            HSCode.is_active == True,
        )
        result = await db.execute(stmt)
        hs_info = result.scalar_one_or_none()

        if not hs_info:
            raise ValidationException(f"HS编码 {hs_code} 无效或不存在")

        if hs_info.is_restricted:
            raise ValidationException(f"HS编码 {hs_code} 为受限商品，需要特殊审批")

        return hs_info

    @staticmethod
    def check_document_completeness(
        declaration: CustomsDeclaration,
        hs_code_info: Optional[HSCode],
    ) -> DocumentCheckResult:
        required_docs: List[str] = []
        if hs_code_info and hs_code_info.required_documents:
            required_docs = list(hs_code_info.required_documents)

        base_required = ["commercial_invoice", "packing_list", "bill_of_lading"]
        for doc in base_required:
            if doc not in required_docs:
                required_docs.append(doc)

        submitted = declaration.submitted_documents or []
        missing = [doc for doc in required_docs if doc not in submitted]

        risk_items: List[Dict[str, Any]] = []
        if hs_code_info and hs_code_info.is_restricted:
            risk_items.append({
                "type": "restricted_goods",
                "level": "high",
                "description": f"商品 {hs_code_info.name} 属于受限品类",
            })

        if declaration.declared_value and declaration.declared_value > 100000:
            risk_items.append({
                "type": "high_value",
                "level": "medium",
                "description": "申报价值超过10万，建议人工复核",
            })

        if missing:
            risk_items.append({
                "type": "missing_documents",
                "level": "high",
                "description": f"缺少 {len(missing)} 份必要单证",
            })

        is_complete = len(missing) == 0 and len([r for r in risk_items if r["level"] == "high"]) == 0

        return DocumentCheckResult(
            is_complete=is_complete,
            submitted_documents=list(submitted),
            missing_documents=missing,
            risk_items=risk_items,
        )

    @staticmethod
    async def apply_trade_agreement(
        db: AsyncSession,
        declaration: CustomsDeclaration,
        agreement_code: str,
    ) -> Dict[str, Any]:
        stmt = select(TradeAgreement).where(
            TradeAgreement.code == agreement_code,
            TradeAgreement.is_active == True,
        )
        result = await db.execute(stmt)
        agreement = result.scalar_one_or_none()

        if not agreement:
            raise ValidationException(f"贸易协定 {agreement_code} 不存在或已失效")

        countries = agreement.countries or []
        origin = declaration.origin_country or ""
        dest = declaration.destination_country or ""
        if origin not in countries and dest not in countries:
            raise ValidationException(f"当前贸易路线不适用 {agreement.name}")

        stmt_hs = select(HSCode).where(HSCode.code == declaration.hs_code)
        hs_result = await db.execute(stmt_hs)
        hs_info = hs_result.scalar_one_or_none()

        preferential_rates = agreement.preferential_rates or {}
        hs_rates = {}
        if hs_info and hs_info.trade_agreement_rates:
            hs_rates = hs_info.trade_agreement_rates or {}

        tariff_rate = hs_rates.get(agreement_code)
        if tariff_rate is None:
            tariff_rate = preferential_rates.get(declaration.hs_code or "")
        if tariff_rate is None:
            tariff_rate = hs_info.tariff_rate if hs_info else 0.1

        declared_value = declaration.declared_value or 0.0
        original_tariff = declared_value * (hs_info.tariff_rate if hs_info else 0.1)
        preferential_tariff = declared_value * tariff_rate
        tariff_saving = original_tariff - preferential_tariff

        vat_rate = hs_info.vat_rate if hs_info else 0.13
        vat_amount = (declared_value + preferential_tariff) * vat_rate

        declaration.trade_agreement = agreement.code
        declaration.tariff_amount = round(preferential_tariff, 2)
        declaration.vat_amount = round(vat_amount, 2)
        declaration.total_tax = round(preferential_tariff + vat_amount + (declaration.other_fees or 0), 2)

        await db.commit()
        await db.refresh(declaration)

        return {
            "agreement_code": agreement.code,
            "agreement_name": agreement.name,
            "original_tariff_rate": hs_info.tariff_rate if hs_info else 0.1,
            "preferential_tariff_rate": tariff_rate,
            "original_tariff_amount": round(original_tariff, 2),
            "preferential_tariff_amount": round(preferential_tariff, 2),
            "tariff_saving": round(tariff_saving, 2),
            "vat_amount": round(vat_amount, 2),
            "total_tax": declaration.total_tax,
        }

    @staticmethod
    async def mark_manual_review(
        db: AsyncSession,
        declaration_id: str,
        reason: str,
        missing_items: Optional[List[Dict[str, Any]]] = None,
        risk_items: Optional[List[Dict[str, Any]]] = None,
    ) -> Tuple[CustomsDeclaration, CustomsReviewTask]:
        stmt = select(CustomsDeclaration).where(CustomsDeclaration.id == declaration_id)
        result = await db.execute(stmt)
        declaration = result.scalar_one_or_none()

        if not declaration:
            raise ValidationException(f"海关申报单 {declaration_id} 不存在")

        declaration.status = CustomsStatus.MANUAL_REVIEW.value
        declaration.is_locked = True
        declaration.lock_reason = reason
        declaration.missing_documents = missing_items or []
        declaration.risk_items = risk_items or []
        declaration.review_start_time = datetime.utcnow()

        review_task = CustomsReviewTask(
            declaration_id=declaration.id,
            order_id=declaration.order_id,
            task_type="manual_review",
            risk_level="high" if risk_items else "medium",
            reason=reason,
            missing_items=missing_items or [],
            risk_details=risk_items or [],
            status="pending",
            priority=1,
        )
        db.add(review_task)

        await CustomsService.lock_transport(db, declaration.order_id, f"海关人工复核: {reason}")

        await db.commit()
        await db.refresh(declaration)
        await db.refresh(review_task)

        await event_bus.publish(EventMessage(
            event_type=EventType.CUSTOMS_REVIEW_REQUIRED,
            order_id=declaration.order_id,
            data={
                "declaration_id": declaration.id,
                "task_id": review_task.id,
                "reason": reason,
                "missing_items": missing_items or [],
                "risk_items": risk_items or [],
            },
            recipients=[EventRecipientType.CUSTOMS_OFFICER, EventRecipientType.DISPATCH_CENTER],
        ))

        return declaration, review_task

    @staticmethod
    async def clear_customs(
        db: AsyncSession,
        declaration_id: str,
        officer_id: Optional[int] = None,
        officer_name: Optional[str] = None,
        notes: Optional[str] = None,
    ) -> CustomsDeclaration:
        stmt = select(CustomsDeclaration).where(CustomsDeclaration.id == declaration_id)
        result = await db.execute(stmt)
        declaration = result.scalar_one_or_none()

        if not declaration:
            raise ValidationException(f"海关申报单 {declaration_id} 不存在")

        declaration.status = CustomsStatus.CLEARED.value
        declaration.is_locked = False
        declaration.lock_reason = None
        declaration.review_officer_id = officer_id
        declaration.review_officer_name = officer_name or "system"
        declaration.review_notes = notes
        declaration.review_result = "cleared"
        declaration.clearance_time = datetime.utcnow()
        declaration.document_check_passed = True

        order_stmt = select(Order).where(Order.id == declaration.order_id)
        order_result = await db.execute(order_stmt)
        order = order_result.scalar_one_or_none()
        if order:
            order.status = OrderStatus.CUSTOMS_CLEARED.value

        await CustomsService.unlock_transport(db, declaration.order_id)

        await db.commit()
        await db.refresh(declaration)

        await event_bus.publish(EventMessage(
            event_type=EventType.CUSTOMS_CLEARED,
            order_id=declaration.order_id,
            data={
                "declaration_id": declaration.id,
                "declaration_no": declaration.declaration_no,
                "clearance_time": declaration.clearance_time.isoformat() if declaration.clearance_time else None,
                "officer_name": officer_name,
            },
            recipients=[
                EventRecipientType.SHIPPER,
                EventRecipientType.CARRIER,
                EventRecipientType.DISPATCH_CENTER,
                EventRecipientType.CUSTOMS_OFFICER,
            ],
        ))

        return declaration

    @staticmethod
    async def lock_transport(
        db: AsyncSession,
        order_id: str,
        reason: str,
    ) -> None:
        stmt = select(Order).where(Order.id == order_id)
        result = await db.execute(stmt)
        order = result.scalar_one_or_none()

        if not order:
            raise ValidationException(f"订单 {order_id} 不存在")

        declaration_stmt = select(CustomsDeclaration).where(CustomsDeclaration.order_id == order_id)
        dec_result = await db.execute(declaration_stmt)
        declaration = dec_result.scalar_one_or_none()

        if declaration:
            declaration.is_locked = True
            declaration.lock_reason = reason
            declaration.status = CustomsStatus.LOCKED.value

        await event_bus.publish(EventMessage(
            event_type=EventType.CUSTOMS_LOCKED,
            order_id=order_id,
            data={
                "order_id": order_id,
                "reason": reason,
                "lock_time": datetime.utcnow().isoformat(),
            },
            recipients=[EventRecipientType.DISPATCH_CENTER, EventRecipientType.CARRIER],
        ))

    @staticmethod
    async def unlock_transport(
        db: AsyncSession,
        order_id: str,
    ) -> None:
        declaration_stmt = select(CustomsDeclaration).where(CustomsDeclaration.order_id == order_id)
        dec_result = await db.execute(declaration_stmt)
        declaration = dec_result.scalar_one_or_none()

        if declaration:
            declaration.is_locked = False
            declaration.lock_reason = None
