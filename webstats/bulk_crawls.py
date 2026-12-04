"""Identify attributable page successes in bulk fetches from a single browser signature."""

import re
from bisect import bisect_left
from collections import Counter, defaultdict
from itertools import groupby
from operator import attrgetter
from urllib.parse import unquote


def _bursts(rows, gap=30):
    burst = []
    for row in rows:
        if burst and row.ts - burst[-1].ts > gap:
            yield burst
            burst = []
        burst.append(row)
    if burst:
        yield burst


def _dense_ids(pages, seconds, minimum):
    """Union of actual windows with enough distinct page paths, including overlapping windows."""
    paths = Counter()
    left = 0
    max_gap = max(1, 2 * seconds // minimum)
    intervals = []
    for right, hit in enumerate(pages):
        if right and hit.ts - pages[right - 1].ts > max_gap:
            paths.clear()
            left = right
        paths[hit.path] += 1
        while hit.ts - pages[left].ts > seconds:
            path = pages[left].path
            paths[path] -= 1
            if not paths[path]:
                del paths[path]
            left += 1
        if len(paths) >= minimum:
            if intervals and left <= intervals[-1][1] + 1:
                intervals[-1] = (intervals[-1][0], right)
            else:
                intervals.append((left, right))
    return {pages[i].id for first, last in intervals for i in range(first, last + 1)}


def _paired_ids(site, run, pages, probe_times):
    redirects = defaultdict(list)
    origins = (f"https://{site}", f"http://{site}", f"https://www.{site}", f"http://www.{site}")
    for r in run:
        if r.method == "GET" and r.status == 301:
            redirects[r.path, r.query].append(r.ts)
    paired = []
    for r in pages:
        ref = r.referrer or ""
        source_path = next((ref[len(origin):] for origin in origins if ref.startswith(origin + "/")), "")
        path, _, query = source_path.partition("?")
        if not path or (query or None) != r.query or path.rstrip("/") != r.path.rstrip("/"):
            continue
        times = redirects.get((path, r.query), ())
        i = bisect_left(times, r.ts - 5)
        if i < len(times) and times[i] <= r.ts:
            paired.append(r)
    if len({r.path for r in paired}) >= 25:
        return {r.id for r in paired}
    return {r.id for r in paired if _near_probe(r.ts, probe_times)}


def _probe_times(site, run, is_probe_path):
    missing = {unquote(r.path).lower() for r in run if r.status >= 400}
    checked = missing
    if site == "pick5.ospdy.com":  # Its SPA returns 200 for nonexistent paths.
        checked = {unquote(r.path).lower() for r in run}
    probes = {p for p in checked if is_probe_path(p) or p.startswith(("/.aws/", "/wp-json/"))
              or re.search(r"/(?:\.env(?:[./]|$)|phpinfo(?:[./]|$))", p)}
    if site == "pick5.ospdy.com":
        for catalog in ({"/register", "/admin/login", "/forgot-password", "/password/reset",
                         "/auth/register", "/email/verify"},
                        {"/proxy", "/api/fetch", "/render", "/preview", "/screenshot", "/fetch"}):
            if catalog <= checked:
                probes.update(catalog)
    # Variants of one filename are one line of evidence. The existing scan
    # classifier already handles pages bracketed by those requests.
    families = {re.sub(r"(?:^|/)\.env(?:[./].*)?$", "/.env", p) for p in probes}
    if len(families) >= 2 and (len(probes) >= 4 or len(missing) >= 10):
        return [r.ts for r in run if unquote(r.path).lower() in probes]
    return []


def _near_probe(ts, times):
    index = bisect_left(times, ts - 15)
    return index < len(times) and times[index] <= ts + 15


def _parameter_ids(visits):
    found = set()
    for _, same_path in groupby(sorted(visits, key=attrgetter("path")), key=attrgetter("path")):
        rows = list(same_path)
        if len(rows) < 6 or rows[-1].ts - rows[0].ts > 15:
            continue
        # Scanner substitutes the same URL into a series of synonymous parameters.
        keys = defaultdict(set)
        for r in rows:
            if r.query:
                key, _, value = unquote(r.query).partition("=")
                if key in {"url", "uri", "target", "u", "link", "dest", "redirect", "redirect_uri"}:
                    keys[value].add(key)
        targets = {v for v, ks in keys.items() if len(ks) >= 4 and v.startswith(("http://", "https://"))}
        if targets:
            found.update(r.id for r in rows if not r.query or unquote(r.query).partition("=")[2] in targets)
        queries = {unquote(r.query) for r in rows if r.query}
        # The same baseline followed by several quote/bracket mutations is a
        # parameter test. Leave other values on that page alone.
        variants = defaultdict(set)
        for q in queries:
            base = q.rstrip("""'"(),.""")
            if base != q and base in queries and re.fullmatch(r"[\w-]+=[\w-]+", base):
                variants[base].add(q)
        matched = set()
        for base, suffixes in variants.items():
            if len(suffixes) >= 4:
                matched.update(suffixes)
                matched.add(base)
        found.update(r.id for r in rows if r.query and unquote(r.query) in matched)
    return found


def _bulk_ids(site, run, pages, is_probe_path):
    if not pages:
        return set(), set()
    origin = f"https://{site}/"
    robots = any(r.path in {"/robots.txt", "/sitemap.xml"} for r in run)
    probe_times = _probe_times(site, run, is_probe_path)
    asset_refs = {r.referrer for r in run if r.asset and r.status in (200, 304) and r.referrer}
    document_refs = {r.referrer for r in pages if r.referrer}
    loaded = asset_refs | document_refs
    pages = [r for r in pages if origin[:-1] + r.path + ("?" + r.query if r.query else "") not in loaded]
    found = _paired_ids(site, run, pages, probe_times)
    dense_ids = set()
    by_ref = defaultdict(list)
    for r in pages:
        url = origin[:-1] + r.path + ("?" + r.query if r.query else "")
        if r.referrer == url:
            continue
        if not r.referrer or r.referrer.startswith(origin):
            by_ref[r.referrer].append(r)
    for ref, visits in by_ref.items():
        span = visits[-1].ts - visits[0].ts
        paths = {r.path for r in visits}
        if not ref:
            found.update(_parameter_ids(visits))
        if not ref and probe_times:
            if not asset_refs and len(paths) >= 15 and span <= 10 * len(visits):
                found.update(r.id for r in visits)
                continue
            found.update(r.id for r in visits if _near_probe(r.ts, probe_times))
        if not ref and robots and not asset_refs and len(paths) >= 8:
            if span <= 60 or len(paths) >= 30 and span <= 10 * len(visits):
                found.update(r.id for r in visits)
                continue
        if len(visits) < 6:
            continue
        # The Ad Fontes reader fetches chapter data as part of navigation.
        if site == "ad-fontes.app" and any(r.path.startswith("/corpus/") for r in run):
            continue
        if not ref and len(paths) >= 40 and span <= 4 * len(paths) and not any(r.referrer for r in run):
            found.update(r.id for r in visits)
            continue
        ordered = [r.path for r in visits]
        if not ref and span <= 30 and len(paths) >= 7 and ordered == sorted(ordered) and not asset_refs:
            found.update(r.id for r in visits)
            continue
        dense = _dense_ids(visits, 2, 6) | _dense_ids(visits, 12, 12) | _dense_ids(visits, 60, 30)
        if not ref:
            dense.discard(visits[0].id)
        dense_ids.update(dense)
    return found, dense_ids


def _later_rendered_ids(site, rows, dense_ids):
    """Attribute a separate asset load to the latest GET of its exact referring URL."""
    pending = {}
    rendered = set()
    for run in _bursts(rows):
        first = run[0]
        page = pending.get(first.referrer)
        if (page and run[-1].ts - page.ts <= 1800 and len(run) >= 2
                and all(r.asset and r.method == "GET" and r.status in (200, 304)
                        and r.referrer == first.referrer for r in run)
                and len({r.path for r in run}) >= 2):
            rendered.add(page.id)
        for r in run:
            if r.method == "GET" and not r.asset:
                url = f"https://{site}{r.path}" + ("?" + r.query if r.query else "")
                if r.id in dense_ids:
                    pending[url] = r
                else:
                    pending.pop(url, None)  # A reload, including a 304, supersedes the earlier GET.
    return rendered


def single_agent_ids(site, rows, classification, is_probe_path):
    found = set()
    for _, group in groupby(sorted(rows, key=attrgetter("agent")), key=attrgetter("agent")):
        agent_rows = list(group)
        dense_ids = set()
        for session in _bursts(agent_rows, gap=120):
            if len(session) < 6:
                continue
            eligible = {r.id for r in session if r.method == "GET" and r.status == 200 and not r.bot
                        and not r.asset and classification(
                            r.method, r.status, False, False, r.path, r.mime, site_name=site,
                            response_bytes=r.size, user_agent=r.agent) in {"observed", "estimated"}}
            if not eligible:
                continue
            # This particular discovery sequence repeatedly walks a link list,
            # pauses, then tests configuration files in the enumerated directories.
            if _directory_survey(session):
                found.update(r.id for r in session if r.id in eligible and not r.referrer)
            for run in _bursts(session):
                if len(run) >= 6:
                    bulk, dense = _bulk_ids(site, run, [r for r in run if r.id in eligible], is_probe_path)
                    found.update(bulk)
                    dense_ids.update(dense)
        if dense_ids:
            found.update(dense_ids - _later_rendered_ids(site, agent_rows, dense_ids))
    return found


def _directory_survey(session):
    if session[-1].ts - session[0].ts > 3600 or any(r.referrer for r in session):
        return False
    missing = {r.path.lower() for r in session if r.status >= 400}
    return ("/site.zip" in missing and len(missing) >= 25
            and sum(p.endswith("/.env") for p in missing) >= 4
            and sum(p.endswith("/phpinfo.php") for p in missing) >= 4)
