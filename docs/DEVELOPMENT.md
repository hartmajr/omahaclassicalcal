# Omaha Classical Calendar — developer notes

*Design record and operating manual for the pipeline. The public-facing
summary is the repository [README](../README.md).*

Aggregates classical-music events from across the Omaha area into a single
subscribable calendar (`.ics`), an RSS feed of newly announced concerts, and
a simple website. Built to run for free on a daily schedule via GitHub
Actions + GitHub Pages — no server.

## Quick start

```bash
pip install -r requirements.txt        # required first -- see note below
python main.py --offline               # build from captured sample data
python main.py                         # fetch live from every source
python main.py --only juilliard        # live, one adapter only (debugging)
```

**Windows (PowerShell):** use `py` and install into that interpreter:

```powershell
py -m pip install -r requirements.txt
py main.py --offline
```

A bare `pip install` can land in a different Python than the one `py` runs,
which shows up as `ModuleNotFoundError: No module named 'icalendar'`.
Running pip through `py -m pip` guarantees they match. Date formatting is
cross-platform (see `dateformat.py`); no other Windows-specific setup is
needed.

Outputs land in `public/`: one `.ics` and one RSS feed per channel (`calendar.ics` + `feed.xml`, `lincoln.ics` + `lincoln-feed.xml`, `online.ics` + `online-feed.xml`),
plus `index.html` (a tabbed site).

The `--offline` flag runs the entire pipeline against the fixtures in
`fixtures/` so you can develop and see output without hitting the live
sites. **Fixtures are demo data** — a mix of captured and constructed
entries whose links may be dead; see `fixtures/README.md` for exact
per-file provenance. Offline builds render a visible demo banner on the
site so they can't be mistaken for live output.

## How it works

```
sources → adapters → normalize (dedupe + classify) → store → publish
```

Every adapter, regardless of how it gets its data, returns a list of the same
`Event` object (`models.py`). Everything downstream is source-agnostic, so
adding a source is just writing one more adapter and adding a line to
`SOURCES` in `pipeline.py`.

- **`models.py`** — the shared `Event` shape and its stable `uid` (used both
  for cross-source dedupe and as the iCalendar UID).
- **`adapters/`** — one module per source style:
  - `localist.py` — UNO School of Music (Localist JSON API).
  - `events_calendar.py` — a reusable REST adapter (KVNO) **and** a generic
    `.ics` feed adapter (Omaha Conservatory). The `.ics` adapter works for any
    iCalendar feed, so it's also how you'd add Creighton once you have its feed
    URL.
  - `symphony.py` — Omaha Symphony, parsed from the server-rendered season page.
- **`normalize.py`** — dedupe across sources (keeping the highest-priority
  source's copy) and classify each event as classical vs other-arts.
- **`store.py`** — SQLite persistence; stamps `first_seen` so the RSS feed can
  show only newly announced concerts.
- **`publish/`** — `ics.py`, `rss.py`, `site.py`.
- **`pipeline.py` / `main.py`** — orchestration and CLI.

## Sources

| Source | How | Channel | Status |
|---|---|---|---|
| UNO School of Music | Localist JSON API | In Omaha | live adapter |
| KVNO Arts Calendar | The Events Calendar REST API | In Omaha | **retired 2026-09-03** — kvno.org's robots.txt now disallows feeds, pagination and all query strings; re-enable only with permission |
| Omaha Conservatory | The Events Calendar `.ics` export | In Omaha | live adapter (documented robots exception) |
| Omaha Symphony | season-page HTML parse | In Omaha | live adapter (verified 2026-08-31) |
| Orchestra Omaha | The Events Calendar REST API | In Omaha | live adapter |
| Vesper Concerts | season-page HTML parse | In Omaha | live adapter (verified 2026-08-31) |
| Opera Omaha | season-page HTML parse | In Omaha | live adapter (verified 2026-08-31) |
| Nebraska Wind Symphony | WordPress REST API, season page prose | In Omaha | live adapter (verified 2026-09-23; newest `seasonNN` page picked each run, Swingtones summer concerts included by decision) |
| Gallery 1516 | Squarespace page HTML parse (hand-typed text blocks, year-less dates) | In Omaha | live adapter (verified 2026-10-27; "Bagels & Sometimes Bach" Sunday series only, classical by category since every blurb says "gallery") |
| UNL Glenn Korff School of Music | official UNL Events `?format=ics` feed | In Lincoln | live adapter |
| Lincoln's Symphony Orchestra | season-page HTML parse | In Lincoln | live adapter (verified 2026-08-31) |
| Lied Center for Performing Arts | the Lied's own UNL Events calendar (`events.unl.edu/Lied_Center`, JSON) | In Lincoln | live adapter (switched 2026-11-10 from liedcenter.org, which challenges every bot and cannot exempt one; JSON for the link back to each Lied event page; no rental events; mixed presenter so the classifier filters hard) |
| Lincoln Friends of Chamber Music | homepage HTML parse (WordPress page builder, one column per concert) | In Lincoln | live adapter (verified 2026-11-10; added because UNL Events carries no Lied rentals, which is how LFCM's concerts used to arrive; classical by category) |
| Nebraska Chamber Players | Squarespace event-list HTML parse | In Lincoln | live adapter (verified 2026-09-22; `?format=ical` export is robots-disallowed and not used) |
| Oberlin Conservatory | Localist JSON API (webcast types) | Online | live adapter |
| Juilliard | Drupal calendar HTML parse (paginated) | Online | live adapter (verify selectors) |
| World Concert Hall | Mastodon RSS + LLM extraction | Broadcasts | **retired 2026-09-01** — same-day broadcasts don't fit a weekly build |
| Creighton (Music) | their `.ics`/RSS feed | In Omaha | **TODO** — robots.txt blocks the HTML listing; use the sanctioned feed once confirmed |
| Omaha Chamber Music Society | LLM page extraction (`llm_extract`) | In Omaha | live adapter (needs `ANTHROPIC_API_KEY`) |

### Source triage (from Orchestra Omaha's Local Arts Links directory)

| Org | Platform | Verdict |
|---|---|---|
| Opera Omaha | WordPress, custom `production` type | **added** — 9 performances |
| Omaha Chamber Music Society | Squarespace, prose pages | **added** via LLM extraction — 3 dates |
| Omaha Symphonic Chorus | Wix + Wix Events | wait — only a fundraising gala listed now; concerts page still says 2023-24 |
| Omaha Area Youth Orchestra | static, **stale** | skip — oayo.org content dates to 2016; find their current home first |
| Nebraska Wind Symphony | WordPress, prose season page | **added** 2026-09-23 via REST API — 7 concerts |
| Intergeneration Orchestra, Papillion Area Concert Band, River City Mixed Chorus, Soli Deo Gloria Cantorum, 1st Nebraska Volunteers Brass Band | unchecked | next round |
| Omaha Performing Arts / Ticket Omaha | large presenter | high value but mostly non-classical; needs hard filtering |
| Creighton Fine & Performing Arts | Drupal | blocked by robots.txt (see above) |
| Playhouse, Rose Theater, Sweet Adelines, Pathfinder Chorus, SING Omaha, Nebraska Arts Council | — | out of scope (drama / barbershop / funder) |

## Channels (tabs + calendars)

Every event carries a `channel`, set by its adapter. Channels are defined in
one place (`CHANNELS` in `config.py`) and drive everything: each becomes a
website tab and its own subscribable `.ics`. Adding a fourth channel is a
one-line config change plus tagging a source with it.

- **In Omaha** (`local`) — in-person concerts, `calendar.ics`.
- **Online** (`online`) — streamed institutional performances (Juilliard,
  Oberlin), `online.ics`. Localist modality comes from its `experience`
  field; Juilliard from "Live Streaming" type / Livestream venues.
- **In Lincoln** (`lincoln`) — concerts in Lincoln, about an hour down I-80,
  `lincoln.ics`. A separate tab so the Omaha calendar isn't diluted by
  events an hour away, while still being one subscribe click for those who
  make the drive.
- **Broadcasts** (`broadcast`) — *retired 2026-09-01.* Carried World Concert
  Hall's curated same-day broadcast picks, which only made sense while the
  build ran daily. The adapter and channel are commented out in
  `pipeline.py` / `config.py` for easy revival alongside a daily cron.

### Juilliard pagination

The calendar's "Load More" button is JavaScript, but `?page=N` **does** work
server-side, so the adapter paginates with plain HTTP — no headless browser
needed. A page is 20 events. In December 2026 that was only 4-5 days, so
`MAX_PAGES = 20` reaches about three months ahead, not a full season (the
season lists 700+ performances). That cap is deliberate: more pages means
more load on a site that has refused us before, and each weekly run moves
the window forward anyway.

**The committed fixture only covers pages 1-2 (Sep 2 - Oct 7).** That is a
limit of how the snapshot was captured, not of the adapter: the live run
paginates further and will pick up the October streams and beyond. To check
that quickly without fetching every other source:

```bash
python main.py --only juilliard        # live, just this adapter
```

The loop also **stops as soon as a page returns content it has already
seen**. That guard matters: if Juilliard ever changes the parameter, the
adapter stops after two fetches instead of re-parsing identical HTML a dozen
times and hammering their server. It likewise stops at the first page with
no `/event/` links (past the season's end, or not the calendar at all).
`page_url_template` is available as an override if the endpoint ever moves.

**Diagnostics.** Each live run publishes `diagnostics.Juilliard` in
`status.json`: per page, the HTTP status, final URL, size, `<title>`, and
count of `/event/` links, plus why the loop stopped; then what the parser
saw (day groups, event articles, event links outside any article, events
with no time, events tagged as streamed, events kept) and the first three
events as parsed. A `0` can therefore be told apart from "no streams this
month", "selectors don't match", and "not the calendar". Page 0
is also saved as `debug/juilliard-page0.html` (gitignored), which the
workflow uploads as the `debug-samples` artifact for 7 days, so the
selectors can be checked against markup the runner actually got.

**Selectors (rewritten 2026-12-18 from the 2026-12-15 run's page 0).** Each
day is an `li.event-group` whose `h2.event-group-date` carries `data-date`
(YYYY-MM-DD, year included); each event is an
`article.event-performance-calendar` holding the title link
(`.title-subtitle a`), `.field--name-field-venue`, the tag list
(`.field--name-field-event-tags .field__item`) and a `<time>`. The first
parser read only the title's wrapper div and so never saw venue, tags or
time: on 2026-12-15 it kept 1 event out of 400, and only because
"Livestreamed" was in that event's title. Page 0 alone had 12 events tagged
Live Streaming.

**Times are New York wall-clock, despite a "Z".** `<time
datetime="2026-12-15T16:00:00Z">4:00PM</time>`: the attribute matched the
displayed time for all 20 events checked, so the "Z" is false. The adapter
drops it and attaches America/New_York, and normalize converts to Omaha
time. Before this, Juilliard times were published an hour late.

`tests/test_juilliard.py` pins all of this down using a *reconstructed*
snippet in the same markup with invented events. The real page stays out of
the repo, because it is Juilliard's to publish, not ours.

There is no separate livestream feed — `juilliard.edu/live` is an
information page whose own FAQ confirms streamed performances are listed in
this same calendar.

### robots.txt: query strings matter

`scripts/check_robots.py` tests the URLs the adapters **actually request**,
query strings included. That distinction is not academic: omahacm.org
publishes `Disallow: /*?`, a blanket ban on query strings, which forbids both
their `?ical=1` export and any `?page=` pagination — while permitting the
same endpoints as bare paths. Checking bare paths alone would have reported
"ALLOWED" for a fetch that is in fact disallowed.

`EventsCalendarRest(no_query=True)` exists for sites where that matters: it
fetches the bare endpoint with no query string, and warns loudly if the
source reports more events than one page returned, so a robots-safe fetch
can never silently truncate.

The Conservatory itself is handled differently, via a **documented
exception** (`ROBOTS_EXCEPTIONS` in `config.py`). Their rule is stock
WordPress SEO boilerplate aimed at stopping search engines indexing
parameterised duplicate URLs; it incidentally catches an `.ics` export that
the site publishes with a subscribe button, whose entire purpose is
automated fetching by calendar software. Deferring to a generic rule against
its author's evident intent is literalism, not care. Every exception is
listed with a dated justification and a stated bar for adding more — the
resource must be published for machine consumption, the rule must be
evidently generic, and access must be low-frequency and identified. The
preflight reports these separately rather than passing them silently.

**Known issue: juilliard.edu returns 403 to this bot.** A live run currently
fails with `403 Forbidden` on the calendar URL. It is not the User-Agent
that is refused: on 2026-09-23 `curl` sending our exact User-Agent got 200
from the same machine where the adapter's `httpx` got 403. Juilliard sits
behind Cloudflare, whose bot management fingerprints the client library.
That is bot protection rather than a stated policy — but a refusal is a
refusal, and matching a fingerprint it happens to allow is evasion just as
much as a fake browser UA would be. The supported responses, in order:

**robots.txt permits this path** — verified with `scripts/check_robots.py`.
So the 403 is bot protection (a WAF filtering unknown User-Agents), not a
stated policy against crawling. That makes the situation ambiguous rather
than a clear refusal, and the honest response is to ask rather than guess:

1. Email Juilliard's press office (news@juilliard.edu — listings are a press
   function, and they can route a Cloudflare rule to web/IT) rather than the
   box office,
   describe the project — a free, non-commercial community calendar that
   links every event back to them — and ask whether they can allow the
   User-Agent or offer a feed. They livestream ~700 performances a year
   specifically to reach audiences outside New York; this is aligned with
   that, not against it.
2. Put a real contact address in `USER_AGENT` (`adapters/base.py`) first. A
   WAF operator deciding whether to allow a bot wants to know who to
   contact; an anonymous bot is easy to keep blocking.
3. Until it is resolved, leave the source enabled or comment it out — either
   is safe. The run degrades cleanly: the error is caught per-source, the
   other ten sources publish normally, and the prune guard means Juilliard's
   stored events are not deleted.

**What this project will not do:** disguise the client to get past the 403 —
neither a browser User-Agent nor swapping to an HTTP library whose
fingerprint Cloudflare lets through. Evading an explicit refusal is the same behaviour we
declined for Creighton and Oberlin, and doing it here would make the whole
"be a good citizen" posture meaningless. `ANTHROPIC_...`-style spoofing is
not a supported configuration. Adding a real contact address to the
User-Agent in `adapters/base.py` is encouraged — that helps a site decide to
allow you.

**Past issue: lincolnsymphony.com and orchestraomaha.org returned 403 to
this bot (2026-10-05, lifted on its own by 2026-10-12).** The two sites share one SiteGround account
(identical `Host-Header` hash, both in 35.206.0.0/16 on Google Cloud), which
is why they have always failed as a pair. Through September they only timed
out together on GitHub's runners while answering instantly from a home
connection. On 2026-10-05 the host served a static nginx
`403 - Forbidden` page to our identified client for *every* URL on both
domains, robots.txt included, while a real browser from the same IP loads
them normally. The symptom in `status.json` is a JSON decode error for
Orchestra Omaha (the REST endpoint returns the HTML error page) and `0` for
Lincoln's Symphony (the parser finds no concerts in the error page).

This is the Juilliard case again -- a refusal aimed at the client, not a
robots.txt policy -- and the same rules apply: do not disguise the client,
ask for permission. Drafted requests to both organisations are in
`docs/REQUESTS.md`, a gitignored local file (it names recipients and the
repo is public); they were not needed, but are kept in case it recurs.
The run degraded cleanly while it lasted: Orchestra Omaha errored, LSO
returned `[]`, and the prune guard trusted neither, so the stored events
stayed published and simply aged. By the 2026-10-12 run every URL answered
200 to our UA again. If the runner-only timeouts return instead, the fix
to try is spacing the two fetches apart rather than lengthening the
timeout.

### Classifier note: sources without series labels

The Omaha Symphony tags concerts Masterworks / LIVE / Family, which makes
filtering reliable. Lincoln's Symphony publishes no series labels on its
season page, so pops and film nights can only be spotted from titles — hence
the film/pops keyword vetoes in `config.py` (`star wars`, `jurassic`,
`deck the halls`, ...). This works for the obvious cases but is inherently
incomplete: LSO's family concert "Lou, the Baby Dinosaur" currently
classifies as classical because nothing in its title says otherwise. Add
titles to the veto list, or fetch each concert's own page, if you want that
tightened.

### LLM page extraction (`adapters/llm_extract.py`)

`LLMPageExtractAdapter` is the reusable fallback for sources with no feed
and no regular markup: it fetches pages, strips them to readable text, and
asks a model for structured events. Point it at a list of URLs and it
works — no per-source parser. Three details make it cheap and safe:
boilerplate stripping (Squarespace repeats its whole nav several times per
page, which would otherwise dominate the prompt), **content-hash** caching
(the URL is constant and the content changes, so re-runs cost nothing until
a page is actually edited), and a prompt that requires an empty list rather
than inventing events — the usual failure mode of LLM extraction.

It handles the case where a series announces dates before programs: Omaha
Chamber Music's Heritage 2027 currently lists three Sundays with "Check back
soon for more information on programs and musicians", so the events publish
with placeholder titles and a TBA note rather than being dropped.

### World Concert Hall / LLM extraction

*Source retired 2026-09-01 with the Broadcasts channel (weekly build); the
mechanism below still describes the adapter, which remains in the tree.*

worldconcerthall.com publishes no feed and blocks scraping, but WCH posts
every pick to Mastodon, whose accounts expose a built-in RSS feed
(`https://mastodon.world/@WConcertHall.rss`). Those posts are free text, so
the adapter pairs the RSS with an LLM extraction step (Anthropic API) that
turns each post into structured event fields. Set `ANTHROPIC_API_KEY` to run
it live (in CI, add it as a repo secret — the workflow already wires it in);
`--offline` uses the fixture and makes no API call. This same RSS-plus-LLM
pattern is what the Omaha Chamber Music Society source will use.

## Classification

KVNO is a broad *arts* calendar, so most of what it carries is gallery
openings, theatre, and pop concerts. `normalize.py` filters to the classical
subset using (1) known source categories — e.g. the Symphony's Masterworks and
Symphony Joslyn series — and (2) keyword signals, with a firm non-classical
denylist. It's a transparent heuristic and deliberately the seam where a
smarter classifier (or an LLM call) slots in. Tune the lists in `config.py`.

## Notes / caveats

- **HTML selectors**: the Symphony, Vesper, and Opera Omaha parsers were
  rewritten against the live pages on 2026-08-31 and verified (37 / 7 / 9
  events respectively); each adapter documents the exact markup shape it
  relies on. If a site redesigns, the parser returns `[]` and the prune
  guard keeps the stored events safe.
- **Be a good citizen**: the HTTP client sends an identifying User-Agent, the
  schedule polls once a week, and every published event links back to its
  source. Respect each site's robots.txt (notably Creighton's) and prefer
  official feeds over scraping.


## Visibility: private repo, public feeds

**A calendar subscription URL must be publicly fetchable.** Google Calendar
and Apple Calendar poll `.ics` URLs from their own servers and cannot log in
to anything. So a genuinely access-controlled page would break every
subscription — the feature the whole project exists to provide.

What GitHub offers (verified Aug 2026):

| Setup | Repo | Site + `.ics` | Plan |
|---|---|---|---|
| Public repo, public site | visible | public | Free |
| **Private repo, public site** | **hidden** | **public** | **Pro / Team** |
| Private repo, private site | hidden | needs login — **breaks .ics** | Enterprise Cloud |

Repository visibility and site visibility are separate settings. The middle
row is almost certainly what you want: your code, `events.db` and caches stay
private, while the built site and feeds are reachable.

### Unlisted mode

If you want the feeds working but the page kept out of search results, set
`UNLISTED=1` when building:

```yaml
      - name: Build calendar (live fetch)
        run: python main.py --fail-under 10
        env:
          UNLISTED: "1"
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
```

That adds `<meta name="robots" content="noindex, nofollow">` to the page and
writes a `Disallow: /` robots.txt, while the `.ics` files remain fetchable.
Anyone with the URL can still open it — this is unlisted, not private. Do not
put anything sensitive in `public/`; everything there is world-readable.


## Keeping the API key out of a public repo

The key is never in your files. `${{ secrets.ANTHROPIC_API_KEY }}` is stored
encrypted by GitHub and injected as an environment variable into the runner
at execution time; the code reads it with `os.environ.get(...)`. Cloning a
public repo reveals only the secret's *name*, and GitHub masks the value in
logs if it ever surfaces.

The workflow triggers matter too. The usual way public repos leak secrets is
a workflow that runs on pull requests, where anyone can propose code that
prints the key. This workflow runs only on `schedule` and
`workflow_dispatch`, so untrusted code never executes with the key in scope.
Do not add `pull_request_target` to it.

The realistic risk is human — pasting the key into a file while debugging
locally. Before making the repo public:

```bash
python scripts/check_secrets.py
```

It scans for Anthropic/OpenAI/GitHub/AWS key shapes and assigned-secret
patterns, and warns about a stray `.env` (which is gitignored). Note it scans
the *working tree only*: git history is separate, so also check
`git log -p | grep -i 'sk-ant'`. **If a key was ever committed, rotate it** —
deleting the line does not remove it from history, and public repos are
scraped for keys within minutes.

For local runs, set the variable in your shell rather than in a file:

```powershell
$env:ANTHROPIC_API_KEY = "sk-ant-..."   # PowerShell, this session only
py main.py
```


## Is the key still good? Rotating it

Every live run asks the API whether the key authenticates and publishes the
answer in `status.json` as `anthropic_key` (`keycheck.py`, added 2026-12-02):

| `status` | meaning | what to do |
|---|---|---|
| `ok` | the key authenticates | nothing |
| `rejected` (with `http`, `error`) | the API refused it: expired, revoked, or mistyped | rotate it, below |
| `missing` | the runner had no key | the repo secret is gone or misnamed |
| `unreachable` | no answer, or a server error | nothing; it says nothing about the key. Read next week's |
| `not checked (offline build)` | a fixtures build | nothing |

The check exists because the LLM sources are content-hash cached: a run calls
the model only when a source's page has changed. Without it a dead key hides
behind a green build for as long as the page stays the same, then fails on
the one run that needed it. (When that happens the source reports an
`ERROR:` in `per_source` and its stored concerts stay published; nothing is
lost, but new concerts stop arriving.)

It is one request for the model list. It costs no tokens. It proves the key
authenticates, **not** that the account has credit: an empty balance is only
refused at the model call. `status.json` is public, so the result carries
the HTTP status and the API's error type and never any part of the key.

To rotate the key:

1. Create a new key in the Anthropic Console. Give it its own name; do not
   share a key with another project, so revoking one never touches the other.
2. GitHub: the repo → Settings → Secrets and variables → Actions →
   `ANTHROPIC_API_KEY` → edit, paste, save.
3. Actions → "Build calendar" → Run workflow. When it finishes,
   `status.json` must read `"anthropic_key": {"status": "ok"}`.
4. Revoke the old key in the Console.

A key with an expiry date fails silently on that date. If you set one, put
it in your calendar.


## Before making the repository public

A checklist, in rough order of consequence:

1. **Credentials.** `python scripts/check_secrets.py` for the working tree,
   then `git log -p | grep -i 'sk-ant'` for history. If a key was ever
   committed, rotate it — public repos are scraped within minutes.
2. **Replace the placeholders.** `USER_AGENT` in `adapters/base.py` and
   `SITE_URL` in `pipeline.py` both say `example.org`. Put your real site
   URL and a contact address in the User-Agent: it is how a presenter
   decides whether to allow your bot rather than block it, and it is the
   difference between an anonymous scraper and an identifiable neighbour.
   Note this publishes an email address — use one you are happy to expose,
   or a project alias.
3. **Third-party content.** The repo contains event text from the presenters
   (~50 KB across `fixtures/`, plus descriptions in `events.db` and the
   `.ics` feeds). Event *facts* — title, date, venue — are not copyrightable
   and are the substance of what this publishes. Promotional prose is the
   presenter's. Mitigations already in place: `.ics` descriptions are capped
   at a 240-character excerpt with a link to the source, the website shows no
   descriptions at all, and `NOTICE.md` states whose material it is and
   offers removal on request. If you would rather carry no third-party prose,
   set `MAX_DESC = 0` in `publish/ics.py`.
4. **Licensing.** `LICENSE` (MIT) covers the code only; `NOTICE.md` makes
   clear it does not extend to the event data. Without a licence file a
   public repo is "all rights reserved", which discourages the contributions
   that would help this project grow.
5. **Nothing else is sensitive.** `events.db` and the `*_cache.json` files
   hold public concert listings only — no personal data, no credentials, no
   attendee information.
