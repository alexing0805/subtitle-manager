from typing import List

import aiohttp
from loguru import logger

from backend.config import settings
from . import BaseSubtitleSource, SubtitleResult, build_search_terms


class OpenSubtitlesSource(BaseSubtitleSource):
    """OpenSubtitles API source."""

    def __init__(self):
        super().__init__("OpenSubtitles")
        self.api_url = "https://api.opensubtitles.com/api/v1"
        self.api_key = None
        self.token = None
        # 最近一次下载失败的原因，供上层拼进用户可见的错误提示
        self.last_error = None

    def _load_config(self):
        self.api_key = settings.OPENSUBTITLES_API_KEY
        self.username = settings.OPENSUBTITLES_USERNAME
        self.password = settings.OPENSUBTITLES_PASSWORD

    async def search(self, video_info: dict) -> List[SubtitleResult]:
        """Search subtitles from OpenSubtitles."""
        results: List[SubtitleResult] = []
        self._load_config()
        if not self.api_key:
            logger.warning("OpenSubtitles API key not configured, skipping")
            return results

        search_terms = build_search_terms(video_info)
        query = search_terms[0] if search_terms else video_info.get("name", "")
        logger.info(f"OpenSubtitles query: {query}")

        try:
            async with aiohttp.ClientSession() as session:
                headers = {
                    "Api-Key": self.api_key,
                    "User-Agent": "SubtitleManager/1.0",
                }
                params = {
                    "languages": "zh-cn,zh-tw",
                    "query": query,
                }

                if video_info.get("imdb_id"):
                    imdb_id = str(video_info["imdb_id"]).removeprefix("tt")
                    if imdb_id.isdigit():
                        params["imdb_id"] = imdb_id

                if video_info.get("season") and video_info.get("episode"):
                    params["season_number"] = video_info["season"]
                    params["episode_number"] = video_info["episode"]

                logger.info(f"OpenSubtitles params: {params}")
                async with session.get(
                    f"{self.api_url}/subtitles",
                    headers=headers,
                    params=params,
                    timeout=30,
                ) as response:
                    logger.info(f"OpenSubtitles status: {response.status}")
                    if response.status != 200:
                        text = await response.text()
                        logger.warning(f"OpenSubtitles search failed: {response.status}, {text[:200]}")
                        return results

                    data = await response.json()
                    subtitles = data.get("data", [])
                    logger.info(f"OpenSubtitles found {len(subtitles)} raw items")

                    for subtitle in subtitles:
                        try:
                            attributes = subtitle.get("attributes", {})
                            files = attributes.get("files", [])
                            if not files:
                                continue

                            file_info = files[0]
                            if not file_info.get("file_id"):
                                continue
                            title = attributes.get("release") or file_info.get("file_name") or query
                            results.append(
                                SubtitleResult(
                                    id=str(subtitle.get("id") or file_info["file_id"]),
                                    source=self.name,
                                    title=title,
                                    language=attributes.get("language", "zh"),
                                    download_url=str(file_info["file_id"]),
                                    score=self._calculate_score(attributes, video_info),
                                    file_format=attributes.get("format", "srt"),
                                    download_count=attributes.get("download_count"),
                                    votes=attributes.get("votes"),
                                    rating=attributes.get("ratings"),
                                )
                            )
                        except Exception as exc:
                            logger.debug(f"OpenSubtitles item parse failed: {exc}")
        except Exception as exc:
            logger.error(f"OpenSubtitles search error: {exc}")

        results.sort(key=lambda item: item.score, reverse=True)
        logger.info(f"OpenSubtitles returning {len(results)} results")
        return results

    def _calculate_score(self, attributes: dict, video_info: dict) -> float:
        release = attributes.get("release") or ""
        base_score = 0.35

        download_count = attributes.get("download_count") or 0
        if download_count > 5000:
            base_score += 0.08
        elif download_count > 1000:
            base_score += 0.05
        elif download_count > 200:
            base_score += 0.03

        return self.score_candidate(release, video_info, base_score=base_score)

    @staticmethod
    def _explain_download_failure(status: int, body: str) -> str:
        """Turn an OpenSubtitles failure response into a human readable reason."""
        lowered = (body or "").lower()

        if status == 406 or "quota" in lowered or "per 24 hours" in lowered:
            return "OpenSubtitles 下载额度已用完，请稍后重试或选择其他字幕源"
        if status == 429:
            return "OpenSubtitles 限流，请稍后重试"
        if status in (401, 403) or "api key" in lowered:
            return "OpenSubtitles API Key 无效或无权限，请检查设置"
        if status == 404:
            return "OpenSubtitles 上该字幕文件已失效"
        return f"OpenSubtitles 返回 HTTP {status}"

    async def download(self, subtitle_result: SubtitleResult, save_path: str) -> bool | str:
        """Download a subtitle file from OpenSubtitles."""
        self._load_config()
        self.unavailable = False
        self.last_error = None
        if not self.api_key:
            self.unavailable = True
            self.last_error = "未配置 OpenSubtitles API Key，请在设置页填写"
            return False

        try:
            async with aiohttp.ClientSession() as session:
                headers = {
                    "Api-Key": self.api_key,
                    "User-Agent": "SubtitleManager/1.0",
                }
                payload = {"file_id": int(subtitle_result.download_url)}

                async with session.post(
                    f"{self.api_url}/download",
                    headers=headers,
                    json=payload,
                    timeout=30,
                ) as response:
                    if response.status != 200:
                        text = await response.text()
                        self.unavailable = response.status in (401, 403, 406, 429)
                        self.last_error = self._explain_download_failure(response.status, text)
                        logger.error(
                            f"OpenSubtitles download link failed: {response.status} | "
                            f"{self.last_error} | {text[:200]}"
                        )
                        return False

                    data = await response.json()
                    download_link = data.get("link")
                    if not download_link:
                        self.last_error = "OpenSubtitles 未返回下载地址"
                        logger.error("OpenSubtitles download link missing")
                        return False

                async with session.get(download_link, timeout=30) as file_response:
                    if file_response.status != 200:
                        self.last_error = f"OpenSubtitles 文件下载失败（HTTP {file_response.status}）"
                        logger.error(f"OpenSubtitles file download failed: {file_response.status}")
                        return False

                    content = await file_response.read()
                    saved_path = await self._save_download_content(
                        content,
                        save_path,
                        file_url=download_link,
                        preferred_format=subtitle_result.file_format,
                    )
                    if saved_path:
                        logger.info(f"Subtitle downloaded: {saved_path}")
                        return saved_path
                    self.last_error = "OpenSubtitles 字幕内容无法保存（可能是无效文件）"
                    logger.error("OpenSubtitles subtitle save failed")
                    return False
        except Exception as exc:
            self.last_error = f"OpenSubtitles 下载异常: {exc}"
            logger.error(f"OpenSubtitles download error: {exc}")

        return False
