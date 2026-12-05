"""Sign-in with AGOV, the Confederation's authentication service (OpenID Connect).

Helvox is an OIDC relying party: authorization code flow with PKCE, the ID token is
checked by Authlib (signature against the issuer's JWKS, issuer, audience, nonce,
expiry). The session is a signed cookie (Starlette SessionMiddleware) that keeps only
the few claims the web app shows.

Optional, like Skilder: without AGOV_CLIENT_ID the routes answer 404 and nothing
requires a login. AGOV_REQUIRE_LOGIN=true makes the chat and speech routes answer
401 to anyone not signed in.

The user's identity stays here: it is never sent to the LLM, ElevenLabs or Langfuse.
"""

import logging
import os
from typing import Any
from urllib.parse import urlencode, urlsplit

import httpx
from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

logger = logging.getLogger("uvicorn.error")

PROVIDER = "agov"
SESSION_KEY = "user"
DEFAULT_SCOPES = "openid profile email"
SESSION_MAX_AGE_S = 8 * 60 * 60  # a working day
# Cookies hold about 4 KB: a larger ID token is not kept (logout then skips the hint).
MAX_ID_TOKEN_CHARS = 2000


class User(BaseModel):
    sub: str
    name: str | None = None
    email: str | None = None


def _env(name: str) -> str | None:
    return os.getenv(name) or None


def is_configured() -> bool:
    return _env("AGOV_CLIENT_ID") is not None


def login_required() -> bool:
    return is_configured() and os.getenv("AGOV_REQUIRE_LOGIN", "").lower() == "true"


_REQUIRED = ("AGOV_ISSUER", "AGOV_CLIENT_SECRET", "AGOV_REDIRECT_URI", "SESSION_SECRET")


def _oauth() -> OAuth:
    missing = [name for name in _REQUIRED if _env(name) is None]
    if missing:
        raise RuntimeError(f"AGOV_CLIENT_ID is set but these are missing: {', '.join(missing)}")
    issuer = _env("AGOV_ISSUER").rstrip("/")
    oauth = OAuth()
    oauth.register(
        name=PROVIDER,
        server_metadata_url=f"{issuer}/.well-known/openid-configuration",
        client_id=_env("AGOV_CLIENT_ID"),
        client_secret=_env("AGOV_CLIENT_SECRET"),
        client_kwargs={
            "scope": _env("AGOV_SCOPES") or DEFAULT_SCOPES,
            "code_challenge_method": "S256",
            "timeout": 10,
        },
    )
    return oauth


def _user_from_claims(claims: dict[str, Any]) -> User:
    name = claims.get("name") or " ".join(
        part for part in (claims.get("given_name"), claims.get("family_name")) if part
    )
    return User(sub=claims["sub"], name=name or None, email=claims.get("email"))


def current_user(request: Request) -> User | None:
    if not is_configured():
        return None
    data = request.session.get(SESSION_KEY)
    return User(**data) if data else None


def require_user(request: Request) -> None:
    """FastAPI dependency for the chat and speech routes."""
    if login_required() and current_user(request) is None:
        raise HTTPException(401, "sign in with AGOV first")


def _client(request: Request):
    oauth: OAuth | None = getattr(request.app.state, "oauth", None)
    if oauth is None:
        raise HTTPException(404, "AGOV sign-in is not configured")
    return oauth.create_client(PROVIDER)


router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/login")
async def login(request: Request):
    client = _client(request)
    try:
        return await client.authorize_redirect(request, _env("AGOV_REDIRECT_URI"))
    except Exception as e:  # discovery failed: AGOV unreachable or wrong issuer
        logger.warning("AGOV login unavailable: %s", e)
        raise HTTPException(503, "AGOV is unreachable, try again later") from e


@router.get("/callback")
async def callback(request: Request):
    client = _client(request)
    try:
        token = await client.authorize_access_token(request)
    except OAuthError as e:
        logger.warning("AGOV callback rejected: %s", e.error)
        return RedirectResponse(f"{_after_url()}?auth_error=1", status_code=303)
    claims = token.get("userinfo") or {}
    if "sub" not in claims:
        logger.warning("AGOV callback without an ID token subject")
        return RedirectResponse(f"{_after_url()}?auth_error=1", status_code=303)
    request.session.clear()  # new session after login: no fixation
    request.session[SESSION_KEY] = _user_from_claims(claims).model_dump()
    id_token = token.get("id_token", "")
    if len(id_token) <= MAX_ID_TOKEN_CHARS:
        request.session["id_token"] = id_token
    return RedirectResponse(_after_url(), status_code=303)


@router.get("/me")
def me(request: Request) -> User:
    _client(request)
    user = current_user(request)
    if user is None:
        raise HTTPException(401, "not signed in")
    return user


@router.get("/logout")
async def logout(request: Request):
    """Ends the Helvox session, then the AGOV session when the issuer supports it."""
    client = _client(request)
    id_token = request.session.get("id_token")
    request.session.clear()
    try:
        metadata = await client.load_server_metadata()
    except (httpx.HTTPError, ValueError) as e:  # unreachable, or not JSON
        logger.warning("AGOV metadata unavailable at logout: %s", e)
        metadata = {}
    end_session = metadata.get("end_session_endpoint")
    if not end_session:
        return RedirectResponse(_after_url(), status_code=303)
    params = {"client_id": _env("AGOV_CLIENT_ID"), "post_logout_redirect_uri": _after_url(absolute=True)}
    if id_token:
        params["id_token_hint"] = id_token
    return RedirectResponse(f"{end_session}?{urlencode(params)}", status_code=303)


def _after_url(absolute: bool = False) -> str:
    """Where the browser lands after login/logout: the web app's root.

    Derived from AGOV_REDIRECT_URI (…/api/auth/callback), never from the request:
    no open redirect.
    """
    parts = urlsplit(_env("AGOV_REDIRECT_URI") or "")
    return f"{parts.scheme}://{parts.netloc}/" if absolute and parts.netloc else "/"


def install(app: FastAPI) -> None:
    """Adds the session middleware and the /auth routes when AGOV is configured."""
    app.include_router(router)
    if not is_configured():
        app.state.oauth = None
        return
    app.state.oauth = _oauth()  # fails fast on a missing variable
    app.add_middleware(
        SessionMiddleware,
        secret_key=_env("SESSION_SECRET"),
        session_cookie="helvox_session",
        max_age=SESSION_MAX_AGE_S,
        same_site="lax",  # the callback is a top-level redirect from AGOV
        https_only=_env("AGOV_REDIRECT_URI").startswith("https://"),
    )
