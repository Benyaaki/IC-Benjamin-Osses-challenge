import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_login_sets_httponly_cookies_and_returns_user(api_client: AsyncClient):
    res = await api_client.post(
        "/auth/login",
        json={"email": "admin@challenge.ai", "password": "MyChallenge2026$1"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["email"] == "admin@challenge.ai"
    assert data["role"] == "admin"
    assert "password_hash" not in data

    # Verifica que se hayan seteado ambas cookies HttpOnly
    set_cookies = res.headers.get_list("set-cookie")
    joined = "\n".join(set_cookies).lower()
    assert "access_token=" in joined
    assert "refresh_token=" in joined
    assert "httponly" in joined

    # Con las cookies guardadas en el cliente, /auth/me debe responder 200
    me_res = await api_client.get("/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "admin@challenge.ai"


@pytest.mark.asyncio
async def test_login_invalid_credentials_returns_401(api_client: AsyncClient):
    bad_pass = await api_client.post(
        "/auth/login",
        json={"email": "admin@challenge.ai", "password": "WrongPassword123"},
    )
    assert bad_pass.status_code == 401

    bad_user = await api_client.post(
        "/auth/login",
        json={"email": "nobody@challenge.ai", "password": "MyChallenge2026$1"},
    )
    assert bad_user.status_code == 401
    # Mismo mensaje genérico para no filtrar existencia de correos
    assert bad_pass.json()["detail"] == bad_user.json()["detail"]


@pytest.mark.asyncio
async def test_protected_routes_require_authentication(api_client: AsyncClient):
    assert (await api_client.get("/auth/me")).status_code == 401
    assert (await api_client.get("/documents")).status_code == 401
    assert (await api_client.get("/documents/summary")).status_code == 401


@pytest.mark.asyncio
async def test_logout_revokes_session_immediately_on_server(api_client: AsyncClient):
    login_res = await api_client.post(
        "/auth/login",
        json={"email": "revisor@challenge.ai", "password": "MyChallenge2026$1"},
    )
    assert login_res.status_code == 200

    # Copiamos los tokens ANTES del logout para simular un token robado o retenido
    stolen_access = api_client.cookies.get("access_token")
    stolen_refresh = api_client.cookies.get("refresh_token")
    assert stolen_access and stolen_refresh

    logout_res = await api_client.post("/auth/logout")
    assert logout_res.status_code == 200

    # Intentar reusar el access_token copiado antes del logout debe fallar (401)
    reuse_access = await api_client.get(
        "/auth/me",
        cookies={"access_token": stolen_access},
    )
    assert reuse_access.status_code == 401

    # Intentar refrescar con el refresh_token revocado también debe fallar (401)
    reuse_refresh = await api_client.post(
        "/auth/refresh",
        cookies={"refresh_token": stolen_refresh},
    )
    assert reuse_refresh.status_code == 401


@pytest.mark.asyncio
async def test_refresh_rotates_token_and_invalidates_previous_refresh(
    api_client: AsyncClient,
):
    login_res = await api_client.post(
        "/auth/login",
        json={"email": "admin@challenge.ai", "password": "MyChallenge2026$1"},
    )
    assert login_res.status_code == 200
    old_refresh = api_client.cookies.get("refresh_token")
    assert old_refresh

    refresh_res = await api_client.post("/auth/refresh")
    assert refresh_res.status_code == 200
    new_refresh = api_client.cookies.get("refresh_token")
    assert new_refresh and new_refresh != old_refresh

    # El refresh token antiguo ya fue rotado y no debe funcionar
    replay_res = await api_client.post(
        "/auth/refresh",
        cookies={"refresh_token": old_refresh},
    )
    assert replay_res.status_code == 401
