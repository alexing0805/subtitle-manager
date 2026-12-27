from bs4 import BeautifulSoup

from backend.api_server import serialize_subtitle_result
from backend.subtitle_manager import SubtitleManager
from backend.subtitle_sources import SubHDSource, normalize_release_text


def card(sid, title, release):
    return f"""
    <div class="clearfix">
      <div class="fw-bold"><a href="/a/{sid}">{title}</a></div>
      <div class="view-text"><a href="/a/{sid}">{release}</a></div>
      <div class="text-truncate">
        <span class="text-white">官方字幕</span><span>双语</span>
        <span>简体</span><span>繁体</span><span>英语</span>
        <span>SRT</span><span>ASS</span><span><svg class="bi-chat"></svg>12</span>
      </div>
      <div><svg class="bi-file-earmark-fill"></svg><span>205k</span>
      <svg class="bi-download"></svg><span>1,842</span></div>
      <a href="/u/test">字幕组</a>
    </div>"""


def parse(html, info):
    source = SubHDSource()
    links = BeautifulSoup(html, "html.parser").select('a[href^="/a/"]')
    return [source._parse_search_link(link, info, source.base_url) for link in links]


def test_card_keeps_title_version_and_matches_distinct_releases():
    info = dict(name="Inception", year=2010, resolution="2160p", source="BluRay", group="TEAM")
    release = "Inception.2010.2160p.BluRay-TEAM"
    html = card("A", "盗梦空间", "Inception.2010.1080p.WEB-DL") + card("B", "盗梦空间", release)
    rows = SubtitleManager()._rerank_subtitle_results(parse(html, info), info)
    assert len(rows) == 2 and rows[0].score > rows[1].score
    item = serialize_subtitle_result(rows[0])
    assert item.title == "盗梦空间" and item.filename == release
    assert item.downloadUrl.endswith("/a/B")
    assert item.metaTags == ["双语", "简体", "繁体", "英语", "SRT", "ASS"]
    assert item.downloadCount == 1842 and item.fileSize == "205k"
    assert item.releaseType == "官方字幕" and item.uploader == "字幕组"
    assert item.matchReasons == ["2010", "2160p", "BluRay", "TEAM"]


def test_same_episode_number_from_another_show_is_not_a_match():
    info = dict(name="The Boys", season=4, episode=3)
    assert not any(parse(card("a", "另一部剧", "Other.S04E03.The.Business.of.Boys"), info))
    assert not any(parse(card("b", "黑袍纠察队", "The.Boys.S04E04"), info))
    assert not any(parse(card("c", "黑袍纠察队", "The.Boys.S03E03"), info))
    rows = parse(card("d", "黑袍纠察队 第四季", "The.Boys.S04E03"), info)
    assert rows[0].match_reasons == ["S04E03"]
    assert normalize_release_text("The.Boys.S04E03") == "the boys s04e03"


def test_foreign_only_and_missing_version():
    html = card("x", "示例", "").replace("<span>双语</span>", "").replace("<span>简体</span><span>繁体</span>", "")
    assert not any(parse(html, {"name": "示例"}))
    result = parse(card("y", "示例", ""), {"name": "示例"})[0]
    assert result.filename is None
