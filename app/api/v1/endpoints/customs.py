from typing import Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.schemas.common import APIResponse, success_response
from app.services.customs_service import CustomsService
from app.services.order_service import OrderService

router = APIRouter(prefix="/customs", tags=["海关通关"])


@router.post("/declarations", response_model=APIResponse)
async def create_customs_declaration(
    order_id: str,
    declaration_data: dict,
    db: AsyncSession = Depends(get_db),
):
    from app.schemas.customs import CustomsDeclarationCreate
    order = await OrderService.get_order(db, order_id)
    data = CustomsDeclarationCreate(**declaration_data)
    declaration = await CustomsService.create_declaration(db, order, data)
    return success_response(declaration, "海关申报创建成功")


@router.get("/declarations/{declaration_id}", response_model=APIResponse)
async def get_customs_declaration(
    declaration_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.customs import CustomsDeclaration

    result = await db.execute(select(CustomsDeclaration).where(CustomsDeclaration.id == declaration_id))
    declaration = result.scalar_one_or_none()
    if not declaration:
        return APIResponse(code=404, message="海关申报不存在")
    return success_response(declaration)


@router.get("/declarations", response_model=APIResponse)
async def list_customs_declarations(
    order_id: Optional[str] = None,
    status: Optional[str] = None,
    hs_code: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, and_
    from app.models.customs import CustomsDeclaration

    stmt = select(CustomsDeclaration)
    conditions = []
    if order_id:
        conditions.append(CustomsDeclaration.order_id == order_id)
    if status:
        conditions.append(CustomsDeclaration.status == status)
    if hs_code:
        conditions.append(CustomsDeclaration.hs_code == hs_code)
    if conditions:
        stmt = stmt.where(and_(*conditions))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.order_by(CustomsDeclaration.created_at.desc())
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(stmt)
    declarations = list(result.scalars().all())

    return success_response({
        "items": declarations,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.post("/declarations/{declaration_id}/check-documents", response_model=APIResponse)
async def check_customs_documents(
    declaration_id: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.customs import CustomsDeclaration, HSCode

    result = await db.execute(select(CustomsDeclaration).where(CustomsDeclaration.id == declaration_id))
    declaration = result.scalar_one_or_none()
    if not declaration:
        return APIResponse(code=404, message="海关申报不存在")

    hs_code_info = None
    if declaration.hs_code:
        hs_result = await db.execute(select(HSCode).where(HSCode.code == declaration.hs_code))
        hs_code_info = hs_result.scalar_one_or_none()

    check_result = CustomsService.check_document_completeness(declaration, hs_code_info)
    return success_response(check_result)


@router.post("/declarations/{declaration_id}/manual-review", response_model=APIResponse)
async def mark_manual_review(
    declaration_id: str,
    reason: str,
    missing_items: Optional[list] = None,
    risk_items: Optional[list] = None,
    db: AsyncSession = Depends(get_db),
):
    result = await CustomsService.mark_manual_review(
        db, declaration_id, reason, missing_items or [], risk_items or []
    )
    return success_response(result, "已标记人工复核")


@router.post("/declarations/{declaration_id}/clear", response_model=APIResponse)
async def clear_customs(
    declaration_id: str,
    officer_id: int,
    notes: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
):
    declaration = await CustomsService.clear_customs(db, declaration_id, officer_id, notes)
    return success_response(declaration, "通关放行成功")


@router.get("/hs-codes", response_model=APIResponse)
async def search_hs_codes(
    keyword: Optional[str] = None,
    code: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select, func, or_
    from app.models.customs import HSCode

    stmt = select(HSCode).where(HSCode.is_active == True)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(or_(HSCode.name.ilike(like), HSCode.description.ilike(like)))
    if code:
        stmt = stmt.where(HSCode.code.startswith(code))

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar()

    stmt = stmt.limit(page_size).offset((page - 1) * page_size)
    result = await db.execute(stmt)
    codes = list(result.scalars().all())

    return success_response({
        "items": codes,
        "total": total,
        "page": page,
        "page_size": page_size,
    })


@router.post("/trade-agreements/apply", response_model=APIResponse)
async def apply_trade_agreement(
    declaration_id: str,
    agreement_code: str,
    db: AsyncSession = Depends(get_db),
):
    from sqlalchemy import select
    from app.models.customs import CustomsDeclaration

    result = await db.execute(select(CustomsDeclaration).where(CustomsDeclaration.id == declaration_id))
    declaration = result.scalar_one_or_none()
    if not declaration:
        return APIResponse(code=404, message="海关申报不存在")

    agreement_result = await CustomsService.apply_trade_agreement(db, declaration, agreement_code)
    return success_response(agreement_result)
