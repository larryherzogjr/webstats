"""Reader page views, retained daily evidence, and content discoveries."""

from __future__ import annotations

import json
import re
import sqlite3
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache
from importlib.resources import files
from itertools import groupby
from operator import itemgetter
from urllib.parse import unquote

from .hugo_redirects import HUGO_REDIRECT_BYTES
from .parser import ASSET_EXTENSIONS
from .rotating_crawls import behavioral_crawl_ids

PROBE_PATH_PREFIXES = (
    "/.env", "/.git", "/.svn", "/wp-admin", "/wp-content",
    "/wp-includes", "/vendor/phpunit", "/cgi-bin/", "/actuator",
    "/_profiler", "/server-status", "/phpmyadmin", "/boaform",
)
PROBE_PATHS = {"/wp-login.php", "/xmlrpc.php", "/phpinfo.php", "/cache/cache/cache.php"}

PICK5_SITE = "pick5.ospdy.com"
# nfl-pick5/frontend/src/App.jsx and pages/WeekView.jsx. nginx serves the
# same HTML shell for unmatched paths, including paths ending in a slash.
PICK5_PAGES = {"/", "/login", "/rules", "/leaderboard", "/profile", "/admin"}


def _is_pick5_page(path: str) -> bool:
    # React Router decodes segments without treating encoded slashes as separators.
    if "%2f" in path.lower():
        return False
    route = unquote(path).lower().rstrip("/") or "/"
    return route in PICK5_PAGES or re.fullmatch(r"/week/0*[1-9][0-9]*", route) is not None


# Missing MIME types can only support an estimate. Extensionless routes,
# HTML, and legitimate dynamic pages (including PHP) can serve articles.
NON_PAGE_EXTENSIONS = ASSET_EXTENSIONS + (
    ".json", ".xml", ".rss", ".atom", ".txt", ".pdf", ".webmanifest",
    ".mp3", ".mp4", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".webm",
    ".m3u", ".m3u8", ".ts", ".csv", ".zip", ".gz", ".wasm", ".mjs",
    ".bmp", ".tif", ".tiff", ".otf", ".eot", ".mov",
)


def is_probe_path(path: str) -> bool:
    lowered = path.lower()
    return lowered in PROBE_PATHS or lowered.startswith(PROBE_PATH_PREFIXES)


# Explicit products in retained browser-formatted user agents. Apply these to
# readership so historical and future operational request counts stay comparable.
_AUTOMATED_PRODUCTS = re.compile(
    r"(?:^|[ (;])(?:GoogleOther|meta-externalagent|CensysInspect|InternetMeasurement|"
    r"NetcraftSurveyAgent|BuiltWith|Dataprovider\.com|l9scan|LeakIX|CriminalIP|FOFA|"
    r"CMS-Checker|CMS detector|WP-Safe-Scanner|WordPressPostChecker|WordPressFormChecker|"
    r"DomainExtractor|domain-list-check|email-guesser|pathscan|heritrix|ArchiveBox|"
    r"cyber-asset-fetch|SenseverShopScanner|ScanProbe|recraft-image-dataset|SoftThinkSiteIndex|"
    r"RedirectChecker|domainscan|WebTechScan|WPScanner|CommonCrawlNewsletterResearch|"
    r"research-scan|DomainLiveChecker|FastSourceScanner|FeedLeadSiteCheck|ContactCollector|"
    r"scrape_central|adscan|serpex-index|BFB2B-StoreIndex|cms-scanner|sitios-scanner|"
    r"node2shell-scan|NextJSDetector|ApifyLinkPreview|BingPreview|Yahoo Link Preview|"
    r"SurpassLeadScanner|next-route-probe|SiteChecker)(?=[/ ;)\t]|$)", re.IGNORECASE
)


@lru_cache(maxsize=2048)
def _automated_reader_agent(agent: str) -> bool:
    return _AUTOMATED_PRODUCTS.search(agent) is not None


def _probe_windows(probes, minimum, marker=None):
    """Merge intervals bounded by enough distinct probe paths within 20 seconds."""
    windows = []
    counts = Counter()
    left = 0
    for ts, path in probes:
        counts[path] += 1
        while ts - probes[left][0] > 20:
            old_path = probes[left][1]
            counts[old_path] -= 1
            if not counts[old_path]:
                del counts[old_path]
            left += 1
        if len(counts) >= minimum and (marker is None or marker in counts):
            first = probes[left][0]
            if windows and first <= windows[-1][1]:
                windows[-1] = (windows[-1][0], ts)
            else:
                windows.append((first, ts))
    return windows


def scan_request_ids(conn, start_day: str, end_day: str) -> set[int]:
    """Only suppress successful GETs bracketed by the same client's probe traffic."""
    rows = conn.execute(
        """SELECT day, s.name, ip_hash, user_agent, ts, path, status, r.id
           FROM requests r JOIN sites s ON s.id=r.site_id
           WHERE day BETWEEN ? AND ? AND method='GET' AND is_bot=0 AND is_asset=0
             AND status IN (200,403,404)
           ORDER BY day, r.site_id, ip_hash, user_agent, ts, r.id""", (start_day, end_day)
    )
    ids = set()
    for (_, site, _, _), client in groupby(rows, itemgetter("day", "name", "ip_hash", "user_agent")):
        group = list(client)
        if len(group) < 10:
            continue
        successes = [(r["ts"], r["id"]) for r in group if r["status"] == 200]
        if not successes:
            continue
        # Pick5 returns the app shell even when the requested file is a probe.
        probes = [(r["ts"], r["path"]) for r in group
                  if (r["status"] != 200 or site == PICK5_SITE) and is_probe_path(r["path"])]
        windows = _probe_windows(probes, minimum=20)
        if site == "hdu.ospdy.com":
            missing = [(r["ts"], r["path"]) for r in group if r["status"] == 404]
            windows.extend(_probe_windows(missing, minimum=10, marker="/api/nonexistent-route-xyz"))
        for first, last in windows:
            lo = bisect_left(successes, first, key=itemgetter(0))
            hi = bisect_right(successes, last, key=itemgetter(0))
            ids.update(row_id for _, row_id in successes[lo:hi])
    return ids


def alexis_crawl_request_ids(conn, start_day: str, end_day: str) -> set[int]:
    """Find rapid crawls from the Alexis HTTP homepage through its tips index."""
    pairs = conn.execute(
        """SELECT r.id, r.day, r.ip_hash, r.ts, r.path, r.user_agent, r.referrer
           FROM requests r
           WHERE r.site_id=(SELECT id FROM sites WHERE name='alexis.tips')
             AND r.day BETWEEN ? AND ? AND r.method='GET' AND r.status=200
             AND r.is_bot=0 AND r.is_asset=0
             AND ((r.path='/' AND r.query IS NULL AND r.referrer IS NULL) OR
                  (r.path GLOB '/tips/*' AND r.referrer IN
                   ('http://www.alexis.tips/', 'http://www.alexis.tips/tips/')))
             AND EXISTS (
                 SELECT 1 FROM requests d INDEXED BY requests_site_ts
                 WHERE d.site_id=r.site_id AND d.ts BETWEEN r.ts-1 AND r.ts
                   AND d.day=r.day AND d.ip_hash=r.ip_hash AND d.method='GET' AND d.status=301
                   AND d.path=r.path AND d.query IS r.query AND d.user_agent=r.user_agent
                   AND d.referrer IS r.referrer)
           ORDER BY r.day, r.ip_hash, r.ts, r.id""", (start_day, end_day)
    )
    ids = set()
    for _, matches in groupby(pairs, itemgetter("day", "ip_hash")):
        for run in _alexis_homepage_runs(matches):
            if (len(run) < 52 or run[1]["path"] != "/tips/"
                    or run[1]["referrer"] != "http://www.alexis.tips/"):
                continue
            tips = {r["path"] for r in run if r["path"] not in {"/", "/tips/"}}
            if len(tips) >= 50 and len({r["user_agent"] for r in run}) >= 20:
                ids.update(r["id"] for r in run)
    return ids


def _alexis_homepage_runs(matches):
    run = []
    for row in matches:
        homepage = row["path"] == "/"
        if run and (homepage or row["ts"] - run[-1]["ts"] > 10 or row["ts"] - run[0]["ts"] > 300):
            yield run
            run = []
        if homepage or run:
            run.append(row)
    if run:
        yield run


def _site_exclusion(site: str | None, path: str, response_bytes: int | None) -> str | None:
    if site == "hdu.ospdy.com" and path == "/healthz":
        return "health check"
    if site == "ordinarymeans.live" and path == "/radio-events":
        return "radio event stream"
    if (site == "euphonium.studio" and path.startswith("/pagefind/")
            and path.endswith((".pf_fragment", ".pf_index", ".pf_meta", ".pagefind"))):
        return "search asset"
    if site == "ad-fontes.app":
        if path == "/analysis/sil-hebrew-glosses-2026-10-28-v1/MACULA-LICENSE.md":
            return "license file"
        if path.startswith("/library/search/") and path.endswith(".bin"):
            return "search asset"
        if path.startswith(("/beta-downloads/", "/desktop-updates/releases/")):
            return "installer download"
        if path.startswith("/read/") and not re.fullmatch(r"/read/[A-Z0-9]{3}/0*[1-9][0-9]*/?", path):
            return "invalid reader route"
    if site == "larryherzogjr.com":
        alias = path.removesuffix("index.html") if path.endswith("/index.html") else path
        if response_bytes in HUGO_REDIRECT_BYTES.get(alias, ()):
            return "HTML redirect"
    if site == PICK5_SITE and not _is_pick5_page(path):
        return "not a Pick5 page"
    return None


def classification(method: str, status: int, is_bot: bool, is_asset: bool,
                   path: str, content_type: str | None, *, site_name: str | None = None,
                   response_bytes: int | None = None, in_scan: bool = False,
                   user_agent: str | None = None, in_crawl: bool = False) -> str:
    """Return the basis for a view, or the first reason to exclude a request."""
    if is_bot:
        return "bot"
    if method != "GET":
        return "method"
    if status != 200:
        return "status"
    if is_probe_path(path):
        return "probe"
    if is_asset:
        return "asset"
    if content_type and content_type not in {"text/html", "application/xhtml+xml"}:
        return "media type"
    if not content_type:
        route = path.lower().rstrip("/")
        if route.startswith("/api/") or route in {"/api", "/feed", "/rss", "/atom"}:
            return "data route"
        if route.endswith(NON_PAGE_EXTENSIONS):
            return "file type"
    if path.startswith("/.well-known/acme-challenge/"):
        return "certificate validation"
    exclusion = _site_exclusion(site_name, path, response_bytes)
    if exclusion:
        return exclusion
    if user_agent and _automated_reader_agent(user_agent):
        return "automated client"
    if in_scan:
        return "confirmed scan"
    if in_crawl:
        return "confirmed crawl"
    return "observed" if content_type else "estimated"


@lru_cache(maxsize=1)
def _reviewed_crawl_fingerprints():
    return json.loads(files("webstats").joinpath("reviewed_crawls.json").read_text(encoding="utf-8"))


def _reviewed_crawl_ids(conn, start_day, end_day):
    """Match reviewed cross-session evidence to the original site, date and log line."""
    ids = set()
    for site, dates in _reviewed_crawl_fingerprints().items():
        for day, fingerprints in dates.items():
            if not start_day <= day <= end_day:
                continue
            # Use the site/fingerprint index and stay within SQLite's bind limit.
            for i in range(0, len(fingerprints), 500):
                batch = fingerprints[i:i + 500]
                placeholders = ",".join("?" for _ in batch)
                rows = conn.execute(
                    f"""SELECT id FROM requests
                        WHERE site_id=(SELECT id FROM sites WHERE name=?)
                          AND day=? AND source_fingerprint IN ({placeholders})""", (site, day, *batch)
                )
                ids.update(row[0] for row in rows)
    return ids


def crawl_request_ids(conn, start_day, end_day, scan_ids):
    alexis_ids = alexis_crawl_request_ids(conn, start_day, end_day)
    behavioral_ids = behavioral_crawl_ids(
        conn, start_day, end_day, alexis_ids | scan_ids, classification, is_probe_path)
    return alexis_ids | behavioral_ids | _reviewed_crawl_ids(conn, start_day, end_day)


def _store_day(conn, day, sites):
    """Replace one complete day. Keep hashes only in memory while counting."""
    affected = set(tuple(row) for row in conn.execute(
        "SELECT site_id, path FROM daily_page_views WHERE day=?", (day,)
    ))
    conn.execute("DELETE FROM daily_page_views WHERE day=?", (day,))
    conn.execute("DELETE FROM daily_readership WHERE day=?", (day,))
    conn.execute("DELETE FROM retained_page_views WHERE request_id IN (SELECT id FROM requests WHERE day=?)", (day,))
    qualifying = []
    site_visitors = defaultdict(set)
    site_counts = defaultdict(lambda: [0, 0])
    scan_ids = scan_request_ids(conn, day, day)
    crawl_ids = crawl_request_ids(conn, day, day, scan_ids)
    rows = conn.execute(
        """SELECT id, site_id, path, method, status, is_bot, is_asset, content_type, bytes,
                  ip_hash, ts, country, user_agent FROM requests WHERE day=?
           AND method='GET' AND status=200 AND is_bot=0 AND is_asset=0
           ORDER BY site_id, path, ts, id""", (day,)
    )
    for (site, path), requests in groupby(rows, lambda r: (r["site_id"], r["path"])):
        visitors = set()
        views = estimated = 0
        for row in requests:
            basis = classification(row["method"], row["status"], row["is_bot"],
                                   row["is_asset"], path, row["content_type"], site_name=sites[site],
                                   response_bytes=row["bytes"], in_scan=row["id"] in scan_ids,
                                   user_agent=row["user_agent"], in_crawl=row["id"] in crawl_ids)
            if basis not in {"estimated", "observed"}:
                continue
            qualifying.append((row["id"],))
            if views == 0:
                first, country = row["ts"], row["country"]
            last = row["ts"]
            views += 1
            estimated += basis == "estimated"
            visitors.add(row["ip_hash"])
        if views:
            conn.execute("INSERT INTO daily_page_views VALUES (?,?,?,?,?,?,?,?,?)",
                         (site, path, day, views, estimated, len(visitors), first, last, country))
            affected.add((site, path))
            site_visitors[site].update(visitors)
            site_counts[site][0] += views
            site_counts[site][1] += estimated
    conn.executemany("INSERT INTO retained_page_views(request_id) VALUES (?)", qualifying)
    conn.executemany(
        "INSERT INTO daily_readership VALUES (?,?,?,?,?)",
        ((site, day, views, estimated, len(site_visitors[site]))
         for site, (views, estimated) in site_counts.items()),
    )
    conn.execute("INSERT OR IGNORE INTO readership_days VALUES (?)", (day,))
    return affected


def _sync_path(conn, site, path, site_name):
    history = conn.execute(
        """SELECT day, visitors, first_at, last_at, first_country FROM daily_page_views
           WHERE site_id=? AND path=? ORDER BY day""", (site, path)
    ).fetchall()
    old = conn.execute(
        """SELECT p.*,
                  first_seen_day NOT IN (SELECT day FROM readership_days) keep_first,
                  last_seen_day NOT IN (SELECT day FROM readership_days) keep_last
           FROM pages p WHERE site_id=? AND path=?""", (site, path)
    ).fetchone()
    first = (history[0]["day"], history[0]["first_at"]) if history else None
    last = (history[-1]["day"], history[-1]["last_at"]) if history else None
    if old:
        for keep, day_field, ts_field in (
            ("keep_first", "first_seen_day", "first_seen_at"),
            ("keep_last", "last_seen_day", "last_seen_at"),
        ):
            if old[keep]:
                boundary = (old[day_field], old[ts_field])
                if first is None or boundary[0] < first[0]:
                    first = boundary
                if last is None or boundary[0] > last[0]:
                    last = boundary
    if first:
        conn.execute(
            """INSERT INTO pages VALUES (?,?,?,?,?,?) ON CONFLICT(site_id,path)
               DO UPDATE SET first_seen_day=excluded.first_seen_day,
                 last_seen_day=excluded.last_seen_day, first_seen_at=excluded.first_seen_at,
                 last_seen_at=excluded.last_seen_at""",
            (site, path, first[0], last[0], first[1], last[1]),
        )
    else:
        conn.execute("DELETE FROM pages WHERE site_id=? AND path=?", (site, path))

    desired = {}
    if history and path != "/":
        mapped = conn.execute(
            "SELECT 1 FROM chronicle_pages WHERE site_id=? AND path=?", (site, path)
        ).fetchone()
        # Pick5 serves an application shell for arbitrary routes. Require
        # independent route evidence there, even for repeated requests.
        corroborated = site_name != PICK5_SITE and (
            len(history) > 1 or any(row["visitors"] >= 2 for row in history)
        )
        if mapped or corroborated:
            previous = None
            for row in history:
                day = row["day"]
                if day == first[0]:
                    desired[f"new_page:{site}:{path}"] = ("new_page", row, None)
                elif previous and (date.fromisoformat(day) - date.fromisoformat(previous)).days >= 30:
                    desired[f"content_resurfaced:{site}:{path}:{day}"] = (
                        "content_resurfaced", row, previous)
                previous = day

    existing = conn.execute(
        """SELECT event_key FROM events WHERE site_id=? AND path=?
           AND kind IN ('new_page','content_resurfaced')
           AND day IN (SELECT day FROM readership_days)""", (site, path)
    )
    obsolete = [(row[0],) for row in existing if row[0] not in desired]
    conn.executemany("DELETE FROM events WHERE event_key=?", obsolete)
    for key, (kind, row, previous) in desired.items():
        conn.execute(
            """INSERT INTO events(site_id,kind,event_key,occurred_at,day,path,country,source)
               VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(event_key) DO UPDATE SET
               occurred_at=excluded.occurred_at, day=excluded.day, country=excluded.country,
               source=excluded.source WHERE events.day IN (SELECT day FROM readership_days)""",
            (site, kind, key, row["first_at"], row["day"], path, row["first_country"], previous),
        )


def refresh_readership(conn, day):
    sites = dict(conn.execute("SELECT id, name FROM sites"))
    for site, path in _store_day(conn, day, sites):
        _sync_path(conn, site, path, sites[site])


def rebuild_retained(conn: sqlite3.Connection):
    """Rebuild from complete open days inside the caller's migration transaction."""
    days = [row[0] for row in conn.execute(
        """WITH raw AS (SELECT day, COUNT(*) n FROM requests GROUP BY day)
           SELECT l.day FROM rollup_days l LEFT JOIN raw r USING(day)
           WHERE l.state='open' AND COALESCE(r.n,0)>=l.raw_requests
           ORDER BY l.day"""
    )]
    sites = dict(conn.execute("SELECT id, name FROM sites"))
    affected = set()
    for day in days:
        affected.update(_store_day(conn, day, sites))
    # The old registry may span a sealed period between two rebuildable days.
    # Recover its protected endpoints from the permanent status history first.
    conn.execute("""CREATE TEMP TABLE protected_sightings AS
        SELECT d.site_id, d.path, MIN(d.day) first_day, MAX(d.day) last_day
        FROM daily_page_status d JOIN pages p USING(site_id,path)
        WHERE d.status BETWEEN 200 AND 399 AND d.human_nonasset_requests>0
          AND d.day NOT IN (SELECT day FROM readership_days)
          AND (p.first_seen_day IN (SELECT day FROM readership_days)
               OR p.last_seen_day IN (SELECT day FROM readership_days))
        GROUP BY d.site_id, d.path""")
    affected.update(tuple(r) for r in conn.execute(
        """SELECT site_id,path FROM pages WHERE first_seen_day IN (SELECT day FROM readership_days)
           OR last_seen_day IN (SELECT day FROM readership_days)
           UNION SELECT site_id,path FROM events WHERE kind IN ('new_page','content_resurfaced')
           AND day IN (SELECT day FROM readership_days)"""
    ))
    conn.execute("""UPDATE pages AS p SET
        first_seen_at=CASE WHEN h.first_day=p.first_seen_day THEN p.first_seen_at END,
        last_seen_at=CASE WHEN h.last_day=p.last_seen_day THEN p.last_seen_at END,
        first_seen_day=h.first_day, last_seen_day=h.last_day
        FROM protected_sightings h WHERE p.site_id=h.site_id AND p.path=h.path""")
    conn.execute("DROP TABLE protected_sightings")
    for site, path in affected:
        _sync_path(conn, site, path, sites[site])
