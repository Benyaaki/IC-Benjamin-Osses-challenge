"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useParams, useRouter, useSearchParams } from "next/navigation";
import axios from "axios";
import {
  ArrowLeft,
  Building2,
  Calendar,
  Check,
  FileText,
  Hash,
  Loader2,
  ShieldCheck,
  UserCheck,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatDate, formatDocType } from "@/lib/labels";
import type { DocumentItem, ReviewDecisionStatus } from "@/lib/types";
import { StatusBadge } from "@/components/StatusBadge";

function DocumentDetailContent() {
  const params = useParams<{ folio: string }>();
  const searchParams = useSearchParams();
  const router = useRouter();

  const folio = params.folio;
  const returnTo = searchParams.get("returnTo");
  const backHref = returnTo ? `/?${returnTo}` : "/";

  const [doc, setDoc] = useState<DocumentItem | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [updating, setUpdating] = useState(false);
  const [feedback, setFeedback] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setNotFound(false);
      try {
        const res = await api.get<DocumentItem>(`/documents/${folio}`);
        if (active) setDoc(res.data);
      } catch (err) {
        if (!active) return;
        if (axios.isAxiosError(err) && err.response?.status === 404) {
          setNotFound(true);
        } else if (axios.isAxiosError(err) && err.response?.status === 401) {
          router.replace("/login");
        }
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [folio, router]);

  async function handleStatusChange(newStatus: ReviewDecisionStatus) {
    if (!doc) return;
    setUpdating(true);
    setFeedback(null);
    try {
      const res = await api.patch<DocumentItem>(
        `/documents/${doc.folio}/status`,
        { status: newStatus }
      );
      setDoc(res.data);
      setFeedback(
        newStatus === "approved"
          ? "Documento aprobado correctamente."
          : "Documento rechazado correctamente."
      );
    } catch {
      setFeedback("Ocurrió un error al actualizar el estado.");
    } finally {
      setUpdating(false);
    }
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-4xl items-center justify-between px-4 py-3 sm:px-6">
          <Link
            href={backHref}
            className="inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 transition hover:text-slate-900"
          >
            <ArrowLeft className="h-4 w-4" />
            Volver al listado
          </Link>
          <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
            <ShieldCheck className="h-4 w-4" />
            Trac Compliance
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 py-8 sm:px-6">
        {loading ? (
          <div className="flex items-center justify-center py-20 text-sm text-slate-500">
            <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            Cargando documento...
          </div>
        ) : notFound || !doc ? (
          <div className="rounded-2xl border border-slate-200 bg-white p-10 text-center shadow-xs">
            <h1 className="text-lg font-semibold text-slate-900">
              Documento no encontrado
            </h1>
            <p className="mt-2 text-sm text-slate-500">
              El folio #{folio} no existe o no pertenece a tu cartera asignada.
            </p>
            <Link
              href={backHref}
              className="mt-6 inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
            >
              <ArrowLeft className="h-4 w-4" />
              Volver al listado
            </Link>
          </div>
        ) : (
          <div className="rounded-2xl border border-slate-200 bg-white shadow-xs">
            <div className="flex flex-col gap-4 border-b border-slate-200 p-6 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <div className="flex items-center gap-3">
                  <h1 className="text-2xl font-semibold tracking-tight text-slate-900">
                    Documento #{doc.folio}
                  </h1>
                  <StatusBadge status={doc.status} />
                </div>
                <p className="mt-1 text-sm text-slate-500">
                  {formatDocType(doc.type)}
                </p>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={updating || doc.status === "approved"}
                  onClick={() => handleStatusChange("approved")}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-emerald-700 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <Check className="h-4 w-4" />
                  Aprobar
                </button>
                <button
                  type="button"
                  disabled={updating || doc.status === "rejected"}
                  onClick={() => handleStatusChange("rejected")}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-rose-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-rose-700 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <X className="h-4 w-4" />
                  Rechazar
                </button>
              </div>
            </div>

            {feedback && (
              <div className="border-b border-slate-200 bg-slate-50 px-6 py-3 text-sm text-slate-700">
                {feedback}
              </div>
            )}

            <dl className="grid grid-cols-1 gap-6 p-6 sm:grid-cols-2">
              <div className="flex items-start gap-3">
                <Hash className="mt-0.5 h-4 w-4 text-slate-400" />
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Folio
                  </dt>
                  <dd className="mt-1 font-mono text-sm font-semibold text-slate-900">
                    #{doc.folio}
                  </dd>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <FileText className="mt-0.5 h-4 w-4 text-slate-400" />
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Tipo de documento
                  </dt>
                  <dd className="mt-1 text-sm font-medium text-slate-900">
                    {formatDocType(doc.type)}{" "}
                    <span className="font-mono text-xs text-slate-400">
                      ({doc.type})
                    </span>
                  </dd>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <Building2 className="mt-0.5 h-4 w-4 text-slate-400" />
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Subcontratista
                  </dt>
                  <dd className="mt-1 text-sm font-medium text-slate-900">
                    {doc.subcontractor_name}
                  </dd>
                  <dd className="mt-0.5 font-mono text-xs text-slate-500">
                    RUT {doc.subcontractor_rut} · ID {doc.subcontractor_id}
                  </dd>
                </div>
              </div>

              <div className="flex items-start gap-3">
                <Calendar className="mt-0.5 h-4 w-4 text-slate-400" />
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                    Fecha de vencimiento
                  </dt>
                  <dd className="mt-1 text-sm font-medium text-slate-900">
                    {formatDate(doc.due_date)}
                  </dd>
                </div>
              </div>

              {doc.updated_by && (
                <div className="flex items-start gap-3 sm:col-span-2">
                  <UserCheck className="mt-0.5 h-4 w-4 text-slate-400" />
                  <div>
                    <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">
                      Última revisión
                    </dt>
                    <dd className="mt-1 text-sm text-slate-700">
                      Actualizado por <strong>{doc.updated_by}</strong>
                      {doc.updated_at
                        ? ` el ${new Date(doc.updated_at).toLocaleString("es-CL")}`
                        : ""}
                    </dd>
                  </div>
                </div>
              )}
            </dl>
          </div>
        )}
      </main>
    </div>
  );
}

export default function DocumentDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
          Cargando documento...
        </div>
      }
    >
      <DocumentDetailContent />
    </Suspense>
  );
}
