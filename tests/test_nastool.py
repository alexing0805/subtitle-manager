import asyncio
from unittest.mock import AsyncMock, Mock

import pytest

from backend.config import settings
from backend.nastool_webhook import NASToolWebhookHandler, NASToolWebhookData
from backend.subtitle_manager import SubtitleManager


@pytest.fixture
def handler(tmp_path, monkeypatch):
    for key, value in dict(MOVIE_DIR=str(tmp_path), TV_DIR="", ANIME_DIR="",
                           NASTOOL_ENABLED=True, AUTO_DOWNLOAD=True, WATCH_NEW_MEDIA=True,
                           SCAN_INTERVAL=1, MIN_FILE_SIZE_MB=0, NASTOOL_WEBHOOK_TOKEN="abc",
                           NASTOOL_PATH_MAPPINGS=f"/nas={tmp_path}").items():
        monkeypatch.setattr(settings, key, value)
    manager = Mock(spec=SubtitleManager)
    manager._is_scan_media_file.side_effect = lambda name, path: True
    manager.search_and_download_subtitle = AsyncMock(return_value=True)
    h = NASToolWebhookHandler(manager)
    h.delay = .01
    h.attempts = 8
    return h


def event(name):
    return NASToolWebhookData(event_type="transfer_finished", file_path="/downloads/source",
                              data={"target_path": "/nas/" + name, "tmdb_id": 12})


async def drain(h):
    while h._active_tasks:
        await asyncio.gather(*h._active_tasks.values())
        await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_late_file_and_duplicate(handler, tmp_path):
    name = "Show.S02E03.mkv"
    assert (await handler.handle_webhook(event(name), "abc"))["status"] == "success"
    assert (await handler.handle_webhook(event(name), "abc"))["status"] == "ignored"
    await asyncio.sleep(.015)
    (tmp_path / name).write_bytes(b"movie")
    await drain(handler)
    download = handler.subtitle_manager.search_and_download_subtitle
    download.assert_awaited_once()
    info = download.await_args.args[0]
    assert (info["path"], info["season"], info["episode"]) == (str(tmp_path / name), 2, 3)


@pytest.mark.asyncio
async def test_guards(handler, tmp_path, monkeypatch):
    assert (await handler.handle_webhook(event("a.mkv"), "bad"))["code"] == 403
    (tmp_path / "link").symlink_to(tmp_path.parent)
    for path in ("link/out.mkv", "../out.mkv", ""):
        assert (await handler.handle_webhook(event(path), "abc"))["status"] == "error"
    monkeypatch.setattr(settings, "AUTO_DOWNLOAD", False)
    assert (await handler.handle_webhook(event("a.mkv"), "abc"))["status"] == "disabled"
    assert not handler._active_tasks


@pytest.mark.asyncio
async def test_poll_baseline_and_chinese(handler, tmp_path):
    (tmp_path / "old.mkv").write_bytes(b"old")
    await handler.poll_once()
    assert not handler._active_tasks
    for name in ["new.mkv", "sample.mkv", "done.mkv", "done.zh.srt"]:
        (tmp_path / name).write_bytes(b"new")
    await handler.poll_once()
    await handler.poll_once()
    await drain(handler)
    download = handler.subtitle_manager.search_and_download_subtitle
    download.assert_awaited_once()
    assert download.await_args.args[0]["filename"] == "new.mkv"


@pytest.mark.asyncio
async def test_timeout_retry_directory(handler, tmp_path):
    handler.attempts = 2
    await handler.handle_webhook(event("season"), "abc")
    await drain(handler)
    assert "超时" in handler.last
    folder = tmp_path / "season"
    folder.mkdir()
    for i in (1, 2):
        (folder / f"show.S01E0{i}.mp4").write_bytes(b"show")
    assert handler.diagnose("/nas/season")["mapped"] == str(folder)
    await handler.handle_webhook(event("season"), "abc")
    await drain(handler)
    assert handler.subtitle_manager.search_and_download_subtitle.await_count == 2


@pytest.mark.asyncio
async def test_threshold_change_rebuilds_baseline(handler, tmp_path, monkeypatch):
    await handler.poll_once()
    (tmp_path / "previously-filtered.mp4").write_bytes(b"small")
    monkeypatch.setattr(settings, "MIN_FILE_SIZE_MB", 5)
    await handler.poll_once()
    assert not handler._active_tasks


@pytest.mark.asyncio
async def test_shutdown_cancels_pending(handler):
    handler.start()
    await handler.handle_webhook(event("pending.mkv"), "abc")
    await handler.close()
    assert handler.poller.done()
    assert not handler._active_tasks
