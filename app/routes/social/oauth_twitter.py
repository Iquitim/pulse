import base64
from datetime import timedelta
import hashlib
import json
import logging
import secrets
import time
from urllib.parse import urlencode, urlsplit

import requests
import tweepy
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from app import config, security
from app.database import SocialAccount, TierConfig, User, get_db, get_system_setting, log_activity
from app.routes.dependencies import get_current_user

logger = logging.getLogger(__name__)
router = APIRouter(tags=["OAuth Twitter"])
_COOKIE = "pulse_x_oauth"
_TOKEN_URL = "https://api.twitter.com/2/oauth2/token"


def get_twitter_redirect_uri(request: Request, db: Session) -> str:
    custom_uri = get_system_setting(db, "twitter_redirect_uri") or config.TWITTER_REDIRECT_URI
    if custom_uri and custom_uri.strip():
        return custom_uri.strip()
    return f"{str(request.base_url).rstrip('/')}/api/social/twitter/callback"


def _client_settings(db):
    client_id = get_system_setting(db, "twitter_client_id") or config.TWITTER_CLIENT_ID
    client_secret = get_system_setting(db, "twitter_client_secret") or config.TWITTER_CLIENT_SECRET
    return client_id, client_secret


@router.post("/api/social/twitter/login")
def twitter_login(
    request: Request, response: Response, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    client_id, client_secret = _client_settings(db)
    if not client_id or not client_secret:
        raise HTTPException(status_code=400, detail="A integração com o X não foi configurada pelo administrador.")

    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
    state = secrets.token_urlsafe(32)
    redirect_uri = get_twitter_redirect_uri(request, db)
    flow = security.create_access_token({
        "purpose": "twitter_oauth", "user_id": current_user.id, "state": state,
        "verifier": verifier, "redirect_uri": redirect_uri, "client_id": client_id,
    }, timedelta(minutes=10))
    callback_path = urlsplit(redirect_uri).path
    response.set_cookie(
        _COOKIE, flow, httponly=True, secure=urlsplit(redirect_uri).scheme == "https",
        max_age=600, samesite="lax", path=callback_path,
    )
    response.headers["Cache-Control"] = "no-store"
    query = urlencode({
        "response_type": "code", "client_id": client_id, "redirect_uri": redirect_uri,
        "scope": "tweet.read tweet.write users.read offline.access",
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    })
    return {"authorization_url": f"https://twitter.com/i/oauth2/authorize?{query}"}


def _popup(request, redirect_uri, message, *, successful=False):
    payload = "twitter_connected" if successful else {"error": message}
    data = json.dumps(payload, ensure_ascii=True).replace("<", "\\u003c")
    out = HTMLResponse(
        f"""<!doctype html><meta charset="utf-8"><title>Conexão com o X</title>
<script>window.opener?.postMessage({data}, window.location.origin); window.close();</script>""",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
    out.delete_cookie(_COOKIE, path=urlsplit(redirect_uri).path or request.url.path)
    return out


@router.get("/api/social/twitter/callback", response_class=HTMLResponse)
def twitter_callback(
    request: Request, code: str = None, state: str = None, error: str = None, db: Session = Depends(get_db)
):
    redirect_uri = get_twitter_redirect_uri(request, db)
    if error:
        return _popup(request, redirect_uri, "O X não autorizou a conexão. Tente novamente.")
    flow = security.verify_access_token(request.cookies.get(_COOKIE, "")) or {}
    if (
        flow.get("purpose") != "twitter_oauth" or not state or not code
        or not secrets.compare_digest(state.encode(), flow.get("state", "").encode())
        or flow.get("redirect_uri") != redirect_uri
    ):
        return _popup(request, redirect_uri, "Sessão de autorização inválida ou expirada. Tente novamente.")
    user = db.query(User).filter_by(id=flow["user_id"], is_active=True).first()
    client_id, client_secret = _client_settings(db)
    if not user or not client_secret or client_id != flow.get("client_id"):
        return _popup(request, redirect_uri, "Não foi possível validar a sessão ou a configuração do X.")

    try:
        token_response = requests.post(
            _TOKEN_URL, auth=(client_id, client_secret), timeout=15,
            data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri,
                  "client_id": client_id, "code_verifier": flow["verifier"]},
        )
        token_response.raise_for_status()
        session = token_response.json()
        token = session["access_token"]
        me = tweepy.Client(bearer_token=token).get_me(user_auth=False)
        if not me or not me.data:
            return _popup(request, redirect_uri, "O X não retornou o perfil autorizado.")
        handle = f"@{me.data.username}"
        encrypted = security.encrypt_value(json.dumps({
            "access_token": token, "refresh_token": session.get("refresh_token"),
            "expires_at": time.time() + session.get("expires_in", 7200), "app_user_id": user.id,
            "twitter_user_id": str(me.data.id), "account_handle": handle,
        }))
        existing = db.query(SocialAccount).filter_by(user_id=user.id, platform="twitter", account_handle=handle).first()
        if existing:
            existing.encrypted_credentials = encrypted
            existing.is_connected = True
        else:
            tier = db.query(TierConfig).filter_by(tier_name=user.plan_tier).first()
            if tier and db.query(SocialAccount).filter_by(user_id=user.id).count() >= tier.max_accounts:
                return _popup(request, redirect_uri, "Limite de contas do seu plano atingido.")
            db.add(SocialAccount(user_id=user.id, platform="twitter", account_handle=handle,
                                 encrypted_credentials=encrypted, is_connected=True))
        db.commit()
        log_activity(db, user.id, "connect_social_account", f"Conta {handle} conectada ao X.")
        return _popup(request, redirect_uri, None, successful=True)
    except Exception:
        db.rollback()
        logger.warning("Não foi possível completar a autorização do X.")
        return _popup(request, redirect_uri, "Não foi possível concluir a conexão com o X. Verifique a configuração.")
