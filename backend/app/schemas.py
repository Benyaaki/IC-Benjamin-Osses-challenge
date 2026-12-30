from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr

DocumentStatus = Literal["pending", "approved", "rejected", "expired"]
ReviewDecisionStatus = Literal["approved", "rejected"]


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class UserResponse(BaseModel):
    id: str
    email: EmailStr
    name: str
    role: Literal["admin", "reviewer"]
    assigned_subcontractors_count: int


class MessageResponse(BaseModel):
    message: str


class SubcontractorResponse(BaseModel):
    id: str
    name: str
    rut: str


class DocumentItem(BaseModel):
    folio: int
    type: str
    due_date: str
    status: DocumentStatus
    subcontractor_id: str
    subcontractor_name: str
    subcontractor_rut: str
    updated_at: datetime | None = None
    updated_by: str | None = None


class PaginatedDocumentsResponse(BaseModel):
    items: list[DocumentItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class TopSubcontractorIssue(BaseModel):
    subcontractor_id: str
    name: str
    rut: str
    issues_count: int
    expired_count: int
    rejected_count: int


class DocumentsSummaryResponse(BaseModel):
    total_documents: int
    pending_documents: int
    top_subcontractors_with_issues: list[TopSubcontractorIssue]


class UpdateDocumentStatusRequest(BaseModel):
    status: ReviewDecisionStatus
