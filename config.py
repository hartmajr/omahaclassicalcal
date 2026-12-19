"""Configuration knobs kept in one place so behaviour is easy to tune.

Classifier design (shaped by real captured data):
  1. Known-classical categories always win (Masterworks, Symphony Joslyn,
     KVNO's Classical).
  2. HARD non-classical categories always lose (Family, Community, Forte).
  3. SOFT non-classical categories (the Symphony's LIVE series) lose UNLESS
     a canonical composer name (or a work that names one, CLASSICAL_WORKS)
     appears -- real data showed LIVE is a mixed bag: mostly film/pops
     nights, but also Carmina Burana, which the title itself now rescues;
     "John Williams" is deliberately NOT a rescue signal, so film nights
     stay out.
  4. Firm keyword vetoes, then soft keyword vetoes (festival), then
     positive keywords (instruments/forms/composers), then source default.
"""

from __future__ import annotations

# Lower number = higher priority when collapsing duplicates.
SOURCE_PRIORITY: dict[str, int] = {
    "Omaha Symphony": 0,
    "UNO School of Music": 0,
    "Omaha Conservatory of Music": 0,
    "Juilliard": 0,
    "Oberlin Conservatory": 0,
    "Orchestra Omaha": 0,
    "Vesper Concerts": 0,
    "Opera Omaha": 0,
    "Omaha Chamber Music Society": 0,
    "UNL Glenn Korff School of Music": 0,
    "Lincoln's Symphony Orchestra": 0,
    "Nebraska Chamber Players": 0,
    "Lincoln Friends of Chamber Music": 0,
    "Nebraska Wind Symphony": 0,
    # Presenter of its own series, and the only copy that carries the
    # series category: UNO's copies of its faculty's appearances name
    # "Gallery 1516" in their prose, which trips the "gallery" veto, so if
    # the two merge in dedupe this one must be the survivor.
    "Gallery 1516": -1,
    "World Concert Hall": 0,        # curated classical-only broadcasts
    # Mixed presenter (Broadway/comedy/pop alongside classical): nonzero so
    # unmatched events default to NON-classical, and so a dedicated source's
    # copy of the same concert wins any dedupe tie.
    "Lied Center for Performing Arts": 2,
    "KVNO Arts Calendar": 5,        # aggregator -> lowest priority
}
DEFAULT_PRIORITY = 3

# The tabs / outputs, in display order.
CHANNELS: list[tuple[str, str, str]] = [
    ("local",     "In Omaha",   "calendar.ics"),
    ("online",    "Online",     "online.ics"),
    ("lincoln",   "In Lincoln", "lincoln.ics"),
    # Broadcasts retired 2026-09-01 with the World Concert Hall source --
    # same-day broadcast picks don't fit a weekly build (see pipeline.SOURCES).
    # ("broadcast", "Broadcasts", "broadcasts.ics"),
]

# Series/categories that are unambiguously classical, by source.
CLASSICAL_CATEGORIES = {
    "Omaha Symphony": {"Masterworks", "Symphony Joslyn", "Symphony Cathedral"},
    "KVNO Arts Calendar": {"Classical"},
    # The band's own summer series, included by decision 2026-09-23. The
    # adapter tags it; this keeps a "swing"/"jazz" blurb from vetoing it.
    "Nebraska Wind Symphony": {"Swingtones"},
    # "Bagels & Sometimes Bach", included by decision 2026-10-27. Every
    # blurb names the venue, and "gallery" is a firm veto below.
    "Gallery 1516": {"Bagels & Sometimes Bach"},
    # A presenter that programmes nothing but chamber music (added
    # 2026-11-10). By category, so an ensemble whose name carries no
    # keyword ("Wingra", "Poiesis") can't fall through.
    "Lincoln Friends of Chamber Music": {"Lincoln Friends of Chamber Music"},
}
# HARD: always non-classical, no rescue.
NON_CLASSICAL_CATEGORIES = {
    "Omaha Symphony": {"Family", "Community Concerts", "Forte"},
    # KVNO carries venue programming that is not music at all (Lauritzen
    # Gardens craft workshops, Samuel Bak Museum lectures). Category rules
    # run before keyword matching, so a stray musical word in a blurb can't
    # rescue a candlemaking class. Live data 2026-09-01 showed exactly that.
    "KVNO Arts Calendar": {"Workshop", "Crafts", "Education", "Lecture",
                           "Photography", "Art Gallery", "Animals"},
    # Juilliard defaults to classical as a source, and its calendar carries
    # its Drama and Dance divisions and its jazz program too. The adapter
    # picks the category from the event's tags, musical genres first, so
    # "Dance" or "Jazz" wins only when no classical tag is present (a dance
    # piece tagged Orchestra stays "Orchestra"). Added 2026-12-18, when the
    # rewritten parser first passed Juilliard's tags through.
    "Juilliard": {"Drama", "Dance", "Jazz"},
}
# SOFT: non-classical unless a composer name appears (see module docstring).
SOFT_NON_CLASSICAL_CATEGORIES = {
    # "Special Concerts" first appeared 2026-11-09 with Jeff Goldblum and the
    # Mildred Snitzer Orchestra (a jazz night), which "orchestra" + the
    # Symphony's name filed as classical. Star-guest nights like LIVE: a
    # named composer still rescues a genuinely classical special concert.
    "Omaha Symphony": {"LIVE with the Omaha Symphony", "Special Concerts"},
}

# Canonical classical composers -- a strong positive signal, and the only
# signal that can rescue a SOFT category. Film composers (John Williams,
# Elfman, Stothart) are deliberately absent. Diacritic variants included.
COMPOSER_KEYWORDS = {
    "bach", "beethoven", "mozart", "brahms", "mahler", "dvořák", "dvorak",
    "sibelius", "schubert", "stravinsky", "rachmaninoff", "haydn",
    "mendelssohn", "orff", "wagner", "verdi", "puccini", "tchaikovsky",
    "handel", "händel", "vivaldi", "chopin", "liszt", "schumann",
    "bartók", "bartok", "gershwin", "strauss", "saint-saëns", "saint-saens",
    "shostakovich", "prokofiev", "debussy", "ravel", "elgar", "grieg",
    "franck", "monteverdi", "purcell", "bruckner", "berlioz", "bizet",
    "buxtehude", "byrd", "gibbons", "kabalevsky", "gregson", "reich",
    # Composers whose surnames are everyday words carry their first names:
    # even with word-boundary matching (normalize._pattern), live data caught
    # "a glass of wine" (Philip Glass) and "participants" (Arvo Pärt)
    # rescuing non-concerts on the KVNO feed.
    "philip glass", "john adams", "pärt", "arvo part", "messiaen", "ligeti",
    "britten", "copland",
}
# Works that name their composer as surely as a surname does, for blurbs
# that name only the piece. Live data 2026-11-02: the Symphony's LIVE blurb
# for Carmina Burana stopped saying "Orff", which silently dropped it from
# the classical feed. Only titles no film or pops night would share.
CLASSICAL_WORKS = {"carmina burana"}
COMPOSER_KEYWORDS |= CLASSICAL_WORKS

# Venue names containing a composer's surname, blanked out of descriptions
# before matching (lowercase). Every UNO blurb names the Strauss Performing
# Arts Center, so "strauss" was a composer match on all of them, jazz nights
# included (found 2026-12-01).
VENUES_WITH_COMPOSER_NAMES = {"strauss performing arts center"}

# Instrument/form keywords -- positive signal (cannot rescue SOFT categories).
CLASSICAL_KEYWORDS = {
    "classical", "symphony", "orchestra", "orchestral", "chamber", "recital",
    "quartet", "quintet", "trio", "sonata", "concerto", "philharmonic",
    "opera", "choral", "chorale", "choir", "baroque", "string", "cello",
    "violin", "viola", "piano", "oratorio", "cantata", "masterworks",
    "carillon", "organ", "woodwind", "brass ensemble", "early music",
    "historical performance", "baryton", "accordion", "lieder",
    "contemporary / new work", "new music", "sonatenabend",
} | COMPOSER_KEYWORDS

# Firm vetoes: always exclude, no rescue by incidental musical words.
NON_CLASSICAL_KEYWORDS = {
    # (word-boundary matched -- see normalize._pattern -- so "pop" no longer
    # needs a trailing space to dodge "popular")
    "tribute", "rock", "pop", "hip hop", "trap", "country", "dj", "jazz",
    "storytime", "scavenger", "birding", "mural", "exhibit", "gallery",
    "fireworks", "gala", "trivia", "comedy", "drag", "karaoke",
    "canceled:", "cancelled:", "postponed:", "convocation", "dedication",
    "star wars", "harry potter", "jurassic", "hollywood", "movie music",
    "film music", "video game", "deck the halls", "holiday pops",
    "volunteer", "letterpress", "art show", "open mic", "yoga",
    "photography", "book club", "reading series",
    "trick",   # trick-or-treat events (Conservatory's "Cass St Trick 'R' Treat")
}
# Soft vetoes: exclude unless a classical keyword co-occurs
# (e.g. "Budapest Festival Orchestra" survives, "Family Festival" doesn't).
SOFT_NON_CLASSICAL_KEYWORDS = {
    "festival",
}


# Deliberate, reasoned exceptions to robots.txt.
#
# A blanket "obey robots.txt" is the right default, but it is a crawler
# protocol aimed at search indexing, and stock rules sometimes forbid things
# their author plainly meant to offer. Rather than either ignoring robots.txt
# silently or deferring to boilerplate against its own intent, exceptions are
# listed here with a written justification, so every one is visible, dated,
# and arguable.
#
# Bar for adding an entry:
#   - the resource is published expressly for machine consumption
#     (an .ics/RSS feed with a "subscribe" link), AND
#   - the blocking rule is evidently generic, not aimed at this resource, AND
#   - our access is low-frequency (about once a day) and identified.
# If any of those fails, do not add it -- ask the site instead.
ROBOTS_EXCEPTIONS: dict[str, str] = {
    "https://omahacm.org/calendar/?ical=1":
        "2026-08-30: omahacm.org publishes 'Disallow: /*?', a stock WordPress "
        "SEO rule that blocks all query strings to stop search engines "
        "indexing duplicate parameterised URLs. It incidentally catches this "
        ".ics export -- which the site itself offers via a subscribe button "
        "and which exists solely to be fetched automatically by calendar "
        "clients. One identified fetch per day is far below the load of a "
        "single human page view. Revisit if omahacm.org adds a rule naming "
        "this path or a bot directive. 2026-09-22: the export moved from "
        "/events/?ical=1 (now a 302 to an HTML page) to /calendar/?ical=1; "
        "the reasoning is unchanged and their /calendar/action* rule does "
        "not cover this path.",
}
