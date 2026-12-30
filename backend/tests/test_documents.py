import pytest
from httpx import AsyncClient
from pymongo.asynchronous.database import AsyncDatabase


async def _login_as(client: AsyncClient, email: str) -> None:
    res = await client.post(
        "/auth/login",
        json={"email": email, "password": "MyChallenge2026$1"},
    )
    assert res.status_code == 200


@pytest.mark.asyncio
async def test_admin_sees_all_documents_and_subcontractors(api_client: AsyncClient):
    await _login_as(api_client, "admin@challenge.ai")

    subs_res = await api_client.get("/subcontractors")
    assert subs_res.status_code == 200
    assert len(subs_res.json()) == 210

    docs_res = await api_client.get("/documents?page=1&page_size=20")
    assert docs_res.status_code == 200
    body = docs_res.json()
    assert body["total"] == 5200
    assert len(body["items"]) == 20
    # Cada fila viene enriquecida con nombre y RUT del subcontratista
    first = body["items"][0]
    assert first["folio"] == 1001
    assert first["subcontractor_name"] == "Constructora Andes SpA"
    assert first["subcontractor_rut"] == "76123456-0"

    summary_res = await api_client.get("/documents/summary")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["total_documents"] == 5200
    assert summary["pending_documents"] > 0
    assert len(summary["top_subcontractors_with_issues"]) == 5


@pytest.mark.asyncio
async def test_reviewer_scope_is_enforced_in_listing_summary_and_filters(
    api_client: AsyncClient,
):
    await _login_as(api_client, "revisor@challenge.ai")
    allowed_ids = {f"sub-{i:03d}" for i in range(1, 61)}

    # Solo ve sus 60 subcontratistas asignados
    subs_res = await api_client.get("/subcontractors")
    assert subs_res.status_code == 200
    subs = subs_res.json()
    assert len(subs) == 60
    assert all(s["id"] in allowed_ids for s in subs)

    # Listado solo contiene documentos de su cartera y total < 5200
    docs_res = await api_client.get("/documents?page=1&page_size=50")
    assert docs_res.status_code == 200
    body = docs_res.json()
    assert 0 < body["total"] < 5200
    assert all(item["subcontractor_id"] in allowed_ids for item in body["items"])

    # Si intenta filtrar por un subcontratista fuera de su cartera, recibe 0 resultados
    bypass_res = await api_client.get("/documents?subcontractor_id=sub-150")
    assert bypass_res.status_code == 200
    assert bypass_res.json()["total"] == 0
    assert bypass_res.json()["items"] == []

    # Resumen respeta exactamente su cartera
    summary_res = await api_client.get("/documents/summary")
    assert summary_res.status_code == 200
    summary = summary_res.json()
    assert summary["total_documents"] == body["total"]
    assert all(
        row["subcontractor_id"] in allowed_ids
        for row in summary["top_subcontractors_with_issues"]
    )


@pytest.mark.asyncio
async def test_reviewer_gets_404_on_out_of_scope_document_detail_and_mutation(
    api_client: AsyncClient,
    test_db: AsyncDatabase,
):
    # Buscamos un documento real que pertenezca a un subcontratista fuera de sub-001..sub-060
    foreign_doc = await test_db.documents.find_one({"subcontractor_id": "sub-150"})
    assert foreign_doc is not None
    foreign_folio = foreign_doc["folio"]
    original_status = foreign_doc["status"]

    await _login_as(api_client, "revisor@challenge.ai")

    # GET detalle fuera de alcance -> 404 (no 403, para no filtrar existencia)
    detail_res = await api_client.get(f"/documents/{foreign_folio}")
    assert detail_res.status_code == 404

    # PATCH cambio de estado fuera de alcance -> 404 y no modifica DB
    patch_res = await api_client.patch(
        f"/documents/{foreign_folio}/status",
        json={"status": "approved"},
    )
    assert patch_res.status_code == 404

    still_same = await test_db.documents.find_one({"folio": foreign_folio})
    assert still_same["status"] == original_status


@pytest.mark.asyncio
async def test_status_update_updates_document_and_summary_and_validates_input(
    api_client: AsyncClient,
    test_db: AsyncDatabase,
):
    await _login_as(api_client, "revisor@challenge.ai")

    # Folio 1003 pertenece a sub-001 (en cartera del Revisor) y parte en 'pending'
    await test_db.documents.update_one({"folio": 1003}, {"$set": {"status": "pending"}})

    before = (await api_client.get("/documents/summary")).json()["pending_documents"]

    # Estado inválido rechazado por Pydantic (422)
    invalid_res = await api_client.patch(
        "/documents/1003/status",
        json={"status": "deleted"},
    )
    assert invalid_res.status_code == 422

    # Aprobar documento
    ok_res = await api_client.patch(
        "/documents/1003/status",
        json={"status": "approved"},
    )
    assert ok_res.status_code == 200
    updated = ok_res.json()
    assert updated["status"] == "approved"
    assert updated["updated_by"] == "revisor@challenge.ai"
    assert updated["updated_at"] is not None

    after = (await api_client.get("/documents/summary")).json()["pending_documents"]
    assert after == before - 1

    # Restauramos el estado original para dejar el dataset limpio
    await test_db.documents.update_one({"folio": 1003}, {"$set": {"status": "pending"}})
