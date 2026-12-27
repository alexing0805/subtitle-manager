import json
from io import BytesIO
from unittest.mock import AsyncMock, Mock

import aiohttp
import pytest
from fastapi import HTTPException, Request, Response, UploadFile

from backend import api_server, subhd_wechat as wechat
from backend.subtitle_manager import SubtitleManager
from backend.subtitle_sources import SubHDSource, SubtitleResult


@pytest.fixture(autouse=True)
def isolate(monkeypatch):
    monkeypatch.setattr(wechat, "_pending", {})
    monkeypatch.setattr(wechat, "_verified", {})


def client(cookie=""):
    return Request({"type": "http", "scheme": "https", "path": "/api/subhd/wechat/status",
                    "headers": [(b"cookie", cookie.encode())]})


def challenge():
    gate = wechat.Gate("https://subhd.me", "https://subhd.me/down/test", aiohttp.CookieJar(), "test")
    response = wechat.challenge(gate)
    assert response.status_code == 202
    assert response.headers["cache-control"] == "no-store"
    return gate, wechat.Ticket(**json.loads(response.body))


@pytest.mark.asyncio
async def test_status_requires_upstream_confirmation_and_isolates_cookie():
    gate, ticket = challenge()
    gate.fetch = AsyncMock(side_effect=[{"code": "012345"}, {"verified": False}, {"verified": True}])
    assert (await wechat.start(ticket, Response()))["code"] == "012345"
    await wechat.start(ticket, Response())
    assert gate.fetch.await_count == 1
    assert not (await wechat.status(ticket, client(), Response()))["verified"]
    assert not (await wechat.status(ticket, client(), Response()))["verified"]
    assert gate.fetch.await_count == 2
    gate.next_check = 0
    response = Response()
    assert (await wechat.status(ticket, client(), response))["verified"]
    assert "HttpOnly" in response.headers["set-cookie"]
    assert "Secure" in response.headers["set-cookie"]
    user = client(response.headers["set-cookie"].split(";")[0])
    assert wechat.verified_gate(user) is gate
    assert wechat.verified_gate(client()) is None
    assert gate.code == ""
    with pytest.raises(HTTPException) as exc:
        await wechat.start(ticket, Response())
    assert exc.value.status_code == 410
    await wechat.logout(user, Response())
    assert wechat.verified_gate(user) is None


@pytest.mark.asyncio
@pytest.mark.parametrize("expired", [True, False])
async def test_cancel_or_expire(expired):
    gate, ticket = challenge()
    if expired:
        gate.expires = 0
    else:
        await wechat.cancel(ticket)
    with pytest.raises(HTTPException) as exc:
        await wechat.status(ticket, client(), Response())
    assert exc.value.status_code == 410
    assert not wechat._verified


@pytest.mark.asyncio
async def test_rejected_code_and_fake_confirmation():
    gate, ticket = challenge()
    gate.fetch = AsyncMock(side_effect=[{"code": "bad"}, {"code": 123456}, {"verified": "false"}])
    with pytest.raises(HTTPException) as exc:
        await wechat.start(ticket, Response())
    assert exc.value.status_code == 502
    await wechat.start(ticket, Response())
    assert not (await wechat.status(ticket, client(), Response()))["verified"]
    assert not wechat._verified


@pytest.mark.asyncio
async def test_verified_jar_reused_for_retry(monkeypatch, tmp_path):
    gate, _ = challenge()
    source = SubHDSource()
    source.verified_gate = gate
    page = AsyncMock(status=200)
    page.text.return_value = "<html></html>"
    get = Mock(return_value=AsyncMock(__aenter__=AsyncMock(return_value=page)))
    monkeypatch.setattr(aiohttp.ClientSession, "get", get)
    resolve = AsyncMock(return_value=None)
    monkeypatch.setattr(source, "_resolve_file_url", resolve)
    item = SubtitleResult("1", "SubHD", "Sample", "zh", "https://subhd.me/a/test", 1)
    await source.download(item, str(tmp_path / "file.srt"))
    assert resolve.await_args.args[0].cookie_jar is gate.jar


@pytest.mark.asyncio
@pytest.mark.parametrize("handler", ["download_movie_subtitle", "download_episode_subtitle", "download_anime_subtitle"])
async def test_manual_challenge_response(handler, monkeypatch):
    gate, _ = challenge()
    method = AsyncMock(return_value={"success": False, "wechat_gate": gate})
    monkeypatch.setattr(api_server.subtitle_manager, handler, method)
    request = api_server.DownloadSubtitleRequest(subtitle_id="x", source_name="SubHD")
    response = await getattr(api_server, handler)(1, request, client())
    assert response.status_code == 202
    assert json.loads(response.body)["wechatRequired"]
    assert "jar" not in response.body.decode()


@pytest.mark.asyncio
async def test_movie_upload_after_manual_verification(tmp_path, monkeypatch):
    manager = SubtitleManager()
    path = tmp_path / "movie.mkv"
    path.touch()
    monkeypatch.setattr(manager, "get_movie", lambda mid: {"path": str(path)} if mid == 42 else None)
    monkeypatch.setattr(manager, "_refresh_plex_media", AsyncMock())
    bad = UploadFile(BytesIO(b"PK"), filename="sample.zip")
    assert not (await manager.upload_single_subtitle("42", bad, "movie"))["success"]
    data = "1\n00:00:01,000 --> 00:00:02,000\n中文字幕\n".encode()
    good = UploadFile(BytesIO(data), filename="sample.srt")
    result = await manager.upload_single_subtitle("42", good, "movie")
    assert result["success"] and next(tmp_path.glob("*.srt")).exists()
