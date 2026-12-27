import json
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from backend import api_server, config, subtitle_manager
from backend.config import settings


@pytest.mark.asyncio
async def test_settings_round_trip(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    monkeypatch.setattr(config, "SETTINGS_JSON_PATH", str(path))
    monkeypatch.setattr(config, "_apply_runtime_env", lambda _: None)
    monkeypatch.setattr(subtitle_manager.tmdb_module, "init_tmdb_api", Mock())
    monkeypatch.setattr(subtitle_manager, "config", config.Config())
    monkeypatch.setattr(api_server, "nastool_webhook_handler", Mock())
    apply = Mock()
    monkeypatch.setattr(api_server, "apply_log_level", apply)
    for key in type(settings).model_fields:
        monkeypatch.setattr(settings, key, getattr(settings, key))
    settings.TMDB_API_KEY = "private1"
    settings.PLEX_TOKEN = "private2"
    settings.OPENSUBTITLES_PASSWORD = "private3"
    settings.NASTOOL_WEBHOOK_TOKEN = "private4"
    payload = await api_server.get_settings()
    assert "private" not in payload.model_dump_json()
    assert "tmdbApiKey" in payload.configuredSecrets
    payload.logLevel = "WARNING"
    payload.watchNewMedia = True
    payload.plexToken = ""
    payload.nastoolWebhookToken = "private5"
    result = await api_server.update_settings(payload)
    assert "private" not in json.dumps(result)
    persisted = json.loads(path.read_text())
    assert persisted["TMDB_API_KEY"] == "private1"
    assert persisted["PLEX_TOKEN"] is None
    assert persisted["OPENSUBTITLES_PASSWORD"] == "private3"
    assert persisted["NASTOOL_WEBHOOK_TOKEN"] == "private5"
    assert settings.WATCH_NEW_MEDIA
    apply.assert_called_once_with("WARNING")


@pytest.mark.asyncio
@pytest.mark.parametrize("key,value", [
    ("movieDir", "/"), ("tvDir", "relative"), ("maxConcurrent", 0),
    ("minFileSize", -1), ("autoDownloadDelayMaxSeconds", -1),
    ("plexPathMappings", "broken"), ("nastoolPathMappings", "/a=relative"),
    ("logLevel", "BAD"), ("scanInterval", 0),
])
async def test_bad_config_never_saved(key, value, monkeypatch):
    save = Mock()
    monkeypatch.setattr(api_server.subtitle_manager, "update_settings", save)
    payload = await api_server.get_settings()
    payload.watchNewMedia = True
    setattr(payload, key, value)
    with pytest.raises(HTTPException) as error:
        await api_server.update_settings(payload)
    assert error.value.status_code == 400
    save.assert_not_called()


def test_plex_mapping_boundary(monkeypatch):
    monkeypatch.setattr(settings, "PLEX_PATH_MAPPINGS", "/movies/=/plex/\n/movies/kids=/kids")
    translate = api_server.subtitle_manager._map_path_for_plex
    assert translate("/movies-old/a.mkv") == "/movies-old/a.mkv"
    assert translate("/movies/a.mkv") == "/plex/a.mkv"
    assert translate("/movies/kids/b.mkv") == "/kids/b.mkv"
