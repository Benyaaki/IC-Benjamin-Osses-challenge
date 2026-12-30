from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4

import jwt
from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pymongo.asynchronous.database import AsyncDatabase

from app.config import settings
from app.deps import get_current_user, get_db
from app.schemas import LoginRequest, MessageResponse, UserResponse
from app.security import (
    create_access_token,
    generate_refresh_token,
    hash_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response, *, access_token: str, refresh_token: str
) -> None:
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
        max_age=settings.access_token_expire_minutes * 60,
    )
    response.set_cookie(
        key="refresh_token",
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/auth",
        max_age=settings.refresh_token_expire_days * 86400,
    )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )
    response.delete_cookie(
        key="refresh_token",
        path="/auth",
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
    )


def _serialize_user(user: dict[str, Any]) -> UserResponse:
    return UserResponse(
        id=str(user["_id"]) if "_id" in user else user["id"],
        email=user["email"],
        name=user["name"],
        role=user["role"],
        assigned_subcontractors_count=len(user.get("assigned_subcontractor_ids", [])),
    )


@router.post("/login", response_model=UserResponse)
async def login(
    body: LoginRequest,
    response: Response,
    db: AsyncDatabase = Depends(get_db),
) -> UserResponse:
    email = body.email.strip().lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(body.password, user["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales inválidas",
        )

    now = datetime.now(timezone.utc)
    session_id = str(uuid4())
    refresh_token = generate_refresh_token()
    expires_at = now + timedelta(days=settings.refresh_token_expire_days)

    await db.sessions.insert_one(
        {
            "session_id": session_id,
            "user_id": str(user["_id"]),
            "refresh_token_hash": hash_token(refresh_token),
            "created_at": now,
            "expires_at": expires_at,
            "revoked_at": None,
        }
    )

    access_token = create_access_token(
        user_id=str(user["_id"]),
        email=user["email"],
        role=user["role"],
        session_id=session_id,
    )
    _set_auth_cookies(
        response, access_token=access_token, refresh_token=refresh_token
    )
    return _serialize_user(user)


@router.post("/refresh", response_model=UserResponse)
async def refresh(
    request: Request,
    response: Response,
    db: AsyncDatabase = Depends(get_db),
) -> UserResponse:
    raw_refresh = request.cookies.get("refresh_token")
    if not raw_refresh:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token ausente",
        )

    now = datetime.now(timezone.utc)
    token_hash = hash_token(raw_refresh)

    session = await db.sessions.find_one(
        {
            "refresh_token_hash": token_hash,
            "revoked_at": None,
            "expires_at": {"$gt": now},
        }
    )
    if not session:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sesión inválida o revocada",
        )

    user = await db.users.find_one({"_id": ObjectId(session["user_id"])})
    if not user:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuario no encontrado",
        )

    # Rotación del refresh token: invalida el anterior y emite uno nuevo
    new_refresh_token = generate_refresh_token()
    new_expires_at = now + timedelta(days=settings.refresh_token_expire_days)

    await db.sessions.update_one(
        {"session_id": session["session_id"]},
        {
            "$set": {
                "refresh_token_hash": hash_token(new_refresh_token),
                "expires_at": new_expires_at,
                "rotated_at": now,
            }
        },
    )

    new_access_token = create_access_token(
        user_id=str(user["_id"]),
        email=user["email"],
        role=user["role"],
        session_id=session["session_id"],
    )
    _set_auth_cookies(
        response, access_token=new_access_token, refresh_token=new_refresh_token
    )
    return _serialize_user(user)


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    db: AsyncDatabase = Depends(get_db),
) -> MessageResponse:
    now = datetime.now(timezone.utc)
    revoked = False

    # 1. Intentar revocar usando el sid del access_token (incluso si recién expiró)
    access_token = request.cookies.get("access_token")
    if access_token:
        try:
            payload = jwt.decode(
                access_token,
                settings.jwt_secret,
                algorithms=[settings.jwt_algorithm],
                options={"verify_exp": False},
            )
            sid = payload.get("sid")
            if sid:
                await db.sessions.update_one(
                    {"session_id": sid, "revoked_at": None},
                    {"$set": {"revoked_at": now}},
                )
                revoked = True
        except jwt.InvalidTokenError:
            pass

    # 2. Respaldo: revocar por refresh_token si el access_token no venía
    if not revoked:
        raw_refresh = request.cookies.get("refresh_token")
        if raw_refresh:
            await db.sessions.update_one(
                {"refresh_token_hash": hash_token(raw_refresh), "revoked_at": None},
                {"$set": {"revoked_at": now}},
            )

    _clear_auth_cookies(response)
    return MessageResponse(message="Sesión cerrada correctamente")


@router.get("/me", response_model=UserResponse)
async def me(
    current_user: dict[str, Any] = Depends(get_current_user),
) -> UserResponse:
    return _serialize_user(current_user)
