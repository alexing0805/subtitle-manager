"""SubHD's user-confirmed WeChat gate. Upstream cookies never leave the server."""
import asyncio
import re
import secrets
import time
from dataclasses import dataclass, field

import aiohttp
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

router = APIRouter(prefix="/api/subhd/wechat")
COOKIE = "subhd_verified"
TTL = 300
SESSION_TTL = 30 * 86400


@dataclass
class Gate:
    domain: str
    referer: str
    jar: aiohttp.CookieJar
    agent: str
    expires: float = field(default_factory=lambda: time.monotonic() + TTL)
    code: str = ""
    next_check: float = 0
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    async def fetch(self, action):
        headers = {"Referer": self.referer, "User-Agent": self.agent, "Cache-Control": "no-store"}
        if action == "code":
            headers["Origin"] = self.domain
        async with aiohttp.ClientSession(cookie_jar=self.jar, headers=headers) as session:
            async with session.request(
                "POST" if action == "code" else "GET",
                f"{self.domain}/api/wechat-gate/{action}",
                skip_auto_headers={"Content-Type"}, allow_redirects=False, timeout=8,
            ) as upstream:
                if upstream.status == 429:
                    raise HTTPException(429, "SubHD 请求过于频繁，请稍后再试")
                upstream.raise_for_status()
                data = await upstream.json(content_type=None)
                if not isinstance(data, dict):
                    raise ValueError("unexpected response")
                return data


class Ticket(BaseModel):
    ticket: str = Field(min_length=32, max_length=64)


_pending: dict[str, Gate] = {}
_verified: dict[str, Gate] = {}


def _prune():
    now = time.monotonic()
    for store in (_pending, _verified):
        for key, gate in list(store.items()):
            if gate.expires <= now:
                store.pop(key, None)


def challenge(gate: Gate):
    _prune()
    if len(_pending) >= 64:
        raise HTTPException(429, "等待验证的请求过多，请稍后再试")
    ticket = secrets.token_urlsafe(32)
    _pending[ticket] = gate
    return JSONResponse({"success": False, "wechatRequired": True, "ticket": ticket},
                        status_code=202, headers={"Cache-Control": "no-store"})


def verified_gate(request: Request):
    _prune()
    return _verified.get(request.cookies.get(COOKIE, ""))


async def _fetch(gate, action):
    try:
        return await gate.fetch(action)
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
        raise HTTPException(502, "无法连接 SubHD 微信验证服务，请稍后重试") from None


def _current(ticket):
    _prune()
    gate = _pending.get(ticket)
    if gate is None:
        raise HTTPException(410, "微信验证已过期或取消，请重新点击下载")
    return gate


@router.post("/start")
async def start(body: Ticket, response: Response):
    response.headers["Cache-Control"] = "no-store"
    gate = _current(body.ticket)
    async with gate.lock:
        _current(body.ticket)
        if not gate.code:
            data = await _fetch(gate, "code")
            _current(body.ticket)
            code = str(data.get("code", ""))
            if not re.fullmatch(r"[0-9]{6}", code):
                raise HTTPException(502, "SubHD 未返回有效验证数字")
            gate.code = code
            gate.expires = time.monotonic() + TTL
        return {"code": gate.code, "expiresIn": max(0, int(gate.expires - time.monotonic()))}


@router.post("/status")
async def status(body: Ticket, request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    gate = _current(body.ticket)
    async with gate.lock:
        _current(body.ticket)
        if not gate.code:
            raise HTTPException(409, "请先获取验证数字")
        if time.monotonic() < gate.next_check:
            return {"verified": False}
        gate.next_check = time.monotonic() + 3
        data = await _fetch(gate, "status")
        _current(body.ticket)
        if data.get("verified") is not True:
            return {"verified": False}
        _pending.pop(body.ticket)
        gate.code = ""
        gate.expires = time.monotonic() + SESSION_TTL
        _verified.pop(request.cookies.get(COOKIE, ""), None)
        if len(_verified) >= 64:
            _verified.pop(next(iter(_verified)))
        key = secrets.token_urlsafe(32)
        _verified[key] = gate
        response.set_cookie(COOKIE, key, max_age=SESSION_TTL, httponly=True,
                            samesite="strict", secure=request.scope.get("scheme") == "https", path="/api")
        return {"verified": True}


@router.post("/cancel")
async def cancel(body: Ticket):
    _pending.pop(body.ticket, None)
    return {"cancelled": True}


@router.delete("/session")
async def logout(request: Request, response: Response):
    _verified.pop(request.cookies.get(COOKIE, ""), None)
    response.delete_cookie(COOKIE, path="/api")
    return {"success": True}
