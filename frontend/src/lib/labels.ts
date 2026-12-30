import type { DocumentStatus } from "./types";

export const STATUS_META: Record<
  DocumentStatus,
  { label: string; badgeClass: string; dotClass: string }
> = {
  pending: {
    label: "Pendiente",
    badgeClass: "bg-amber-50 text-amber-800 ring-1 ring-inset ring-amber-600/20",
    dotClass: "bg-amber-500",
  },
  approved: {
    label: "Aprobado",
    badgeClass: "bg-emerald-50 text-emerald-800 ring-1 ring-inset ring-emerald-600/20",
    dotClass: "bg-emerald-500",
  },
  rejected: {
    label: "Rechazado",
    badgeClass: "bg-rose-50 text-rose-800 ring-1 ring-inset ring-rose-600/20",
    dotClass: "bg-rose-500",
  },
  expired: {
    label: "Vencido",
    badgeClass: "bg-slate-100 text-slate-700 ring-1 ring-inset ring-slate-500/20",
    dotClass: "bg-slate-500",
  },
};

export const DOC_TYPE_LABELS: Record<string, string> = {
  F30: "Certificado F30",
  "F30-1": "Certificado F30-1",
  employment_contract: "Contrato de trabajo",
  payslip: "Liquidación de sueldo",
  mutual_certificate: "Certificado de mutual",
};

export function formatDocType(type: string): string {
  return DOC_TYPE_LABELS[type] ?? type;
}

export function formatDate(isoDate: string): string {
  if (!isoDate) return "-";
  const [y, m, d] = isoDate.slice(0, 10).split("-");
  if (!y || !m || !d) return isoDate;
  return `${d}/${m}/${y}`;
}
