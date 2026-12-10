"""Collect public episode metadata for the static site."""

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen
from urllib.robotparser import RobotFileParser
from xml.etree import ElementTree
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
JST = ZoneInfo("Asia/Tokyo")
USER_AGENT = "ComicNippo/1.0"
MAX_BYTES = 5_000_000
HISTORY_DAYS = 30
NON_EPISODES = {"更新スケジュール", "お知らせ", "連載作品一覧"}
THUMBNAIL_CDNS = {
    "alphapolis": {"cdn-image.alphapolis.co.jp"},
    "bunch": {"cdn-scissors.gigaviewer.com"},
    "comichi": {"cdn-public.comici.jp"},
    "kadokomi": {"cdn.comic-walker.com"},
    "magapoke": {"mgpk-cdn.magazinepocket.com"},
    "morning": {"cdn-img.comic-days.com"},
    "nico_rss": {"deliver.cdn.nicomanga.jp"},
    "sofa": {"cdn-scissors.gigaviewer.com"},
    "yanmaga": {"eh96lnrmau.user-space.cdn.idcfcloud.net"},
}


def read_url(url, max_bytes=MAX_BYTES):
    request = Request(url, headers={"User-Agent": USER_AGENT})
    with urlopen(request, timeout=12) as response:
        data = response.read(max_bytes + 1)
        if len(data) > max_bytes:
            raise ValueError("response too large")
        return data


def fetch(source):
    url = source["url"]
    robots_url = urljoin(url, "/robots.txt")
    robots = RobotFileParser(robots_url)
    try:
        rules = read_url(robots_url, 512_000)
    except HTTPError as error:
        if error.code not in (404, 410):
            raise
    else:
        robots.parse(rules.decode("utf-8-sig", errors="replace").splitlines())
        if not robots.can_fetch(USER_AGENT, url):
            raise ValueError("disallowed by robots.txt")
    return read_url(url)


def iso_time(value):
    if not value:
        return None
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        try:
            timestamp = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=JST)
    return timestamp.astimezone(timezone.utc)


def clean(value):
    return re.sub(r"\s+", " ", value or "").strip()


def episode_kind(episode):
    text = unicodedata.normalize("NFKC", episode)
    if re.match(r"^[【\[]?(?:特別)?(?:読み切り|読切|よみきり|ワンショット)", text):
        return "oneshot"
    if re.match(r"^(?:第\s*)?(?:0*1|一)\s*話|^(?:#|Act\.?\s*)0*1(?![\d.])", text, re.I):
        return "first"
    return "regular"


def date_in_heading(text, now):
    match = re.search(r"(\d{1,2})\s*(?:月|/|\.)\s*(\d{1,2})", text)
    if not match:
        raise ValueError("update date not found")
    month, day = map(int, match.groups())
    today = now.astimezone(JST).date()
    for year in (today.year, today.year - 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if candidate <= today:
            return candidate
    raise ValueError("invalid update date")


def next_page(html):
    script = html.find("script", id="__NEXT_DATA__")
    if script is None or script.string is None:
        raise ValueError("page data not found")
    return json.loads(script.string)["props"]["pageProps"]


def image_src(parent, selector="img"):
    image = parent.select_one(selector)
    if image is not None:
        return image.get("data-src") or image.get("src")
    return None


def rss(data, _source, _now):
    root = ElementTree.fromstring(data)
    if root.tag.rsplit("}", 1)[-1] != "rss" or root.find("channel") is None:
        raise ValueError("RSS channel not found")
    for item in root.findall("./channel/item"):
        url = item.findtext("link")
        if not url or not re.fullmatch(r"/episode/\d+/?", urlsplit(url).path):
            continue
        title = clean(item.findtext("description"))
        episode = clean(item.findtext("title"))
        prefixed = re.match(r"^\[([^\]]+)\]\s*(.+)$", episode)
        if prefixed and (not title or prefixed[2] == title):
            episode, title = prefixed.groups()
        if not title or title in NON_EPISODES:
            continue
        published = iso_time(item.findtext("pubDate"))
        if published:
            thumbnail = next((node.get("url") for node in item.findall("enclosure")
                              if node.get("type", "").startswith("image/")), None)
            yield dict(title=title, episode=episode, url=url, when=published, thumbnail=thumbnail)


def comichi(html, _source, now):
    cards = html.select('a[data-log-category="updated_today"][href]:has(.home-series-tile-item-h)')
    if not cards and not html.select_one(".h-main-logo"):
        raise ValueError("publisher homepage layout changed")
    today = now.astimezone(JST).date()
    for anchor in cards:
        heading = anchor.select_one(".home-series-tile-item-h")
        if heading is not None:
            card = anchor.find_parent("li", class_="home-series-tile-item")
            yield dict(title=heading.get_text(strip=True), episode="", url=anchor["href"],
                       when=today, series_only=True, thumbnail=image_src(card) if card else None)


def kadokomi(html, _source, _now):
    queries = next_page(html)["dehydratedState"]["queries"]
    for query in queries:
        if query["queryKey"][0][0] != "/api/series/new":
            continue
        for work in query["state"]["data"]["result"]:
            if not work.get("episode") or not work.get("latestUpdateDate"):
                continue
            episode = work["episode"]
            link = f"/detail/{work['code']}/episodes/{episode['code']}"
            if episode.get("type") == "latest":
                link += "?episodeType=latest"
            kind = episode_kind(episode["title"])
            if work.get("isNewSerialization") and kind == "regular":
                kind = "first"
            yield dict(title=work["title"], episode=episode["title"], url=link,
                       when=iso_time(work["latestUpdateDate"]), kind=kind, thumbnail=work.get("thumbnail"))
        return
    raise ValueError("new series list not found")


def magapoke(html, _source, now):
    heading = html.select_one(".p-index-update__ttl")
    if heading is None:
        raise ValueError("new episodes heading not found")
    day = date_in_heading(heading.get_text(" ", strip=True), now)
    for anchor in html.select(".p-index-update a.c-comic-item[href]"):
        title = anchor.select_one(".c-comic-item__ttl")
        if title and re.fullmatch(r"/title/\d+/episode/\d+", anchor["href"]):
            yield dict(title=title.get_text(strip=True), episode="", url=anchor["href"], when=day,
                       thumbnail=image_src(anchor, ".c-comic-item__thumb img"))


def corona(html, _source, _now):
    for work in next_page(html)["fallbackData"]["comics"]["resources"]:
        episode = work.get("latest_episode")
        if episode and episode.get("published_at"):
            yield dict(title=work["title"], episode=episode["title"],
                       url=f"/episodes/{episode['id']}", when=iso_time(episode["published_at"]))


def gangan(html, _source, _now):
    sections = next_page(html)["data"]["sections"]
    titles = next(section["titleSection"]["titles"] for section in sections if "titleSection" in section)
    for work in titles:
        updated = re.fullmatch(r"(\d{4})\.(\d{2})\.(\d{2})\s*更新", work.get("updated", ""))
        if updated:
            yield dict(title=work["header"], episode="", url=f"/title/{work['titleId']}",
                       when=date(*map(int, updated.groups())), series_only=True)


def bunch(html, _source, now):
    heading = html.select_one('section[class*="LatestUpdated_latest_update"] h2')
    if heading is None:
        raise ValueError("latest updates heading not found")
    day = date_in_heading(heading.get_text(" ", strip=True), now)
    for anchor in html.select("a.gtm-top-thisweek-updated-item[data-series-title][data-episode-title]"):
        oneshot = anchor.select_one('img[alt="読切"]')
        yield dict(title=anchor["data-series-title"], episode=anchor["data-episode-title"],
                   url=anchor["href"], when=day, kind="oneshot" if oneshot else None,
                   thumbnail=image_src(anchor, 'img[src*="cdn-scissors.gigaviewer.com"]'))


def sofa(html, _source, now):
    wrapper = html.select_one(".updated-episodes-wrapper")
    if wrapper is None:
        raise ValueError("latest updates panel not found")
    day = date_in_heading(wrapper.select_one(".updated-episodes-date").get_text(), now)
    for title in wrapper.select("a[href] img[alt]"):
        anchor = title.find_parent("a")
        episode = anchor.select_one(".episode-title")
        if episode:
            yield dict(title=title["alt"], episode=episode.get_text(strip=True),
                       url=anchor["href"], when=day, thumbnail=title.get("data-src"))


def morning(html, _source, _now):
    state = next_page(html)["initialApolloState"]
    group = next(value for key, value in state["ROOT_QUERY"].items() if key.startswith("serialGroup("))
    for key, refs in group.items():
        if not key.startswith("updatedFreeEpisodes("):
            continue
        # This list gives a week-long publication slot. Its opening day is the
        # date shown on the magazine's public updates page.
        since = iso_time(json.loads(key[len("updatedFreeEpisodes("):-1])["since"])
        for reference in refs:
            episode = state[reference["__ref"]]
            series = state[episode["series"]["__ref"]]
            yield dict(title=series["title"], episode=episode["title"],
                       url=episode["permalink"], when=since.astimezone(JST).date(),
                       thumbnail=series.get('subThumbnailUri({"type":"HORIZONTAL_WITH_LOGO"})')
                       or series.get("thumbnailUri"))


def nico_rss(data, _source, _now):
    root = ElementTree.fromstring(data)
    if root.find("channel") is None:
        raise ValueError("RSS channel not found")
    for item in root.findall("./channel/item"):
        title = item.findtext("{*}content_title")
        url = item.findtext("link")
        if title and url and re.fullmatch(r"/watch/mg\d+", urlsplit(url).path):
            yield dict(title=title, episode=item.findtext("{*}episode_title"), url=url,
                       when=iso_time(item.findtext("pubDate")), thumbnail=item.findtext("{*}comic_square_visual"))


def firecross(html, _source, _now):
    title = html.find("h3", string=lambda text: text and text.strip() == "マンガ")
    listings = title.parent.find_next_sibling("div", class_="ebookSeriesList") if title else None
    if listings is None:
        raise ValueError("comic updates list not found")
    for card in listings.select(".seriesList_item"):
        anchor = card.select_one("a.seriesList_itemTitle_single")
        value = card.select_one(".book-meta-value")
        if anchor and value:
            day = date(*map(int, value.get_text(strip=True).split(".")))
            yield dict(title=anchor.get_text(strip=True), episode="", url=anchor["href"],
                       when=day, series_only=True, thumbnail=image_src(card, "img.series-list-img"))


def hifumi(html, _source, _now):
    for card in html.select(".comic__list > li"):
        anchor = card.select_one("figure a[href]")
        heading = card.select_one("figcaption h3")
        published = card.select_one(".date")
        if not (anchor and heading and published):
            continue
        day = re.fullmatch(r"(\d{4})年\s*(\d{1,2})月\s*(\d{1,2})日", published.get_text(strip=True))
        chapter = re.fullmatch(r"(.+?)\s*((?:第\s*)?\d+\s*話.*)", heading.get_text(strip=True))
        if day and chapter and "告知" not in chapter[2]:
            yield dict(title=chapter[1], episode=chapter[2], url=anchor["href"],
                       when=date(*map(int, day.groups())), series_only=True,
                       thumbnail=image_src(anchor))


def alphapolis(html, _source, now):
    if not html.select_one(".mangas-list"):
        raise ValueError("official manga list not found")
    for card in html.select(".mangas-list .official-manga-panel"):
        anchor = card.select_one('a[href^="/manga/official/"]')
        published = card.select_one(".last-update .new")
        title = card.select_one(".manga-info .title")
        if anchor and published and title:
            day = date_in_heading(published.get_text(strip=True), now)
            panel = card.select_one(".panel[data-bg]")
            yield dict(title=title.get_text(strip=True), episode="", url=anchor["href"],
                       when=day, series_only=True, thumbnail=panel["data-bg"] if panel else None)


def souffle(html, _source, _now):
    for card in html.select(".sp-slide"):
        heading = card.select_one(".sf-slider_h1_first a[href]")
        chapter = card.select_one(".sf-slider_h1_second")
        if not (heading and chapter) or not urlsplit(heading["href"]).path.startswith("/manga/"):
            continue
        title = re.search(r"『([^』]+)』", heading.get_text(strip=True))
        dated = re.search(r"-(\d{4})(\d{2})(\d{2})/?$", urlsplit(heading["href"]).path)
        if title and dated:
            yield dict(title=title[1], episode=chapter.get_text(strip=True), url=heading["href"],
                       when=date(*map(int, dated.groups())), thumbnail=image_src(card, "img.sp-image"))


def yanmaga(html, _source, now):
    if not html.select_one("#top-books"):
        raise ValueError("publisher's update section not found")
    today = now.astimezone(JST).date()
    for anchor in html.select('#top-books a.ga-top-today-update-item[href^="/comics/"]'):
        title = anchor.select_one(".mod-book-title")
        if title:
            yield dict(title=title.get_text(strip=True), episode="", url=anchor["href"],
                       when=today, series_only=True, thumbnail=image_src(anchor))


def bigcomics(html, _source, now):
    if not html.select_one(".h-main-logo"):
        raise ValueError("publisher homepage layout changed")
    today = now.astimezone(JST).date()
    for card in html.select(".home-series-tile-item:has(.g-updated-mark)"):
        anchor = card.select_one('a[href$="/new"]:has(.home-series-tile-item-h)')
        if anchor:
            yield dict(title=anchor.get_text(strip=True), episode="", url=anchor["href"],
                       when=today, series_only=True, thumbnail=image_src(card))


def yawaspi(html, _source, _now):
    thumbnails = {
        urlsplit(card["href"]).path.removesuffix("/index.html").rstrip("/"): image_src(card)
        for card in html.select(".newrelease a[href]:has(img)")
    }
    for anchor in html.select(".newrelease__info a[href]:has(dt):has(dd)"):
        notice = anchor.select_one("dd").get_text(" ", strip=True)
        match = re.fullmatch(r"『(.+)』(.+?)を更新しました[。.]?", notice)
        if not match:
            continue
        title, description = match.groups()
        episode = re.search(r"第\s*[0-9０-９]+\s*話[^、。]*|(?:読み切り|読切|よみきり)", description)
        if not episode:
            continue
        day = datetime.strptime(anchor.select_one("dt").get_text(strip=True), "%Y/%m/%d").date()
        href = anchor["href"]
        yield dict(title=title, episode=episode.group(), url=href, when=day,
                   series_only=True, thumbnail=thumbnails.get(urlsplit(href).path.rstrip("/")))


ADAPTERS = {
    "rss": rss, "comichi": comichi, "kadokomi": kadokomi, "magapoke": magapoke,
    "corona": corona, "gangan": gangan, "bunch": bunch, "sofa": sofa, "morning": morning,
    "nico_rss": nico_rss, "firecross": firecross, "hifumi": hifumi,
    "alphapolis": alphapolis, "souffle": souffle, "yanmaga": yanmaga, "bigcomics": bigcomics,
    "yawaspi": yawaspi,
}


def public_thumbnail(source, value):
    if not isinstance(value, str) or not value.strip() or len(value) > 1600:
        return None
    home_host = urlsplit(source["home"]).hostname
    adapter = source["adapter"]
    bare_host = home_host.removeprefix("www.")
    hosts = {home_host, bare_host, *THUMBNAIL_CDNS.get(adapter, ())}
    if adapter == "rss":
        hosts.update(f"{prefix}.{host}" for prefix in ("cdn-img", "cdn-ak-img") for host in (home_host, bare_host))
    if adapter in {"comichi", "bigcomics"}:
        hosts.add(f"cdn-public.{bare_host}")
    try:
        url = urlsplit(urljoin(source["home"], value.strip()))
        if url.scheme != "https" or url.hostname not in hosts or url.username or url.password or url.port is not None:
            return None
    except ValueError:
        return None
    # Do not publish credentials or short-lived signed image links in the snapshot.
    parameters = {key.lower() for key, _ in parse_qsl(url.query, keep_blank_values=True)}
    if any(key.startswith(("x-amz-", "x-goog-")) for key in parameters):
        return None
    if parameters & {"expires", "expiry", "token", "access_token", "signature", "policy", "key-pair-id"}:
        return None
    return urlunsplit((url.scheme, url.netloc, url.path, url.query, "")) if url.path not in ("", "/") else None


def make_entry(source, row, now):
    when = row["when"]
    title = clean(row["title"])
    episode = clean(row["episode"])
    if not when or not title or len(title) > 300 or len(episode) > 250:
        return None
    if isinstance(when, datetime):
        if when > now:
            return None
        day = when.astimezone(JST).date()
    else:
        day = when
    if day > now.astimezone(JST).date():
        return None
    link = urlsplit(urljoin(source["home"], row["url"]))
    hosts = {urlsplit(source["home"]).hostname, *source.get("link_hosts", [])}
    hosts = {host.removeprefix("www.") for host in hosts}
    if link.scheme != "https" or not link.hostname or link.hostname.removeprefix("www.") not in hosts:
        return None
    query = urlencode([pair for pair in parse_qsl(link.query) if pair[0] == "episodeType"])
    url = urlunsplit((link.scheme, link.netloc, link.path.rstrip("/"), query, ""))
    key = f"{source['id']}:{url}"
    if row.get("series_only"):
        key += f":{day}:{episode}"
    item = dict(id=hashlib.sha256(key.encode()).hexdigest()[:24],
                source=source["id"], title=title, episode=episode, url=url,
                date=day.isoformat(), kind=row.get("kind") or episode_kind(episode))
    if row.get("series_only"):
        item["seriesOnly"] = True
    if isinstance(when, datetime):
        item["publishedAt"] = when.isoformat(timespec="seconds")
    thumbnail = public_thumbnail(source, row.get("thumbnail"))
    if thumbnail:
        item["thumbnail"] = thumbnail
    return item


def collect_source(source, now):
    try:
        raw = fetch(source)
        adapter = source["adapter"]
        data = raw if adapter in {"rss", "nico_rss"} else BeautifulSoup(raw, "html.parser", from_encoding="utf-8")
        entries = []
        for row in ADAPTERS[adapter](data, source, now):
            entry = make_entry(source, row, now)
            if entry:
                entries.append(entry)
        if not entries and adapter not in {"comichi", "yanmaga", "bigcomics", "alphapolis"}:
            raise ValueError("no usable updates in response")
        return entries, None
    except (OSError, ValueError, KeyError, TypeError, AttributeError, StopIteration, ElementTree.ParseError) as error:
        return [], str(error) or type(error).__name__


def write_snapshot(path, snapshot):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    temporary.replace(path)


def apply_serialization(items, registrations):
    by_work = {
        (clean(work["title"]), source): (role, work["origin"])
        for work in registrations
        for source, role in work["sources"].items()
    }
    for item in items:
        item.pop("serialization", None)
        item.pop("serializationOrigin", None)
        match = by_work.get((clean(item["title"]), item["source"]))
        if match:
            item["serialization"], item["serializationOrigin"] = match


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "site/data/updates.json")
    args = parser.parse_args()
    sources = json.loads((ROOT / "sources.json").read_text(encoding="utf-8"))
    prior = json.loads(args.output.read_text(encoding="utf-8")) if args.output.exists() else {}
    now = datetime.now(timezone.utc)
    checked = now.isoformat(timespec="seconds")
    cutoff = (now.astimezone(JST).date() - timedelta(days=HISTORY_DAYS - 1)).isoformat()
    previous_sources = {source["id"]: source for source in prior.get("sources", [])}
    source_ids = {source["id"] for source in sources}
    retained = {item["id"]: item for item in prior.get("items", [])
                if item["source"] in source_ids and item["date"] >= cutoff}
    results = []
    succeeded = 0
    with ThreadPoolExecutor(max_workers=8) as pool:
        for source, (entries, error) in zip(sources, pool.map(lambda source: collect_source(source, now), sources)):
            record = {key: source[key] for key in ("id", "name", "publisher", "label", "home")}
            record["status"] = "error" if error else ("ok" if entries else "empty")
            record["lastSuccess"] = previous_sources.get(source["id"], {}).get("lastSuccess") if error else checked
            results.append(record)
            if error:
                print(f"{source['name']}: {error}", file=sys.stderr)
                continue
            succeeded += 1
            print(f"{source['name']}: {len(entries)}")
            for item in entries:
                if item["date"] >= cutoff:
                    retained[item["id"]] = item
    if not succeeded:
        raise SystemExit("All sources failed. The previous snapshot was preserved.")
    items = sorted(retained.values(), key=lambda item: (
        item["date"], item.get("publishedAt", ""), item["id"],
    ), reverse=True)
    registrations = json.loads((ROOT / "serialization.json").read_text(encoding="utf-8"))
    apply_serialization(items, registrations)
    write_snapshot(args.output, {"updatedAt": checked, "sources": results, "items": items})
    print(f"{succeeded}/{len(sources)} sources checked; {len(items)} updates saved.")


if __name__ == "__main__":
    main()
