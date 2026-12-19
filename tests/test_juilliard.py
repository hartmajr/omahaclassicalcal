"""Tests for the Juilliard calendar parser (adapters/juilliard.py).

The HTML below is RECONSTRUCTED, not captured: it copies the markup shape
of the calendar's page 0 as the GitHub runner received it on 2026-12-15
(the `debug-samples` artifact), with invented events. The real page is
Juilliard's to publish, not ours, and this repo is public.

What it pins down, each from that page:
  - day groups carry the full date in `h2.event-group-date[data-date]`;
  - the title link sits in a small `.title-subtitle` div, while venue, tags
    and time are siblings further up in the `article` (reading the small
    div alone is what made the old parser blind);
  - the link text ends in a visually-hidden ", View Details";
  - hrefs carry the listing's filter state as a query string;
  - `<time datetime="...T20:00:00Z">8:00PM</time>`: the "Z" is false, the
    time is New York wall-clock;
  - a non-event call-to-action row sits among the events.

    python tests/test_juilliard.py
"""
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from adapters.juilliard import JuilliardAdapter  # noqa: E402
from normalize import _is_classical, dedupe  # noqa: E402


def _article(eid, title, venue, tags, iso, shown, query=""):
    tag_html = "".join(f'<div class="field__item">{t}</div>' for t in tags)
    time_html = (f'<time datetime="{iso}">{shown}</time>' if iso is not None
                 else "")
    return f"""
<li class="views-row event"><article class="event-performance-calendar">
  <div class="title-subtitle"><h3>
    <a href="/event/{eid}/slug{query}" rel="bookmark"><span>{title}</span>
    <span class="visually-hidden">, View Details</span></a>
  </h3></div>
  <div class="inner-container">
    <div class="field--name-field-venue field__item">{venue}</div>
    <div class="supporting-info">
      <div class="extended-info"><div class="field--name-field-event-tags field__items">{tag_html}</div></div>
      <div class="times-pricing"><div class="field--name-field-event-start-date field__item">{time_html}</div></div>
    </div>
  </div>
  <div class="field--name-field-event-purchase-url field__item">
    <span aria-hidden="true" class="event-view-details">View Details</span>
  </div>
</article></li>"""


def _group(date, month, day, dow, *articles):
    return f"""
<li class="event-group">
  <h2 class="event-group-date" data-date="{date}"><span class="event-group-date-inner">
    <span class="month-day"><span class="month">{month}</span> <span class="day">{day}</span></span>
    <span class="day-of-week">{dow}</span></span></h2>
  <ul class="event-group-events">{''.join(articles)}</ul>
</li>"""


CTA = """<li class="event-cta views-row event"><div class="paragraph">
  <a href="/get-updates">Sign Up</a></div></li>"""

PAGE = f"""<!DOCTYPE html><html><head><title>Juilliard Performances</title></head>
<body><ul class="event-groups">
{_group("2026-12-15", "Dec", "15", "Tue",
        _article(1, "Lunchtime Trio | Brahms and Ravel", "Juilliard Station",
                 ["Free", "Music", "Juilliard Station"],
                 "2026-12-15T16:00:00Z", "4:00PM",
                 "?start_date_from=now&amp;tags=ticketed"),
        CTA,
        _article(2, "Test Student, Viola", "Morse Hall",
                 ["Free", "Music", "Live Streaming", "Recital"],
                 "2026-12-15T20:00:00Z", "8:00PM",
                 "?start_date_from=now&amp;division=All"))}
{_group("2026-12-16", "Dec", "16", "Wed",
        _article(3, "Rush  Hour |  Two   Spaces", "Paul Hall",
                 ["Free", "Music", "Live Streaming", "Recital"],
                 "2026-12-16T15:00:00Z", "3:00PM"),
        _article(4, "Test Student, Jazz Drums", "Morse Hall",
                 ["Free", "Music", "Live Streaming", "Recital"],
                 "2026-12-16T20:00:00Z", "8:00PM"),
        _article(5, "Spring Dance Showcase", "Peter Jay Sharp Theater",
                 ["Dance", "Live Streaming"],
                 "2026-12-16T19:30:00Z", "7:30PM"),
        _article(6, "Untimed Stream", "Paul Hall",
                 ["Live Streaming", "Recital"], None, ""))}
{_group("2027-03-30", "Mar", "30", "Tue",
        _article(7, "Master Class With a Conductor", "Livestream",
                 ["Free", "Music", "Live Streaming"],
                 "2027-03-30T19:00:00Z", "7:00PM"))}
</ul><a href="?page=1">Load More</a></body></html>"""


def _parse(online_only=True):
    a = JuilliardAdapter(online_only=online_only)
    a.diagnostics = {}
    events = a.parse(PAGE)
    dedupe(events)          # localizes to Omaha wall-clock, as the pipeline does
    return a, {e.url.rsplit("/", 2)[-2]: e for e in events}


def main() -> int:
    checks = []

    def check(name, got, want):
        ok = got == want
        checks.append(ok)
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}, want {want!r}"))

    a, ev = _parse()
    d = a.diagnostics["parse"]
    check("all 7 articles found, CTA row skipped", d["articles"], 7)
    check("no event links outside articles", d["links_outside_articles"], 0)
    check("untimed event counted, not given an invented time", d["untimed"], 1)
    check("only streamed events kept", sorted(ev), ["2", "3", "4", "5", "7"])

    check("8:00PM New York -> 7pm Omaha (the 'Z' is not UTC)",
          ev["2"].start, datetime(2026, 12, 15, 19, 0))
    check("after the March DST change (EDT -> CDT) still one hour: 7pm -> 6pm",
          ev["7"].start, datetime(2027, 3, 30, 18, 0))
    check("title excludes the hidden ', View Details'",
          ev["2"].title, "Test Student, Viola")
    check("title whitespace collapsed", ev["3"].title, "Rush Hour | Two Spaces")
    check("listing query string dropped from the URL",
          ev["2"].url, "https://www.juilliard.edu/event/2/slug")
    check("streamed events published at the online venue",
          ev["2"].venue, "Online / Livestream")
    check("category from genre tags, not 'Free'", ev["2"].category, "Recital")
    check("every tag kept in the description for the classifier",
          ev["2"].description, "Tags: Free, Music, Live Streaming, Recital.")

    check("streamed recital is classical", _is_classical(ev["2"]), True)
    check("jazz drums recital is vetoed", _is_classical(ev["4"]), False)
    check("Dance category is non-classical for Juilliard",
          (ev["5"].category, _is_classical(ev["5"])), ("Dance", False))

    a, ev_all = _parse(online_only=False)
    check("online_only=False keeps the in-person event too", "1" in ev_all, True)
    check("in-person event keeps its hall as venue", ev_all["1"].venue, "Juilliard Station")

    print(f"\n{sum(checks)}/{len(checks)} passed")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
