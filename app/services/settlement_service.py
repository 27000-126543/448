import uuid
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy import select, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.settlement import Settlement, SettlementItem, ContractRate
from app.models.order import Order
from app.models.transport import TransportSegment, TransportPlan
from app.schemas.common import SettlementStatus
from app.core.exceptions import ValidationException, SettlementException


def generate_settlement_no() -> str:
    now = datetime.now()
    prefix = "ST" + now.strftime("%Y%m%d")
    return prefix + uuid.uuid4().hex[:8].upper()


MODE_NAMES = {
    "road": "公路运输",
    "rail": "铁路运输",
    "water": "水路运输",
    "air": "航空运输",
}


class SettlementService:

    @staticmethod
    async def get_applicable_rate(
        db: AsyncSession,
        carrier_id: int,
        mode: str,
        origin: Optional[str] = None,
        destination: Optional[str] = None,
    ) -> Optional[ContractRate]:
        now = datetime.utcnow()
        conditions = [
            ContractRate.carrier_id == carrier_id,
            ContractRate.mode == mode,
            ContractRate.is_active == True,
        ]

        if origin and destination:
            conditions.append(
                and_(
                    ContractRate.route_origin == origin,
                    ContractRate.route_destination == destination,
                )
            )

        if origin and not destination:
            conditions.append(ContractRate.route_origin == origin)

        stmt = (
            select(ContractRate)
            .where(and_(*conditions))
            .order_by(
                ContractRate.route_origin.is_not(None).desc(),
                ContractRate.route_destination.is_not(None).desc(),
                ContractRate.created_at.desc(),
            )
        )
        result = await db.execute(stmt)
        rates = list(result.scalars().all())

        for rate in rates:
            if rate.effective_date and rate.effective_date > now:
                continue
            if rate.expiry_date and rate.expiry_date < now:
                continue
            return rate

        return None

    @staticmethod
    def calculate_segment_cost(
        segment: TransportSegment,
        rate: Optional[ContractRate],
    ) -> Dict[str, Any]:
        distance = segment.distance_km or 0
        weight = segment.assigned_weight or 0
        volume = segment.assigned_volume or 0

        cost = 0.0
        cost_breakdown: Dict[str, Any] = {}
        rate_applied = None

        if rate:
            rate_applied = rate.discount_rate or 1.0
            if rate.base_rate_per_km and distance > 0:
                km_cost = distance * rate.base_rate_per_km * rate_applied
                cost += km_cost
                cost_breakdown["base_rate_per_km"] = round(km_cost, 2)

            if rate.rate_per_ton and weight > 0:
                ton_cost = weight * rate.rate_per_ton * rate_applied
                cost += ton_cost
                cost_breakdown["rate_per_ton"] = round(ton_cost, 2)

            if rate.rate_per_cbm and volume > 0:
                cbm_cost = volume * rate.rate_per_cbm * rate_applied
                cost += cbm_cost
                cost_breakdown["rate_per_cbm"] = round(cbm_cost, 2)

            if rate.rate_per_package:
                pkg_cost = rate.rate_per_package * rate_applied
                cost += pkg_cost
                cost_breakdown["rate_per_package"] = round(pkg_cost, 2)

            if rate.minimum_charge and cost < rate.minimum_charge:
                cost = rate.minimum_charge
                cost_breakdown["minimum_charge_applied"] = True

        if cost == 0 and segment.cost:
            cost = segment.cost
            cost_breakdown["segment_planned_cost"] = round(cost, 2)

        cost = round(cost, 2)
        return {
            "amount": cost,
            "cost_breakdown": cost_breakdown,
            "rate_applied": rate_applied,
        }

    @staticmethod
    async def generate_settlement(
        db: AsyncSession,
        order_id: str,
    ) -> Settlement:
        order_result = await db.execute(select(Order).where(Order.id == order_id))
        order = order_result.scalar_one_or_none()
        if not order:
            raise ValidationException(f"订单 {order_id} 不存在")

        exist_result = await db.execute(
            select(Settlement).where(
                and_(
                    Settlement.order_id == order_id,
                    Settlement.status.in_([
                        SettlementStatus.PENDING.value,
                        SettlementStatus.GENERATED.value,
                        SettlementStatus.CONFIRMED.value,
                    ]),
                )
            )
        )
        existing = exist_result.scalar_one_or_none()
        if existing:
            raise SettlementException(
                f"订单 {order_id} 已存在结算单 {existing.settlement_no}，状态: {existing.status}"
            )

        segments_stmt = (
            select(TransportSegment)
            .where(TransportSegment.order_id == order_id)
            .order_by(TransportSegment.segment_order)
        )
        seg_result = await db.execute(segments_stmt)
        segments = list(seg_result.scalars().all())

        if not segments:
            raise SettlementException(f"订单 {order_id} 无运输分段信息，无法生成结算单")

        settlement_items: List[SettlementItem] = []
        total_amount = 0.0
        segment_costs: List[float] = []

        for segment in segments:
            rate = None
            if segment.carrier_id:
                rate = await SettlementService.get_applicable_rate(
                    db=db,
                    carrier_id=segment.carrier_id,
                    mode=segment.mode,
                    origin=segment.origin_city,
                    destination=segment.destination_city,
                )

            cost_result = SettlementService.calculate_segment_cost(segment, rate)
            seg_cost = cost_result["amount"]
            segment_costs.append(seg_cost)

        total_segment_cost = sum(segment_costs)

        for idx, segment in enumerate(segments):
            seg_cost = segment_costs[idx]
            percentage = 0.0
            if total_segment_cost > 0:
                percentage = round((seg_cost / total_segment_cost) * 100, 2)

            mode_name = MODE_NAMES.get(segment.mode, segment.mode)
            description = (
                f"{mode_name} "
                f"{segment.origin_city or ''} → {segment.destination_city or ''}"
            )

            rate = None
            if segment.carrier_id:
                rate = await SettlementService.get_applicable_rate(
                    db=db,
                    carrier_id=segment.carrier_id,
                    mode=segment.mode,
                    origin=segment.origin_city,
                    destination=segment.destination_city,
                )
            cost_result = SettlementService.calculate_segment_cost(segment, rate)

            item = SettlementItem(
                segment_id=segment.id,
                carrier_id=segment.carrier_id,
                carrier_name=segment.carrier_name,
                mode=segment.mode,
                item_type="transport",
                description=description,
                distance_km=segment.distance_km,
                weight=segment.assigned_weight,
                volume=segment.assigned_volume,
                unit_price=round(seg_cost, 2),
                quantity=1,
                unit="次",
                amount=seg_cost,
                percentage=percentage,
                rate_applied=cost_result.get("rate_applied"),
            )
            settlement_items.append(item)
            total_amount += seg_cost

        discount_amount = 0.0
        tax_rate = 0.06
        tax_amount = round(total_amount * tax_rate, 2)
        final_amount = round(total_amount - discount_amount + tax_amount, 2)

        settlement = Settlement(
            id=uuid.uuid4().hex,
            settlement_no=generate_settlement_no(),
            order_id=order_id,
            shipper_id=order.shipper_id,
            shipper_name=order.shipper_name,
            total_amount=round(total_amount, 2),
            currency="CNY",
            discount_amount=discount_amount,
            tax_amount=tax_amount,
            final_amount=final_amount,
            status=SettlementStatus.GENERATED.value,
            confirmation_deadline=datetime.utcnow() + timedelta(days=7),
            items=settlement_items,
        )

        db.add(settlement)
        await db.commit()
        await db.refresh(settlement)

        return settlement

    @staticmethod
    async def confirm_settlement(
        db: AsyncSession,
        settlement_id: str,
        confirmer_id: int,
    ) -> Settlement:
        result = await db.execute(select(Settlement).where(Settlement.id == settlement_id))
        settlement = result.scalar_one_or_none()
        if not settlement:
            raise ValidationException(f"结算单 {settlement_id} 不存在")

        if settlement.status == SettlementStatus.CONFIRMED.value:
            return settlement

        if settlement.status not in (
            SettlementStatus.GENERATED.value,
            SettlementStatus.DISPUTED.value,
        ):
            raise SettlementException(
                f"结算单 {settlement_id} 状态为 {settlement.status}，无法确认"
            )

        settlement.status = SettlementStatus.CONFIRMED.value
        settlement.confirmed_at = datetime.utcnow()
        settlement.confirmed_by = confirmer_id

        await db.commit()
        await db.refresh(settlement)

        return settlement

    @staticmethod
    async def submit_dispute(
        db: AsyncSession,
        settlement_id: str,
        item_id: Optional[int],
        dispute_reason: str,
    ) -> Settlement:
        result = await db.execute(select(Settlement).where(Settlement.id == settlement_id))
        settlement = result.scalar_one_or_none()
        if not settlement:
            raise ValidationException(f"结算单 {settlement_id} 不存在")

        if settlement.status not in (
            SettlementStatus.GENERATED.value,
            SettlementStatus.CONFIRMED.value,
        ):
            raise SettlementException(
                f"结算单 {settlement_id} 状态为 {settlement.status}，无法提交争议"
            )

        if item_id:
            items_stmt = select(SettlementItem).where(
                and_(
                    SettlementItem.settlement_id == settlement_id,
                    SettlementItem.id == item_id,
                )
            )
            item_result = await db.execute(items_stmt)
            item = item_result.scalar_one_or_none()
            if not item:
                raise ValidationException(f"结算明细 {item_id} 不存在")

            item.is_disputed = True
            item.dispute_reason = dispute_reason
        else:
            settlement.dispute_reason = dispute_reason

        settlement.status = SettlementStatus.DISPUTED.value
        settlement.disputed_at = datetime.utcnow()

        await db.commit()
        await db.refresh(settlement)

        return settlement

    @staticmethod
    async def resolve_dispute(
        db: AsyncSession,
        settlement_id: str,
        resolution: str,
    ) -> Settlement:
        result = await db.execute(select(Settlement).where(Settlement.id == settlement_id))
        settlement = result.scalar_one_or_none()
        if not settlement:
            raise ValidationException(f"结算单 {settlement_id} 不存在")

        if settlement.status != SettlementStatus.DISPUTED.value:
            raise SettlementException(
                f"结算单 {settlement_id} 状态为 {settlement.status}，无待解决争议"
            )

        settlement.dispute_resolution = resolution
        settlement.dispute_resolved_at = datetime.utcnow()
        settlement.status = SettlementStatus.CONFIRMED.value

        items_stmt = select(SettlementItem).where(
            SettlementItem.settlement_id == settlement_id
        )
        items_result = await db.execute(items_stmt)
        items = list(items_result.scalars().all())
        for item in items:
            if item.is_disputed:
                item.is_disputed = False

        await db.commit()
        await db.refresh(settlement)

        return settlement
