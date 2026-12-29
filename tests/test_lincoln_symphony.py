"""Tests for the Lincoln's Symphony season-page parser.

The markup below is RECONSTRUCTED; the date lines and venues are as the
live page printed them on 2026-12-28. What it pins down:
  - a card with no year takes it from the stated weekday, not from the day
    the build runs;
  - each day on a card keeps its own list of times;
  - a card with more than three lines is read to the end of its dates;
  - the older forms (two times on one date, one time for two dates) hold.

    python tests/test_lincoln_symphony.py
"""
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from adapters.lincoln_symphony import LincolnSymphonyAdapter  # noqa: E402


def _card(title, *lines):
    body = "".join(f"<p>{line}</p>" for line in lines)
    return f'<div class="card"><h2><a href="/x/">{title}</a></h2>{body}</div>'


NUTCRACKER = _card(
    "The Story of the Nutcracker",
    "Friday, February 26, 6:00pm",
    "Saturday, February 27, 11:00am, 2:00pm, &amp; 3:30pm",
    "Sunday, February 28, 2:00pm &amp; 3:30pm",
    "MusicBox")
DECK = _card("Deck the Halls", "Sunday, December 6, 2026, 2:00PM &amp; 6:00PM",
             "Lied Center for Performing Arts")
ORGAN = _card("Organ Celebration",
              "Friday, April 30 &amp; Saturday, May 1, 2027, 7:30PM",
              "First-Plymouth Church")

NUTCRACKER_STARTS = [
    datetime(2027, 2, 26, 18, 0),
    datetime(2027, 2, 27, 11, 0),
    datetime(2027, 2, 27, 14, 0),
    datetime(2027, 2, 27, 15, 30),
    datetime(2027, 2, 28, 14, 0),
    datetime(2027, 2, 28, 15, 30),
]


def _parse(html, today=date(2026, 12, 28)):
    a = LincolnSymphonyAdapter()
    a._today = lambda: today    # keeps these tests valid in later years
    return a.parse(html)


def _starts(html, **kw):
    return [e.start for e in _parse(html, **kw)]


def main() -> int:
    checks = []

    def check(name, got, want):
        ok = got == want
        checks.append(ok)
        print(f"{'ok  ' if ok else 'FAIL'} {name}" + ("" if ok else f": got {got!r}, want {want!r}"))

    for today in (date(2026, 8, 1), date(2026, 12, 31), date(2027, 1, 1),
                  date(2027, 2, 28), date(2028, 1, 1)):
        check(f"Nutcracker: six performances in 2027, built {today}",
              _starts(NUTCRACKER, today=today), NUTCRACKER_STARTS)
    check("Nutcracker: repeats labelled with date and time",
          [e.title.split(" (")[1] for e in _parse(NUTCRACKER)],
          ["Feb 26, 6pm)", "Feb 27, 11am)", "Feb 27, 2pm)", "Feb 27, 3:30pm)",
           "Feb 28, 2pm)", "Feb 28, 3:30pm)"])

    check("two times on one date", _starts(DECK),
          [datetime(2026, 12, 6, 14, 0), datetime(2026, 12, 6, 18, 0)])
    check("one time for two dates sharing a year", _starts(ORGAN),
          [datetime(2027, 4, 30, 19, 30), datetime(2027, 5, 1, 19, 30)])
    check("a stated year ignores the build date",
          _starts(DECK + ORGAN, today=date(2031, 6, 1)),
          _starts(DECK + ORGAN))
    check("venue still read from the card",
          {e.venue for e in _parse(ORGAN)}, {"First-Plymouth Church"})
    check("MusicBox is read as a venue",
          {e.venue for e in _parse(NUTCRACKER)}, {"MusicBox"})

    check("yearless date whose weekday fits no nearby year is skipped",
          _starts(_card("Typo", "Tuesday, February 26, 6:00pm")), [])
    check("yearless date without a weekday is skipped",
          _starts(_card("Bare", "February 26, 6:00pm")), [])
    check("dates in prose below the venue are not performances",
          _starts(_card("Prose", "Friday, March 5, 2027, 7:30PM", "Some Hall",
                        "About the concert", "Monday, March 1, 9:00am: on sale")),
          [datetime(2027, 3, 5, 19, 30)])

    fixture = LincolnSymphonyAdapter().collect(offline=True)
    check("offline fixture: 12 performances", len(fixture), 12)

    print(f"\n{sum(checks)}/{len(checks)} passed")
    return 0 if all(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
