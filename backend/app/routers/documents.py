import math
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pymongo.asynchronous.database import AsyncDatabase

from app.deps import get_current_user, get_db
from app.schemas import (
    DocumentItem,
    DocumentStatus,
    DocumentsSummaryResponse,
    PaginatedDocumentsResponse,
    SubcontractorResponse,
    TopSubcontractorIssue,
    UpdateDocumentStatusRequest,
)

router = APIRouter(tags=["documents"])


def _build_scope_filter(
    user: dict[str, Any],
    *,
    subcontractor_id: str | None = None,
    doc_status: DocumentStatus | None = None,
) -> dict[str, Any]:
    """
    Construye el filtro de MongoDB forzando siempre el alcance del perfil en el servidor.
    - Admin: ve todos los documentos (y puede filtrar libremente por subcontractor_id).
    - Revisor: solo puede ver documentos de su cartera assigned_subcontractor_ids.
    """
    query: dict[str, Any] = {}

    if user["role"] == "reviewer":
        allowed = user.get("assigned_subcontractor_ids", [])
        if subcontractor_id:
            # Si el Revisor intenta filtrar por un subcontratista fuera de su cartera,
            # devolvemos un filtro imposible para garantizar 0 resultados.
            if subcontractor_id not in allowed:
                query["subcontractor_id"] = {"$in": []}
            else:
                query["subcontractor_id"] = subcontractor_id
        else:
            query["subcontractor_id"] = {"$in": allowed}
    else:
        if subcontractor_id:
            query["subcontractor_id"] = subcontractor_id

    if doc_status:
        query["status"] = doc_status

    return query


@router.get("/subcontractors", response_model=list[SubcontractorResponse])
async def list_subcontractors(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
) -> list[SubcontractorResponse]:
    query: dict[str, Any] = {}
    if current_user["role"] == "reviewer":
        query["id"] = {"$in": current_user.get("assigned_subcontractor_ids", [])}

    cursor = db.subcontractors.find(
        query,
        {"_id": 0, "id": 1, "name": 1, "rut": 1},
    ).sort("name", 1)

    docs = await cursor.to_list(length=None)
    return [SubcontractorResponse(**d) for d in docs]


@router.get("/documents/summary", response_model=DocumentsSummaryResponse)
async def get_documents_summary(
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
) -> DocumentsSummaryResponse:
    base_match = _build_scope_filter(current_user)

    pipeline = [
        {"$match": base_match},
        {
            "$facet": {
                "total": [{"$count": "count"}],
                "pending": [
                    {"$match": {"status": "pending"}},
                    {"$count": "count"},
                ],
                "top_issues": [
                    {"$match": {"status": {"$in": ["expired", "rejected"]}}},
                    {
                        "$group": {
                            "_id": "$subcontractor_id",
                            "issues_count": {"$sum": 1},
                            "expired_count": {
                                "$sum": {
                                    "$cond": [{"$eq": ["$status", "expired"]}, 1, 0]
                                }
                            },
                            "rejected_count": {
                                "$sum": {
                                    "$cond": [{"$eq": ["$status", "rejected"]}, 1, 0]
                                }
                            },
                        }
                    },
                    {"$sort": {"issues_count": -1, "_id": 1}},
                    {"$limit": 5},
                    {
                        "$lookup": {
                            "from": "subcontractors",
                            "localField": "_id",
                            "foreignField": "id",
                            "as": "sub",
                        }
                    },
                    {"$unwind": "$sub"},
                    {
                        "$project": {
                            "_id": 0,
                            "subcontractor_id": "$_id",
                            "name": "$sub.name",
                            "rut": "$sub.rut",
                            "issues_count": 1,
                            "expired_count": 1,
                            "rejected_count": 1,
                        }
                    },
                ],
            }
        },
    ]

    cursor = await db.documents.aggregate(pipeline)
    results = await cursor.to_list(length=1)
    facet = results[0] if results else {}

    total_docs = facet.get("total", [{}])[0].get("count", 0) if facet.get("total") else 0
    pending_docs = (
        facet.get("pending", [{}])[0].get("count", 0) if facet.get("pending") else 0
    )
    top_issues = [
        TopSubcontractorIssue(**row) for row in facet.get("top_issues", [])
    ]

    return DocumentsSummaryResponse(
        total_documents=total_docs,
        pending_documents=pending_docs,
        top_subcontractors_with_issues=top_issues,
    )


@router.get("/documents", response_model=PaginatedDocumentsResponse)
async def list_documents(
    status_filter: DocumentStatus | None = Query(default=None, alias="status"),
    subcontractor_id: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
) -> PaginatedDocumentsResponse:
    match_filter = _build_scope_filter(
        current_user,
        subcontractor_id=subcontractor_id,
        doc_status=status_filter,
    )
    skip = (page - 1) * page_size

    # Hacemos $lookup DESPUÉS de $sort + $skip + $limit para enriquecer
    # únicamente los documentos de la página actual (ej. 20), no los 5.200.
    pipeline = [
        {"$match": match_filter},
        {
            "$facet": {
                "total": [{"$count": "count"}],
                "items": [
                    {"$sort": {"folio": 1}},
                    {"$skip": skip},
                    {"$limit": page_size},
                    {
                        "$lookup": {
                            "from": "subcontractors",
                            "localField": "subcontractor_id",
                            "foreignField": "id",
                            "as": "sub",
                        }
                    },
                    {"$unwind": "$sub"},
                    {
                        "$project": {
                            "_id": 0,
                            "folio": 1,
                            "type": 1,
                            "due_date": 1,
                            "status": 1,
                            "subcontractor_id": 1,
                            "subcontractor_name": "$sub.name",
                            "subcontractor_rut": "$sub.rut",
                            "updated_at": 1,
                            "updated_by": 1,
                        }
                    },
                ],
            }
        },
    ]

    cursor = await db.documents.aggregate(pipeline)
    results = await cursor.to_list(length=1)
    facet = results[0] if results else {}

    total = facet.get("total", [{}])[0].get("count", 0) if facet.get("total") else 0
    items = [DocumentItem(**doc) for doc in facet.get("items", [])]
    total_pages = max(1, math.ceil(total / page_size)) if total > 0 else 0

    return PaginatedDocumentsResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def _get_enriched_document_or_404(
    db: AsyncDatabase,
    *,
    folio: int,
    user: dict[str, Any],
) -> DocumentItem:
    match_filter = _build_scope_filter(user)
    match_filter["folio"] = folio

    pipeline = [
        {"$match": match_filter},
        {"$limit": 1},
        {
            "$lookup": {
                "from": "subcontractors",
                "localField": "subcontractor_id",
                "foreignField": "id",
                "as": "sub",
            }
        },
        {"$unwind": "$sub"},
        {
            "$project": {
                "_id": 0,
                "folio": 1,
                "type": 1,
                "due_date": 1,
                "status": 1,
                "subcontractor_id": 1,
                "subcontractor_name": "$sub.name",
                "subcontractor_rut": "$sub.rut",
                "updated_at": 1,
                "updated_by": 1,
            }
        },
    ]

    cursor = await db.documents.aggregate(pipeline)
    results = await cursor.to_list(length=1)
    if not results:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento no encontrado",
        )
    return DocumentItem(**results[0])


@router.get("/documents/{folio}", response_model=DocumentItem)
async def get_document_detail(
    folio: int,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
) -> DocumentItem:
    return await _get_enriched_document_or_404(db, folio=folio, user=current_user)


@router.patch("/documents/{folio}/status", response_model=DocumentItem)
async def update_document_status(
    folio: int,
    body: UpdateDocumentStatusRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
    db: AsyncDatabase = Depends(get_db),
) -> DocumentItem:
    match_filter = _build_scope_filter(current_user)
    match_filter["folio"] = folio

    now = datetime.now(timezone.utc)
    result = await db.documents.update_one(
        match_filter,
        {
            "$set": {
                "status": body.status,
                "updated_at": now,
                "updated_by": current_user["email"],
            }
        },
    )

    if result.matched_count == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Documento no encontrado",
        )

    return await _get_enriched_document_or_404(db, folio=folio, user=current_user)
