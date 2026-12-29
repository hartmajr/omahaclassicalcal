"""Lincoln's Symphony Orchestra -- season-page HTML parse.

lincolnsymphony.com is WordPress with concerts as ordinary pages; there is
no calendar plugin, no .ics, no events REST endpoint. The "Season at a
Glance" page lists every concert as a card:

    Mozart & Haydn
    Friday, October 9, 2026, 7:30PM
    Saint Paul United Methodist Church

Structural wrinkles, all real in the current season:
  - "Organ Celebration" runs on TWO dates (Apr 30 & May 1).
  - "Deck the Halls" runs TWICE IN ONE DAY (2:00PM & 6:00PM).
  - "The Story of the Nutcracker" gives each day its own line and its own
    list of times, and NO YEAR ("Friday, February 26, 6:00pm"). The weekday
    pins the year, as in gallery_1516.py; a yearless date whose weekday is
    missing or fits no nearby year is skipped rather than guessed.
So a card can yield several events, and the second case means dates alone
don't disambiguate -- repeats are labelled with date *and* time.

LSO publishes no series labels on this page (unlike the Omaha Symphony's
Masterworks / LIVE tags), so pops and film nights can only be identified
from their titles. That is what the film/pops keyword vetoes in config.py
are for; see the note in docs/DEVELOPMENT.md about the limits of that.

HONESTY NOTE: live CSS selectors are a documented best-effort; verify
against page source. The offline fixture holds the real captured season.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any

from bs4 import BeautifulSoup

from adapters.base import Adapter
from dateformat import fmt
from models import Event

SEASON_URL = "https://lincolnsymphony.com/season-at-a-glance/"

_WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
             "Saturday", "Sunday"]
_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"]

# "Friday, October 9, 2026, 7:30PM" / "Sunday, December 6, 2026, 2:00PM & 6:00PM"
# / "Friday, April 30 & Saturday, May 1, 2027, 7:30PM"
# / "Saturday, February 27, 11:00am, 2:00pm, & 3:30pm"
_DATE_RE = re.compile(
    rf"(?:\b({'|'.join(_WEEKDAYS)}),?\s+)?"
    rf"\b({'|'.join(_MONTHS)})\s+(\d{{1,2}})(?!\d)(?:,\s*(\d{{4}}))?")
_TIME_RE = re.compile(r"(\d{1,2})(?::(\d{2}))?\s*([AP])\.?M\.?", re.IGNORECASE)


class LincolnSymphonyAdapter(Adapter):
    name = "lincoln_symphony"
    source_label = "Lincoln's Symphony Orchestra"
    channel = "lincoln"
    fixture_ext = "json"

    def fetch_raw(self) -> Any:
        return self._get(SEASON_URL).text

    def parse(self, raw: Any) -> list[Event]:
        if isinstance(raw, (list, dict)):
            rows = raw["concerts"] if isinstance(raw, dict) else raw
            return [e for r in rows for e in self._expand(r)]
        return self._from_html(raw)

    def _from_html(self, html: str) -> list[Event]:
        soup = BeautifulSoup(html, "html.parser")
        events: list[Event] = []
        seen: set[str] = set()
        for heading in soup.find_all(["h2", "h3"]):
            title = heading.get_text(strip=True)
            if not title or title in seen:
                continue
            block = heading.find_parent(["div", "section", "article"]) or heading.parent
            text = block.get_text("\n", strip=True)
            # The date/venue lines follow the heading inside the same card.
            after = text.split(title, 1)[-1]
            line = " ".join(self._schedule_lines(after.splitlines()))
            if not self._dates(line):
                continue
            seen.add(title)
            link = heading.find("a") or block.find("a", href=True)
            venue = None
            for cand in after.splitlines():
                if any(k in cand for k in ("Center", "Hall", "Church", "Theater", "MusicBox")):
                    venue = cand.strip()
                    break
            events.extend(self._expand({
                "title": title, "date_text": line, "venue": venue,
                "url": link["href"] if link and link.has_attr("href") else None,
            }))
        return events

    @staticmethod
    def _schedule_lines(lines: list[str]) -> list[str]:
        """The first three lines, plus any unbroken run of date lines after.

        A card can give each day its own line, so three is not always enough;
        requiring the run to be unbroken keeps dates in later prose out.
        """
        n = min(3, len(lines))
        while 0 < n < len(lines) and all(
                _DATE_RE.match(line) for line in lines[n - 1:n + 1]):
            n += 1
        return lines[:n]

    def _expand(self, r: dict) -> list[Event]:
        starts = self._dates(r["date_text"])
        events = []
        multi = len(starts) > 1
        for start in starts:
            title = r["title"].strip()
            if multi:
                # Two shows can share a date (Deck the Halls 2pm & 6pm), so
                # include the time. Keep minutes when they're not :00 --
                # labelling a 7:30 concert "7pm" would be plainly wrong.
                pat = "%b %-d, %-I%p" if start.minute == 0 else "%b %-d, %-I:%M%p"
                title = f"{title} ({fmt(start, pat)})".replace("AM", "am").replace("PM", "pm")
            events.append(Event(
                title=title,
                start=start,
                venue=r.get("venue"),
                url=r.get("url"),
                description=r.get("description"),
                category=r.get("category"),
                source=self.source_label,
            ))
        return events

    def _today(self) -> date:
        return date.today()  # a method so tests can pin it

    def _dates(self, text: str) -> list[datetime]:
        """Expand a card's date line into every performance datetime."""
        if not text:
            return []
        dates = list(_DATE_RE.finditer(text))
        times = list(_TIME_RE.finditer(text))
        if not dates or not times:
            return []
        year_m = re.search(r"(20\d{2})", text)
        card_year = int(year_m.group(1)) if year_m else None

        # Times belong to the date(s) they follow: a date after a time starts
        # a new group. "Apr 30 & May 1, 7:30" is one group of two dates; the
        # Nutcracker card is three groups of one date each.
        groups: list[tuple[list, list]] = []
        if len(times) == 1:
            groups.append((dates, times))
        else:
            for m in sorted(dates + times, key=lambda m: m.start()):
                if m.re is _DATE_RE:
                    if not groups or groups[-1][1]:
                        groups.append(([], []))
                    groups[-1][0].append(m)
                elif groups:
                    groups[-1][1].append(m)

        out: set[datetime] = set()
        for ds, ts in groups:
            pairs = ([(d, t) for d in ds for t in ts]
                     if len(ds) == 1 or len(ts) == 1 else zip(ds, ts))
            for d, t in pairs:
                day = self._day(d, card_year)
                hour, minute = int(t.group(1)), int(t.group(2) or 0)
                if day is None or not (1 <= hour <= 12 and minute < 60):
                    continue
                hour = hour % 12 + (12 if t.group(3).lower() == "p" else 0)
                out.add(datetime(day.year, day.month, day.day, hour, minute))
        return sorted(out)

    def _day(self, m: re.Match, card_year: int | None) -> date | None:
        """Resolve one date: its own year, else the card's, else the weekday's."""
        weekday, month, dom, own_year = m.groups()
        stated = int(own_year) if own_year else card_year
        this_year = self._today().year
        # Three consecutive years never repeat a weekday for a given date, so
        # at most one of them fits.
        years = [stated] if stated else [this_year - 1, this_year, this_year + 1]
        for year in years:
            try:
                d = date(year, _MONTHS.index(month) + 1, int(dom))
            except ValueError:
                continue  # Feb 29 in a non-leap year, or a typo
            if stated or _WEEKDAYS[d.weekday()] == weekday:
                return d
        return None
