from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from sqlalchemy import select, and_, or_, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.transport import TransportResource, TransportSegment, Station
from app.schemas.dispatch import (
    SegmentResponse,
    ConflictDetail,
    ConflictResolutionResult,
)
from app.core.events import event_bus, EventMessage, EventType, EventRecipientType


class ConflictResolver:

    @staticmethod
    async def check_resource_conflict(
        db: AsyncSession,
        resource_id: str,
        start_time: datetime,
        end_time: datetime,
        exclude_segment_id: Optional[str] = None,
        exclude_plan_id: Optional[str] = None,
    ) -> List[ConflictDetail]:
        conflicts: List[ConflictDetail] = []

        if not resource_id:
            return conflicts

        stmt = select(TransportSegment).where(
            and_(
                TransportSegment.resource_id == resource_id,
                TransportSegment.status.notin_(["cancelled", "completed"]),
                or_(
                    and_(
                        TransportSegment.planned_departure_time < end_time,
                        TransportSegment.planned_arrival_time > start_time,
                    ),
                ),
            )
        )

        if exclude_segment_id:
            stmt = stmt.where(TransportSegment.id != exclude_segment_id)

        if exclude_plan_id:
            stmt = stmt.where(TransportSegment.plan_id != exclude_plan_id)

        result = await db.execute(stmt)
        conflicting_segments = list(result.scalars().all())

        for seg in conflicting_segments:
            overlap_start = max(start_time, seg.planned_departure_time)
            conflicts.append(ConflictDetail(
                conflict_type="resource_time_conflict",
                resource_id=resource_id,
                conflict_time=overlap_start,
                conflict_end_time=seg.planned_arrival_time,
                severity="high" if (seg.planned_arrival_time - seg.planned_departure_time).total_seconds() > 3600 * 6 else "medium",
                description=f"资源 {resource_id} 时间冲突: 与分段 {seg.id}({seg.planned_departure_time.strftime('%H:%M')}-{seg.planned_arrival_time.strftime('%H:%M')}) 在 {overlap_start.strftime('%H:%M')} 重叠",
            ))

        return conflicts

    @staticmethod
    async def check_station_capacity(
        db: AsyncSession,
        station_id: int,
        check_time: datetime,
        time_window_hours: int = 2,
        exclude_plan_id: Optional[str] = None,
    ) -> List[ConflictDetail]:
        conflicts: List[ConflictDetail] = []

        if not station_id:
            return conflicts

        station_stmt = select(Station).where(Station.id == station_id)
        station_result = await db.execute(station_stmt)
        station = station_result.scalar_one_or_none()

        if not station:
            return conflicts

        window_start = check_time - timedelta(hours=time_window_hours)
        window_end = check_time + timedelta(hours=time_window_hours)

        departure_stmt = select(func.count(TransportSegment.id)).where(
            and_(
                or_(
                    TransportSegment.origin_station_id == station_id,
                    TransportSegment.destination_station_id == station_id,
                ),
                TransportSegment.status.notin_(["cancelled", "completed"]),
                or_(
                    and_(
                        TransportSegment.planned_departure_time >= window_start,
                        TransportSegment.planned_departure_time <= window_end,
                    ),
                    and_(
                        TransportSegment.planned_arrival_time >= window_start,
                        TransportSegment.planned_arrival_time <= window_end,
                    ),
                ),
            )
        )

        if exclude_plan_id:
            departure_stmt = departure_stmt.where(TransportSegment.plan_id != exclude_plan_id)

        count_result = await db.execute(departure_stmt)
        operation_count = count_result.scalar() or 0

        capacity = station.capacity or 10
        if operation_count >= capacity:
            severity = "high" if operation_count >= capacity * 1.2 else "medium"
            conflicts.append(ConflictDetail(
                conflict_type="station_capacity_exceeded",
                station_id=station_id,
                conflict_time=check_time,
                severity=severity,
                description=f"站场 {station.name}({station_id}) 在 {check_time} 吞吐能力超限: 外部任务 {operation_count}/{capacity}",
            ))
        elif operation_count >= capacity * 0.8:
            conflicts.append(ConflictDetail(
                conflict_type="station_capacity_warning",
                station_id=station_id,
                conflict_time=check_time,
                severity="low",
                description=f"站场 {station.name}({station_id}) 在 {check_time} 吞吐接近上限: 外部任务 {operation_count}/{capacity}",
            ))

        return conflicts

    @staticmethod
    async def notify_conflict(
        order_id: str,
        conflict_details: List[ConflictDetail],
    ) -> None:
        if not conflict_details:
            return

        high_count = sum(1 for c in conflict_details if c.severity == "high")
        medium_count = sum(1 for c in conflict_details if c.severity == "medium")
        low_count = sum(1 for c in conflict_details if c.severity == "low")

        conflict_summaries = [
            {
                "type": c.conflict_type,
                "severity": c.severity,
                "description": c.description,
                "conflict_time": c.conflict_time.isoformat() if c.conflict_time else None,
                "resource_id": c.resource_id,
                "station_id": c.station_id,
            }
            for c in conflict_details
        ]

        event_data = {
            "order_id": order_id,
            "conflict_count": len(conflict_details),
            "high_count": high_count,
            "medium_count": medium_count,
            "low_count": low_count,
            "conflicts": conflict_summaries,
            "notification_time": datetime.utcnow().isoformat(),
        }

        await event_bus.publish(EventMessage(
            event_type=EventType.DISPATCH_CONFLICT_DETECTED,
            order_id=order_id,
            data=event_data,
            recipients=[
                EventRecipientType.DISPATCH_CENTER,
                EventRecipientType.CARRIER,
            ],
        ))

    @staticmethod
    async def resolve_schedule_conflicts(
        db: AsyncSession,
        segments: List[SegmentResponse],
        plan_id: Optional[str] = None,
    ) -> ConflictResolutionResult:
        all_conflicts: List[ConflictDetail] = []
        adjusted_segments: List[SegmentResponse] = list(segments)
        resolution_applied = False
        current_plan_segment_ids = {s.id for s in segments if s.id}

        for i, segment in enumerate(adjusted_segments):
            if segment.resource_id:
                resource_conflicts = await ConflictResolver.check_resource_conflict(
                    db=db,
                    resource_id=segment.resource_id,
                    start_time=segment.planned_departure_time,
                    end_time=segment.planned_arrival_time,
                    exclude_segment_id=segment.id,
                    exclude_plan_id=plan_id,
                )
                real_conflicts = []
                for rc in resource_conflicts:
                    if rc.resource_id and rc not in real_conflicts:
                        real_conflicts.append(rc)

                all_conflicts.extend(real_conflicts)

                if real_conflicts:
                    adjusted_segment = await ConflictResolver._adjust_segment_time(
                        segment=segment,
                        conflicts=real_conflicts,
                    )
                    if adjusted_segment:
                        adjusted_segments[i] = adjusted_segment
                        resolution_applied = True

            if segment.origin_station_id:
                station_conflicts = await ConflictResolver.check_station_capacity(
                    db=db,
                    station_id=segment.origin_station_id,
                    check_time=segment.planned_departure_time,
                    exclude_plan_id=plan_id,
                )
                for sc in station_conflicts:
                    if sc.severity == "high":
                        all_conflicts.append(sc)

            if segment.destination_station_id:
                station_conflicts = await ConflictResolver.check_station_capacity(
                    db=db,
                    station_id=segment.destination_station_id,
                    check_time=segment.planned_arrival_time,
                    exclude_plan_id=plan_id,
                )
                for sc in station_conflicts:
                    if sc.severity == "high":
                        all_conflicts.append(sc)

        if resolution_applied:
            adjusted_segments = ConflictResolver._rechain_segment_times(adjusted_segments)

        notes = None
        if all_conflicts:
            notes = f"检测到 {len(all_conflicts)} 个冲突，{'已自动调整时序' if resolution_applied else '需要人工干预'}"
        else:
            notes = "未检测到冲突"

        return ConflictResolutionResult(
            has_conflicts=len(all_conflicts) > 0,
            conflicts=all_conflicts,
            adjusted_segments=adjusted_segments,
            resolution_applied=resolution_applied,
            notes=notes,
        )

    @staticmethod
    async def _adjust_segment_time(
        segment: SegmentResponse,
        conflicts: List[ConflictDetail],
    ) -> Optional[SegmentResponse]:
        if not conflicts:
            return None

        latest_occupied_end = None
        for conflict in conflicts:
            if conflict.conflict_type == "resource_time_conflict":
                conflict_end = conflict.conflict_end_time or conflict.conflict_time
                if latest_occupied_end is None or conflict_end > latest_occupied_end:
                    latest_occupied_end = conflict_end

        if not latest_occupied_end:
            return None

        buffer_hours = 2
        new_departure = latest_occupied_end + timedelta(hours=buffer_hours)
        duration = (segment.planned_arrival_time - segment.planned_departure_time).total_seconds() / 3600
        new_arrival = new_departure + timedelta(hours=duration)

        adjusted = segment.model_copy(deep=True)
        adjusted.planned_departure_time = new_departure
        adjusted.planned_arrival_time = new_arrival

        if adjusted.extra_data is None:
            adjusted.extra_data = {}
        adjusted.extra_data["time_adjusted"] = True
        adjusted.extra_data["original_departure"] = segment.planned_departure_time.isoformat()
        adjusted.extra_data["original_arrival"] = segment.planned_arrival_time.isoformat()
        adjusted.extra_data["adjustment_reason"] = "resource_conflict"
        adjusted.extra_data["conflict_occupied_until"] = latest_occupied_end.isoformat()
        adjusted.extra_data["buffer_hours"] = buffer_hours
        adjusted.extra_data["delay_from_original"] = (new_departure - segment.planned_departure_time).total_seconds() / 3600

        return adjusted

    @staticmethod
    def _rechain_segment_times(segments: List[SegmentResponse]) -> List[SegmentResponse]:
        if len(segments) <= 1:
            return segments

        sorted_segments = sorted(segments, key=lambda s: s.segment_order)
        handover_buffer = timedelta(hours=2)

        for i in range(1, len(sorted_segments)):
            prev_segment = sorted_segments[i - 1]
            curr_segment = sorted_segments[i]

            min_departure = prev_segment.planned_arrival_time + handover_buffer
            if curr_segment.planned_departure_time < min_departure:
                duration = (curr_segment.planned_arrival_time - curr_segment.planned_departure_time).total_seconds() / 3600
                curr_segment.planned_departure_time = min_departure
                curr_segment.planned_arrival_time = min_departure + timedelta(hours=duration)

                if curr_segment.extra_data is None:
                    curr_segment.extra_data = {}
                curr_segment.extra_data["chain_adjusted"] = True

        return sorted_segments
