"use client";

import { Suspense, useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Check,
  ChevronLeft,
  ChevronRight,
  Clock,
  FileText,
  Filter,
  Loader2,
  LogOut,
  ShieldCheck,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { formatDate, formatDocType } from "@/lib/labels";
import type {
  DocumentItem,
  DocumentsSummary,
  DocumentStatus,
  PaginatedDocuments,
  ReviewDecisionStatus,
  Subcontractor,
  User,
} from "@/lib/types";
import { StatusBadge } from "@/components/StatusBadge";

const PAGE_SIZE = 20;

function HomeContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  // Estado de filtros y paginación sincronizado con la URL (fuente de verdad)
  const statusParam = (searchParams.get("status") || "") as DocumentStatus | "";
  const subParam = searchParams.get("subcontractor_id") || "";
  const pageParam = Math.max(1, Number(searchParams.get("page") || "1") || 1);

  const [user, setUser] = useState<User | null>(null);
  const [subcontractors, setSubcontractors] = useState<Subcontractor[]>([]);
  const [summary, setSummary] = useState<DocumentsSummary | null>(null);
  const [docsData, setDocsData] = useState<PaginatedDocuments | null>(null);
  const [loadingInit, setLoadingInit] = useState(true);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [updatingFolio, setUpdatingFolio] = useState<number | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const updateUrlParams = useCallback(
    (next: { status?: string; subcontractor_id?: string; page?: number }) => {
      const params = new URLSearchParams();
      const nextStatus = next.status !== undefined ? next.status : statusParam;
      const nextSub =
        next.subcontractor_id !== undefined ? next.subcontractor_id : subParam;
      const nextPage = next.page !== undefined ? next.page : pageParam;

      if (nextStatus) params.set("status", nextStatus);
      if (nextSub) params.set("subcontractor_id", nextSub);
      if (nextPage > 1) params.set("page", String(nextPage));

      const qs = params.toString();
      router.push(qs ? `/?${qs}` : "/");
    },
    [pageParam, router, statusParam, subParam]
  );

  const loadSummary = useCallback(async () => {
    const res = await api.get<DocumentsSummary>("/documents/summary");
    setSummary(res.data);
  }, []);

  const loadDocuments = useCallback(async () => {
    setLoadingDocs(true);
    setErrorMsg(null);
    try {
      const params: Record<string, string | number> = {
        page: pageParam,
        page_size: PAGE_SIZE,
      };
      if (statusParam) params.status = statusParam;
      if (subParam) params.subcontractor_id = subParam;

      const res = await api.get<PaginatedDocuments>("/documents", { params });
      setDocsData(res.data);
    } catch {
      setErrorMsg("No pudimos cargar el listado de documentos.");
    } finally {
      setLoadingDocs(false);
    }
  }, [pageParam, statusParam, subParam]);

  // Carga inicial: validar sesión + cargar resumen y subcontratistas
  useEffect(() => {
    let active = true;
    async function bootstrap() {
      try {
        const meRes = await api.get<User>("/auth/me");
        if (!active) return;
        setUser(meRes.data);

        const [summaryRes, subsRes] = await Promise.all([
          api.get<DocumentsSummary>("/documents/summary"),
          api.get<Subcontractor[]>("/subcontractors"),
        ]);
        if (!active) return;
        setSummary(summaryRes.data);
        setSubcontractors(subsRes.data);
      } catch {
        if (active) router.replace("/login");
      } finally {
        if (active) setLoadingInit(false);
      }
    }
    bootstrap();
    return () => {
      active = false;
    };
  }, [router]);

  // Recargar listado cada vez que cambian los query params de la URL
  useEffect(() => {
    if (user) {
      loadDocuments();
    }
  }, [user, loadDocuments]);

  async function handleLogout() {
    try {
      await api.post("/auth/logout");
    } finally {
      router.replace("/login");
    }
  }

  async function handleStatusChange(
    folio: number,
    newStatus: ReviewDecisionStatus
  ) {
    setUpdatingFolio(folio);
    try {
      const res = await api.patch<DocumentItem>(`/documents/${folio}/status`, {
        status: newStatus,
      });
      setDocsData((prev) =>
        prev
          ? {
              ...prev,
              items: prev.items.map((item) =>
                item.folio === folio ? res.data : item
              ),
            }
          : prev
      );
      // Refrescar resumen y listado si hay un filtro por estado activo
      await loadSummary();
      if (statusParam) {
        await loadDocuments();
      }
    } catch {
      setErrorMsg("No fue posible actualizar el estado del documento.");
    } finally {
      setUpdatingFolio(null);
    }
  }

  if (loadingInit || !user) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50">
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          Cargando panel...
        </div>
      </div>
    );
  }

  const currentQueryString = searchParams.toString();
  const hasFilters = Boolean(statusParam || subParam);

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Topbar */}
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-slate-900 text-white">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-semibold text-slate-900">
                Trac Compliance
              </span>
              <span className="ml-2 hidden rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600 sm:inline-block">
                {user.role === "admin"
                  ? "Admin · Acceso total"
                  : `Revisor · ${user.assigned_subcontractors_count} subcontratistas`}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="text-right">
              <p className="text-sm font-medium text-slate-900">{user.name}</p>
              <p className="text-xs text-slate-500">{user.email}</p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 transition hover:border-slate-300 hover:bg-slate-50"
            >
              <LogOut className="h-3.5 w-3.5" />
              Cerrar sesión
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl space-y-6 px-4 py-6 sm:px-6">
        {/* Resumen */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-12">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:col-span-5 lg:grid-cols-1">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  Total de documentos
                </span>
                <FileText className="h-4 w-4 text-slate-400" />
              </div>
              <p className="mt-2 text-3xl font-semibold tracking-tight text-slate-900">
                {summary ? summary.total_documents.toLocaleString("es-CL") : "—"}
              </p>
              <p className="mt-1 text-xs text-slate-500">
                {user.role === "admin"
                  ? "Todos los subcontratistas registrados"
                  : "Dentro de tu cartera asignada"}
              </p>
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs">
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
                  Pendientes de revisión
                </span>
                <Clock className="h-4 w-4 text-amber-500" />
              </div>
              <div className="mt-2 flex items-baseline justify-between">
                <p className="text-3xl font-semibold tracking-tight text-amber-700">
                  {summary
                    ? summary.pending_documents.toLocaleString("es-CL")
                    : "—"}
                </p>
                <button
                  type="button"
                  onClick={() =>
                    updateUrlParams({ status: "pending", page: 1 })
                  }
                  className="text-xs font-medium text-slate-600 underline decoration-slate-300 underline-offset-4 hover:text-slate-900"
                >
                  Filtrar pendientes
                </button>
              </div>
              <p className="mt-1 text-xs text-slate-500">
                Documentos esperando aprobación o rechazo
              </p>
            </div>
          </div>

          {/* Top 5 subcontratistas con más vencidos o rechazados */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-xs lg:col-span-7">
            <div className="mb-3 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-rose-500" />
                <h2 className="text-sm font-semibold text-slate-900">
                  Top 5 subcontratistas con más vencidos o rechazados
                </h2>
              </div>
              <span className="text-xs text-slate-400">
                Clic para filtrar
              </span>
            </div>

            <div className="divide-y divide-slate-100">
              {summary?.top_subcontractors_with_issues.map((item, idx) => (
                <button
                  key={item.subcontractor_id}
                  type="button"
                  onClick={() =>
                    updateUrlParams({
                      subcontractor_id: item.subcontractor_id,
                      status: "",
                      page: 1,
                    })
                  }
                  className="flex w-full items-center justify-between py-2.5 text-left transition hover:bg-slate-50/80"
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md bg-slate-100 text-xs font-semibold text-slate-600">
                      {idx + 1}
                    </span>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900">
                        {item.name}
                      </p>
                      <p className="text-xs text-slate-500">RUT {item.rut}</p>
                    </div>
                  </div>
                  <div className="ml-4 flex shrink-0 items-center gap-2">
                    <span className="hidden text-xs text-slate-400 sm:inline">
                      {item.expired_count} venc. · {item.rejected_count} rech.
                    </span>
                    <span className="rounded-full bg-rose-50 px-2.5 py-0.5 text-xs font-semibold text-rose-700 ring-1 ring-inset ring-rose-600/20">
                      {item.issues_count}
                    </span>
                  </div>
                </button>
              ))}
              {summary && summary.top_subcontractors_with_issues.length === 0 && (
                <p className="py-6 text-center text-sm text-slate-500">
                  No hay documentos vencidos ni rechazados.
                </p>
              )}
            </div>
          </div>
        </section>

        {/* Filtros y Tabla */}
        <section className="rounded-xl border border-slate-200 bg-white shadow-xs">
          <div className="flex flex-col gap-3 border-b border-slate-200 p-4 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2">
              <Filter className="h-4 w-4 text-slate-400" />
              <h2 className="text-sm font-semibold text-slate-900">
                Documentos
              </h2>
              {docsData && (
                <span className="rounded-md bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">
                  {docsData.total.toLocaleString("es-CL")} resultados
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-2.5">
              <select
                aria-label="Filtrar por estado"
                value={statusParam}
                onChange={(e) =>
                  updateUrlParams({ status: e.target.value, page: 1 })
                }
                className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:border-slate-900 focus:outline-none"
              >
                <option value="">Todos los estados</option>
                <option value="pending">Pendiente</option>
                <option value="approved">Aprobado</option>
                <option value="rejected">Rechazado</option>
                <option value="expired">Vencido</option>
              </select>

              <select
                aria-label="Filtrar por subcontratista"
                value={subParam}
                onChange={(e) =>
                  updateUrlParams({
                    subcontractor_id: e.target.value,
                    page: 1,
                  })
                }
                className="max-w-xs rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm text-slate-700 focus:border-slate-900 focus:outline-none"
              >
                <option value="">Todos los subcontratistas</option>
                {subcontractors.map((sub) => (
                  <option key={sub.id} value={sub.id}>
                    {sub.name} ({sub.rut})
                  </option>
                ))}
              </select>

              {hasFilters && (
                <button
                  type="button"
                  onClick={() =>
                    updateUrlParams({
                      status: "",
                      subcontractor_id: "",
                      page: 1,
                    })
                  }
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
                >
                  <X className="h-3.5 w-3.5" />
                  Limpiar
                </button>
              )}
            </div>
          </div>

          {errorMsg && (
            <div className="border-b border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-700">
              {errorMsg}
            </div>
          )}

          <div className="overflow-x-auto">
            <table className="min-w-full divide-y divide-slate-200 text-sm">
              <thead className="bg-slate-50/70 text-left text-xs font-medium uppercase tracking-wide text-slate-500">
                <tr>
                  <th className="px-4 py-3">Folio</th>
                  <th className="px-4 py-3">Tipo</th>
                  <th className="px-4 py-3">Subcontratista</th>
                  <th className="px-4 py-3">RUT</th>
                  <th className="px-4 py-3">Vencimiento</th>
                  <th className="px-4 py-3">Estado</th>
                  <th className="px-4 py-3 text-right">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 bg-white">
                {loadingDocs && !docsData ? (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-4 py-10 text-center text-slate-400"
                    >
                      Cargando documentos...
                    </td>
                  </tr>
                ) : docsData && docsData.items.length > 0 ? (
                  docsData.items.map((doc) => {
                    const detailHref = currentQueryString
                      ? `/documents/${doc.folio}?returnTo=${encodeURIComponent(
                          currentQueryString
                        )}`
                      : `/documents/${doc.folio}`;
                    const isBusy = updatingFolio === doc.folio;

                    return (
                      <tr
                        key={doc.folio}
                        className="transition hover:bg-slate-50/70"
                      >
                        <td className="whitespace-nowrap px-4 py-3 font-mono text-xs font-semibold text-slate-900">
                          <Link
                            href={detailHref}
                            className="text-slate-900 underline decoration-slate-300 underline-offset-4 hover:decoration-slate-900"
                          >
                            #{doc.folio}
                          </Link>
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-slate-700">
                          <Link href={detailHref} className="hover:underline">
                            {formatDocType(doc.type)}
                          </Link>
                        </td>
                        <td className="px-4 py-3 font-medium text-slate-900">
                          {doc.subcontractor_name}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 font-mono text-xs text-slate-600">
                          {doc.subcontractor_rut}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-slate-600">
                          {formatDate(doc.due_date)}
                        </td>
                        <td className="whitespace-nowrap px-4 py-3">
                          <StatusBadge status={doc.status} />
                        </td>
                        <td className="whitespace-nowrap px-4 py-3 text-right">
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              disabled={isBusy || doc.status === "approved"}
                              onClick={() =>
                                handleStatusChange(doc.folio, "approved")
                              }
                              className="inline-flex items-center gap-1 rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700 transition hover:bg-emerald-100 disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              <Check className="h-3.5 w-3.5" />
                              Aprobar
                            </button>
                            <button
                              type="button"
                              disabled={isBusy || doc.status === "rejected"}
                              onClick={() =>
                                handleStatusChange(doc.folio, "rejected")
                              }
                              className="inline-flex items-center gap-1 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 transition hover:bg-rose-100 disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              <X className="h-3.5 w-3.5" />
                              Rechazar
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })
                ) : (
                  <tr>
                    <td
                      colSpan={7}
                      className="px-4 py-10 text-center text-slate-500"
                    >
                      No se encontraron documentos con los filtros actuales.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          {/* Paginación */}
          {docsData && docsData.total_pages > 0 && (
            <div className="flex items-center justify-between border-t border-slate-200 px-4 py-3 text-xs text-slate-600">
              <span>
                Página <strong>{docsData.page}</strong> de{" "}
                <strong>{docsData.total_pages}</strong>
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={docsData.page <= 1 || loadingDocs}
                  onClick={() => updateUrlParams({ page: docsData.page - 1 })}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <ChevronLeft className="h-3.5 w-3.5" />
                  Anterior
                </button>
                <button
                  type="button"
                  disabled={
                    docsData.page >= docsData.total_pages || loadingDocs
                  }
                  onClick={() => updateUrlParams({ page: docsData.page + 1 })}
                  className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 font-medium text-slate-700 hover:bg-slate-50 disabled:cursor-not-allowed disabled:opacity-40"
                >
                  Siguiente
                  <ChevronRight className="h-3.5 w-3.5" />
                </button>
              </div>
            </div>
          )}
        </section>
      </main>
    </div>
  );
}

export default function HomePage() {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-slate-50 text-sm text-slate-500">
          Cargando...
        </div>
      }
    >
      <HomeContent />
    </Suspense>
  );
}
