"""Tests for the classical/other classifier (normalize._is_classical), built
from shapes real data produced. Descriptions are shortened paraphrases of
UNO's recital listings: a lede naming the program, then a performer bio.

    python tests/test_classify.py
"""
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from models import Event  # noqa: E402
from normalize import _is_classical  # noqa: E402

UNO = "UNO School of Music"
OTHER = "Unlisted Source"  # DEFAULT_PRIORITY: no classical default

CASES = [
    # (name, source, title, description, want)
    ("bio's rock ensemble does not veto a Bach/Elgar recital (2026-12-02)",
     UNO, "Student Recital - Cellist",
     "A senior cello recital at the Strauss Performing Arts Center. "
     "Works by Bach, Romberg, and Elgar.\n\n \n\n"
     "He has performed with the UNO Rock Ensemble on electric guitar.",
     True),
    ("bio's jazz bands and 'Gala Flagello' do not veto Haydn (2026-12-10)",
     UNO, "Student Recital - Trumpeter",
     "A senior trumpet recital. Works by Tartini, Haydn, and Bozza.\n\n"
     "She has recorded with composer Gala Flagello and played in jazz bands.",
     True),
    ("bio's Gallery 1516 series does not veto Schumann (2026-12-11)",
     UNO, "Student Recital - Soprano",
     "A senior voice recital. Works by Schumann and Vernon Duke.\n\n"
     "She has concertized as part of the Gallery 1516 concert series.",
     True),
    ("bio veto still applies when the lede names no composer (2026-10-29)",
     UNO, "Student Recital - Pianist",
     "A graduate piano recital. Songs by Charlie Parker and The Toadies.\n\n"
     "He is a jazz pianist from Lincoln.",
     False),
    ("a veto in the lede wins even with a composer named",
     UNO, "Student Recital - Pianist",
     "A jazz piano recital, with a nod to Bach.\n\nShe studies with Dr. X.",
     False),
    ("a veto in the title wins",
     UNO, "UNO Jazz Combos Concert",
     "Choose Your Own Ticket Price.\n\nWorks by Mozart.",
     False),
    ("single-paragraph blurb: veto anywhere still applies",
     OTHER, "Evening Concert",
     "Music by Beethoven, then the whole band rocks out. A tribute night.",
     False),
    ("Strauss Performing Arts Center is a hall, not a composer",
     OTHER, "Open House",
     "Tour the Strauss Performing Arts Center.",
     False),
    ("Richard Strauss is still a composer",
     OTHER, "Evening Concert",
     "Strauss's Four Last Songs at the Strauss Performing Arts Center.",
     True),
]


def main() -> int:
    failures = 0
    for name, source, title, desc, want in CASES:
        ev = Event(title=title, start=datetime(2026, 12, 1, 19, 30),
                   source=source, description=desc)
        got = _is_classical(ev)
        if got != want:
            failures += 1
            print(f"FAIL {name}: expected {want}, got {got}")
        else:
            print(f"PASS {name}")
    print(f"\n{len(CASES) - failures}/{len(CASES)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
