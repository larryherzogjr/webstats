"""SQLite schema and connection helpers."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from .bots import classify_user_agent
from .config import Config


SCHEMA_VERSION = 11

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sites (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS requests (
    id INTEGER PRIMARY KEY,
    source_key TEXT NOT NULL UNIQUE,
    source_fingerprint TEXT NOT NULL,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    ts INTEGER NOT NULL,
    day TEXT NOT NULL,
    ip_hash TEXT NOT NULL,
    method TEXT NOT NULL,
    path TEXT NOT NULL,
    query TEXT,
    status INTEGER NOT NULL,
    bytes INTEGER NOT NULL DEFAULT 0,
    referrer_host TEXT,
    referrer TEXT,
    user_agent TEXT NOT NULL,
    ua_family TEXT NOT NULL,
    os_family TEXT NOT NULL,
    is_bot INTEGER NOT NULL DEFAULT 0 CHECK (is_bot IN (0, 1)),
    is_asset INTEGER NOT NULL DEFAULT 0 CHECK (is_asset IN (0, 1)),
    country TEXT,
    request_time_ms INTEGER,
    content_type TEXT
);
CREATE INDEX IF NOT EXISTS requests_site_ts ON requests(site_id, ts);
CREATE INDEX IF NOT EXISTS requests_site_path ON requests(site_id, path);
CREATE INDEX IF NOT EXISTS requests_site_bot_ts ON requests(site_id, is_bot, ts);
CREATE INDEX IF NOT EXISTS requests_day ON requests(day);
CREATE INDEX IF NOT EXISTS requests_site_fingerprint
    ON requests(site_id, source_fingerprint);
CREATE TABLE IF NOT EXISTS ingest_runs (
    id INTEGER PRIMARY KEY,
    started_at INTEGER NOT NULL,
    finished_at INTEGER,
    lines_seen INTEGER NOT NULL DEFAULT 0,
    parsed INTEGER NOT NULL DEFAULT 0,
    parse_failures INTEGER NOT NULL DEFAULT 0,
    inserted INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS rollup_days (
    day TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK (state IN ('open', 'sealed')),
    rolled_up_at INTEGER NOT NULL,
    raw_requests INTEGER NOT NULL DEFAULT 0,
    late_requests INTEGER NOT NULL DEFAULT 0
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS pages (
    site_id INTEGER NOT NULL REFERENCES sites(id),
    path TEXT NOT NULL,
    first_seen_day TEXT NOT NULL,
    last_seen_day TEXT NOT NULL,
    first_seen_at INTEGER,
    last_seen_at INTEGER,
    PRIMARY KEY(site_id, path)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS pages_last_seen
    ON pages(last_seen_day DESC, site_id);
CREATE TABLE IF NOT EXISTS readership_days (
    day TEXT PRIMARY KEY
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS retained_page_views (
    request_id INTEGER PRIMARY KEY REFERENCES requests(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS daily_readership (
    site_id INTEGER NOT NULL, day TEXT NOT NULL, page_views INTEGER NOT NULL,
    estimated_views INTEGER NOT NULL, visitors INTEGER NOT NULL,
    PRIMARY KEY(site_id, day)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS daily_page_views (
    site_id INTEGER NOT NULL, path TEXT NOT NULL, day TEXT NOT NULL,
    page_views INTEGER NOT NULL, estimated_views INTEGER NOT NULL,
    visitors INTEGER NOT NULL, first_at INTEGER NOT NULL, last_at INTEGER NOT NULL,
    first_country TEXT,
    PRIMARY KEY(site_id, path, day)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_page_views_day ON daily_page_views(day, site_id);
CREATE TABLE IF NOT EXISTS daily_filter (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    include_bots INTEGER NOT NULL, include_assets INTEGER NOT NULL,
    requests INTEGER NOT NULL, unique_visitors INTEGER NOT NULL,
    bytes INTEGER NOT NULL, status_2xx INTEGER NOT NULL,
    status_3xx INTEGER NOT NULL, status_4xx INTEGER NOT NULL,
    status_5xx INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, include_bots, include_assets)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_filter_scope_day
    ON daily_filter(include_bots, include_assets, day, site_id);
CREATE TABLE IF NOT EXISTS daily_path (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, requests INTEGER NOT NULL,
    unique_visitors INTEGER NOT NULL, human_requests INTEGER NOT NULL,
    human_unique_visitors INTEGER NOT NULL, asset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_path_day ON daily_path(day, site_id);
CREATE TABLE IF NOT EXISTS daily_referrer (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    referrer_host TEXT NOT NULL, requests INTEGER NOT NULL,
    human_requests INTEGER NOT NULL, nonasset_requests INTEGER NOT NULL,
    human_nonasset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, referrer_host)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_referrer_day ON daily_referrer(day, site_id);
CREATE TABLE IF NOT EXISTS daily_page_referrer (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, referrer_host TEXT NOT NULL,
    requests INTEGER NOT NULL, human_requests INTEGER NOT NULL,
    nonasset_requests INTEGER NOT NULL,
    human_nonasset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path, referrer_host)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_page_referrer_day
    ON daily_page_referrer(day, site_id);
CREATE TABLE IF NOT EXISTS daily_agent (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    ua_family TEXT NOT NULL, os_family TEXT NOT NULL,
    is_bot INTEGER NOT NULL, requests INTEGER NOT NULL,
    asset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, ua_family, os_family, is_bot)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_agent_day ON daily_agent(day, site_id);
CREATE TABLE IF NOT EXISTS daily_page_agent (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, ua_family TEXT NOT NULL,
    is_bot INTEGER NOT NULL, requests INTEGER NOT NULL,
    asset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path, ua_family, is_bot)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_page_agent_day
    ON daily_page_agent(day, site_id);
CREATE TABLE IF NOT EXISTS daily_page_country (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, country TEXT NOT NULL,
    requests INTEGER NOT NULL, human_requests INTEGER NOT NULL,
    nonasset_requests INTEGER NOT NULL,
    human_nonasset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path, country)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_page_country_day
    ON daily_page_country(day, site_id);
CREATE TABLE IF NOT EXISTS daily_page_status (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, status INTEGER NOT NULL,
    requests INTEGER NOT NULL, human_requests INTEGER NOT NULL,
    nonasset_requests INTEGER NOT NULL,
    human_nonasset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path, status)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_page_status_history
    ON daily_page_status(site_id, path, day, status);
CREATE INDEX IF NOT EXISTS daily_page_status_day
    ON daily_page_status(day, site_id);
CREATE TABLE IF NOT EXISTS daily_feed_reader (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, reader TEXT NOT NULL,
    requests INTEGER NOT NULL, reported_subscribers INTEGER,
    first_seen INTEGER NOT NULL, last_seen INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path, reader)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_feed_reader_day
    ON daily_feed_reader(day, reader);
CREATE TABLE IF NOT EXISTS daily_country (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    country TEXT NOT NULL, requests INTEGER NOT NULL,
    human_requests INTEGER NOT NULL, nonasset_requests INTEGER NOT NULL,
    human_nonasset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, country)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_country_day ON daily_country(day, site_id);
CREATE TABLE IF NOT EXISTS daily_status (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    status INTEGER NOT NULL, requests INTEGER NOT NULL,
    human_requests INTEGER NOT NULL, nonasset_requests INTEGER NOT NULL,
    human_nonasset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, status)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_status_day ON daily_status(day, site_id);
CREATE TABLE IF NOT EXISTS daily_404 (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, requests INTEGER NOT NULL,
    human_requests INTEGER NOT NULL, nonasset_requests INTEGER NOT NULL,
    human_nonasset_requests INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_404_day ON daily_404(day, site_id);
CREATE TABLE IF NOT EXISTS daily_performance (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, requests INTEGER NOT NULL,
    timed_requests INTEGER NOT NULL, total_ms INTEGER NOT NULL,
    p50_ms INTEGER, p95_ms INTEGER, max_ms INTEGER,
    total_bytes INTEGER NOT NULL, avg_bytes INTEGER NOT NULL,
    max_bytes INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_performance_day
    ON daily_performance(day, site_id);
CREATE TABLE IF NOT EXISTS daily_reliability (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    requests INTEGER NOT NULL, timed_requests INTEGER NOT NULL,
    total_ms INTEGER NOT NULL, p50_ms INTEGER, p95_ms INTEGER, max_ms INTEGER,
    total_bytes INTEGER NOT NULL, avg_bytes INTEGER NOT NULL,
    max_bytes INTEGER NOT NULL, app_4xx INTEGER NOT NULL,
    app_5xx INTEGER NOT NULL, scanner_requests INTEGER NOT NULL,
    scanner_errors INTEGER NOT NULL,
    PRIMARY KEY(site_id, day)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS daily_journey (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    sessions INTEGER NOT NULL, pageviews INTEGER NOT NULL,
    path_steps INTEGER NOT NULL, single_page_sessions INTEGER NOT NULL,
    multi_page_sessions INTEGER NOT NULL, max_depth INTEGER NOT NULL,
    duration_seconds INTEGER NOT NULL,
    PRIMARY KEY(site_id, day)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS daily_journey_endpoint (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    path TEXT NOT NULL, entrances INTEGER NOT NULL, exits INTEGER NOT NULL,
    single_page_sessions INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, path)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_journey_endpoint_day
    ON daily_journey_endpoint(day, site_id);
CREATE TABLE IF NOT EXISTS daily_journey_transition (
    site_id INTEGER NOT NULL REFERENCES sites(id), day TEXT NOT NULL,
    from_path TEXT NOT NULL, to_path TEXT NOT NULL,
    transitions INTEGER NOT NULL,
    PRIMARY KEY(site_id, day, from_path, to_path)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS daily_journey_transition_day
    ON daily_journey_transition(day, site_id);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    kind TEXT NOT NULL,
    event_key TEXT NOT NULL UNIQUE,
    occurred_at INTEGER NOT NULL,
    day TEXT NOT NULL,
    path TEXT,
    source TEXT,
    agent TEXT,
    country TEXT,
    value INTEGER,
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE INDEX IF NOT EXISTS events_content_path ON events(site_id, path)
    WHERE kind IN ('new_page','content_resurfaced');
CREATE INDEX IF NOT EXISTS events_day ON events(day, occurred_at DESC);
CREATE INDEX IF NOT EXISTS events_site_day
    ON events(site_id, day, occurred_at DESC);
CREATE TABLE IF NOT EXISTS chronicle_snapshots (
    id INTEGER PRIMARY KEY,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    captured_at INTEGER NOT NULL,
    day TEXT NOT NULL,
    sitemap_status TEXT NOT NULL,
    sitemap_digest TEXT NOT NULL,
    page_count INTEGER NOT NULL,
    robots_status TEXT NOT NULL,
    robots_digest TEXT NOT NULL,
    robots_text TEXT NOT NULL,
    error_count INTEGER NOT NULL DEFAULT 0,
    limited INTEGER NOT NULL DEFAULT 0 CHECK (limited IN (0, 1)),
    UNIQUE(site_id, captured_at)
);
CREATE INDEX IF NOT EXISTS chronicle_snapshots_site_time
    ON chronicle_snapshots(site_id, captured_at DESC);
CREATE TABLE IF NOT EXISTS chronicle_pages (
    site_id INTEGER NOT NULL REFERENCES sites(id),
    path TEXT NOT NULL,
    url TEXT NOT NULL,
    lastmod TEXT,
    first_seen_at INTEGER NOT NULL,
    last_seen_at INTEGER NOT NULL,
    removed_at INTEGER,
    state TEXT NOT NULL,
    http_status INTEGER,
    redirect_to TEXT,
    PRIMARY KEY(site_id, path)
);
CREATE INDEX IF NOT EXISTS chronicle_pages_state
    ON chronicle_pages(site_id, state, last_seen_at DESC);
CREATE TABLE IF NOT EXISTS chronicle_events (
    id INTEGER PRIMARY KEY,
    site_id INTEGER NOT NULL REFERENCES sites(id),
    snapshot_id INTEGER REFERENCES chronicle_snapshots(id),
    occurred_at INTEGER NOT NULL,
    day TEXT NOT NULL,
    kind TEXT NOT NULL,
    path TEXT,
    summary TEXT NOT NULL,
    from_value TEXT,
    to_value TEXT,
    event_key TEXT NOT NULL UNIQUE
);
CREATE INDEX IF NOT EXISTS chronicle_events_day
    ON chronicle_events(day, occurred_at DESC);
CREATE INDEX IF NOT EXISTS chronicle_events_site_day
    ON chronicle_events(site_id, day, occurred_at DESC);
"""


def connect(path: str | Path, readonly: bool = False) -> sqlite3.Connection:
    db_path = Path(path)
    if not readonly:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path), timeout=30)
    else:
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")
    if not readonly:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
    return conn


def _migrate_1_to_2(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(requests)")}
    if "source_fingerprint" not in columns:
        conn.execute(
            "ALTER TABLE requests ADD COLUMN source_fingerprint TEXT NOT NULL DEFAULT ''"
        )
    conn.execute(
        """
        UPDATE requests SET source_fingerprint=substr(source_key, -16)
        WHERE source_fingerprint=''
        """
    )


def _migrate_2_to_3(conn: sqlite3.Connection) -> None:
    _execute_schema(conn)
    _reclassify_retained_requests(conn)

    # Rebuild only days whose complete raw rows still exist. Older permanent
    # rollups remain untouched, while every retained day gains the new page
    # dimensions and event history using the current agent classifier.
    _recompute_retained_days(conn)


def _reclassify_retained_requests(conn: sqlite3.Connection) -> None:
    reclassified = []
    for row in conn.execute(
        "SELECT id, user_agent, ua_family, is_bot FROM requests"
    ):
        family, is_bot = classify_user_agent(row["user_agent"])
        if family != row["ua_family"] or int(is_bot) != row["is_bot"]:
            reclassified.append((family, int(is_bot), row["id"]))
    conn.executemany(
        "UPDATE requests SET ua_family=?, is_bot=? WHERE id=?", reclassified
    )


def _recompute_retained_days(conn: sqlite3.Connection) -> None:
    from .rollup import recompute_day

    days = [
        row["day"] for row in conn.execute(
            "SELECT DISTINCT day FROM requests ORDER BY day"
        )
    ]
    for day in days:
        recompute_day(conn, day, readership=False)


def _migrate_3_to_4(conn: sqlite3.Connection) -> None:
    _execute_schema(conn)
    _recompute_retained_days(conn)


def _migrate_4_to_5(conn: sqlite3.Connection) -> None:
    _execute_schema(conn)
    _reclassify_retained_requests(conn)
    _recompute_retained_days(conn)


def _migrate_5_to_6(conn: sqlite3.Connection) -> None:
    _execute_schema(conn)
    _recompute_retained_days(conn)


def _migrate_6_to_7(conn: sqlite3.Connection) -> None:
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(requests)")}
    if "request_time_ms" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN request_time_ms INTEGER")
    _execute_schema(conn)
    # Existing retained rows do not contain latency, but rebuilding immediately
    # preserves their response-size and reliability history.
    _recompute_retained_days(conn)


def _migrate_7_to_8(conn: sqlite3.Connection) -> None:
    _execute_schema(conn)


def _migrate_8_to_9(conn: sqlite3.Connection) -> None:
    """Add the second-generation lifecycle ledger and page registry.

    The old site and traffic summaries duplicated information already present
    in ``daily_filter``.  Existing installations can migrate without losing
    history; fresh databases also get compact WITHOUT ROWID aggregate tables
    directly from ``SCHEMA``.
    """
    _execute_schema(conn)
    conn.execute(
        """
        INSERT OR IGNORE INTO rollup_days(
            day, state, rolled_up_at, raw_requests, late_requests
        )
        SELECT f.day,
               CASE WHEN EXISTS(
                   SELECT 1 FROM requests r WHERE r.day=f.day
               ) THEN 'open' ELSE 'sealed' END,
               unixepoch(),
               COALESCE((SELECT COUNT(*) FROM requests r WHERE r.day=f.day), 0),
               0
        FROM daily_filter f
        GROUP BY f.day
        """
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO pages(
            site_id, path, first_seen_day, last_seen_day,
            first_seen_at, last_seen_at
        )
        SELECT d.site_id, d.path, MIN(d.day), MAX(d.day),
               (
                   SELECT MIN(r.ts) FROM requests r
                   WHERE r.site_id=d.site_id AND r.path=d.path
                     AND r.is_bot=0 AND r.is_asset=0
                     AND r.method IN ('GET', 'HEAD')
                     AND r.status BETWEEN 200 AND 399
               ),
               (
                   SELECT MAX(r.ts) FROM requests r
                   WHERE r.site_id=d.site_id AND r.path=d.path
                     AND r.is_bot=0 AND r.is_asset=0
                     AND r.method IN ('GET', 'HEAD')
                     AND r.status BETWEEN 200 AND 399
               )
        FROM daily_page_status d
        WHERE d.status BETWEEN 200 AND 399
          AND d.human_nonasset_requests>0
        GROUP BY d.site_id, d.path
        """
    )
    conn.execute("DROP TABLE IF EXISTS daily_site")
    conn.execute("DROP TABLE IF EXISTS daily_traffic")


def _migrate_9_to_10(conn: sqlite3.Connection) -> None:
    from .pageviews import rebuild_retained

    columns = {row["name"] for row in conn.execute("PRAGMA table_info(requests)")}
    if "content_type" not in columns:
        conn.execute("ALTER TABLE requests ADD COLUMN content_type TEXT")
    _execute_schema(conn)
    rebuild_retained(conn)


def _migrate_10_to_11(conn: sqlite3.Connection) -> None:
    # A direct upgrade from v9 has already built both aggregates and membership.
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='retained_page_views'").fetchone():
        from .pageviews import rebuild_retained

        _execute_schema(conn)
        rebuild_retained(conn)


MIGRATIONS = {
    1: _migrate_1_to_2,
    2: _migrate_2_to_3,
    3: _migrate_3_to_4,
    4: _migrate_4_to_5,
    5: _migrate_5_to_6,
    6: _migrate_6_to_7,
    7: _migrate_7_to_8,
    8: _migrate_8_to_9,
    9: _migrate_9_to_10,
    10: _migrate_10_to_11,
}


def _execute_schema(conn: sqlite3.Connection) -> None:
    for statement in SCHEMA.split(";"):
        if statement.strip():
            conn.execute(statement)


def initialize(conn: sqlite3.Connection, config: Config) -> None:
    try:
        # Gunicorn workers can initialize concurrently. An immediate transaction
        # serializes version checks and migrations before either worker proceeds.
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)"
        )
        row = conn.execute("SELECT version FROM schema_version LIMIT 1").fetchone()
        if row is None:
            _execute_schema(conn)
            conn.execute(
                "INSERT INTO schema_version(version) VALUES (?)", (SCHEMA_VERSION,)
            )
        else:
            version = row["version"]
            if version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Database schema {version} is newer than app schema {SCHEMA_VERSION}"
                )
            while version < SCHEMA_VERSION:
                migration = MIGRATIONS.get(version)
                if migration is None:
                    raise RuntimeError(
                        f"No migration from database schema {version} to "
                        f"app schema {SCHEMA_VERSION}"
                    )
                migration(conn)
                version += 1
                conn.execute("UPDATE schema_version SET version=?", (version,))
            _execute_schema(conn)
        conn.executemany(
            "INSERT INTO sites(name) VALUES (?) ON CONFLICT(name) DO NOTHING",
            ((site.name,) for site in config.sites),
        )
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def site_id_map(conn: sqlite3.Connection) -> dict[str, int]:
    return {row["name"]: row["id"] for row in conn.execute("SELECT id, name FROM sites")}


def insert_requests(conn: sqlite3.Connection, rows: Iterable[tuple]) -> int:
    normalized = (tuple(row) + (None,) * (21 - len(row)) for row in rows)
    before = conn.total_changes
    conn.executemany(
        """
        INSERT OR IGNORE INTO requests(
            source_key, source_fingerprint, site_id, ts, day, ip_hash, method,
            path, query, status, bytes, referrer_host, referrer, user_agent,
            ua_family, os_family, is_bot, is_asset, country, request_time_ms, content_type
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        normalized,
    )
    return conn.total_changes - before
