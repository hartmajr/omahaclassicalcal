"""The pipeline: collect -> dedupe -> classify -> store -> publish.

This is the whole flow in one readable place. Each source is just an entry
in SOURCES; the rest of the function never needs to know how any given
event was obtained. Adding a source = add one line to SOURCES.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from adapters.events_calendar import EventsCalendarRest, ICSFeedAdapter
from adapters.gallery_1516 import Gallery1516Adapter
from adapters.juilliard import JuilliardAdapter
from adapters.llm_extract import LLMPageExtractAdapter
from adapters.localist import LocalistAdapter
from adapters.nebraska_chamber_players import NebraskaChamberPlayersAdapter
from adapters.nebraska_wind_symphony import NebraskaWindSymphonyAdapter
from adapters.lfcm import LFCMAdapter
from adapters.lied_center import LiedCenterAdapter
from adapters.lincoln_symphony import LincolnSymphonyAdapter
from adapters.opera_omaha import OperaOmahaAdapter
from adapters.symphony import SymphonyAdapter
from adapters.vesper import VesperAdapter
from adapters.world_concert_hall import WorldConcertHallAdapter  # noqa: F401 (retired source, see SOURCES)
from config import CHANNELS
from keycheck import check_anthropic_key
from normalize import classify, dedupe
from publish.ics import write_ics
from publish.rss import write_rss
from publish.site import write_site
from store import Store

SITE_TITLE = "Omaha Classical Calendar"
SITE_URL = "https://hartmajr.github.io/omahaclassicalcal"
OUT_DIR = Path(__file__).resolve().parent / "public"
RSS_NAME = "feed.xml"   # the Omaha channel's feed keeps its original name


def _rss_name(ics_name: str) -> str:
    """calendar.ics -> feed.xml (unchanged for existing subscribers);
    lincoln.ics -> lincoln-feed.xml, online.ics -> online-feed.xml."""
    if ics_name == "calendar.ics":
        return RSS_NAME
    return ics_name.rsplit(".", 1)[0] + "-feed.xml"

# The source registry. Local Omaha sources feed the "In Omaha" tab; the
# online sources are configured online_only, so they contribute just their
# streamed performances to the "Online" tab.
SOURCES = [
    # --- Local (in-person, Omaha area) ---
    LocalistAdapter(
        name="uno_localist",
        source_label="UNO School of Music",
        base_url="https://events.unomaha.edu",
        group_id=47382944493642,
        type_ids=[39447356775896],
    ),
    # KVNO is RETIRED (2026-09-03), not forgotten. kvno.org rewrote its
    # robots.txt into a deliberate anti-scraping policy: separate sections
    # disallowing feeds, pagination, and every query string. That is not
    # the generic-boilerplate case config.ROBOTS_EXCEPTIONS is for, and the
    # robots-safe bare endpoint returns 6 of ~390 events. After dedupe
    # against the primary sources KVNO contributed exactly one unique
    # classical event, so the calendar loses almost nothing. Re-enable only
    # with KVNO's permission or a feed they sanction.
    # EventsCalendarRest(
    #     name="kvno",
    #     source_label="KVNO Arts Calendar",
    #     base_url="https://kvno.org",
    # ),
    # Uses the .ics export. omahacm.org's "Disallow: /*?" catches this URL,
    # but that is a stock SEO rule about parameterised duplicates, not a
    # decision about their calendar feed -- which they publish with a
    # subscribe button precisely so software can fetch it. Documented in
    # config.ROBOTS_EXCEPTIONS; see the bar for adding entries there.
    ICSFeedAdapter(
        name="omaha_conservatory",
        source_label="Omaha Conservatory of Music",
        feed_url="https://omahacm.org/calendar/?ical=1",
    ),
    SymphonyAdapter(),
    # Orchestra Omaha runs The Events Calendar -- the same plugin as KVNO and
    # the Conservatory -- so it needs no new adapter code, just this entry.
    EventsCalendarRest(
        name="orchestra_omaha",
        source_label="Orchestra Omaha",
        base_url="https://orchestraomaha.org",
    ),
    VesperAdapter(),
    OperaOmahaAdapter(),
    # Omaha's community concert band. No feed; the season is prose on a
    # page whose slug changes yearly, read via WordPress's REST API --
    # see the adapter docstring.
    NebraskaWindSymphonyAdapter(),
    # No feed and no regular markup -- the season is prose on a single
    # "Events & Tickets" page -- so this uses the reusable LLM page
    # extractor. The site was restructured between 2026-09-28 and
    # 2026-10-05: the old /heritage-series and /summer-concert-series pages
    # now 404 and both series live on /concerts-new (Squarespace; the slug
    # is what the nav links to, and the sitemap is the place to look if it
    # moves again).
    LLMPageExtractAdapter(
        name="omaha_chamber_music",
        source_label="Omaha Chamber Music Society",
        urls=["https://www.omahachambermusic.org/concerts-new"],
        category="Chamber Music",
        series_hint="Omaha Chamber Music Society",
        default_venue="Omaha Conservatory of Music",
    ),
    # An art gallery's free Sunday-morning chamber series. Hand-typed text
    # blocks with year-less dates on a plain Squarespace page; only the
    # music series is read -- see the adapter docstring.
    Gallery1516Adapter(),

    # --- Lincoln (about an hour down I-80) ---
    # UNL publishes an official ICS feed, so the generic feed adapter serves
    # it with no new code -- same as the Omaha Conservatory.
    ICSFeedAdapter(
        name="unl_music",
        source_label="UNL Glenn Korff School of Music",
        feed_url="https://events.unl.edu/music/upcoming/?format=ics&limit=-1",
        channel="lincoln",
    ),
    LincolnSymphonyAdapter(),
    # A dedicated chamber ensemble at the Unitarian Church of Lincoln --
    # a venue no other source covers, so this is new coverage rather than
    # another view of a Lied/Kimball booking. Their per-event .ics export
    # is off limits (robots.txt: "Disallow: /*?format=ical"), so we parse
    # the permitted /calendar page; see the adapter docstring.
    NebraskaChamberPlayersAdapter(),
    # UNL's presenting venue: touring classical acts mixed with Broadway,
    # comedy, and pop, so the classifier filters hard here (default verdict
    # is non-classical -- see SOURCE_PRIORITY). Read from the Lied's own
    # posts on UNL Events since 2026-11-10: liedcenter.org challenges every
    # bot and cannot exempt one (see the adapter docstring). LSO
    # co-presentations are skipped in favour of LSO's own adapter.
    LiedCenterAdapter(),
    # A chamber-music presenter renting Lied and Kimball halls. Its concerts
    # used to arrive via the Lied's listing; UNL Events carries no rentals,
    # so LFCM is read from its own homepage.
    LFCMAdapter(),

    # --- Online (streamed institutional performances) ---
    # Oberlin is DISABLED, not forgotten: calendar.oberlin.edu's robots.txt
    # disallows automated access, and a daily job must not hammer a URL we've
    # been asked not to fetch. Re-enable only after confirming a sanctioned
    # path (their Localist /api/2/events, or a feed they point you to).
    # LocalistAdapter(
    #     name="oberlin_localist",
    #     source_label="Oberlin Conservatory",
    #     base_url="https://calendar.oberlin.edu",
    #     type_ids=[19263, 17936],
    #     online_only=True,
    #     channel="online",
    # ),
    JuilliardAdapter(online_only=True),

    # --- Broadcasts: RETIRED 2026-09-01 ---
    # World Concert Hall curates same-day/near-term broadcasts, which only
    # make sense with a daily build. The calendar now updates weekly, so the
    # channel was dropped rather than publish mostly-stale listings.
    # Re-enable by restoring this line, the "broadcast" entry in
    # config.CHANNELS, and the daily cron in .github/workflows/build.yml.
    # WorldConcertHallAdapter(),
]


def run(offline: bool = False, fail_under: int | None = None,
        only: str | None = None, publish: bool = True) -> dict:
    OUT_DIR.mkdir(exist_ok=True)
    run_started = datetime.now().isoformat()

    # 1. Collect from every source (resilient: one bad source can't sink the run).
    raw_events = []
    per_source = {}
    diagnostics = {}
    sources_ok: list[str] = []
    sources = SOURCES
    if only:
        sources = [a for a in SOURCES
                   if only.lower() in (a.source_label.lower() + " " + a.name.lower())]
        if not sources:
            raise SystemExit(f"No source matches {only!r}. Available: "
                             + ", ".join(a.name for a in SOURCES))
    for adapter in sources:
        try:
            evs = adapter.collect(offline=offline)
            per_source[adapter.source_label] = len(evs)
            warn = getattr(adapter, "truncated", None)
            if warn:
                per_source[adapter.source_label] = (
                    f"{len(evs)} events -- WARNING: source reports {warn[1]} "
                    f"but query-free mode fetched only {warn[0]}. Robots.txt "
                    "forbids pagination here; ask the site for a feed.")
            # A parser that recognized an entry but could not date it says
            # so here, rather than losing one concert silently while the
            # rest of the source looks healthy.
            unparsed = getattr(adapter, "unparsed", None)
            if unparsed:
                per_source[adapter.source_label] = (
                    f"{len(evs)} events -- WARNING: could not read a date for "
                    + "; ".join(unparsed[:5]) + ". The page layout may have changed.")
            # Only a source that returned events counts as healthy. A broken
            # parser returns [] WITHOUT raising -- if that counted as "ok",
            # pruning would silently delete every event the source had.
            # A source that is legitimately empty simply keeps its old events
            # until it reports something again, which is the safe direction.
            if evs:
                sources_ok.append(adapter.source_label)
            raw_events.extend(evs)
        except Exception as exc:  # noqa: BLE001
            per_source[adapter.source_label] = f"ERROR: {exc}"
        if getattr(adapter, "diagnostics", None):
            diagnostics[adapter.source_label] = adapter.diagnostics

    # Does the API key still authenticate? Asked on every live run, because
    # the LLM sources are cached and call the model only when their page
    # changes -- a dead key would otherwise hide until the run that needs
    # it. One free request; never raises (see keycheck.py).
    anthropic_key = ({"status": "not checked (offline build)"} if offline
                     else check_anthropic_key())

    # 2. Dedupe across sources, then 3. classify classical-vs-other.
    deduped = dedupe(raw_events)
    classified = classify(deduped)

    # 4. Persist (tracks newly-seen events for the RSS feed), then drop
    #    future events a healthy source stopped listing (= cancelled).
    store = Store()
    new_uids = store.upsert(classified)
    pruned = store.prune_missing(sources_ok, run_started)

    # 5. Publish from the store (the source of truth), one output per channel.
    #    --only is a DIAGNOSTIC mode: running one adapter must never overwrite
    #    the published site with a near-empty calendar built from one source.
    if only and publish:
        publish = False
    generated = datetime.now()
    groups = []
    for channel_id, label, ics_name in CHANNELS:
        events = store.upcoming(classical_only=True, channel=channel_id)
        groups.append({"id": channel_id, "label": label,
                       "ics": ics_name, "rss": _rss_name(ics_name),
                       "events": events})

    # Publish gate: abort BEFORE writing anything if the calendar has
    # collapsed. In CI this fails the job, so the previously deployed site
    # stays up instead of being replaced by an empty one.
    total = sum(len(g["events"]) for g in groups)
    if fail_under is not None and total < fail_under:
        raise RuntimeError(
            f"Refusing to publish: only {total} upcoming events "
            f"(threshold {fail_under}). Per-source results: {per_source}"
        )

    if not publish:
        return {
            "mode": "diagnostic (--only): no files written",
            "per_source": per_source,
            "anthropic_key": anthropic_key,
            "diagnostics": diagnostics,
            "collected": len(raw_events),
            "after_dedupe": len(deduped),
            "by_channel": {g["label"]: len(g["events"]) for g in groups},
        }

    for g in groups:
        write_ics(g["events"], OUT_DIR / g["ics"], f"{SITE_TITLE} — {g['label']}")

    # One RSS feed per channel: everything announced in the last 60 days,
    # newest first (a rolling window, not just this run's additions). A
    # fresh database has no announcement history, so fall back to the
    # soonest upcoming events rather than publish an empty feed.
    for g in groups:
        announced = store.recently_announced(g["id"]) or g["events"][:15]
        write_rss(announced, OUT_DIR / g["rss"],
                  title=f"{SITE_TITLE} — {g['label']}", site_url=SITE_URL,
                  description=f"Newly announced classical concerts: {g['label']}")
    import os as _os
    # UNLISTED=1 keeps the site out of search results while leaving the .ics
    # feeds fetchable -- calendar apps cannot authenticate, so a genuinely
    # access-controlled page would break every subscription.
    unlisted = _os.environ.get("UNLISTED") == "1"
    write_site(groups, OUT_DIR / "index.html", title=SITE_TITLE,
               generated=generated, demo=offline,
               demo_note=_os.environ.get("SNAPSHOT_NOTE"), unlisted=unlisted)
    (OUT_DIR / "robots.txt").write_text(
        "User-agent: *\nDisallow: /\n" if unlisted
        else "User-agent: *\nAllow: /\n")

    summary = {
        "per_source": per_source,
        "anthropic_key": anthropic_key,
        "collected": len(raw_events),
        "after_dedupe": len(deduped),
        "by_channel": {g["label"]: len(g["events"]) for g in groups},
        "newly_seen": len(new_uids),
        "pruned_cancelled": pruned,
        "diagnostics": diagnostics,
        "out_dir": str(OUT_DIR),
    }
    # Publish the run summary alongside the site so per-source health can
    # be checked from the public URL, without Actions-log access.
    import json as _json
    (OUT_DIR / "status.json").write_text(_json.dumps(
        {"generated": generated.isoformat(), "offline": offline,
         **{k: v for k, v in summary.items() if k != "out_dir"}},
        indent=1), encoding="utf-8")
    return summary
