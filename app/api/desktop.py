from __future__ import annotations

import ipaddress
import secrets

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, get_current_user_id, hash_password
from app.db import get_db
from app.models import User
from app.services.admin_service import get_setting, set_setting

router = APIRouter(prefix="/api/desktop", tags=["desktop"])


class DesktopAIConfigIn(BaseModel):
    api_url: str = Field(default="", max_length=500)
    api_key: str = Field(default="", max_length=4000)
    model: str = Field(default="", max_length=200)


def _check_local_request(request: Request) -> None:
    if not settings.desktop_mode:
        raise HTTPException(404, "Desktop mode is not enabled")
    host = request.client.host if request.client else ""
    try:
        if not ipaddress.ip_address(host).is_loopback:
            raise HTTPException(403, "Local desktop access only")
    except ValueError as exc:
        raise HTTPException(403, "Local desktop access only") from exc
    origin = request.headers.get("origin")
    if origin and settings.desktop_origin and origin != settings.desktop_origin:
        raise HTTPException(403, "Invalid desktop origin")


@router.get("/session")
def desktop_session(request: Request, db: Session = Depends(get_db)):
    _check_local_request(request)
    email = "desktop-user@local.invalid"
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        user = User(email=email, password_hash=hash_password(secrets.token_urlsafe(48)))
        db.add(user)
        db.commit()
        db.refresh(user)
    if not user.is_active:
        raise HTTPException(403, "Local desktop user is disabled")
    return {"access_token": create_access_token(user.id), "token_type": "bearer", "user_id": user.id}


@router.get("/ai-config")
def desktop_ai_config(
    request: Request,
    _user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    _check_local_request(request)
    api_url = get_setting(db, "ai_api_url", settings.ai_api_url)
    api_model = get_setting(db, "ai_model", settings.ai_model)
    api_key = get_setting(db, "ai_api_key", settings.ai_api_key)
    return {"api_url": api_url, "model": api_model, "api_key_configured": bool(api_key)}


@router.put("/ai-config")
def update_desktop_ai_config(
    data: DesktopAIConfigIn,
    request: Request,
    _user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    _check_local_request(request)
    set_setting(db, "ai_api_url", data.api_url.strip())
    set_setting(db, "ai_model", data.model.strip())
    if data.api_key.strip():
        set_setting(db, "ai_api_key", data.api_key.strip())
    return {"updated": True, "api_key_configured": bool(get_setting(db, "ai_api_key", settings.ai_api_key))}
