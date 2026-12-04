from datetime import date, timedelta
from pathlib import Path
import tempfile
import unittest

from scripts.compare_pageviews import compare
from webstats.config import Config, GeoIPConfig, ServerConfig, SiteConfig, StorageConfig
from webstats.db import connect, initialize, insert_requests, site_id_map
from webstats.pageviews import classification
from webstats.rollup import (
    _refresh_summary_moments,
    maintain_rollups,
    recompute_day,
)


class RollupTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory()
        root = Path(self.tempdir.name)
        self.config = Config(
            server=ServerConfig("127.0.0.1:5010", "secret", "admin", "hash", "UTC"),
            storage=StorageConfig(root / "test.db", root / "state.json", 90),
            geoip=GeoIPConfig(False, root / "geo.mmdb"),
            ip_hash_salt_rotation="daily",
            log_format="combined",
            sites=(SiteConfig("example.com", (root / "access.log",)),),
            source_path=root / "config.toml",
        )
        self.conn = connect(self.config.storage.db_path)
        initialize(self.conn, self.config)

    def tearDown(self):
        self.conn.close()
        self.tempdir.cleanup()

    def test_recompute_is_idempotent(self):
        site_id = site_id_map(self.conn)["example.com"]
        row = (
            "source-1", "fingerprint-1", site_id, 1790600000, "2026-09-28", "visitor", "GET",
            "/", None, 200, 10, None, None, "Mozilla/5.0", "Other browser",
            "Other", 0, 0, None,
        )
        insert_requests(self.conn, [row])
        recompute_day(self.conn, "2026-09-28")
        first = tuple(self.conn.execute(
            "SELECT * FROM daily_filter WHERE include_bots=1 AND include_assets=1"
        ).fetchone())
        recompute_day(self.conn, "2026-09-28")
        second = tuple(self.conn.execute(
            "SELECT * FROM daily_filter WHERE include_bots=1 AND include_assets=1"
        ).fetchone())
        self.assertEqual(first, second)

    def test_page_view_history_uses_path_index(self):
        plan = self.conn.execute(
            "EXPLAIN QUERY PLAN SELECT day FROM daily_page_views "
            "WHERE site_id=? AND path=? ORDER BY day", (1, "/story")
        ).fetchall()
        self.assertTrue(any("SEARCH daily_page_views USING PRIMARY KEY" in row[3] for row in plan))

    def test_rollup_maintenance_optimizes_query_planner(self):
        statements = []
        self.conn.set_trace_callback(statements.append)
        try:
            maintain_rollups(self.conn, 90, set())
        finally:
            self.conn.set_trace_callback(None)
        self.assertIn("PRAGMA optimize", statements)

    def test_performance_rollup_separates_application_health_from_probes(self):
        site_id = site_id_map(self.conn)["example.com"]
        observations = (
            ("/essay", 200, 1000, 100),
            ("/essay", 200, 3000, 300),
            ("/essay", 200, 5000, 900),
            ("/missing", 404, 100, 20),
            ("/broken", 500, 200, 80),
            ("/.env", 404, 50, 10),
        )
        rows = []
        for index, (path, status, size, timing) in enumerate(observations):
            rows.append((
                f"performance-{index}", f"performance-fingerprint-{index}",
                site_id, index + 1, "2026-09-28", f"visitor-{index}", "GET",
                path, None, status, size, None, None, "Mozilla/5.0",
                "Other browser", "Other", 0, 0, None, timing,
            ))
        insert_requests(self.conn, rows)
        recompute_day(self.conn, "2026-09-28")

        page = self.conn.execute(
            "SELECT requests, timed_requests, p50_ms, p95_ms, max_ms, "
            "avg_bytes, max_bytes FROM daily_performance WHERE path='/essay'"
        ).fetchone()
        self.assertEqual(tuple(page), (3, 3, 300, 900, 900, 3000, 5000))
        site = self.conn.execute(
            "SELECT app_4xx, app_5xx, scanner_requests, scanner_errors "
            "FROM daily_reliability"
        ).fetchone()
        self.assertEqual(tuple(site), (1, 1, 1, 1))

    def test_journeys_collapse_refreshes_split_sessions_and_ignore_noise(self):
        site_id = site_id_map(self.conn)["example.com"]
        rows = []
        observations = (
            ("a", 100, "/start", 200, 0, 0),
            ("a", 110, "/start", 200, 0, 0),
            ("a", 120, "/middle", 200, 0, 0),
            ("a", 130, "/end", 200, 0, 0),
            ("a", 2000, "/later", 200, 0, 0),
            ("b", 140, "/start", 200, 0, 0),
            ("c", 150, "/bot", 200, 1, 0),
            ("d", 160, "/asset.css", 200, 0, 1),
            ("e", 170, "/missing", 404, 0, 0),
        )
        for index, (visitor, ts, path, status, bot, asset) in enumerate(observations):
            rows.append((
                f"journey-source-{index}", f"journey-fingerprint-{index}",
                site_id, ts, "2026-09-28", visitor, "GET", path, None,
                status, 10, None, None, "Mozilla/5.0", "Other browser",
                "Other", bot, asset, None,
            ))
        insert_requests(self.conn, rows)
        recompute_day(self.conn, "2026-09-28")

        summary = self.conn.execute(
            "SELECT sessions, pageviews, path_steps, single_page_sessions, "
            "multi_page_sessions, max_depth, duration_seconds "
            "FROM daily_journey WHERE site_id=? AND day='2026-09-28'",
            (site_id,),
        ).fetchone()
        self.assertEqual(tuple(summary), (3, 6, 5, 2, 1, 3, 30))
        transitions = {
            (row["from_path"], row["to_path"], row["transitions"])
            for row in self.conn.execute(
                "SELECT from_path, to_path, transitions "
                "FROM daily_journey_transition"
            )
        }
        self.assertEqual(
            transitions,
            {("/start", "/middle", 1), ("/middle", "/end", 1)},
        )
        start = self.conn.execute(
            "SELECT entrances, exits, single_page_sessions "
            "FROM daily_journey_endpoint WHERE path='/start'"
        ).fetchone()
        self.assertEqual(tuple(start), (2, 1, 1))

    def test_ad_fontes_participates_in_journey_rollups(self):
        self.conn.execute("INSERT INTO sites(name) VALUES ('ad-fontes.app')")
        private_id = site_id_map(self.conn)["ad-fontes.app"]
        rows = [
            (
                f"private-source-{index}", f"private-fingerprint-{index}",
                private_id, 100 + index, "2026-09-28", "private-reader",
                "GET", path, None, 200, 10, None, None, "Mozilla/5.0",
                "Other browser", "Other", 0, 0, None,
            )
            for index, path in enumerate(("/private-one", "/private-two"))
        ]
        insert_requests(self.conn, rows)
        recompute_day(self.conn, "2026-09-28")
        summary = self.conn.execute(
            "SELECT sessions, pageviews, path_steps FROM daily_journey "
            "WHERE site_id=?",
            (private_id,),
        ).fetchone()
        self.assertEqual(tuple(summary), (1, 2, 2))

    def test_retention_keeps_rollup(self):
        old_day = (date.today() - timedelta(days=200)).isoformat()
        site_id = site_id_map(self.conn)["example.com"]
        row = (
            "source-old", "fingerprint-old", site_id, 1, old_day, "visitor", "GET", "/old", None,
            200, 10, None, None, "Mozilla/5.0", "Other browser", "Other", 0, 0, None,
        )
        insert_requests(self.conn, [row])
        maintain_rollups(self.conn, 90)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM requests").fetchone()[0], 0)
        self.assertEqual(
            self.conn.execute(
                "SELECT requests FROM daily_filter WHERE day=? "
                "AND include_bots=1 AND include_assets=1",
                (old_day,),
            ).fetchone()[0],
            1,
        )
        self.assertEqual(
            self.conn.execute(
                "SELECT state FROM rollup_days WHERE day=?", (old_day,)
            ).fetchone()[0],
            "sealed",
        )

    def test_late_request_cannot_replace_a_sealed_day(self):
        old_day = (date.today() - timedelta(days=200)).isoformat()
        site_id = site_id_map(self.conn)["example.com"]
        rows = [
            (
                f"complete-{index}", f"complete-fingerprint-{index}",
                site_id, index + 1, old_day, f"visitor-{index}", "GET",
                "/history", None, 200, 10, None, None, "Mozilla/5.0",
                "Other browser", "Other", 0, 0, None,
            )
            for index in range(5)
        ]
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 90, {old_day})

        late = (
            "late-source", "late-fingerprint", site_id, 100, old_day,
            "late-visitor", "GET", "/late", None, 200, 10, None, None,
            "Mozilla/5.0", "Other browser", "Other", 0, 0, None,
        )
        insert_requests(self.conn, [late])
        maintain_rollups(self.conn, 90, {old_day})

        total = self.conn.execute(
            "SELECT requests FROM daily_filter WHERE site_id=? AND day=? "
            "AND include_bots=1 AND include_assets=1",
            (site_id, old_day),
        ).fetchone()[0]
        ledger = self.conn.execute(
            "SELECT state, raw_requests, late_requests FROM rollup_days "
            "WHERE day=?",
            (old_day,),
        ).fetchone()
        self.assertEqual(self.conn.execute(
            "SELECT page_views FROM daily_readership WHERE site_id=? AND day=?",
            (site_id, old_day),
        ).fetchone()[0], 5)
        self.assertEqual(total, 5)
        self.assertEqual(tuple(ledger), ("sealed", 5, 1))
        self.assertEqual(
            self.conn.execute(
                "SELECT COUNT(*) FROM requests WHERE day=?", (old_day,)
            ).fetchone()[0],
            0,
        )

    def test_events_and_page_dimensions_are_idempotent(self):
        site_id = site_id_map(self.conn)["example.com"]
        self.conn.executemany(
            """INSERT INTO chronicle_pages(site_id,path,url,first_seen_at,last_seen_at,state)
               VALUES (1,?,'https://example.com/',1,1,'published')""",
            [("/essay",), ("/older-essay",)],
        )
        rows = [
            (
                "source-referrer", "fingerprint-referrer", site_id, 1790600000,
                "2026-09-28", "visitor", "GET", "/essay", None, 200, 10,
                "news.ycombinator.com", "https://news.ycombinator.com/item?id=1",
                "Mozilla/5.0", "Other browser", "Other", 0, 0, "US",
            ),
            (
                "source-ai", "fingerprint-ai", site_id, 1790600001,
                "2026-09-28", "crawler", "GET", "/essay", None, 200, 10,
                None, None, "GPTBot/1.2", "GPTBot", "Other", 1, 0, "US",
            ),
        ]
        insert_requests(self.conn, rows)
        recompute_day(self.conn, "2026-09-28")
        recompute_day(self.conn, "2026-09-28")

        older = (
            "source-referrer-older", "fingerprint-referrer-older", site_id,
            1790500000, "2026-09-27", "older-visitor", "GET", "/older-essay",
            None, 200, 10, "news.ycombinator.com",
            "https://news.ycombinator.com/item?id=0", "Mozilla/5.0",
            "Other browser", "Other", 0, 0, "CA",
        )
        insert_requests(self.conn, [older])
        recompute_day(self.conn, "2026-09-27")

        self.assertEqual(
            self.conn.execute("SELECT COUNT(*) FROM events").fetchone()[0], 4
        )
        first_referrer = self.conn.execute(
            "SELECT day, path, country FROM events WHERE kind='new_referrer'"
        ).fetchone()
        self.assertEqual(tuple(first_referrer), ("2026-09-27", "/older-essay", "CA"))
        page = self.conn.execute(
            "SELECT first_seen_day, last_seen_day, first_seen_at, last_seen_at "
            "FROM pages WHERE site_id=? AND path='/essay'",
            (site_id,),
        ).fetchone()
        self.assertEqual(
            tuple(page),
            ("2026-09-28", "2026-09-28", 1790600000, 1790600000),
        )
        self.assertEqual(
            tuple(
                self.conn.execute(
                    "SELECT path, referrer_host, human_nonasset_requests "
                    "FROM daily_page_referrer WHERE day='2026-09-28'"
                ).fetchone()
            ),
            ("/essay", "news.ycombinator.com", 1),
        )
        self.assertEqual(
            tuple(
                self.conn.execute(
                    "SELECT path, ua_family, requests FROM daily_page_agent "
                    "WHERE ua_family='GPTBot'"
                ).fetchone()
            ),
            ("/essay", "GPTBot", 1),
        )
        self.assertEqual(
            tuple(
                self.conn.execute(
                    "SELECT path, country, requests, human_nonasset_requests "
                    "FROM daily_page_country WHERE day='2026-09-28' AND country='US'"
                ).fetchone()
            ),
            ("/essay", "US", 2, 1),
        )
        self.assertEqual(
            tuple(
                self.conn.execute(
                    "SELECT path, status, requests, human_nonasset_requests "
                    "FROM daily_page_status WHERE day='2026-09-28' AND status=200"
                ).fetchone()
            ),
            ("/essay", 200, 2, 1),
        )

        pages = {
            (row["day"], row["path"])
            for row in self.conn.execute(
                "SELECT day, path FROM events WHERE kind='new_page'"
            )
        }
        self.assertEqual(
            pages,
            {("2026-09-27", "/older-essay"), ("2026-09-28", "/essay")},
        )

    def test_new_page_moments_ignore_probes_and_keep_first_sighting(self):
        site_id = site_id_map(self.conn)["example.com"]
        rows = [
            (
                "source-page", "fingerprint-page", site_id, 1790600000,
                "2026-09-28", "visitor", "GET", "/new-essay", None, 200,
                10, None, None, "Mozilla/5.0", "Other browser", "Other",
                0, 0, "US",
            ),
            (
                "source-probe", "fingerprint-probe", site_id, 1790600001,
                "2026-09-28", "visitor-2", "GET", "/wp-login.php", None,
                200, 10, None, None, "Mozilla/5.0", "Other browser", "Other",
                0, 0, "US",
            ),
            (
                "source-failed", "fingerprint-failed", site_id, 1790600002,
                "2026-09-28", "visitor-3", "GET", "/missing", None, 404,
                10, None, None, "Mozilla/5.0", "Other browser", "Other",
                0, 0, "US",
            ),
        ]
        insert_requests(self.conn, rows)
        recompute_day(self.conn, "2026-09-28")
        later = (
            "source-page-later", "fingerprint-page-later", site_id, 1790686400,
            "2026-09-29", "visitor-4", "GET", "/new-essay", None, 200,
            10, None, None, "Mozilla/5.0", "Other browser", "Other",
            0, 0, "CA",
        )
        insert_requests(self.conn, [later])
        recompute_day(self.conn, "2026-09-29")

        pages = [
            tuple(row)
            for row in self.conn.execute(
                "SELECT day, path, country FROM events WHERE kind='new_page'"
            )
        ]
        self.assertEqual(pages, [("2026-09-28", "/new-essay", "US")])

    def test_resurfaced_content_moment_after_thirty_quiet_days(self):
        site_id = site_id_map(self.conn)["example.com"]
        old = (
            "old-revival", "old-revival-fingerprint", site_id, 1785592800,
            "2026-08-01", "old-reader", "GET", "/evergreen", None, 200,
            10, None, None, "Mozilla/5.0", "Other browser", "Other",
            0, 0, "US",
        )
        current = (
            "new-revival", "new-revival-fingerprint", site_id, 1790600000,
            "2026-09-28", "new-reader", "GET", "/evergreen", None, 200,
            10, None, None, "Mozilla/5.0", "Other browser", "Other",
            0, 0, "CA",
        )
        insert_requests(self.conn, [old])
        recompute_day(self.conn, "2026-08-01")
        insert_requests(self.conn, [current])
        recompute_day(self.conn, "2026-09-28")
        recompute_day(self.conn, "2026-09-28")

        rows = [
            tuple(row) for row in self.conn.execute(
                """
                SELECT day, path, source FROM events
                WHERE kind='content_resurfaced'
                """
            )
        ]
        self.assertEqual(rows, [("2026-09-28", "/evergreen", "2026-08-01")])

    def test_site_resources_and_invalid_reader_routes(self):
        routes = {
            "hdu.ospdy.com": (["/healthz"], ["/"]),
            "ordinarymeans.live": (["/radio-events"], ["/main/", "/broadcast-manager/terms/"]),
            "euphonium.studio": (["/pagefind/index/en.pf_index", "/pagefind/fragment/en.pf_fragment",
                                  "/pagefind/en.pf_meta", "/pagefind/wasm.en.pagefind"], ["/repertoire/"]),
            "ad-fontes.app": (["/library/search/release/terms/hebrew.bin", "/beta-downloads/5/app.dmg",
                               "/desktop-updates/releases/app.exe", "/read/jhn/1", "/read/JhN/1"],
                              ["/library", "/search", "/downloads", "/read/JHN/1", "/read/1CO/11"]),
        }
        for mime, expected in [(None, "estimated"), ("text/html", "observed")]:
            for site, (excluded, pages) in routes.items():
                for path in excluded + pages:
                    with self.subTest(site=site, path=path, mime=mime):
                        self.assertEqual(classification("GET", 200, False, False, path, mime,
                                                        site_name=site) == expected, path in pages)
                        self.assertEqual(classification("GET", 200, False, False, path, mime,
                                                        site_name="example.com"), expected)

    def test_retained_assets_and_automated_page_clients(self):
        site = "ad-fontes.app"
        license_file = "/analysis/sil-hebrew-glosses-2026-10-28-v1/MACULA-LICENSE.md"
        for mime, page in ((None, "estimated"), ("text/html", "observed")):
            for path, reason in (("/.well-known/acme-challenge/proof", "certificate validation"),
                                 (license_file, "license file"), ("/account", page),
                                 ("/.well-known/article", page), ("/read/BEL/1", page)):
                self.assertEqual(classification("GET", 200, False, False, path, mime,
                                                site_name=site), reason)
            for product, reason in (("GoogleOther", "automated client"),
                                    ("META-ExternalAgent/1.1", "automated client"),
                                    ("CensysInspect/1.1", "automated client"),
                                    ("GoogleOtherBrowser/1", page), ("Google-Read-Aloud", page)):
                agent = f"Mozilla/5.0 (compatible; {product})"
                self.assertEqual(classification("GET", 200, False, False, "/", mime,
                                                user_agent=agent), reason)
        for size, reason in ((188, "HTML redirect"), (199, "HTML redirect"), (16000, "estimated")):
            self.assertEqual(classification("GET", 200, False, False, "/ad-fontes/mark-16-and-confidence/",
                                            None, site_name="larryherzogjr.com", response_bytes=size), reason)

    def test_docs_and_app_shell_pages_require_corroboration_to_exclude_a_scan(self):
        day = "2026-10-30"
        for name, page in (("hdu.ospdy.com", "/docs"), ("pick5.ospdy.com", "/admin/")):
            site = self.conn.execute("INSERT INTO sites(name) VALUES (?)", (name,)).lastrowid
            probes = (["/api/nonexistent-route-xyz"] + [f"/absent/{i}" for i in range(9)]
                      if name == "hdu.ospdy.com" else [f"/.env.variant{i}" for i in range(20)])
            status = 404 if name == "hdu.ospdy.com" else 200
            events = [(p, 100, status, "Browser") for p in probes]
            events.extend([(page, 100, 200, "Browser"), (page, 125, 200, "Browser"),
                           (page, 100, 200, "Another browser"), (page, 125, 200, "GoogleOther")])
            for idx, (path, ts, response, agent) in enumerate(events):
                key = f"{name}-{idx}"
                insert_requests(self.conn, [(key, "fp", site, ts, day, "same-hash", "GET", path,
                                            None, response, 800, None, None, agent, "Chrome",
                                            "Other", 0, 0, None)])
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(dict(self.conn.execute("SELECT path,page_views FROM daily_page_views")),
                         {"/docs": 2, "/admin/": 2})
        for site, reasons, kept, _ in compare(self.conn, date.fromisoformat(day), date.fromisoformat(day)):
            if site in {"hdu.ospdy.com", "pick5.ospdy.com"}:
                self.assertEqual((reasons["confirmed scan"], reasons["automated client"], kept.total()), (1, 1, 2))

    def test_redirect_sizes_preserve_the_article_previously_at_the_same_url(self):
        site = self.conn.execute("INSERT INTO sites(name) VALUES ('larryherzogjr.com')").lastrowid
        alias = "/ad-fontes/session-08-the-comma-johanneum/"
        page = "/ad-fontes/session-12-the-comma-johanneum/"
        day = "2026-11-28"
        for n, (path, size, mime) in enumerate([
            (alias, 16177, None), (alias, 188, None), (alias, 199, "text/html"),
            (alias + "index.html", 357, None), (page, 188, "text/html"),
        ]):
            insert_requests(self.conn, [(str(n), "fp", site, n, day, "reader", "GET", path,
                                        None, 200, size, None, None, "Mozilla/5.0", "Chrome",
                                        "Other", 0, 0, None, 10, mime)])
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(dict(self.conn.execute("SELECT path,page_views FROM daily_page_views")),
                         {alias: 1, page: 1})
        result = next(row for row in compare(self.conn, date.fromisoformat(day), date.fromisoformat(day))
                      if row[0] == "larryherzogjr.com")
        self.assertEqual(result[1], {"estimated": 1, "observed": 1, "HTML redirect": 3})
        self.assertEqual(classification("GET", 200, False, False, alias, None,
                                        site_name="example.com", response_bytes=188), "estimated")

    def test_rotating_alexis_crawl_removes_only_its_paired_destinations(self):
        site = self.conn.execute("INSERT INTO sites(name) VALUES ('alexis.tips')").lastrowid
        day = "2026-11-05"
        home = "http://www.alexis.tips/"
        index = home + "tips/"
        rows = []

        def add(ts, path, ref, agent, status, visitor="shared", query=None):
            rows.append((str(len(rows)), "fp", site, ts, day, visitor, "GET", path,
                         query, status, 1200, None, ref, agent, "Chrome", "Other",
                         0, 0, None, 20, "text/html"))

        def pair(ts, path, ref, agent, visitor="shared"):
            add(ts, path, ref, agent, 301, visitor)
            add(ts + 1, path, ref, agent, 200, visitor)

        pair(0, "/", None, "Browser 0")
        pair(2, "/tips/", home, "Browser 1")
        for i in range(50):
            pair(i + 4, f"/tips/article-{i}/", index, f"Browser {i % 20}")

        page = "/tips/article-30/"
        pair(34, page, index, "Browser 10", visitor="other reader")
        pair(34, page, "https://alexis.tips/tips/", "Browser 10")
        add(35, page, index, "reader with no redirect", 200)
        add(35, page, index, "Browser 10", 200, query="topic=band")
        pair(70, page, index, "Browser 10")
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 3650, {day})

        self.assertEqual(dict(self.conn.execute("SELECT path,page_views FROM daily_page_views")),
                         {page: 5})
        result = next(x for x in compare(self.conn, date.fromisoformat(day), date.fromisoformat(day))
                      if x[0] == "alexis.tips")
        self.assertEqual(result[1], {"confirmed crawl": 52, "observed": 5, "status": 55})

        # A rerun with just 19 distinct agents should restore all 52 pages.
        self.conn.execute("UPDATE requests SET user_agent='Browser 0' WHERE user_agent='Browser 19'")
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(self.conn.execute("SELECT page_views FROM daily_readership").fetchone()[0], 57)

    def test_rotating_direct_crawls_protect_other_readers_and_short_fragments(self):
        site = site_id_map(self.conn)["example.com"]
        day = "2026-11-11"
        rows = []
        root = "https://example.com/"

        def add(ts, path, agent, visitor, ref=None, mime="text/html"):
            rows.append((str(len(rows)), "fp", site, ts, day, visitor, "GET", path,
                         None, 200, 100, None, ref, agent, "Chrome", "Other",
                         0, int(path.endswith(".css")), None, 10, mime))

        for i in range(45):
            add(100 + i, f"/tip/{i}", f"profile-{i % 5}", "main", root)
        for i in range(3):
            add(120 + i, f"/parallel/{i}", f"profile-{i % 2}", "parallel", root)
            add(120 + i, f"/unrelated/{i}", f"other-{i}", "other address", root)
            add(200 + i, f"/later/{i}", f"profile-{i % 2}", "later", root)
        add(110, "/reading", "reader", "main", root)
        add(111, "/style.css", "reader", "main", root + "reading", "text/css")
        add(112, "/direct-article", "reader", "main", root + "index")
        add(113, "/api-data", "profile-0", "main", root, "application/json")
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 3650, {day})
        result = next(x for x in compare(self.conn, date.fromisoformat(day), date.fromisoformat(day))
                      if x[0] == "example.com")
        self.assertEqual(result[1], {"confirmed crawl": 48, "observed": 8, "media type": 1})
        self.assertEqual(self.conn.execute("SELECT page_views FROM daily_readership").fetchone()[0], 8)

    def test_reviewed_hebrew_crawl_matches_only_the_original_site_day_and_log_line(self):
        site = self.conn.execute("INSERT INTO sites(name) VALUES ('larryherzogjr.com')").lastrowid
        other = site_id_map(self.conn)["example.com"]
        day = "2026-11-12"
        tomorrow = "2026-11-13"
        # Fingerprint of the reviewed /hebrew/eden/ success just after midnight.
        reviewed = "9a50d17408831d84"
        rows = []
        for owner, when, fingerprint in ((site, day, reviewed), (site, day, "reader"),
                                         (other, day, reviewed), (site, tomorrow, reviewed)):
            rows.append((str(len(rows)), fingerprint, owner, 1000, when, "shared", "GET",
                         "/hebrew/eden/", None, 200, 1234, None, "https://larryherzogjr.com/",
                         "Chrome", "Chrome", "Other", 0, 0, None, 1, None))
        insert_requests(self.conn, rows)
        for _ in range(2):
            maintain_rollups(self.conn, 3650, {day, tomorrow})
            counts = dict(self.conn.execute(
                "SELECT day,page_views FROM daily_page_views WHERE site_id=?", (site,)))
            self.assertEqual(counts, {day: 1, tomorrow: 1})
        reasons = {name: counts for name, counts, _, _ in
                   compare(self.conn, date.fromisoformat(day), date.fromisoformat(tomorrow))}
        self.assertEqual(reasons["larryherzogjr.com"], {"confirmed crawl": 1, "estimated": 2})
        self.assertEqual(reasons["example.com"], {"estimated": 1})

    def test_rotating_probe_evidence_must_link_to_the_page(self):
        site = site_id_map(self.conn)["example.com"]
        day = "2026-10-20"
        rows = []
        def add(ts, path, agent, status=200):
            rows.append((str(len(rows)), "fp", site, ts, day, "shared", "GET", path,
                         None, status, 200, None, None, agent, "Chrome", "Other", 0, 0, None))

        for i in range(6):
            add(100 + i, f"/.env.missing-{i}", f"profile-{i % 2}", 404)
        add(100, "/", "profile-0")
        add(101, "/article", "profile-1")
        add(101, "/from-reader", "another browser")
        add(130, "/return", "profile-0")
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 3650, {day})
        kept = dict(self.conn.execute("SELECT path,page_views FROM daily_page_views"))
        self.assertEqual(kept, {"/from-reader": 1, "/return": 1})

    def test_direct_sweeps_require_repeated_browser_profiles(self):
        site = site_id_map(self.conn)["example.com"]
        day = "2026-10-04"
        rows = []
        for start, visitor, agents in [(100, "first", ["a", "b", "c", "solo"]),
                                      (200, "second", ["a", "b", "c", "other"]),
                                      (300, "office", ["d", "e", "f", "g"])]:
            for i in range(8):
                rows.append((str(len(rows)), "fp", site, start + i, day, visitor, "GET",
                             f"/article/{start}-{i}", None, 200, 100, None, None,
                             agents[i % 4], "Chrome", "Other", 0, 0, None))
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 3650, {day})
        result = next(x for x in compare(self.conn, date.fromisoformat(day), date.fromisoformat(day))
                      if x[0] == "example.com")
        self.assertEqual(result[1], {"confirmed crawl": 12, "estimated": 12})

    def test_rotated_header_diagnostics_preserve_other_browsers(self):
        site = site_id_map(self.conn)["example.com"]
        day = "2026-11-28"
        base = "Mozilla/5.0 Chrome/120.0.0.0 Safari/537.36"
        agents = [base + suffix for suffix in ("", "'", ").", "abc.d'", "xh3test")]
        for i, agent in enumerate([*agents, "actual reader"]):
            insert_requests(self.conn, [(str(i), "fp", site, 100 + i, day, "shared", "GET",
                                         "/article", None, 200, 100, None, None, agent,
                                         "Chrome", "Other", 0, 0, None)])
        maintain_rollups(self.conn, 3650, {day})
        result = next(x for x in compare(self.conn, date.fromisoformat(day), date.fromisoformat(day))
                      if x[0] == "example.com")
        self.assertEqual(result[1], {"confirmed crawl": 5, "estimated": 1})

    def test_single_agent_bulk_fetch_preserves_landing_and_other_visitors(self):
        day = "2026-11-30"
        site = site_id_map(self.conn)["example.com"]
        landing = "https://example.com/library/"
        rows = []

        def add(tick, path, ref=None, visitor="shared", agent="Browser", mime="text/html", asset=0):
            rows.append((str(len(rows)), "fp", site, tick, day, visitor, "GET", path,
                         None, 200, 1000, None, ref, agent, "Chrome", "Other",
                         0, asset, None, 10, mime))

        add(100, "/library/")
        add(100, "/site.css", landing, asset=1)
        for index in range(36):
            add(104 + index // 12, f"/article/{index}", landing)
        add(105, "/article/0", landing, agent="Other browser")
        add(105, "/article/1", landing, visitor="other address")
        add(106, "/data", landing, mime="application/json")
        add(129, "/article/2", landing)  # Same client and referrer, outside the dense window.
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(dict(self.conn.execute("SELECT path,page_views FROM daily_page_views")),
                         {"/library/": 1, "/article/0": 1, "/article/1": 1, "/article/2": 1})
        result = next(compare(self.conn, date.fromisoformat(day), date.fromisoformat(day)))
        self.assertEqual(result[1], {"observed": 4, "confirmed crawl": 36, "media type": 1})

    def test_bulk_fetch_counts_only_the_document_with_an_attributable_later_render(self):
        site = site_id_map(self.conn)["example.com"]
        day = "2026-11-29"
        origin = "https://example.com"
        rows = []

        def add(tick, path, ref=None, *, query=None, status=200, asset=0,
                agent="Browser", visitor="shared"):
            rows.append((str(len(rows)), "fp", site, tick, day, visitor, "GET", path, query,
                         status, 1000, None, ref, agent, "Chrome", "Other", 0, asset, None))

        def covers(tick, ref, **kwargs):
            for image in ("front", "back"):
                add(tick, f"/{image}.webp", origin + ref, asset=1, **kwargs)

        covers(10, "/books/0")  # Assets loaded before the sweep.
        for i in range(12):
            add(100, f"/books/{i}", origin + "/studies/", query="v=1" if i == 1 else None)
        add(100, "/books/2", origin + "/studies/")  # Two successes, one later render.
        add(190, "/books/3", status=304)
        covers(240, "/books/3")
        covers(300, "/books/4", agent="Other browser")
        covers(360, "/books/5", visitor="other address")
        add(420, "/favicon.ico", origin + "/books/6", asset=1)
        covers(490, "/books/1?v=2")
        covers(933, "/books/2")
        covers(2000, "/books/7")
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(dict(self.conn.execute("SELECT path,page_views FROM daily_page_views")),
                         {"/books/2": 1})
        counts = next(compare(self.conn, date.fromisoformat(day), date.fromisoformat(day)))[1]
        self.assertEqual((counts["estimated"], counts["confirmed crawl"]), (1, 12))

    def test_browser_rendering_and_distinct_reader_chapters_do_not_establish_a_bulk_fetch(self):
        site = self.conn.execute("INSERT INTO sites(name) VALUES ('ad-fontes.app')").lastrowid
        day = "2026-11-30"
        rows = []
        for chapter in range(1, 10):
            for path in (f"/read/GEN/{chapter}", f"/corpus/version/GEN/{chapter}.json"):
                rows.append((str(len(rows)), "fp", site, 100 + chapter // 3, day, "shared",
                             "GET", path, None, 200, 1000, None, None, "Firefox", "Firefox", "Other",
                             0, 0, None))
        insert_requests(self.conn, rows)
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(self.conn.execute("SELECT SUM(page_views) FROM daily_page_views").fetchone()[0], 9)

    def test_confirmed_scan_only_removes_successes_within_failed_probes(self):
        site = self.conn.execute("INSERT INTO sites(name) VALUES ('herzogenclave.com')").lastrowid
        day = "2026-11-28"

        def add(path, tick, status=200, visitor="scan", agent="Chrome"):
            key = f"{path}-{tick}-{visitor}-{agent}"
            insert_requests(self.conn, [(key, "fp", site, tick, day, visitor, "GET", path,
                                        None, status, 800, None, None, agent, "Chrome", "Other",
                                        0, 0, None)])

        for n in range(19):
            add(f"/.env.variant{n}", 100, 404)
        add("/%2f", 101)
        add("/.", 102)
        add("/contact/", 101)
        add("/", 99)
        add("/", 104)
        add("/contact/", 101, visitor="another")
        add("/contact/", 101, agent="Safari")
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(self.conn.execute("SELECT page_views FROM daily_readership").fetchone()[0], 7)
        add("/.env.last", 103, 404)
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual(dict(self.conn.execute("SELECT path,page_views FROM daily_page_views")),
                         {"/": 2, "/contact/": 2})
        result = next(row for row in compare(self.conn, date.fromisoformat(day), date.fromisoformat(day))
                      if row[0] == "herzogenclave.com")
        self.assertEqual(result[1], {"estimated": 4, "confirmed scan": 3, "status": 20})

    def test_pick5_counts_frontend_routes_for_legacy_and_typed_html(self):
        pages = ("/", "/login", "/rules", "/leaderboard", "/profile", "/admin", "/week/12",
                 "/WEEK/013/", "/r%75les/")
        other = ("/auth/me", "/api/weeks/current", "/healthz", "/avatars/7", "/wishlist",
                 "/register", "/admin/login", "/week", "/week/0", "/week/-1", "/week/nope",
                 "/week/12/games", "/week%2F12", "/week/1.5")
        for mime, expected in [(None, "estimated"), ("text/html", "observed")]:
            for path in pages + other:
                with self.subTest(path=path, mime=mime):
                    basis = classification("GET", 200, False, False, path, mime,
                                           site_name="pick5.ospdy.com")
                    self.assertEqual(basis == expected, path in pages)
            self.assertEqual(classification("GET", 200, False, False, "/wishlist", mime,
                                            site_name="example.com"), expected)
        for method, status, bot, mime in [
            ("HEAD", 200, False, "text/html"), ("GET", 304, False, None),
            ("GET", 200, True, "text/html"), ("GET", 200, False, "application/json"),
        ]:
            self.assertNotIn(classification(method, status, bot, False, "/rules", mime,
                                            site_name="pick5.ospdy.com"), {"estimated", "observed"})

    def test_pick5_comparison_rollups_and_discoveries_use_verified_routes(self):
        site = self.conn.execute("INSERT INTO sites(name) VALUES ('pick5.ospdy.com')").lastrowid
        day = "2026-11-27"
        for path in ("/wishlist", "/results", "/rules", "/week/12"):
            for n in (1, 2):
                insert_requests(self.conn, [(
                    f"{path}-{n}", "fingerprint", site, n, day, f"reader{n}",
                    "GET", path, None, 200, 12, None, None, "Mozilla/5.0", "Chrome",
                    "Other", 0, 0, None, 10, None if n == 1 else "text/html",
                )])
        self.conn.executemany(
            """INSERT INTO chronicle_pages(site_id,path,url,first_seen_at,last_seen_at,state)
               VALUES (?,?,?,1,2,'published')""",
            [(site, p, "https://pick5.ospdy.com" + p) for p in ("/results", "/rules")],
        )
        maintain_rollups(self.conn, 3650, {day})
        self.assertEqual([r[0] for r in self.conn.execute(
            "SELECT path FROM events WHERE kind='new_page'"
        )], ["/rules"])
        self.assertEqual(tuple(self.conn.execute(
            "SELECT page_views,estimated_views FROM daily_readership WHERE day=?", (day,)
        ).fetchone()), (4, 2))
        self.assertEqual(dict(self.conn.execute("SELECT path,page_views FROM daily_page_views")),
                         {"/rules": 2, "/week/12": 2})
        report = list(compare(self.conn, date.fromisoformat(day), date.fromisoformat(day)))
        reasons = next(row[1] for row in report if row[0] == "pick5.ospdy.com")
        self.assertEqual(reasons, {"estimated": 2, "observed": 2, "not a Pick5 page": 4})

    def test_late_eligible_day_corrects_resurfacing_baseline(self):
        for n, day in enumerate(("2026-08-01", "2026-09-10", "2026-08-22")):
            insert_requests(self.conn, [(
                str(n), str(n), 1, n+1, day, "reader", "GET", "/essay", None,
                200, 10, None, None, "Mozilla/5.0", "Chrome", "Other", 0, 0, None,
            )])
            recompute_day(self.conn, day)
            revivals = self.conn.execute(
                "SELECT source,day FROM events WHERE kind='content_resurfaced'"
            ).fetchall()
            if n == 1:
                self.assertEqual([tuple(r) for r in revivals], [("2026-08-01","2026-09-10")])
            else:
                self.assertEqual(revivals, [])
        self.assertEqual(self.conn.execute(
            "SELECT day FROM events WHERE kind='new_page'"
        ).fetchone()[0], "2026-08-01")

    def test_summary_moments_are_meaningful_and_idempotent(self):
        site_id = site_id_map(self.conn)["example.com"]
        start = date(2026, 9, 1)
        rows = []
        for offset in range(17):
            day = (start + timedelta(days=offset)).isoformat()
            requests = 50 if offset == 0 else 2
            visitors = 90 if offset == 0 else 15 if offset == 1 else 1
            if offset == 15:
                requests = 20
            if offset == 16:
                requests = 60
            rows.append(
                (
                    site_id, day, 0, 0, requests, visitors, requests * 10,
                    requests, 0, 0, 0,
                )
            )
        self.conn.executemany(
            """
            INSERT INTO daily_filter(
                site_id, day, include_bots, include_assets, requests,
                unique_visitors, bytes, status_2xx, status_3xx,
                status_4xx, status_5xx
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        self.conn.executemany(
            """
            INSERT INTO daily_feed_reader(
                site_id, day, path, reader, requests, reported_subscribers,
                first_seen, last_seen
            ) VALUES (?, ?, '/feed.xml', 'Inoreader', 1, ?, ?, ?)
            """,
            (
                (site_id, "2026-09-01", 42, 1790600000, 1790600000),
                (site_id, "2026-09-02", 55, 1790686400, 1790686400),
            ),
        )
        _refresh_summary_moments(self.conn, "UTC")
        _refresh_summary_moments(self.conn, "UTC")

        moments = [
            tuple(row)
            for row in self.conn.execute(
                """
                SELECT kind, day, value, source
                FROM events ORDER BY day, kind
                """
            )
        ]
        self.assertEqual(
            moments,
            [
                ("feed_subscriber_milestone", "2026-09-01", 25, "Inoreader"),
                ("feed_subscriber_milestone", "2026-09-02", 50, "Inoreader"),
                ("visitor_milestone", "2026-09-02", 100, None),
                ("traffic_spike", "2026-09-16", 20, None),
                ("traffic_record", "2026-09-17", 60, None),
            ],
        )

    def test_feed_reader_rollup_keeps_reported_counts_and_observations(self):
        site_id = site_id_map(self.conn)["example.com"]
        rows = [
            (
                "source-inoreader", "fingerprint-inoreader", site_id, 1790600000,
                "2026-09-28", "reader", "GET", "/feed.xml", None, 200, 10,
                None, None,
                "Inoreader/1.0 (+http://www.inoreader.com/feed-fetcher; 7 subscribers; )",
                "Inoreader", "Other", 1, 0, "US",
            ),
            (
                "source-feedly", "fingerprint-feedly", site_id, 1790600001,
                "2026-09-28", "reader-2", "GET", "/feed.xml", None, 200, 10,
                None, None, "Feedly/1.0", "Feedly", "Other", 1, 0, "US",
            ),
        ]
        insert_requests(self.conn, rows)
        recompute_day(self.conn, "2026-09-28")
        recompute_day(self.conn, "2026-09-28")

        observed = {
            row["reader"]: (row["requests"], row["reported_subscribers"])
            for row in self.conn.execute(
                "SELECT reader, requests, reported_subscribers FROM daily_feed_reader"
            )
        }
        self.assertEqual(observed, {"Inoreader": (1, 7), "Feedly": (1, None)})


if __name__ == "__main__":
    unittest.main()
