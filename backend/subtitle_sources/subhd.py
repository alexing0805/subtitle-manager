import asyncio
import hashlib
import os
import re
from typing import Dict, List
from urllib.parse import quote, urljoin, urlsplit

import aiohttp
from bs4 import BeautifulSoup
from loguru import logger

from . import (
    BaseSubtitleSource, SubtitleResult, build_title_aliases, normalize_release_text,
    _extract_explicit_seasons, _extract_explicit_episodes,
)


class SubHDSource(BaseSubtitleSource):
    """SubHD subtitle source."""

    FORMAT_TOKENS = {"SUP", "ASS", "SSA", "SRT", "VTT", "IDX", "SUB", "SMI"}
    SUPPORTED_SUBTITLE_EXTENSIONS = (".srt", ".ass", ".ssa", ".vtt", ".smi", ".sami", ".sub", ".idx", ".sup")

    def __init__(self):
        super().__init__("SubHD")
        self.verified_gate = None
        self.pending_gate = None
        self.domains = [
            "https://subhd.me",
            "https://subhd.cc",
            "https://subhd.top",
            "https://subhd.one",
            "https://subhdtw.com",
            "https://subhd.tv",
            "https://subhd.com",
        ]
        self.base_url = self.domains[0]
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        }

    async def search(self, video_info: dict) -> List[SubtitleResult]:
        """Search subtitles directly from SubHD pages."""
        search_terms = self.get_search_terms(video_info)[:6]
        logger.info(f"SubHD search terms: {search_terms}")

        for domain in self.domains:
            valid_page = False
            try:
                logger.info(f"Trying SubHD domain: {domain}")
                domain_results: Dict[str, SubtitleResult] = {}

                async with aiohttp.ClientSession() as session:
                    for search_term in search_terms:
                        logger.info(f"SubHD searching: {search_term}")
                        search_url = f"{domain}/search/{quote(search_term)}"

                        async with session.get(search_url, headers=self.headers, timeout=4) as response:
                            if response.status != 200:
                                logger.warning(f"SubHD search failed: {response.status}")
                                if response.status in (403, 429):
                                    return []
                                break

                            html = await response.text()
                            if html.strip().startswith("{") or '"success":false' in html:
                                logger.warning("SubHD returned an error payload")
                                break

                            soup = BeautifulSoup(html, "html.parser")
                            subtitle_links = [
                                link
                                for link in soup.find_all("a", href=True)
                                if "/a/" in link.get("href", "")
                            ]
                            valid_page |= bool(subtitle_links) or bool(soup.title and "subhd" in soup.title.get_text().lower())
                            logger.info(f"SubHD found {len(subtitle_links)} raw links")

                            deduped_links = {}
                            for link in subtitle_links:
                                href = self._normalize_detail_url(link.get("href", ""), domain)
                                text = link.get_text(strip=True)
                                if not href or not text:
                                    continue
                                if href not in deduped_links:
                                    deduped_links[href] = link

                            for link in deduped_links.values():
                                try:
                                    result = self._parse_search_link(link, video_info, domain)
                                except Exception as exc:
                                    logger.debug(f"SubHD parse failed: {exc}")
                                    continue

                                if not result:
                                    continue

                                dedupe_key = result.id
                                existing = domain_results.get(dedupe_key)
                                if existing is None or result.score > existing.score:
                                    domain_results[dedupe_key] = result

                            if len(domain_results) >= 12:
                                break

            except Exception as exc:
                logger.warning(f"SubHD ({domain}) search error: {type(exc).__name__}")
            if domain_results:
                return sorted(domain_results.values(), key=lambda item: item.score, reverse=True)[:12]
            if valid_page:
                break  # All mirrors share the same catalogue.

        logger.info("SubHD returning 0 results")
        return []

    def _parse_search_link(self, link, video_info: dict, domain: str) -> SubtitleResult | None:
        """A card links the work title and release description to the same SID."""
        detail_url = self._normalize_detail_url(link.get("href", ""), domain)
        if not detail_url:
            return None
        card = link.find_parent("div", class_="clearfix") or link.parent
        heading = release = ""
        for anchor in card.select('a[href*="/a/"]'):
            if self._normalize_detail_url(anchor["href"], domain) != detail_url:
                continue
            text = " ".join(anchor.stripped_strings)
            if anchor.find_parent(class_="view-text"):
                release = text
            elif text and not heading:
                heading = text
        title = heading or release or link.get_text(" ", strip=True)
        if not title:
            return None
        filename = release if release and release != title else None
        match_text = " ".join(filter(None, (title, filename)))
        reasons = []
        # Episode names after SxxExx can contain another show's name.
        if video_info.get("season") and video_info.get("episode"):
            prefix = re.split(r"(?i)s[0-9]{1,2}e[0-9]{1,3}", match_text, maxsplit=1)[0]
            aliases = build_title_aliases(video_info)
            # A local filename may include both translated and original titles.
            keys = {
                self._semantic_key(part)
                for alias in aliases
                for part in re.split(r"(?<=[一-鿿])\s+(?=[A-Za-z])|(?<=[A-Za-z])\s+(?=[一-鿿])", alias)
                if len(self._semantic_key(part)) >= 2
            }
            series_key = self._semantic_key(prefix)
            if keys and not any(key in series_key for key in keys):
                return None
            season, episode = int(video_info["season"]), int(video_info["episode"])
            seasons = _extract_explicit_seasons(match_text)
            episodes = _extract_explicit_episodes(match_text)
            if (seasons and season not in seasons) or (episodes and episode not in episodes):
                return None
            if season in seasons and episode in episodes:
                reasons.append(f"S{season:02d}E{episode:02d}")
        elif video_info.get("year") and re.search(r"(?<!\d)" + re.escape(str(video_info["year"])) + r"(?!\d)", match_text):
            reasons.append(str(video_info["year"]))

        tags = []
        release_type = None
        for badge in card.select(".text-truncate > span"):
            if badge.find("svg"):
                continue
            text = badge.get_text(" ", strip=True)
            if not text or len(text) > 28:
                continue
            if "text-white" in badge.get("class", []):
                release_type = text
            elif text not in tags:
                tags.append(text)
        formats = [tag.lower() for tag in tags if tag.upper() in self.FORMAT_TOKENS]
        if "简体" in tags and "繁体" not in tags:
            language = "zh-cn"
        elif "繁体" in tags and "简体" not in tags:
            language = "zh-tw"
        elif {"英语", "英文", "日语", "韩语"} & set(tags) and not {"双语", "简体", "繁体", "中文"} & set(tags):
            return None
        else:
            language = "zh"

        def stat(icon):
            node = card.select_one(icon)
            value = node.find_next_sibling("span") if node else None
            return value.get_text(strip=True) if value else None

        downloads = (stat(".bi-download") or "").replace(",", "")
        author = card.select_one('a[href^="/u/"]')
        sid = detail_url.rsplit("/", 1)[-1]
        # Separate work identity from version evidence so a matching episode
        # does not saturate every score before resolution and group are checked.
        identity = {**video_info, "resolution": None, "source": None, "group": None}
        score = min(0.79, self.score_candidate(match_text, identity, base_score=0.35))
        version = normalize_release_text(filename or title)
        for key, pattern, weight in (
            ("resolution", r"(?<![a-z0-9])(?:720p|1080p|2160p|4k|8k)(?![a-z0-9])", 0.06),
            ("source", r"\b(?:web[ -]?dl|web[ -]?rip|blu[ -]?ray|brrip|hdrip|dvdrip|hdtv)\b", 0.05),
        ):
            expected = video_info.get(key)
            if not expected:
                continue
            found = {self._version_key(token) for token in re.findall(pattern, version)}
            if self._version_key(expected) in found:
                score += weight
                reasons.append(expected)
            elif found:
                score -= weight
        group = video_info.get("group")
        if group and re.search(r"(?<![a-z0-9])" + re.escape(group.lower()) + r"(?![a-z0-9])", version):
            score += 0.07
            reasons.append(group)

        return SubtitleResult(
            id=hashlib.md5(f"SubHD_{sid}".encode()).hexdigest()[:12],
            source=self.name, title=title, filename=filename, language=language,
            download_url=detail_url, score=score, match_reasons=reasons,
            file_format=formats[0] if formats else "",
            summary=" · ".join(filter(None, [release_type, *tags])) or None,
            release_type=release_type, meta_tags=tags,
            download_count=int(downloads) if downloads.isdecimal() else None,
            uploader=author.get_text(strip=True) if author else None,
            file_size=stat(".bi-file-earmark-fill"),
        )

    @staticmethod
    def _version_key(text: str) -> str:
        return re.sub(r"[ -]", "", text.lower()).replace("4k", "2160p")

    @staticmethod
    def _semantic_key(text: str) -> str:
        return "".join(ch for ch in normalize_release_text(text) if ch.isalnum())

    def _normalize_detail_url(self, href: str, domain: str) -> str:
        """Normalize detail page URLs so duplicates collapse reliably."""
        if not href:
            return ""

        url = urljoin(domain + "/", href)
        parsed = urlsplit(url)
        normalized_path = parsed.path.rstrip("/")
        if f"{parsed.scheme}://{parsed.netloc}" not in self.domains:
            return ""
        if not re.fullmatch(r"/a/[a-zA-Z0-9_-]+", normalized_path):
            return ""
        return domain + normalized_path

    async def download(self, subtitle_result: SubtitleResult, save_path: str) -> bool | str:
        """Download subtitles through the SubHD JS download flow.

        SubHD replaced the static ``<a class="down" href="/down/<sid>">`` anchor with a
        three-step JS flow:

        1. ``GET  /a/<sid>``                  detail page
        2. ``POST /api/sub/prepare-download`` ``{"sid": sid}`` -> ``{"url": "/down/<sid>"}``
        3. ``GET  /down/<sid>``               arms a cookie scoped to ``/api/sub/down``
        4. ``POST /api/sub/down``             ``{"sid": sid}`` -> ``{"success", "pass", "url"}``

        Steps 2 and 3 hand out short-lived cookies (5 minutes, one of them scoped to the
        API path), so every request has to share a single client session.
        """
        self.pending_gate = None
        self.unavailable = False
        self.last_error = None
        try:
            original = subtitle_result.download_url or ""
            domain = original.split("/a/")[0]
            if domain not in self.domains or not self._normalize_detail_url(original, domain):
                self.last_error = "SubHD 详情链接无效，请重新搜索"
                return False
            headers = dict(self.headers)
            gate = self.verified_gate
            jar = gate.jar if gate and gate.domain == domain else None
            async with aiohttp.ClientSession(cookie_jar=jar) as session:
                for host in [domain, *(d for d in self.domains if d != domain)]:
                    detail_url = self._normalize_detail_url(original, host)
                    headers["Referer"] = host + "/"
                    try:
                        async with session.get(detail_url, headers=headers, timeout=4) as response:
                            if response.status >= 500:
                                continue
                            if response.status != 200:
                                self.last_error = f"SubHD 详情页访问失败（HTTP {response.status}）"
                                return False
                            detail_html = await response.text()
                            domain = host
                            break
                    except (aiohttp.ClientConnectionError, asyncio.TimeoutError):
                        continue
                else:
                    self.last_error = "SubHD 备用域名均无法连接"
                    self.unavailable = True
                    return False

                sid = self._extract_subtitle_id(detail_url, detail_html)
                if not sid:
                    logger.warning("SubHD subtitle id not found on detail page")
                    return False

                file_url = await self._resolve_file_url(session, domain, detail_url, sid, headers)
                if not file_url:
                    return False

                logger.info(f"Downloading subtitle file: {file_url}")
                headers["Referer"] = domain + "/"
                headers["Accept"] = "*/*"
                async with session.get(file_url, headers=headers, timeout=60) as response:
                    if response.status != 200:
                        logger.warning(f"SubHD file download failed: {response.status}")
                        return False
                    content = await response.read()

            if len(content) < 100:
                logger.warning(f"SubHD content too small: {len(content)} bytes")
                return False

            return await self._save_download_content(content, save_path, file_url=file_url)
        except Exception as exc:
            logger.error(f"SubHD download error: {exc}")
            import traceback

            logger.error(traceback.format_exc())
            return False

    def _extract_subtitle_id(self, detail_url: str, detail_html: str) -> str | None:
        """Read the subtitle id from the download button, falling back to the URL tail."""
        soup = BeautifulSoup(detail_html, "html.parser")
        for selector, attribute in (
            ("button.subtitle-prepare-download[data-sid]", "data-sid"),
            ("button.download-submit[sid]", "sid"),
        ):
            node = soup.select_one(selector)
            if node:
                value = (node.get(attribute) or "").strip()
                if value:
                    return value

        tail = detail_url.rstrip("/").rsplit("/", 1)[-1].strip()
        return tail or None

    async def _resolve_file_url(
        self,
        session: aiohttp.ClientSession,
        domain: str,
        detail_url: str,
        sid: str,
        headers: dict,
    ) -> str | None:
        """Run the prepare-download handshake and return the real subtitle file URL."""
        ajax_headers = dict(headers)
        ajax_headers.update(
            {
                "Accept": "application/json, text/javascript, */*; q=0.01",
                "Content-Type": "application/json; charset=utf-8",
                "X-Requested-With": "XMLHttpRequest",
                "Referer": detail_url,
            }
        )

        temp_url = None
        async with session.post(
            f"{domain}/api/sub/prepare-download",
            json={"sid": sid},
            headers=ajax_headers,
            timeout=15,
        ) as response:
            if response.status == 200:
                try:
                    prepared = await response.json(content_type=None)
                except Exception:
                    prepared = {}
                prepared = prepared if isinstance(prepared, dict) else {}
                prepared_url = str(prepared.get("url") or "")
                if prepared.get("success") and prepared_url.startswith("/down/"):
                    temp_url = domain + prepared_url
                else:
                    logger.warning(f"SubHD prepare-download rejected: {prepared}")
            else:
                logger.warning(f"SubHD prepare-download failed: {response.status}")

        if not temp_url:
            # 老版站点没有预热接口，直接给 /down/<sid>
            temp_url = f"{domain}/down/{sid}"
        logger.info(f"Opening SubHD download page: {temp_url}")

        # 这一页会下发 Path=/api/sub/down 的短期 cookie，缺了它接口会报“临时页面已经失效”
        async with session.get(
            temp_url, headers={**headers, "Referer": detail_url}, timeout=15
        ) as response:
            if response.status != 200:
                logger.warning(f"SubHD download page failed: {response.status}")
                return None
            await response.text()

        api_url = f"{domain}/api/sub/down"
        api_headers = {**ajax_headers, "Referer": temp_url}
        payload = {"sid": sid}
        data: dict = {}

        for attempt in range(2):
            async with session.post(
                api_url, json=payload, headers=api_headers, timeout=15
            ) as response:
                try:
                    data = await response.json(content_type=None)
                except Exception:
                    data = {}
                data = data if isinstance(data, dict) else {}

            if data.get("wechatRequired"):
                from backend.subhd_wechat import Gate
                self.pending_gate = Gate(domain, temp_url, session.cookie_jar, self.headers["User-Agent"])
                self.unavailable = True
                self.last_error = "SubHD 要求微信公众号验证，请在原站手动下载或选择其他字幕源"
                logger.warning(self.last_error)
                return None
            if data.get("turnstileRequired") or "人机验证" in str(data.get("msg", "")):
                self.unavailable = True
                self.last_error = "SubHD 还需要人机验证，请打开原站下载"
                return None
            if response.status != 200:
                self.unavailable = response.status in (403, 429)
                self.last_error = f"SubHD 下载接口拒绝请求（HTTP {response.status}）"
                logger.warning(self.last_error)
                return None

            if data.get("success") and data.get("url"):
                file_url = str(data["url"])
                if not file_url.startswith("http"):
                    file_url = domain + file_url
                return file_url

            if attempt == 0 and data.get("pass") is False and data.get("msg"):
                logger.info("Solving SubHD captcha...")
                code = await self._solve_captcha(str(data["msg"]))
                if not code:
                    logger.warning("SubHD captcha solve failed")
                    return None
                payload["cap"] = code
                continue

            logger.warning(f"SubHD download failed: {data}")
            return None

        return None

    async def _solve_captcha(self, svg_content: str) -> str | None:
        """Solve the SubHD captcha challenge."""
        try:
            from .captcha_solver import SubHDSolver

            solver = SubHDSolver()
            return solver.solve(svg_content)
        except Exception as exc:
            logger.error(f"Captcha solver error: {exc}")
            return None

    def _archive_member_score(self, archive_name: str) -> tuple[int, int, int, str]:
        """Prefer simplified Chinese subtitle members and more usable formats inside archives."""
        raw_name = archive_name.replace("\\", "/").split("/")[-1]
        normalized = raw_name.lower()
        stem, extension = os.path.splitext(normalized)

        format_score = {
            ".srt": 90,
            ".ass": 80,
            ".ssa": 78,
            ".vtt": 72,
            ".smi": 68,
            ".sami": 68,
            ".sup": 55,
            ".idx": 50,
            ".sub": 48,
        }.get(extension, 0)

        has_simplified = ("简" in raw_name) or ("chs" in normalized)
        has_traditional = ("繁" in raw_name) or ("cht" in normalized)
        has_bilingual = ("双语" in raw_name) or ("中英" in raw_name)
        has_chinese = has_simplified or has_traditional or any(marker in stem for marker in ("zh", "zho", "chi", "中文", "中字"))
        has_foreign_only = any(marker in stem for marker in ("eng", "english", "英文", "英语", "jpn", "japanese", "日语", "korean", "韩语")) and not has_chinese

        priority_bucket = 0
        if has_simplified and has_bilingual:
            priority_bucket = 5
        elif has_simplified:
            priority_bucket = 4
        elif has_bilingual and not has_traditional:
            priority_bucket = 3
        elif has_traditional:
            priority_bucket = 2
        elif has_chinese:
            priority_bucket = 1

        language_score = 0
        if has_chinese:
            language_score += 80
        if has_simplified:
            language_score += 40
        if has_traditional:
            language_score -= 10
        if has_bilingual:
            language_score += 15
        if has_foreign_only:
            language_score -= 40

        return (priority_bucket, language_score, format_score, normalized)

    def _pick_archive_member(self, names: List[str]) -> str | None:
        """Pick the best subtitle member from a compressed archive."""
        candidates = [
            name for name in names
            if os.path.splitext(name)[1].lower() in self.SUPPORTED_SUBTITLE_EXTENSIONS
        ]
        if not candidates:
            logger.info(f"SubHD archive subtitle candidates: none from {names}")
            return None
        scored = sorted(((name, self._archive_member_score(name)) for name in candidates), key=lambda item: item[1], reverse=True)
        logger.info(
            "SubHD archive subtitle candidates: " + ", ".join(
                f"{name}=>bucket={score[0]},lang={score[1]},fmt={score[2]}" for name, score in scored
            )
        )
        selected = scored[0][0]
        logger.info(f"SubHD archive subtitle selected: {selected}")
        return selected
