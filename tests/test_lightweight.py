from unittest.mock import AsyncMock, Mock

import aiohttp
import pytest
from starlette.requests import Request

from backend import api_server
from backend.subtitle_manager import SubtitleManager, settings
from backend.subtitle_sources import AssrtSource, SubHDSource, SubtitleResult


@pytest.mark.asyncio
async def test_art_does_not_consume_search_quota(monkeypatch):
    monkeypatch.setattr(api_server, "rate_limiter", api_server.RateLimiter(1))
    handler = AsyncMock(return_value="ok")

    async def call(method, path):
        request = Request({"type": "http", "method": method, "path": path, "headers": []})
        return await api_server.rate_limit_middleware(request, handler)

    for path in ("/api/art/movie/1", "/api/poster/tvshow/2"):
        assert await call("GET", path) == "ok"
    assert await call("POST", "/api/movies/1/search-subtitles") == "ok"
    assert (await call("POST", "/api/movies/1/search-subtitles")).status_code == 429


@pytest.mark.asyncio
async def test_health_does_not_read_media(monkeypatch):
    stats = Mock()
    monkeypatch.setattr(api_server.subtitle_manager, "get_stats", stats)
    assert (await api_server.health_check()).status == "healthy"
    stats.assert_not_called()


@pytest.mark.asyncio
async def test_scan_without_download(tmp_path, monkeypatch):
    manager = SubtitleManager()
    monkeypatch.setattr(manager, "_record_activity", Mock())
    process = AsyncMock()
    monkeypatch.setattr(manager, "_process_video_with_semaphore", process)
    monkeypatch.setattr(settings, "MIN_FILE_SIZE_MB", 0)
    monkeypatch.setattr(settings, "AUTO_DOWNLOAD", False)
    for name in ("MOVIE_DIR", "TV_DIR", "ANIME_DIR"):
        folder = tmp_path / name
        folder.mkdir()
        (folder / "sample.mkv").touch()
        (folder / "sample.txt").touch()
        monkeypatch.setattr(settings, name, str(folder))
    await manager.scan_and_process()
    status = manager.get_scan_status()
    assert status["totalDiscoveredMedia"] == status["scannedDirectories"] == 3
    assert status["phase"] == "complete" and not status["isScanning"]
    assert status["tree"] == []
    process.assert_not_called()


@pytest.mark.asyncio
async def test_subhd_wechat_required():
    source = SubHDSource()
    session = Mock()
    prepared = AsyncMock(status=200)
    prepared.json.return_value = {"success": True, "url": "/down/1"}
    denied = AsyncMock(status=403)
    denied.json.return_value = {"wechatRequired": True, "pass": False}
    session.post.side_effect = [AsyncMock(__aenter__=AsyncMock(return_value=r))
                                for r in (prepared, denied)]
    session.get.return_value = AsyncMock(__aenter__=AsyncMock(return_value=AsyncMock(status=200)))
    assert await source._resolve_file_url(session, "https://example.org", "/a/1", "1", {}) is None
    assert "微信" in source.last_error


@pytest.mark.asyncio
async def test_assrt_connection_reset(monkeypatch, tmp_path):
    source = AssrtSource()
    monkeypatch.setattr(aiohttp.ClientSession, "get", Mock(side_effect=aiohttp.ClientConnectionError()))
    item = SubtitleResult("1", "Assrt", "test", "zh", "https://example.org/test.zip", 1)
    assert not await source.download(item, str(tmp_path / "test.srt"))
    assert "无法连接" in source.last_error
