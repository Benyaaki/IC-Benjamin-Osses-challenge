export type DocumentStatus = "pending" | "approved" | "rejected" | "expired";
export type ReviewDecisionStatus = "approved" | "rejected";

export interface User {
  id: string;
  email: string;
  name: string;
  role: "admin" | "reviewer";
  assigned_subcontractors_count: number;
}

export interface Subcontractor {
  id: string;
  name: string;
  rut: string;
}

export interface DocumentItem {
  folio: number;
  type: string;
  due_date: string;
  status: DocumentStatus;
  subcontractor_id: string;
  subcontractor_name: string;
  subcontractor_rut: string;
  updated_at?: string | null;
  updated_by?: string | null;
}

export interface PaginatedDocuments {
  items: DocumentItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface TopSubcontractorIssue {
  subcontractor_id: string;
  name: string;
  rut: string;
  issues_count: number;
  expired_count: number;
  rejected_count: number;
}

export interface DocumentsSummary {
  total_documents: number;
  pending_documents: number;
  top_subcontractors_with_issues: TopSubcontractorIssue[];
}
