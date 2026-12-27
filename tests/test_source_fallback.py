import asyncio
import hashlib
import io
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, Mock
from zipfile import ZipFile

import pytest

from backend import subtitle_manager as manager_module
from backend.subtitle_manager import SubtitleManager, settings
from backend.subtitle_sources import ShooterSource, SubtitleResult, get_source


def candidate(name, number):
    return SubtitleResult(str(number), name, "Example 2020", "zh-CN", str(number), 0.9)


def test_shooter_four_chunks(tmp_path):
    path = tmp_path / "video.mkv"
    chunks = [bytes([n]) * 4096 for n in range(12)]
    path.write_bytes(b"".join(chunks))
    expected = ";".join(hashlib.md5(chunks[i]).hexdigest() for i in (1, 8, 4, 10))
    assert ShooterSource()._calculate_file_hash(str(path)) == expected


@pytest.mark.asyncio
@pytest.mark.parametrize("entry", ["scan", "webhook"])
async def test_cross_source_download(entry, tmp_path, monkeypatch):
    manager = SubtitleManager()
    video = tmp_path / "Example.2020.mkv"
    video.touch()
    hits = [candidate("SubHD", i) for i in range(4)]
    hits.extend([candidate("Assrt", 5), candidate("OpenSubtitles", 6)])
    calls = []

    async def download(item, path):
        calls.append(item.source)
        if item.source == "SubHD":
            return False
        if item.source == "Assrt":
            raise TimeoutError()
        Path(path).write_text("1\n00:00:01,000 --> 00:00:03,000\n这是一条用于测试的中文字幕。\n")
        return path

    monkeypatch.setattr(manager_module, "get_source", lambda name: Mock(download=download, unavailable=False))
    monkeypatch.setattr(manager, "_search_subtitles", AsyncMock(return_value=hits))
    monkeypatch.setattr(manager, "_throttle_auto_requests", AsyncMock())
    monkeypatch.setattr(manager, "_refresh_plex_media", AsyncMock())
    monkeypatch.setattr(manager, "_record_activity", Mock())
    if entry == "scan":
        assert await manager._process_video(str(video))
    else:
        from backend import api_server
        from backend.nastool_webhook import NASToolWebhookHandler, NASToolWebhookData

        video.write_bytes(b"movie")
        for key, value in dict(MOVIE_DIR=str(tmp_path), MIN_FILE_SIZE_MB=0, AUTO_DOWNLOAD=True,
                               NASTOOL_ENABLED=True, NASTOOL_WEBHOOK_TOKEN="test",
                               NASTOOL_PATH_MAPPINGS=f"/media={tmp_path}").items():
            monkeypatch.setattr(settings, key, value)
        handler = NASToolWebhookHandler(manager)
        handler.delay = 0
        monkeypatch.setattr(api_server, "nastool_webhook_handler", handler)
        payload = NASToolWebhookData(event="transfer.completed", target_path="/media/" + video.name)
        for _ in range(2):
            response = await api_server.nastool_webhook(payload, x_webhook_token="test")
            assert response["status"] == "success"
            await asyncio.gather(*handler._active_tasks.values())
        assert "已有中文字幕" in handler.last
        manager._search_subtitles.assert_awaited_once()
    assert calls == ["SubHD", "Assrt", "OpenSubtitles"]
    assert "中文字幕" in next(tmp_path.glob("*.srt")).read_text()
    manager._refresh_plex_media.assert_awaited_once()


@pytest.mark.asyncio
async def test_only_search_selected_enabled_source(monkeypatch):
    manager = SubtitleManager()
    monkeypatch.setattr(settings, "SUBTITLE_SOURCES", "subhd,opensubtitles")
    monkeypatch.setattr(settings, "TMDB_API_KEY", None)
    source = Mock(search=AsyncMock(return_value=[candidate("OpenSubtitles", 1)]))
    factory = Mock(return_value=source)
    monkeypatch.setattr(manager_module, "get_source", factory)
    assert await manager._search_subtitles({"name": "Example"}, "OpenSubtitles")
    assert not await manager._search_subtitles({"name": "Example"}, "assrt")
    factory.assert_called_once_with("opensubtitles")


@pytest.mark.asyncio
@pytest.mark.parametrize("provider", ["subhd", "assrt", "opensubtitles", "shooter"])
async def test_zip_signature_overrides_format_hint(tmp_path, provider):
    archive = io.BytesIO()
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("test.chs.ass", "[Script Info]")
    source = get_source(provider)
    target = str(tmp_path / "test.srt")
    saved = await source._save_download_content(archive.getvalue(), target, preferred_format="srt")
    assert Path(saved).suffix == ".ass"
    assert Path(saved).read_text() == "[Script Info]"
    assert not await source._save_download_content(b"<html>failed</html>", target)
    assert not Path(target).exists()


def test_retry_old_failures_after_cooldown():
    manager = SubtitleManager()
    assert manager._retry_due("old")
    manager._record_failure("old")
    assert not manager._retry_due("old")
    manager.file_timestamps["old"] = (datetime.now() - timedelta(days=2)).isoformat()
    assert manager._retry_due("old")


@pytest.mark.asyncio
async def test_assrt_retry_same_link(monkeypatch):
    import aiohttp

    source = get_source("assrt")
    session = Mock()
    response = AsyncMock(status=200)
    response.read.return_value = b"subtitle"
    session.get.side_effect = [
        aiohttp.ClientConnectionError(), aiohttp.ClientConnectionError(),
        AsyncMock(__aenter__=AsyncMock(return_value=response)),
    ]
    monkeypatch.setattr("asyncio.sleep", AsyncMock())
    link = "https://assrt.net/download/1/file.zip"
    assert await source._fetch_file(session, link, "https://assrt.net/") == b"subtitle"
    assert [call.args[0] for call in session.get.call_args_list] == [link] * 3


@pytest.mark.asyncio
async def test_assrt_respects_rate_limit():
    source = get_source("assrt")
    session = Mock()
    session.get.return_value = AsyncMock(__aenter__=AsyncMock(return_value=AsyncMock(status=429)))
    assert await source._fetch_file(session, "https://assrt.net/download/1/file.zip", "") is None
    session.get.assert_called_once()
    assert source.unavailable and "429" in source.last_error


@pytest.mark.asyncio
async def test_assrt_notice_only_zip(tmp_path):
    archive = io.BytesIO()
    with ZipFile(archive, "w") as zipped:
        zipped.writestr("notice.txt", "No subtitles")
    source = get_source("assrt")
    assert not await source._save_download_content(archive.getvalue(), str(tmp_path / "test.srt"))
    assert "没有支持的字幕" in source.last_error
    assert not list(tmp_path.iterdir())


def test_subhd_detail_stays_on_working_mirror():
    source = get_source("subhd")
    assert source.domains[0] == "https://subhd.me"
    assert len(set(source.domains)) == 7
    normalize = source._normalize_detail_url
    assert normalize("https://subhd.tv/a/58k0EQ?ref=1", source.base_url) == "https://subhd.me/a/58k0EQ"
    assert not normalize("https://example.org/a/58k0EQ", source.base_url)


@pytest.mark.asyncio
async def test_subhd_detail_failover_stops_at_verification(monkeypatch):
    import aiohttp

    source = get_source("subhd")
    item = candidate("SubHD", 1)
    item.download_url = source.base_url + "/a/58k0EQ"
    page = AsyncMock(status=200)
    page.text.return_value = "<html></html>"
    get = Mock(side_effect=[TimeoutError(), AsyncMock(__aenter__=AsyncMock(return_value=page))])
    monkeypatch.setattr(aiohttp.ClientSession, "get", get)
    resolve = AsyncMock(return_value=None)
    monkeypatch.setattr(source, "_resolve_file_url", resolve)
    assert not await source.download(item, "unused.srt")
    assert get.call_count == 2
    assert resolve.await_args.args[1:4] == (source.domains[1], source.domains[1] + "/a/58k0EQ", "58k0EQ")
