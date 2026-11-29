"""API přihlášení: první nastavení klíče, přihlášení, odhlášení, změna jména a klíče."""

from __future__ import annotations

import asyncio
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from downloader.api.deps import get_auth, require_user
from downloader.auth import (
    COOKIE_MAX_AGE,
    COOKIE_NAME,
    EXTENSION_USER,
    AuthError,
    AuthService,
    clean_name,
)

router = APIRouter(prefix="/api/auth")

AuthDep = Annotated[AuthService, Depends(get_auth)]
UserDep = Annotated[str, Depends(require_user)]


class SetupIn(BaseModel):
    key: str = Field(max_length=200)
    name: str = Field(max_length=100)


class LoginIn(BaseModel):
    key: str = Field(max_length=200)
    name: str = Field(max_length=100)


class NameIn(BaseModel):
    name: str = Field(max_length=100)


class ChangeKeyIn(BaseModel):
    current: str = Field(max_length=200)
    new: str = Field(max_length=200)


def _set_cookie(response: Response, value: str) -> None:
    response.set_cookie(
        COOKIE_NAME,
        value,
        max_age=COOKIE_MAX_AGE,
        httponly=True,
        samesite="lax",
        path="/",
    )


def _http(exc: AuthError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.message)


@router.get("/status")
def status(request: Request, auth: AuthDep) -> dict[str, Any]:
    user = auth.verify_cookie(request.cookies.get(COOKIE_NAME))
    return {"configured": auth.configured, "authenticated": user is not None, "user": user}


@router.post("/setup")
def setup(body: SetupIn, response: Response, auth: AuthDep) -> dict[str, Any]:
    try:
        name = clean_name(body.name)
        auth.setup(body.key)
    except AuthError as exc:
        raise _http(exc) from exc
    _set_cookie(response, auth.issue(name))
    return {"configured": True, "authenticated": True, "user": name}


@router.post("/login")
async def login(
    body: LoginIn, request: Request, response: Response, auth: AuthDep
) -> dict[str, Any]:
    ip = request.client.host if request.client else "?"
    try:
        cookie = auth.login(body.key, body.name, ip)
    except AuthError as exc:
        if exc.status == 401:
            await asyncio.sleep(0.5)  # zpomalí hádání
        raise _http(exc) from exc
    _set_cookie(response, cookie)
    user = auth.verify_cookie(cookie)
    return {"configured": True, "authenticated": True, "user": user}


@router.post("/logout")
def logout(response: Response) -> dict[str, Any]:
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"authenticated": False}


@router.put("/me")
def rename(body: NameIn, response: Response, auth: AuthDep, user: UserDep) -> dict[str, Any]:
    if user == EXTENSION_USER:
        raise HTTPException(status_code=409, detail="Jméno doplňku se nastavuje v doplňku")
    try:
        name = clean_name(body.name)
    except AuthError as exc:
        raise _http(exc) from exc
    _set_cookie(response, auth.issue(name))
    return {"configured": True, "authenticated": True, "user": name}


@router.post("/change-key")
def change_key(
    body: ChangeKeyIn, response: Response, auth: AuthDep, user: UserDep
) -> dict[str, Any]:
    try:
        auth.change_key(body.current, body.new)
    except AuthError as exc:
        raise _http(exc) from exc
    _set_cookie(response, auth.issue(user))  # tento prohlížeč zůstane přihlášený
    return {"configured": True, "authenticated": True, "user": user}
