"""Juilliard -- server-rendered Drupal 10 performance calendar.

Unlike the Omaha Symphony's JS calendar, Juilliard's renders events right
in the HTML, paginated with ?page=N. Each event block carries a date, a
title linking to /event/{id}/{slug}, a venue, one or more type tags
(Music, Chamber Music, Recital, Orchestra, Live Streaming, ...), and a time.

Online detection is explicit and reliable here: Juilliard tags streamed
performances with the "Live Streaming" performance type and/or places them
at the "Livestream" / "Streaming Event" venues. With online_only=True we
keep just those -- the point of including Juilliard in an Omaha calendar is
the performances you can actually watch from Omaha.

The HTML selectors were rewritten 2026-12-18 against page 0 as the runner
received it on 2026-12-15 (the `debug-samples` artifact): each day is an
`li.event-group` whose `h2.event-group-date` carries `data-date`
(YYYY-MM-DD), and each event an `article.event-performance-calendar` with
the title link, a venue field, a tag list and a `<time>`. The earlier
best-effort parser read only the title's tiny wrapper div, so it saw no
venue, tags or time: 1 of ~200 streamed events got through, and only
because "Livestreamed" was in its title.

Times are New York wall-clock. The `<time datetime>` attribute ends in "Z"
but is NOT UTC -- "2026-12-15T16:00:00Z" displays as "4:00PM" -- so the
"Z" is dropped and the time is taken as America/New_York, which normalize
then converts to Omaha time (an 8pm stream is 7pm here).
"""

from __future__ import annotations

import hashlib
import re
import time
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dateutil import parser as dtparse

from adapters.base import Adapter
from models import Event

CALENDAR_URL = "https://www.juilliard.edu/stage-beyond/performance/calendar"
STREAMING_VENUES = {"livestream", "streaming event"}
STREAMING_TYPES = {"live streaming"}
NEW_YORK = ZoneInfo("America/New_York")
# A page is 20 events, about 4-5 days in December 2026, so 20 pages reach
# roughly three months ahead -- not the whole season (700+ performances).
# Kept at 20 deliberately: more pages is more load on a site that is already
# wary of us, and each weekly run moves the window forward anyway.
MAX_PAGES = 20
# juilliard.edu's robots.txt sets no Crawl-delay, but up to 20 pages back to
# back is a burst from a site that is already wary of us. Pace them the way
# the sites that do set one ask for (~3 minutes a week at most) -- and the
# request for a Cloudflare allowance promises exactly this.
PAGE_DELAY_SECONDS = 10
DEBUG_DIR = Path(__file__).resolve().parent.parent / "debug"


class JuilliardAdapter(Adapter):
    name = "juilliard"
    source_label = "Juilliard"
    channel = "online"
    fixture_ext = "json"   # offline fixture is structured; live path parses HTML

    def __init__(self, online_only: bool = True,
                 page_url_template: str | None = None):
        self.online_only = online_only
        # Optional override for the real "Load More" endpoint, if you capture
        # it from devtools. Must contain "{page}".
        self.page_url_template = page_url_template

    def fetch_raw(self) -> Any:
        """Fetch calendar pages, stopping as soon as one adds nothing new
        (a repeat of an earlier page, or a page with no event links).

        The calendar's "Load More" is JavaScript. Whether `?page=N` also
        works server-side could not be confirmed, so this must handle BOTH
        cases safely: if pagination works we keep going; if the server
        ignores `?page` and returns page 1 every time, the identical-content
        check stops us after the second fetch instead of re-parsing the same
        HTML a dozen times.

        If you want the events beyond page 1 and `?page=` turns out not to
        work, open the calendar in a browser with devtools' Network tab
        open, click "Load More", and copy the request URL it fires. Pass
        that pattern as `page_url_template` (it takes `{page}`).
        """
        pages: list[str] = []
        seen_digests: dict[str, int] = {}
        log: list[dict] = []
        # Published in status.json: until 2026-11-16 Juilliard only ever
        # 403'd, so its live HTML has never been checked against the parser.
        # Registered before fetching so a refusal mid-run still shows the
        # pages that came back first.
        self.diagnostics["fetch"] = {"pages": log,
                                     "stopped": "error -- see per_source"}
        stop = f"reached MAX_PAGES ({MAX_PAGES})"
        for page in range(MAX_PAGES):
            if page:
                time.sleep(PAGE_DELAY_SECONDS)
            url = (self.page_url_template.format(page=page)
                   if self.page_url_template else CALENDAR_URL)
            params = {} if self.page_url_template else ({"page": page} if page else {})
            resp = self._get(url, **params)
            html = resp.text
            digest = hashlib.sha1(html.encode()).hexdigest()
            title = re.search(r"<title[^>]*>(.*?)</title>", html, re.S | re.I)
            links = len(re.findall(r'href="[^"]*/event/', html))
            log.append({"page": page, "status": resp.status_code,
                        "url": str(resp.url), "bytes": len(html),
                        "title": " ".join(title.group(1).split())[:100] if title else None,
                        "event_links": links, "sha1": digest[:10]})
            if page == 0:
                _save_sample(html)
            if digest in seen_digests:
                # Server ignored the page parameter -- further fetches would
                # return the same HTML. Stop rather than hammering the site.
                stop = f"page {page} repeats page {seen_digests[digest]}"
                break
            seen_digests[digest] = page
            if not links:
                # Past the end of the season -- or not the calendar at all
                # (a challenge or error page served as 200). Either way more
                # pages won't help. On 2026-11-16 the runner's build took
                # ~4 extra minutes -- likely all 20 pages -- for 0 events.
                stop = f"page {page} has no /event/ links"
                break
            pages.append(html)
        self.diagnostics["fetch"]["stopped"] = stop
        return "\n".join(pages)

    def parse(self, raw: Any) -> list[Event]:
        if isinstance(raw, (list, dict)):
            rows = raw["events"] if isinstance(raw, dict) else raw
            return self._from_rows(rows)
        return self._from_html(raw)

    def _from_rows(self, rows: list[dict]) -> list[Event]:
        events: list[Event] = []
        for r in rows:
            online = self._is_online(r.get("venue"), r.get("types", []))
            if self.online_only and not online:
                continue
            events.append(self._build(r, online))
        return events

    def _from_html(self, html: str) -> list[Event]:
        soup = BeautifulSoup(html, "html.parser")
        events: list[Event] = []
        # Each stage is counted, so a 0 in status.json says *where* the
        # events went: no day groups (layout changed), event links outside
        # any article (markup changed), no usable time, or simply none
        # tagged as streamed.
        n = {"day_groups": 0, "articles": 0, "event_links": 0,
             "links_outside_articles": 0, "untimed": 0, "online": 0, "kept": 0}
        samples: list[str] = []
        n["event_links"] = sum(1 for a in soup.find_all("a", href=True)
                               if "/event/" in a["href"])
        for group in soup.select("li.event-group"):
            n["day_groups"] += 1
            heading = group.select_one("h2.event-group-date")
            day = heading.get("data-date") if heading else None
            for art in group.select("article.event-performance-calendar"):
                link = art.select_one(".title-subtitle a[href]")
                if not link or "/event/" not in link["href"]:
                    continue
                n["articles"] += 1
                row = _article_row(art, link, day)
                if len(samples) < 3:
                    samples.append(" | ".join(str(row.get(k)) for k in
                                              ("start", "title", "venue", "types"))[:200])
                if not row.get("start"):
                    # Never invent a time: a stream you can't tune in to
                    # isn't worth a calendar entry.
                    n["untimed"] += 1
                    continue
                online = self._is_online(row.get("venue"), row["types"])
                n["online"] += online
                if self.online_only and not online:
                    continue
                events.append(self._build(row, online))
        n["links_outside_articles"] = n["event_links"] - n["articles"]
        n["kept"] = len(events)
        self.diagnostics["parse"] = {**n, "samples": samples}
        return events

    # Type tags ranked by how much they say about the music. "Live Streaming",
    # "Free" and bare "Music" describe delivery/price, not genre, so they must
    # never win: picking one as the category hides the genre tag ("Jazz",
    # "Orchestra") that the classifier actually needs.
    _GENRE_TYPES = ["orchestra", "chamber music", "historical performance",
                    "opera / voice", "recital", "classical", "jazz", "dance",
                    "drama", "contemporary / new work", "special event"]

    def _build(self, r: dict, online: bool) -> Event:
        start = r.get("start") or self._date(r["date_text"], r.get("time", "7:00PM"))
        types = r.get("types", [])
        lowered = [t.lower() for t in types]
        category = next((t.title() for t in self._GENRE_TYPES if t in lowered),
                        types[0].title() if types else "Performance")
        # Keep EVERY tag in the description: the classifier reads this text,
        # and dropping tags loses the genre signal entirely.
        desc_parts = [r["description"]] if r.get("description") else []
        if types:
            desc_parts.append("Tags: " + ", ".join(types) + ".")
        ev = Event(
            title=r["title"].strip(),
            start=start,
            venue="Online / Livestream" if online else r.get("venue"),
            url=("https://www.juilliard.edu" + r["url"]
                 if r.get("url", "").startswith("/") else r.get("url")),
            description=" ".join(desc_parts) or None,
            category=category,
            source=self.source_label,
        )
        return ev

    def _is_online(self, venue: str | None, types: list[str]) -> bool:
        v = (venue or "").lower()
        t = {x.lower() for x in types}
        return v in STREAMING_VENUES or bool(t & STREAMING_TYPES)

    def _date(self, date_text: str, time_text: str) -> datetime | None:
        # date_text like "Jul 09 Thu" (no year) -> assume the coming season.
        m = re.search(r"([A-Z][a-z]{2})\s+(\d{1,2})", date_text)
        if not m:
            return None
        month, day = m.group(1), m.group(2)
        year = _season_year(month)
        try:
            return dtparse.parse(f"{month} {day} {year} {time_text}").replace(
                tzinfo=NEW_YORK)
        except (ValueError, OverflowError):
            return None


def _article_row(art, link, day: str | None) -> dict:
    """One `article.event-performance-calendar` -> the row `_build` takes."""
    # The link holds the title in a <span> plus a visually-hidden
    # ", View Details" for screen readers; only the first span is the title.
    title_el = link.find("span") or link
    title = " ".join(title_el.get_text(" ", strip=True).split())
    venue_el = art.select_one(".field--name-field-venue")
    tags = [t.get_text(" ", strip=True) for t in
            art.select(".field--name-field-event-tags .field__item")]
    return {
        "title": title,
        # The listing appends its own filter state (?start_date_from=now&...);
        # the event page is the path alone.
        "url": link["href"].split("?", 1)[0],
        "venue": venue_el.get_text(" ", strip=True) if venue_el else None,
        "types": [t for t in tags if t],
        "start": _start(art, day),
    }


def _start(art, day: str | None) -> datetime | None:
    """New York start time of an article, or None if it shows none.

    `<time datetime="2026-12-15T16:00:00Z">4:00PM</time>`: the attribute is
    wall-clock time with a false "Z" (checked against the displayed text for
    all 20 events on 2026-12-15's page 0), so the "Z" is dropped. Falls back
    to the group's date plus the displayed text if the attribute is missing.
    """
    t = art.select_one(".field--name-field-event-start-date time")
    if t is None:
        return None
    attr = (t.get("datetime") or "").strip()
    if attr:
        try:
            naive = datetime.fromisoformat(attr.rstrip("Zz")).replace(tzinfo=None)
            return naive.replace(tzinfo=NEW_YORK)
        except ValueError:
            pass
    text = t.get_text(" ", strip=True)
    if day and re.match(r"\d{1,2}:\d{2}\s*[AP]M$", text, re.I):
        try:
            return dtparse.parse(f"{day} {text}").replace(tzinfo=NEW_YORK)
        except (ValueError, OverflowError):
            return None
    return None


def _save_sample(html: str) -> None:
    # Page 0 as the server sent it, for checking the selectors against real
    # markup. Written to debug/ (gitignored, never published); the workflow
    # uploads it as a short-lived build artifact.
    DEBUG_DIR.mkdir(exist_ok=True)
    (DEBUG_DIR / "juilliard-page0.html").write_text(html, encoding="utf-8")


def _season_year(month_abbr: str) -> int:
    # Academic calendar spans two years; map months to the right one so a
    # "Jan" event lands next year, not this past January.
    now = datetime.now()
    try:
        m = dtparse.parse(f"{month_abbr} 1").month
    except ValueError:
        return now.year
    return now.year if m >= now.month else now.year + 1
