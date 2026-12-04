from pathlib import Path
import sqlite3
import tempfile
import unittest

from webstats.config import Config, GeoIPConfig, ServerConfig, SiteConfig, StorageConfig
from webstats.db import SCHEMA, SCHEMA_VERSION, connect, initialize


class DatabaseMigrationTests(unittest.TestCase):
    def config(self, root: Path) -> Config:
        return Config(
            server=ServerConfig("127.0.0.1:5010", "secret", "admin", "hash", "UTC"),
            storage=StorageConfig(root / "test.db", root / "state.json", 90),
            geoip=GeoIPConfig(False, root / "geo.mmdb"),
            ip_hash_salt_rotation="daily",
            log_format="combined",
            sites=(SiteConfig("example.com", (root / "access.log",)),),
            source_path=root / "config.toml",
        )

    def test_new_database_uses_latest_schema(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with connect(root / "test.db") as conn:
                initialize(conn, self.config(root))
                version = conn.execute("SELECT version FROM schema_version").fetchone()[0]
                columns = {
                    row["name"] for row in conn.execute("PRAGMA table_info(requests)")
                }
                tables = {
                    row["name"]
                    for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                aggregate_sql = conn.execute(
                    "SELECT sql FROM sqlite_master WHERE type='table' "
                    "AND name='daily_page_status'"
                ).fetchone()[0]
            self.assertEqual(version, SCHEMA_VERSION)
            self.assertIn("source_fingerprint", columns)
            self.assertIn("request_time_ms", columns)
            self.assertTrue(
                {
                    "daily_page_referrer", "daily_page_agent",
                    "daily_page_country", "daily_page_status",
                    "daily_feed_reader", "daily_journey",
                    "daily_journey_endpoint", "daily_journey_transition", "events",
                    "daily_performance", "daily_reliability",
                    "chronicle_snapshots", "chronicle_pages", "chronicle_events",
                    "rollup_days", "pages",
                } <= tables
            )
            self.assertNotIn("daily_site", tables)
            self.assertNotIn("daily_traffic", tables)
            self.assertIn("WITHOUT ROWID", aggregate_sql)

    def test_v10_upgrade_rebuilds_live_membership_and_pruning_removes_it(self):
        from webstats.db import insert_requests

        with tempfile.TemporaryDirectory() as temp:
            cfg = self.config(Path(temp))
            with connect(cfg.storage.db_path) as conn:
                initialize(conn, cfg)
                day = "2026-11-27"
                insert_requests(conn, [("one", "fp", 1, 10, day, "reader", "GET", "/essay",
                                        None, 200, 100, None, None, "Browser", "Browser",
                                        "Other", 0, 0, None)])
                conn.execute("INSERT INTO rollup_days VALUES (?, 'open', 10, 1, 0)", (day,))
                conn.execute("DROP TABLE retained_page_views")
                conn.execute("UPDATE schema_version SET version=10")
                conn.commit()
                initialize(conn, cfg)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM retained_page_views").fetchone()[0], 1)
                conn.execute("DELETE FROM requests WHERE day=?", (day,))
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM retained_page_views").fetchone()[0], 0)
                self.assertEqual(conn.execute("SELECT page_views FROM daily_readership").fetchone()[0], 1)

    def test_v9_rebuild_preserves_protected_history_and_retries_atomically(self):
        from unittest.mock import patch
        from webstats.pageviews import rebuild_retained
        from webstats.db import insert_requests

        with tempfile.TemporaryDirectory() as temp:
            cfg = self.config(Path(temp))
            with connect(cfg.storage.db_path) as conn:
                initialize(conn, cfg)
                old, early, current, partial = "2026-08-01", "2026-09-28", "2026-11-27", "2026-11-28"
                conn.executemany("INSERT INTO rollup_days VALUES (?,?,0,?,0)", [
                    (old, "sealed", 100), (early, "open", 2), (current, "open", 3),
                    (partial, "open", 20),
                ])
                observations = [
                    (early, "/index.json", 200), (early, "/essay", 302),
                    (current, "/essay", 200), (current, "/essay", 200),
                    (current, "/old", 200), (partial, "/partial", 200),
                ]
                for n, (day, path, status) in enumerate(observations):
                    insert_requests(conn, [(str(n), str(n), 1, n+1, day, f"reader{n}",
                        "GET", path, None, status, 1, None, None, "Mozilla/5.0", "Chrome",
                        "Other", 0, 0, None)])
                conn.executemany("INSERT INTO pages VALUES (1,?,?,?,?,?)", [
                    ("/index.json", early, early, 1, 1), ("/essay", early, current, 2, 4),
                    ("/old", old, current, 1, 5),
                ])
                conn.executemany("""INSERT INTO events(site_id,kind,event_key,occurred_at,day,path)
                    VALUES (1,?,?,1,?,?)""", [
                        ("new_page", "new_page:1:/index.json", early, "/index.json"),
                        ("new_page", "new_page:1:/old", old, "/old"),
                        ("new_page", "new_page:1:/essay", early, "/essay"),
                        ("content_resurfaced", "content_resurfaced:1:/essay:" + current, current, "/essay"),
                        ("first_ai_visit", "keep-ai", early, "/index.json"),
                    ])
                for table in ("readership_days", "daily_readership", "daily_page_views"):
                    conn.execute(f"DROP TABLE {table}")
                conn.execute("ALTER TABLE requests DROP COLUMN content_type")
                conn.execute("UPDATE schema_version SET version=9")
                conn.commit()

                def interrupted(db):
                    rebuild_retained(db)
                    raise RuntimeError("interrupted rebuild")

                with patch("webstats.pageviews.rebuild_retained", side_effect=interrupted):
                    with self.assertRaisesRegex(RuntimeError, "interrupted"):
                        initialize(conn, cfg)
                self.assertEqual(conn.execute("SELECT version FROM schema_version").fetchone()[0], 9)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM events").fetchone()[0], 5)
                initialize(conn, cfg)

                def snapshot():
                    return {table: [tuple(r) for r in conn.execute(f"SELECT * FROM {table} ORDER BY 1,2")]
                            for table in ("daily_readership", "daily_page_views", "events", "pages")}

                before = snapshot()
                self.assertEqual([r[0] for r in conn.execute("SELECT day FROM readership_days ORDER BY day")],
                                 [early, current])
                self.assertEqual([tuple(r) for r in conn.execute(
                    "SELECT day,page_views,estimated_views FROM daily_readership"
                )], [(current, 3, 3)])
                registry = {r["path"]: (r["first_seen_day"], r["last_seen_day"])
                            for r in conn.execute("SELECT * FROM pages")}
                self.assertEqual(registry, {"/essay": (current, current), "/old": (old, current)})
                events = dict(conn.execute("SELECT event_key,day FROM events"))
                self.assertEqual(events, {"new_page:1:/essay": current, "new_page:1:/old": old,
                                          "keep-ai": early})
                rebuild_retained(conn)
                self.assertEqual(before, snapshot())

    def test_version_eight_adds_lifecycle_tables_and_removes_duplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with connect(root / "test.db") as conn:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute("DELETE FROM schema_version")
                conn.execute("INSERT INTO schema_version VALUES (8)")
                conn.execute(
                    "CREATE TABLE daily_site(site_id, day, requests)"
                )
                conn.execute(
                    "CREATE TABLE daily_traffic(site_id, day, requests)"
                )
                conn.commit()
                initialize(conn, self.config(root))
                tables = {
                    row["name"] for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                version = conn.execute(
                    "SELECT version FROM schema_version"
                ).fetchone()[0]
            self.assertEqual(version, SCHEMA_VERSION)
            self.assertIn("rollup_days", tables)
            self.assertIn("pages", tables)
            self.assertNotIn("daily_site", tables)
            self.assertNotIn("daily_traffic", tables)

    def test_version_six_adds_request_timing_and_performance_rollups(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with connect(root / "test.db") as conn:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute("DELETE FROM schema_version")
                conn.execute("INSERT INTO schema_version VALUES (6)")
                conn.execute("DROP TABLE daily_performance")
                conn.execute("DROP TABLE daily_reliability")
                conn.commit()
                initialize(conn, self.config(root))
                columns = {
                    row["name"] for row in conn.execute("PRAGMA table_info(requests)")
                }
                tables = {
                    row["name"] for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                version = conn.execute(
                    "SELECT version FROM schema_version"
                ).fetchone()[0]
            self.assertEqual(version, SCHEMA_VERSION)
            self.assertIn("request_time_ms", columns)
            self.assertTrue({"daily_performance", "daily_reliability"} <= tables)

    def test_version_seven_adds_living_chronicle_tables(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with connect(root / "test.db") as conn:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute("DELETE FROM schema_version")
                conn.execute("INSERT INTO schema_version VALUES (7)")
                for table in (
                    "chronicle_snapshots", "chronicle_pages", "chronicle_events"
                ):
                    conn.execute(f"DROP TABLE {table}")
                conn.commit()
                initialize(conn, self.config(root))
                tables = {
                    row["name"] for row in conn.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                version = conn.execute(
                    "SELECT version FROM schema_version"
                ).fetchone()[0]
            self.assertEqual(version, SCHEMA_VERSION)
            self.assertTrue({
                "chronicle_snapshots", "chronicle_pages", "chronicle_events"
            } <= tables)

    def test_version_one_database_is_migrated_in_place(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            raw = sqlite3.connect(root / "test.db")
            raw.executescript(
                """
                CREATE TABLE schema_version(version INTEGER NOT NULL);
                INSERT INTO schema_version VALUES (1);
                CREATE TABLE sites(
                    id INTEGER PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE
                );
                INSERT INTO sites(id, name) VALUES (1, 'example.com');
                CREATE TABLE requests(
                    id INTEGER PRIMARY KEY,
                    source_key TEXT NOT NULL UNIQUE,
                    site_id INTEGER NOT NULL,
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
                    is_bot INTEGER NOT NULL,
                    is_asset INTEGER NOT NULL,
                    country TEXT
                );
                INSERT INTO requests(
                    source_key, site_id, ts, day, ip_hash, method, path,
                    status, bytes, user_agent, ua_family, os_family,
                    is_bot, is_asset
                ) VALUES (
                    '/log:123:0:0123456789abcdef', 1, 1, '2026-09-28',
                    'visitor', 'GET', '/', 200, 10, 'GPTBot/1.2',
                    'GPTBot', 'Other', 1, 0
                );
                """
            )
            raw.close()

            with connect(root / "test.db") as conn:
                initialize(conn, self.config(root))
                version = conn.execute("SELECT version FROM schema_version").fetchone()[0]
                fingerprint = conn.execute(
                    "SELECT source_fingerprint FROM requests"
                ).fetchone()[0]
                page_agent = conn.execute(
                    "SELECT path, ua_family FROM daily_page_agent"
                ).fetchone()
                event = conn.execute(
                    "SELECT kind, agent FROM events"
                ).fetchone()
                page_status = conn.execute(
                    "SELECT path, status, requests FROM daily_page_status"
                ).fetchone()
            self.assertEqual(version, SCHEMA_VERSION)
            self.assertEqual(fingerprint, "0123456789abcdef")
            self.assertEqual(tuple(page_agent), ("/", "GPTBot"))
            self.assertEqual(tuple(event), ("first_ai_visit", "GPTBot"))
            self.assertEqual(tuple(page_status), ("/", 200, 1))

    def test_newer_database_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with connect(root / "test.db") as conn:
                conn.execute("CREATE TABLE schema_version(version INTEGER NOT NULL)")
                conn.execute("INSERT INTO schema_version VALUES (?)", (SCHEMA_VERSION + 1,))
                conn.commit()
                with self.assertRaises(RuntimeError):
                    initialize(conn, self.config(root))

    def test_version_five_builds_journeys_from_retained_rows(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with connect(root / "test.db") as conn:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute("DELETE FROM schema_version")
                conn.execute("INSERT INTO schema_version VALUES (5)")
                conn.execute("INSERT INTO sites(id, name) VALUES (1, 'example.com')")
                for table in (
                    "daily_journey", "daily_journey_endpoint",
                    "daily_journey_transition",
                ):
                    conn.execute(f"DROP TABLE {table}")
                for index, path in enumerate(("/start", "/next")):
                    conn.execute(
                        """
                        INSERT INTO requests(
                            source_key, source_fingerprint, site_id, ts, day,
                            ip_hash, method, path, status, bytes, user_agent,
                            ua_family, os_family, is_bot, is_asset
                        ) VALUES (?, ?, 1, ?, '2026-09-28', 'reader', 'GET', ?,
                                  200, 10, 'Mozilla/5.0', 'Other browser',
                                  'Other', 0, 0)
                        """,
                        (f"source-{index}", f"fingerprint-{index}", index + 1, path),
                    )
                conn.commit()

                initialize(conn, self.config(root))
                version = conn.execute(
                    "SELECT version FROM schema_version"
                ).fetchone()[0]
                transition = conn.execute(
                    "SELECT from_path, to_path, transitions "
                    "FROM daily_journey_transition"
                ).fetchone()

            self.assertEqual(version, SCHEMA_VERSION)
            self.assertEqual(tuple(transition), ("/start", "/next", 1))

    def test_version_four_reclassifies_and_rolls_up_feed_readers(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with connect(root / "test.db") as conn:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        conn.execute(statement)
                conn.execute("DELETE FROM schema_version")
                conn.execute("INSERT INTO schema_version VALUES (4)")
                conn.execute("INSERT INTO sites(id, name) VALUES (1, 'example.com')")
                conn.execute("DROP TABLE daily_feed_reader")
                conn.execute(
                    """
                    INSERT INTO requests(
                        source_key, source_fingerprint, site_id, ts, day,
                        ip_hash, method, path, status, bytes, user_agent,
                        ua_family, os_family, is_bot, is_asset
                    ) VALUES (
                        'source', 'fingerprint', 1, 1, '2026-09-28',
                        'reader', 'GET', '/feed.xml', 200, 10,
                        'Inoreader/1.0 (; 9 subscribers;)',
                        'Non-browser client', 'Other', 1, 0
                    )
                    """
                )
                conn.commit()

                initialize(conn, self.config(root))
                version = conn.execute(
                    "SELECT version FROM schema_version"
                ).fetchone()[0]
                family = conn.execute(
                    "SELECT ua_family FROM requests"
                ).fetchone()[0]
                report = conn.execute(
                    "SELECT reader, reported_subscribers FROM daily_feed_reader"
                ).fetchone()

            self.assertEqual(version, SCHEMA_VERSION)
            self.assertEqual(family, "Inoreader")
            self.assertEqual(tuple(report), ("Inoreader", 9))


if __name__ == "__main__":
    unittest.main()
