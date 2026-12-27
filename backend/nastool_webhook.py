"""
NASTool Webhook 对接模块
接收 NASTool 的 Webhook 通知并自动处理字幕下载
"""

import logging
from typing import Optional, Dict, Any
from pydantic import BaseModel, model_validator, PrivateAttr
from backend.config import settings
from backend.utils import has_chinese_subtitle
from backend.nfo_parser import NFOParser
from backend.subtitle_manager import VIDEO_EXTENSIONS
import re
from pathlib import Path
import asyncio
import os
import time

logger = logging.getLogger(__name__)


class NASToolWebhookData(BaseModel):
    """NASTool Webhook 数据模型"""
    _record: Optional[dict] = PrivateAttr(default=None)
    event: str  # 事件类型: download.completed, media.scraped, etc.
    title: Optional[str] = None
    year: Optional[int] = None
    type: Optional[str] = None  # movie, tv, anime
    media_type: Optional[str] = None
    category: Optional[str] = None
    file_path: Optional[str] = None  # 视频文件路径
    file_name: Optional[str] = None  # 视频文件名
    path: Optional[str] = None
    filepath: Optional[str] = None
    target_path: Optional[str] = None
    transfer_path: Optional[str] = None
    source_path: Optional[str] = None
    original_path: Optional[str] = None
    tmdb_id: Optional[str | int] = None
    imdb_id: Optional[str] = None
    season: Optional[int] = None
    episode: Optional[int] = None
    quality: Optional[str] = None
    site: Optional[str] = None
    message: Optional[str] = None
    # 扩展字段
    media_info: Optional[Dict[str, Any]] = None


    @model_validator(mode="before")
    @classmethod
    def unwrap(cls, value):
        if not isinstance(value, dict):
            return value
        nested = value.get("data")
        fields = {**(nested if isinstance(nested, dict) else {}), **value}
        event = value.get("event") or value.get("event_type")
        if not event and isinstance(nested, dict) and value.get("type"):
            event = value["type"]
            # hsuyelin/nas-tools 的 type 是事件名，媒体类型在 data 内。
            fields["type"] = nested.get("type")
        fields["event"] = event or fields.get("event") or fields.get("event_type")
        fields["target_path"] = fields.get("target_path") or fields.get("dest_path") or fields.get("destination")
        return fields


class NASToolWebhookHandler:
    """NASTool Webhook 处理器"""

    def __init__(self, subtitle_manager):
        self.subtitle_manager = subtitle_manager
        self.supported_events = [
            "download.completed",  # 下载完成
            "media.scraped",       # 媒体刮削完成
            "subtitle.missing",    # 字幕缺失（自定义事件）
            "transfer.completed",  # 文件转移完成
        ]
        self._event_aliases = {
            "download.complete": "download.completed",
            "download.completed": "download.completed",
            "media.scrape": "media.scraped",
            "media.scraped": "media.scraped",
            "subtitle.missing": "subtitle.missing",
            "subtitle-missing": "subtitle.missing",
            "subtitle_missing": "subtitle.missing",
            "transfer.finished": "transfer.completed",
            "download.finished": "download.completed",
            "transfer.complete": "transfer.completed",
            "transfer.completed": "transfer.completed",
        }
        self._active_tasks: dict[str, asyncio.Task] = {}
        self.changed = asyncio.Event()
        self.poller = None
        self.snapshots = {}
        self.identities = {}
        self.last = None
        self.history = []
        self.last_push = None
        self.last_rejected = None
        self.last_poll = None
        self.delay = 3
        self.attempts = 21
        self.slots = asyncio.Semaphore(2)

    @staticmethod
    def roots():
        return {Path(d).resolve() for d in (settings.MOVIE_DIR, settings.TV_DIR, settings.ANIME_DIR)
                if d and Path(d).is_absolute() and Path(d).resolve() != Path("/")}

    def checked(self, path):
        if not path.is_absolute():
            raise ValueError("请使用绝对路径")
        path = path.resolve()
        if path in self.roots() or not any(root in path.parents for root in self.roots()):
            raise ValueError("请指定媒体库内的文件或子目录，检查路径映射")
        return path

    @staticmethod
    def video(path):
        return path.suffix.lower() in VIDEO_EXTENSIONS and not re.search(
            r"(?i)(?:^|[._ -])(?:sample|trailer)(?:$|[._ -])", path.stem)

    def browse(self, directory):
        roots = self.roots()
        if not directory:
            return dict(parent=None, entries=[dict(path=str(root), folder=True) for root in sorted(roots)])
        folder = Path(directory).resolve()
        if folder not in roots:
            self.checked(folder)
        entries = []
        for child in folder.iterdir():
            if child.name.startswith(".") or child.is_symlink():
                continue
            is_dir = child.is_dir()
            if is_dir or (self.video(child) and child.is_file()):
                entries.append(dict(path=str(child), folder=is_dir))
        entries.sort(key=lambda item: (not item["folder"], item["path"]))
        return dict(parent="" if folder in roots else str(folder.parent), entries=entries)

    def remember(self, origin, event, raw, mapped=None):
        record = dict(time=time.strftime("%m-%d %H:%M:%S"), origin=origin, event=event,
                      raw=raw, mapped=mapped, status="pending", message="等待文件稳定")
        self.history = [record, *self.history[:19]]
        if origin == "NASTool":
            self.last_push = record
        return record

    def diagnose(self, path=None):
        result = dict(enabled=settings.NASTOOL_ENABLED, autoDownload=settings.AUTO_DOWNLOAD,
                      supported_events=self.supported_events, endpoint="/api/webhook/nastool",
                      method="POST", pending=len(self._active_tasks), last=self.last,
                      history=[r.copy() for r in self.history], lastPush=self.last_push and self.last_push.copy(),
                      lastPoll=self.last_poll, lastRejected=self.last_rejected)
        try:
            if path:
                target = self.checked(Path(self._apply_path_mappings(path)))
                result["mapped"] = str(target)
                if not target.exists() or not os.access(target, os.R_OK):
                    raise ValueError("路径不可读或尚未入库")
                if not target.is_dir() and not (target.is_file() and self.video(target)):
                    raise ValueError("不是支持的视频文件")
                if target.is_file():
                    result["hasSubtitle"] = has_chinese_subtitle(str(target))
                    if target.stat().st_size < max(1, settings.MIN_FILE_SIZE_MB * 1024**2):
                        raise ValueError("视频小于最小文件大小")
                if not os.access(target if target.is_dir() else target.parent, os.W_OK):
                    raise ValueError("字幕目录不可写")
            if not settings.NASTOOL_ENABLED or not settings.AUTO_DOWNLOAD:
                raise ValueError("需要同时开启 NASTool 和自动下载")
            if not settings.get_subtitle_sources():
                raise ValueError("未选择字幕源")
            return dict(result, status="ok", message="路径可读，目录可写" if path else "已启用回调")
        except (ValueError, OSError, RuntimeError) as exc:
            return dict(result, status="warning", message=str(exc))

    async def handle_webhook(self, data, token=None, simulate=False):
        if not settings.NASTOOL_ENABLED:
            return dict(status="disabled", message="NASTool 对接未启用")
        if settings.NASTOOL_WEBHOOK_TOKEN and token != settings.NASTOOL_WEBHOOK_TOKEN:
            if not simulate:
                self.last_rejected = time.strftime("%m-%d %H:%M:%S")
            return dict(status="error", code=403, message="安全令牌验证失败")
        if self._normalize_event(data.event) not in self.supported_events:
            return dict(status="ignored", message="不支持的事件")
        if not simulate:
            self.last_rejected = None
        raw = self._extract_file_path(data)
        record = self.remember("模拟入库" if simulate else "NASTool", data.event, raw)
        data._record = record

        def finish(status, message):
            record.update(status="failed" if status == "error" else status, message=message)
            return dict(status=status, message=message)

        if not settings.AUTO_DOWNLOAD:
            return finish("disabled", "自动下载未开启")
        if not raw:
            return finish("error", "缺少入库路径")
        try:
            record["mapped"] = self._apply_path_mappings(raw)
            path = await asyncio.to_thread(self.checked, Path(record["mapped"]))
            if (path.is_dir() and data.file_name and Path(data.file_name).name == data.file_name
                    and not (data.target_path or data.transfer_path)):
                path = self.checked(path / data.file_name)
            record["mapped"] = str(path)
            if simulate:
                if not path.is_file() or not self.video(path):
                    return finish("error", "模拟入库只能选择单个已有视频")
                check = await asyncio.to_thread(self.diagnose, raw)
                if check["status"] != "ok":
                    return finish("error", check["message"])
            if path.is_file() and not self.video(path):
                return finish("ignored", "不支持的视频文件")
            if not self.enqueue(path, data):
                return finish("ignored", "任务正在处理中")
            return dict(status="success", message="已排队，等待文件稳定", path=str(path))
        except (ValueError, OSError, RuntimeError) as exc:
            return finish("error", str(exc))

    def enqueue(self, path, data=None):
        key = str(path)
        if key in self._active_tasks:
            return False
        task = asyncio.create_task(self.process(path, data))
        self._active_tasks[key] = task
        task.add_done_callback(lambda _: self._active_tasks.pop(key, None))
        return True

    def report(self, path, message, status, data):
        record = data._record if data else self.remember("新增巡检", "watch", None, str(path))
        if record:
            record.update(status=status, message=message)
        origin = record["origin"] if record else "NASTool"
        self.last = f"{time.strftime('%m-%d %H:%M')} · {origin} · {message} · {path.name}"
        self.subtitle_manager._record_activity("download", self.last, status)

    def probe(self, path):
        if self.checked(path) != path:
            raise ValueError("路径已改变")
        if path.is_dir():
            return tuple(sorted(p for p in path.iterdir()
                                if self.video(p) and not p.is_symlink() and p.is_file())) or None
        if path.is_file() and self.video(path):
            stat = path.stat()
            if stat.st_size > 0 and stat.st_size >= settings.MIN_FILE_SIZE_MB * 1024**2:
                return stat.st_size, stat.st_mtime_ns
        return None

    async def process(self, path, data):
        previous = None
        try:
            for attempt in range(self.attempts):
                if attempt:
                    await asyncio.sleep(self.delay)
                if not settings.AUTO_DOWNLOAD or not (settings.NASTOOL_ENABLED if data else settings.WATCH_NEW_MEDIA):
                    return
                try:
                    current = await asyncio.to_thread(self.probe, path)
                except FileNotFoundError:
                    current = None
                if current and current == previous:
                    if isinstance(current[0], Path):
                        for child in current:
                            item = NASToolWebhookData(event=data.event) if data else None
                            if item and self.enqueue(child, item):
                                item._record = self.remember("目录子任务", data.event, data._record["raw"], str(child))
                            elif not item:
                                self.enqueue(child)
                        if data and data._record:
                            data._record.update(status="completed", message=f"目录内发现 {len(current)} 个视频")
                        return
                    async with self.slots:
                        if not settings.AUTO_DOWNLOAD or not (settings.NASTOOL_ENABLED if data else settings.WATCH_NEW_MEDIA):
                            return
                        if await asyncio.to_thread(self.probe, path) != current:
                            previous = None
                            continue
                        cache = self.subtitle_manager._cache_key_for_video_path(str(path))
                        if cache:
                            self.subtitle_manager._invalidate_library_cache(cache)
                        if await asyncio.to_thread(has_chinese_subtitle, str(path)):
                            self.report(path, "已有中文字幕", "completed", data)
                            return
                        if data and data._record:
                            data._record.update(message="搜索和下载中")
                        info = await asyncio.to_thread(NFOParser.get_video_info_with_nfo, str(path))
                        if data:
                            extra = self._build_video_info(data, str(path))
                            for key in ("year", "tmdb_id", "imdb_id", "season", "episode", "quality", "type"):
                                if extra.get(key) is not None and not info.get(key):
                                    info[key] = extra[key]
                            if data.title or (data.media_info or {}).get("title"):
                                info["title"] = info["name"] = extra["title"]
                        info["path"] = str(path)
                        ok = await self.subtitle_manager.search_and_download_subtitle(info)
                        self.report(path, "字幕已就绪" if ok else "未匹配或下载失败",
                                    "success" if ok else "failed", data)
                        return
                previous = current
            # 大文件可能仍在复制，允许下轮巡检重新发现。
            for files in self.snapshots.values():
                files.discard(path)
            self.report(path, "等待超时，请检查入库路径和最小文件大小", "failed", data)
        except Exception:
            logger.exception("自动下载失败 %s", path)
            self.report(path, "处理异常，请查看日志", "failed", data)

        finally:
            if data and data._record and data._record["status"] == "pending":
                data._record.update(status="cancelled", message="已停止")

    def inventory(self, root):
        def raise_error(error):
            raise error
        files = set()
        for directory, _, names in os.walk(root, onerror=raise_error):
            for name in names:
                path = Path(directory, name)
                if self.video(path) and not path.is_symlink() and self.subtitle_manager._is_scan_media_file(name, str(path)):
                    files.add(path)
        return files

    async def poll_once(self):
        roots = self.roots() if settings.AUTO_DOWNLOAD and settings.WATCH_NEW_MEDIA and settings.SCAN_INTERVAL > 0 else set()
        for old in set(self.snapshots) - roots:
            del self.snapshots[old]
            self.identities.pop(old, None)
        for root in roots:
            try:
                stat = await asyncio.to_thread(root.stat)
                identity = (stat.st_dev, stat.st_ino, settings.MIN_FILE_SIZE_MB)
                files = await asyncio.to_thread(self.inventory, root)
            except OSError as exc:
                logger.warning("巡检目录不可用 %s: %s", root, exc)
                continue
            # 首次只建立基线，避免为历史媒体批量下载。
            if self.identities.get(root) != identity:
                self.snapshots[root] = files
                self.identities[root] = identity
            for path in files - self.snapshots[root]:
                self.enqueue(path)
            self.snapshots[root] = files
            self.last_poll = time.strftime("%m-%d %H:%M:%S")

    async def watch(self):
        while True:
            self.changed.clear()
            try:
                await self.poll_once()
            except Exception:
                logger.exception("新增媒体巡检失败")
            try:
                await asyncio.wait_for(self.changed.wait(), max(1, settings.SCAN_INTERVAL) * 60)
            except asyncio.TimeoutError:
                pass

    def start(self):
        self.poller = asyncio.create_task(self.watch())

    async def close(self):
        tasks = list(self._active_tasks.values())
        if self.poller:
            tasks.append(self.poller)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def _build_video_info(self, data: NASToolWebhookData, resolved_path: Optional[str] = None) -> Dict[str, Any]:
        """
        从 Webhook 数据构建视频信息

        Args:
            data: Webhook 数据

        Returns:
            视频信息字典
        """
        media_info = data.media_info or {}
        media_path = resolved_path or self._extract_file_path(data)
        filename = self._first_non_empty(
            data.file_name,
            media_info.get("file_name"),
            media_info.get("filename"),
            Path(media_path).name if media_path else None,
        )

        video_info = {
            "path": media_path,
            "name": filename,
            "filename": filename,
            "type": self._resolve_media_type(data, media_path or ""),
            "title": self._first_non_empty(
                data.title,
                media_info.get("title"),
                media_info.get("name"),
                media_info.get("media_name"),
                Path(filename).stem if filename else None,
            ),
            "year": self._coerce_int(
                data.year,
                media_info.get("year"),
                media_info.get("release_year"),
            ),
            "tmdb_id": self._first_non_empty(data.tmdb_id, media_info.get("tmdb_id"), media_info.get("tmdbid")),
            "imdb_id": self._first_non_empty(data.imdb_id, media_info.get("imdb_id"), media_info.get("imdbid")),
            "season": self._coerce_int(data.season, media_info.get("season"), media_info.get("season_number")),
            "episode": self._coerce_int(data.episode, media_info.get("episode"), media_info.get("episode_number")),
            "quality": self._first_non_empty(data.quality, media_info.get("quality"), media_info.get("video_quality")),
        }

        # 从文件名解析季集信息（如果是剧集）
        if video_info["type"] == "tv" and (not data.season or not data.episode):
            season, episode = self._parse_episode_info(video_info["filename"])
            if season:
                video_info["season"] = season
            if episode:
                video_info["episode"] = episode

        return video_info

    def _normalize_event(self, event: Optional[str]) -> str:
        raw_event = (event or "").strip().lower()
        normalized = raw_event.replace("_", ".").replace("-", ".")
        return self._event_aliases.get(normalized, normalized)

    def _first_non_empty(self, *values: Any) -> Optional[str]:
        for value in values:
            if isinstance(value, str):
                stripped = value.strip()
                if stripped:
                    return stripped
            elif value is not None:
                return str(value)
        return None

    def _coerce_int(self, *values: Any) -> Optional[int]:
        for value in values:
            if value in (None, ""):
                continue
            try:
                return int(value)
            except (TypeError, ValueError):
                continue
        return None

    def _extract_file_path(self, data: NASToolWebhookData) -> Optional[str]:
        media_info = data.media_info or {}
        candidates = []
        for key in ("target_path", "transfer_path", "dest_path", "destination", "dest",
                    "file_path", "filepath", "full_path", "path", "save_path", "source_path", "original_path"):
            candidates.extend((getattr(data, key, None), media_info.get(key)))
        return self._first_non_empty(*candidates)

    def _resolve_media_type(self, data: NASToolWebhookData, file_path: str) -> str:
        media_info = data.media_info or {}
        raw_type = self._first_non_empty(
            data.type,
            data.media_type,
            data.category,
            media_info.get("type"),
            media_info.get("media_type"),
            media_info.get("category"),
        )

        if raw_type:
            normalized = raw_type.strip().lower()
            if normalized in {"tv", "series", "show", "episode", "season", "电视剧"}:
                return "tv"
            if normalized in {"anime", "animation", "动漫", "动画", "动画片"}:
                return "anime"
            if normalized in {"movie", "film", "电影"}:
                return "movie"

        return self._detect_type(file_path)

    def _parse_path_mappings(self) -> list[tuple[str, str]]:
        from backend.config import settings

        raw_value = settings.NASTOOL_PATH_MAPPINGS or ""
        mappings = []
        for line in raw_value.splitlines():
            entry = line.strip()
            if not entry or "=" not in entry:
                continue
            source_prefix, target_prefix = entry.split("=", 1)
            source_prefix = source_prefix.strip().rstrip("/\\")
            target_prefix = target_prefix.strip().rstrip("/\\")
            if source_prefix and target_prefix:
                mappings.append((source_prefix, target_prefix))
        mappings.sort(key=lambda item: len(item[0]), reverse=True)
        return mappings

    def _apply_path_mappings(self, file_path: str) -> str:
        normalized_path = os.path.normpath(file_path)
        for source_prefix, target_prefix in self._parse_path_mappings():
            normalized_source = os.path.normpath(source_prefix)
            if normalized_path == normalized_source or normalized_path.startswith(normalized_source + os.sep):
                suffix = normalized_path[len(normalized_source):].lstrip("\\/")
                mapped = os.path.join(target_prefix, suffix) if suffix else target_prefix
                logger.info(f"NASTool 路径映射: {file_path} -> {mapped}")
                return mapped
        return file_path

    def _detect_type(self, file_path: str) -> str:
        """
        根据文件路径检测视频类型

        Args:
            file_path: 文件路径

        Returns:
            类型: movie, tv, anime
        """
        path_lower = file_path.lower()

        # 检查路径中是否包含动漫相关关键词
        anime_keywords = ["anime", "动漫", "animation", "动画片"]
        for keyword in anime_keywords:
            if keyword in path_lower:
                return "anime"

        # 检查是否包含剧集相关关键词
        tv_keywords = ["tv", "tvshows", "电视剧", "series", "show"]
        for keyword in tv_keywords:
            if keyword in path_lower:
                return "tv"

        # 检查文件名是否包含季集信息
        if self._has_episode_info(path_lower):
            return "tv"

        return "movie"

    def _has_episode_info(self, filename: str) -> bool:
        """检查文件名是否包含季集信息"""
        patterns = [
            r'[Ss]\d{1,2}[Ee]\d{1,2}',  # S01E01
            r'[Ss]\d{1,2}\s*[Ee]\d{1,2}',  # S01 E01
            r'\d{1,2}[Xx]\d{1,2}',  # 1x01
            r'第\s*\d+\s*集',  # 第01集
            r'[Ee][Pp]?\s*\d+',  # EP01, E01
        ]
        for pattern in patterns:
            if re.search(pattern, filename):
                return True
        return False

    def _parse_episode_info(self, filename: str) -> tuple:
        """
        从文件名解析季集信息

        Args:
            filename: 文件名

        Returns:
            (season, episode) 元组，解析失败返回 (None, None)
        """

        # 尝试匹配 S01E01 格式
        match = re.search(r'[Ss](\d{1,2})[Ee](\d{1,2})', filename)
        if match:
            return int(match.group(1)), int(match.group(2))

        # 尝试匹配 1x01 格式
        match = re.search(r'(\d{1,2})[Xx](\d{1,2})', filename)
        if match:
            return int(match.group(1)), int(match.group(2))

        # 尝试匹配第几季第几集格式
        match = re.search(r'第\s*(\d+)\s*季.*第\s*(\d+)\s*集', filename)
        if match:
            return int(match.group(1)), int(match.group(2))

        return None, None
