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


@pytest.mark.asyncio
async def test_native_transfer_and_simulation(handler, tmp_path, monkeypatch):
    from backend import api_server
    monkeypatch.setattr(api_server, "nastool_webhook_handler", handler)
    remote = "/downloads/Link/Movies"
    monkeypatch.setattr(settings, "NASTOOL_PATH_MAPPINGS", f"{remote}={tmp_path}")
    video = tmp_path / "Example.2020.mkv"
    video.write_bytes(b"movie")
    payload = NASToolWebhookData.model_validate({
        "type": "transfer.finished",
        "data": {"file": "/downloads/cache/raw.mkv", "dest": remote,
                 "target_path": f"{remote}/{video.name}", "media_info": {"type": "movie"}}
    })
    assert payload.event == "transfer.finished"
    assert (await api_server.nastool_videos(str(tmp_path)))["entries"] == [
        {"path": str(video), "folder": False}]
    assert (await handler.handle_webhook(payload, "bad", True))["code"] == 403
    assert not handler.history
    assert (await api_server.nastool_webhook(payload, x_webhook_token="abc", simulate=True))["status"] == "success"
    await drain(handler)
    state = await api_server.nastool_webhook_test()
    assert state["lastPush"] is None
    assert state["history"][0]["origin"] == "模拟入库"
    assert state["history"][0]["status"] == "success"
    assert (await api_server.nastool_webhook(payload, x_webhook_token="abc"))["status"] == "success"
    await drain(handler)
    state = handler.diagnose()
    assert state["lastPush"]["raw"] == f"{remote}/{video.name}"
    assert state["lastPush"]["mapped"] == str(video)
    assert state["lastPush"]["status"] == "success"


@pytest.mark.asyncio
async def test_failure_history_and_picker_boundary(handler, tmp_path):
    (tmp_path / "outside").symlink_to(tmp_path.parent)
    (tmp_path / "notes.txt").touch()
    (tmp_path / "sample.mp4").touch()
    assert not handler.browse(str(tmp_path))["entries"]
    with pytest.raises(ValueError):
        handler.browse(str(tmp_path / "outside"))
    folder = tmp_path / "season"
    folder.mkdir()
    assert (await handler.handle_webhook(event("season"), "abc", True))["status"] == "error"
    assert not handler._active_tasks
    for i in range(22):
        await handler.handle_webhook(event(f"outside/{i}.mkv"), "abc")
    state = handler.diagnose()
    assert len(state["history"]) == 20
    assert state["lastPush"]["status"] == "failed"
    assert not handler._active_tasks
