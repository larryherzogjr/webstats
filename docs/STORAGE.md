# Storage architecture

Webstats uses SQLite in WAL mode. The workload has one periodic writer, two
local dashboard workers, and one administrator, so a separate database server
would add operations without improving the application model.

## Data lifetimes

- `requests` contains deduplicated parsed log records for the configured raw
  retention window. It is rebuildable from available nginx logs.
- `pages` records the permanent first and last successful human sightings for
  each site and path. New-page detection consults this registry instead of
  scanning every historical daily status row.
- `daily_*` tables contain permanent typed aggregates. Composite-key tables use
  SQLite `WITHOUT ROWID` storage on a fresh database.
- `events` contains permanent derived moments.
- `chronicle_*` contains public sitemap and robots observations.
- `rollup_days` is the lifecycle boundary. Open days may be rebuilt from raw
  rows. Sealed days have outlived raw retention and must never be replaced by
  partial late input. Late rows are discarded after being counted in
  `rollup_days.late_requests`.

`daily_filter` is the canonical daily site summary. Its four rows per site and
day preserve exact distinct-visitor counts for every combination of bot and
asset filtering. The former `daily_site` and `daily_traffic` tables duplicated
that information and have been removed.

## Page views and historical coverage

Overview, Site detail, and Page detail default to page views. A browser-like
GET returning 200 and an HTML media type counts as an observed view. Known bots,
probes and assets are excluded. For rows without a response type, the same
method, status and client rules apply, with file extensions used to estimate
eligibility. Classifications do not identify individuals. Chapter opens and
stream starts have no dedicated metric. Select **Requests** for operational
traffic, hourly investigations, and the earlier bot and asset controls.

The classifier also checks site-specific routes. HDU's liveness check and
Ordinary Means Radio's now-playing event stream are operational requests.
Euphonium Studio's Pagefind data, Ad Fontes library search shards and installer
downloads are excluded. Ad Fontes chapter URLs require an uppercase book code.
On larryherzogjr.com, a known Hugo alias counts as a redirect when the logged
body size matches a verified representation of its redirect file. This
preserves earlier article views at URLs that changed during a reporting period.

ACME certificate-validation paths and the Ad Fontes gloss package's raw Markdown
license are excluded. Readership also checks for named automated products in
the logged user agent, including GoogleOther, Meta ExternalAgent and CensysInspect.

The scan check groups browser-like GETs by site, reporting day, daily client
hash and exact user agent. A 20-second window must include 20 distinct known
probe paths with 403 or 404 responses. Pick5 also serves successful HTML for
nonexistent paths, so a 200 on a known probe there can supply evidence. HDU
also recognizes a 404 for its explicit nonexistent-route test with at least
nine other distinct missing paths in that window. The check excludes eligible
requests only between the first and last corroborating probe timestamps.
The operational request metrics retain their original bot and asset filters.

On alexis.tips, readership also checks for a crawl that rotates browser
signatures while following redirects. Each candidate is a successful GET
paired with a 301 on the same site and day within one second, matching the
address hash, path, query, user agent and raw referrer. The sequence starts
at the homepage and follows a link to the tips index. Tip requests must
refer back to the HTTP www homepage or tips index. Within five minutes,
the same address hash must fetch at least 50 distinct tip paths using at
least 20 user-agent strings, with at most ten seconds between consecutive
paired destinations. Only the matching destinations lose their page views.

All sites also check for crawls that switch user agents while requesting
pages directly. Webstats inspects activity on one site and reporting day at
a time. A sequence from one daily address hash ends after a 15-second gap.
The check considers sequences lasting up to five minutes.

- A rapid sequence of distinct pages and browser signatures can qualify
  with a matching robots request or a large sweep that repeatedly reports
  the homepage as its referrer. Without either signal, a short sweep needs
  another sweep on that site and date sharing at least three exact browser
  signatures. Only the signatures present in both qualify. A short sweep
  from another address can also qualify during the large homepage-referred
  sweep when its browser signatures and referrer match.
- During searches for credentials, CMS installations, or administrative
  endpoints, the check looks for evidence tying the page user agent to
  those requests. It also recognizes corroborated series of parameter and
  browser-header tests. A successful response on a real URL can be part of
  such a series. Detailed counts and examples are in the
  [all-site crawl audit](PAGEVIEW-HANDOFF.md#rotating-crawls-across-all-ten-sites).

The comparison and daily readership rebuild use the same request IDs.
The reporting tables retain aggregate counts. They do not store address
hashes or user-agent strings for this check.

The single-agent check tracks each exact browser signature separately within a
site, reporting day and daily address hash. It examines dense groups of distinct
documents with a shared or absent referrer, sustained catalog traversals,
matched canonical redirects, and corroborated endpoint surveys. The density
check protects destinations that supplied a referrer for an asset or another
counted document, and skips Ad Fontes sessions that fetched chapter data in the
same burst. A page excluded on density evidence alone can also qualify when the
same client later loads assets from it. Within 30 minutes, a separate burst must
consist entirely of successful (200 or 304) asset GETs for at least two distinct
paths, all referring to the exact document URL including its query. The most
recent GET for that URL receives the evidence. An intervening reload, including
a 304, supersedes the earlier request. Repeated requests to a single path cannot
satisfy a distinct-path threshold. [Single-agent evidence and counts](PAGEVIEW-HANDOFF.md#single-agent-bulk-fetches) · [Reader visit review](PAGEVIEW-HANDOFF.md#reader-visit-review-of-the-18251-removals)

Historical findings that required comparing independent runs use the ingestion
fingerprint of each reviewed raw log line, scoped to its site and reporting
day. Replaying the same line from an archive reproduces the correction even
when adjacent days have been pruned. [Hebrew Word Explorer audit](PAGEVIEW-HANDOFF.md#november-12-hebrew-word-explorer)

Schema v11 records the IDs of qualifying retained requests in `retained_page_views`. Live uses those IDs for the activity feed, map and site totals. The daily rebuild replaces the IDs inside the same transaction as its aggregates. Raw retention deletes the corresponding IDs automatically. An upgrade from v9 rebuilds the retained dates once. An installation with the earlier v10 schema also rebuilds its retained membership.

Schema v10 builds `daily_page_views` and `daily_readership` from complete
retained days in the migration transaction. The former counts distinct daily
hashes per path, the latter per site. `readership_days` records which days
support a measured zero. Missing coverage produces a null chart bucket.
Daily aggregates survive raw pruning. Missing response types contribute to the
estimated portion, including on days that mix old and new nginx formats.

A content discovery requires an eligible sighting and a recorded sitemap path,
two different daily hashes on the same day, or eligible visits on two days.
Pick5 counts page views for the homepage, login, rules, leaderboard,
profile, admin, and `/week/<positive decimal ID>`.
The check also applies to recorded HTML because nginx returns the same app
shell for arbitrary URLs. Auth, API, avatar, and health endpoints are excluded.
Pick5 content discoveries additionally require sitemap evidence. See the
[route verification and snapshot counts](PAGEVIEW-HANDOFF.md#production-snapshot-comparison-november-27december-3-2026).
The event is attributed to the first qualifying sighting after corroboration.
Resurfacing uses qualifying sightings 30 or more days apart. The homepage
contributes page views and is excluded from discovery alerts.

Compare a complete local v9 or v10 copy without migrating it:

```sh
python -m scripts.compare_pageviews /path/to/snapshot.db --from 2026-11-27 --to 2026-12-03
```

## Ad Fontes collection boundary

`ad-fontes.app` participates in the same authenticated analytics as every
other configured site. Its privacy boundary is at collection: nginx logs
`$uri`, never `$request_uri`, and writes a literal `-` referrer. OAuth codes,
passage queries, and referrers therefore never enter the source log or SQLite
database. Raw IP addresses for every site are replaced in memory by daily
rotating hashes before insertion.

## Backups and recovery

Stop the dashboard and ingestion services before copying the database files.
Keep `webstats.db`, `webstats.db-wal`, `webstats.db-shm`, and
`ingest-state.json` together. A clean rebuild removes those active files,
initializes the current schema, and runs `scripts/backfill.py` against the
available live and rotated nginx logs.

The health endpoint reports open and sealed rollup-day counts plus discarded
late-row counts. A nonzero late count is diagnostic information: it means an
old log line arrived after that day's permanent history had already been
sealed.
