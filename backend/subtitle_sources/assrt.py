import asyncio
import gzip
import hashlib
import random
from typing import Dict, List
from urllib.parse import urljoin, urlsplit

import aiohttp
from bs4 import BeautifulSoup
from loguru import logger

from . import BaseSubtitleSource, SubtitleResult


class AssrtSource(BaseSubtitleSource):
    """Assrt subtitle source."""

    def __init__(self):
        super().__init__("Assrt")
        self.base_url = "https://assrt.net"
        self.search_url = f"{self.base_url}/sub/"
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
            "Referer": "https://assrt.net/",
        }

    def _minimum_score(self, video_info: dict) -> float:
        if video_info.get("season") and video_info.get("episode"):
            return 0.52
        return 0.48

    async def search(self, video_info: dict) -> List[SubtitleResult]:
        """Search subtitles."""
        results: List[SubtitleResult] = []
        search_terms = self.get_search_terms(video_info)[:6]
        minimum_score = self._minimum_score(video_info)
        logger.info(f"Assrt search terms: {search_terms}")

        try:
            await asyncio.sleep(random.uniform(0.2, 0.6))
            async with aiohttp.ClientSession(headers=self.headers) as session:
                collected: Dict[str, Dict[str, str]] = {}

                for search_term in search_terms:
                    params = {"searchword": search_term, "page": 1}
                    logger.info(f"Assrt searching: {search_term}")

                    async with session.get(self.search_url, params=params, timeout=8) as response:
                        logger.info(f"Assrt status: {response.status}")
                        if response.status == 429:
                            logger.warning("Assrt rate limited")
                            break
                        if response.status != 200:
                            logger.warning(f"Assrt search failed: {response.status}")
                            continue

                        html = await response.text()
                        soup = BeautifulSoup(html, "html.parser")
                        result_items = soup.find_all("div", class_="subitem")
                        logger.info(f"Assrt found {len(result_items)} raw items")

                        for item in result_items:
                            title_elem = item.find("a", class_="introtitle")
                            if not title_elem:
                                continue

                            title = title_elem.get_text(strip=True)
                            detail_url = title_elem.get("href", "")
                            if detail_url and not detail_url.startswith("http"):
                                detail_url = self.base_url + detail_url
                            if not title or not detail_url or detail_url in collected:
                                continue

                            language = "zh-cn"
                            lang_elem = item.find("span", class_="lang")
                            if lang_elem:
                                lang_text = lang_elem.get_text(strip=True)
                                if "繁" in lang_text:
                                    language = "zh-tw"
                                elif "英" in lang_text:
                                    language = "en"

                            collected[detail_url] = {
                                "title": title,
                                "language": language,
                            }

                        if len(collected) >= 16:
                            break

                for detail_url, item in list(collected.items())[:16]:
                    title = item["title"]
                    score = self.score_candidate(title, video_info, base_score=0.30)
                    if score < minimum_score:
                        logger.debug(
                            f"Assrt skip weak match: {title} ({score:.2f} < {minimum_score:.2f})"
                        )
                        continue

                    subtitle_id = hashlib.md5(
                        f"{self.name}_{detail_url}".encode()
                    ).hexdigest()[:12]

                    results.append(
                        SubtitleResult(
                            id=subtitle_id,
                            source=self.name,
                            title=title,
                            language=item["language"],
                            download_url=detail_url,
                            score=score,
                            file_format="srt",
                        )
                    )
        except asyncio.TimeoutError:
            logger.warning("Assrt search timed out")
            raise
        except Exception as exc:
            logger.error(f"Assrt search error: {exc}")
            raise

        results.sort(key=lambda result: result.score, reverse=True)
        logger.info(f"Assrt returning {len(results)} results")
        return results

    def _is_direct_download_url(self, url: str) -> bool:
        """Whether the URL already points to a downloadable ASSRT resource."""
        if not url:
            return False
        lower_url = url.lower()
        # Assrt 的 /xml/sub/<id>/<id>.xml 返回的是详情页 HTML（或字幕元数据），
        # 不是字幕文件本身，必须当作详情页去解析出 /download/ 链接。
        return (
            "/download/" in lower_url
            or lower_url.endswith((".zip", ".gz", ".rar", ".7z", ".srt", ".ass", ".ssa", ".vtt"))
        )

    def _file_link(self, html: str, detail_url: str) -> str | None:
        soup = BeautifulSoup(html, "html.parser")
        for link in soup.select('a[href]'):
            url = urljoin(detail_url, link["href"])
            parsed = urlsplit(url)
            host = parsed.hostname or ""
            if parsed.scheme != "https" or not (host == "assrt.net" or host.endswith(".assrt.net")):
                continue
            if self._is_direct_download_url(parsed.path):
                return url
        return None

    async def _fetch_file(self, session, url, referer):
        """Retry the original link so Assrt can issue a fresh file redirect."""
        timeout = aiohttp.ClientTimeout(total=13, connect=6)
        for attempt in range(3):
            try:
                async with session.get(url, headers={"Referer": referer}, timeout=timeout) as response:
                    if response.status != 200:
                        self.last_error = f"Assrt 文件下载失败（HTTP {response.status}）"
                        self.unavailable = response.status in (403, 429)
                        return None
                    return await response.read()
            except (aiohttp.ClientSSLError, aiohttp.ServerFingerprintMismatch):
                raise
            except (aiohttp.ClientConnectionError, aiohttp.ClientPayloadError, asyncio.TimeoutError):
                if attempt == 2:
                    raise
                logger.warning(f"Assrt 文件传输中断，重试 {attempt + 1}/2")
                await asyncio.sleep(0.5 * 2 ** attempt)

    async def download(self, subtitle_result: SubtitleResult, save_path: str) -> bool | str:
        self.unavailable = False
        self.last_error = None
        try:
            async with aiohttp.ClientSession(headers=self.headers) as session:
                url = subtitle_result.download_url
                referer = self.headers["Referer"]
                if not self._is_direct_download_url(url):
                    async with session.get(url, timeout=12) as response:
                        if response.status != 200:
                            self.last_error = f"Assrt 详情页访问失败（HTTP {response.status}）"
                            return False
                        referer = str(response.url)
                        url = self._file_link(await response.text(), referer)
                        if not url:
                            self.last_error = "Assrt 详情页未找到下载链接"
                            return False

                content = await self._fetch_file(session, url, referer)
                if content is None:
                    return False
                if content.startswith(b"\x1f\x8b"):
                    content = gzip.decompress(content)
                saved = await self._save_download_content(
                    content, save_path, file_url=url, preferred_format=subtitle_result.file_format,
                )
                if saved:
                    return saved
                self.last_error = self.last_error or "Assrt 文件无效或无法保存"
        except asyncio.TimeoutError:
            self.last_error = "Assrt 下载超时，请稍后重试或选择其他字幕源"
        except (aiohttp.ClientConnectionError, aiohttp.ClientPayloadError) as exc:
            self.last_error = "无法连接 Assrt 下载服务器，请稍后重试或选择其他字幕源"
            logger.warning(f"{self.last_error}: {type(exc).__name__}")
        except Exception as exc:
            self.last_error = "Assrt 下载失败，请检查字幕文件或保存路径"
            logger.error(f"Assrt download error: {type(exc).__name__}")
        return False
