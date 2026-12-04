"""Attribute page requests to corroborated bulk and multi-agent crawls."""

import re
from bisect import bisect_left
from collections import Counter, defaultdict, namedtuple
from itertools import groupby
from operator import attrgetter, itemgetter
from urllib.parse import unquote

from .bulk_crawls import single_agent_ids

_Hit = namedtuple("_Hit", "id ts path agent method status referrer query asset bot size mime")
_WP_PROBE = re.compile(r"/(?:wp-login\.php|wp-admin|wp-json|xmlrpc\.php|wp-config\.php)(?:$|[./])", re.I)
_SECRET_FILES = {"/.aws/credentials", "/.aws/config", "/.dev.vars", "/secrets.json"}
_QUERY_PROBE = re.compile(
    r"\bunion\s+(?:all\s+)?select\b|\bextractvalue\s*\(|\border by \d+--|\bsleep\s*\("
    r"|\bAND\s+\(?'([a-z]{4,})'\s*=\s*'\1'", re.I)
_BROWSER_LABEL = re.compile(r"(?:\\x09|\t)(?:Firefox|Chrome|Safari|Opera|Edge) (?:Generic|\d)", re.I)


def _short_runs(rows):
    run = []
    for hit in rows:
        if run and hit.ts - run[-1].ts > 15:
            yield run
            run = []
        run.append(hit)
    if run:
        yield run


_Sweep = namedtuple("_Sweep", "source visits agents kind")


def _navigation_sweeps(site, source, run, pages):
    origin = f"https://{site}/"
    linked_agents = {r.agent for r in run if r.asset and r.status in (200, 304)
                     and (r.referrer or "").startswith(origin) and r.referrer != origin}
    for ref in (None, origin):
        visits = [r for r in pages if r.referrer == ref and r.agent not in linked_agents]
        paths = {r.path for r in visits}
        agents = {r.agent for r in visits}
        if len(paths) < 3 or len(agents) < 2:
            continue
        span = visits[-1].ts - visits[0].ts
        switches = sum(a.agent != b.agent for a, b in zip(visits, visits[1:]))
        rotating = switches * 2 >= len(visits) - 1
        robots = any(r.path == "/robots.txt" and r.referrer == ref for r in run)
        if rotating and ref and len(paths) >= 40 and len(agents) >= 4:
            kind = "homepage sweep"
        elif rotating and robots and span <= 30 and len(paths) >= 5 and len(agents) >= 3:
            kind = "robots sweep"
        elif ref and span <= 5 and len(visits) == len(run):
            kind = "parallel fragment"
        elif rotating and not ref and span <= 20 and len(paths) >= 6 and len(agents) >= 3:
            kind = "unreferred sweep"
        else:
            continue
        yield _Sweep(source, visits, agents, kind)


def _confirmed_navigation(sweeps):
    found = set()
    for sweep in sweeps:
        visits, agents = sweep.visits, sweep.agents
        if sweep.kind == "parallel fragment":
            if not any(p.kind == "homepage sweep" and p.source != sweep.source and agents <= p.agents
                       and p.visits[0].ts <= visits[0].ts <= visits[-1].ts <= p.visits[-1].ts
                       for p in sweeps):
                continue
        elif sweep.kind == "unreferred sweep":
            # Short runs with no robots or referrer evidence need an independent
            # replay on this site and day. Only remove agents shared with a peer.
            peers = [p for p in sweeps if p.kind == "unreferred sweep"
                     and len(agents & p.agents) >= 3 and
                     (p.source != sweep.source or visits[0].ts - p.visits[-1].ts >= 30
                      or p.visits[0].ts - visits[-1].ts >= 30)]
            agents = set().union(*(agents & p.agents for p in peers))
        found.update(r.id for r in visits if r.agent in agents)
    return found


def _repeated_asset_pairs(run, pages):
    # A repeated homepage/stylesheet pair with a different browser on the
    # stylesheet is a scripted check. An ordinary page load keeps its agent.
    if len(pages) < 4 or len(run) != 2 * len(pages) or run[-1].ts - run[0].ts > 15:
        return set()
    documents, assets = run[::2], run[1::2]
    if (documents != pages or len({r.agent for r in pages}) < 4 or
            any(r.path != "/" or r.referrer or r.query for r in pages) or
            len({r.path for r in assets}) != 1):
        return set()
    if all(a.ts == b.ts and b.asset and b.status == 200 and not b.referrer
           for a, b in zip(documents, assets)):
        if sum(a.agent != b.agent for a, b in zip(documents, assets)) >= 3:
            return {r.id for r in pages}
    return set()


def _scan_ids(site, run, pages, is_probe_path):
    targets = [r for r in run if (r.status >= 400 or site == "pick5.ospdy.com")
               and (is_probe_path(r.path) or _WP_PROBE.search(r.path) or r.path.lower() in _SECRET_FILES)]
    failed = [r for r in run if r.status >= 400]
    bad_paths = {r.path for r in failed}
    # Repeated two-agent preflight seen on Ad Fontes. The second header retries
    # each missing administrative route and the homepage in a few seconds.
    admin_routes = {"/admin", "/dashboard", "/login", "/api"}
    if (site == "ad-fontes.app" and bad_paths - {"/"} == admin_routes and run[-1].ts - run[0].ts <= 15
            and len(pages) >= 5 and all(r.path == "/" for r in pages)
            and all((r.method == "GET" or r.method == "POST" and r.status >= 400)
                    and not r.referrer for r in run)
            and run[0].path == "/" and "Chrome/124.0.0.0 Safari/537.36" in run[0].agent
            and {r.agent for r in run[1:]} == {"Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0"}
            and min(Counter(r.path for r in failed).values()) >= 4):
        return {r.id for r in pages}
    survey = (len({r.path for r in targets}) >= 4
              or ("/wp-json/" in bad_paths and {"/wordpress/", "/wp/"} <= bad_paths)
              or ({"/kontak/", "/hubungi-kami/"} <= bad_paths and len(bad_paths) >= 8)
              or (sum(r.method == "POST" for r in failed) >= 20
                  and any(p.startswith("/_next/") for p in bad_paths))
              or (len({p for p in bad_paths if p.endswith("/livewire/update")}) >= 4))
    if not survey:
        return set()
    # Require the *specific* page user agent to participate in discovery.
    # Other agents on the same network can browse concurrently.
    evidence = list(targets)
    misses = defaultdict(set)
    for r in failed:
        if not r.asset:
            misses[r.agent].add(r.path)
    evidence.extend(r for r in failed if not r.asset and len(misses[r.agent]) >= 2)
    if len({r.agent for r in evidence}) < 2:
        return set()
    evidence.extend(r for r in run if r.path in {"/robots.txt", "/sitemap.xml"} and len(targets) >= 4)
    times = defaultdict(list)
    for r in sorted(evidence, key=attrgetter("ts")):
        times[r.agent].append(r.ts)
    redirects = {(r.agent, r.path, r.query, r.ts) for r in run if r.method == "GET" and r.status == 301}
    wp = len({r.path for r in targets if _WP_PROBE.search(r.path)}) >= 4
    found = set()
    for r in pages:
        ticks = times[r.agent]
        i = bisect_left(ticks, r.ts - 15)
        if i < len(ticks) and ticks[i] <= r.ts + 15:
            found.add(r.id)
        elif (len(misses[r.agent]) >= 50 and run[-1].ts - run[0].ts <= 90 and not r.referrer):
            found.add(r.id)
        elif r.path == "/":
            redirected = any((r.agent, r.path, r.query, r.ts - lag) in redirects for lag in (0, 1))
            own_root = r.referrer in (f"http://{site}/", f"http://www.{site}/", f"https://www.{site}/")
            if (redirected and own_root) or (wp and (r.query or "").startswith(("rest_route=", "feed="))):
                found.add(r.id)
    return found


def _diagnostic_ids(pages):
    found = set()
    header_agents = set()
    parameters = defaultdict(list)
    for _, requests in groupby(sorted(pages, key=attrgetter("path")), key=attrgetter("path")):
        visits = list(requests)
        for r in visits:
            if r.query:
                parameters[r.path, r.query.partition("=")[0]].append(r)
        # Repeated permutations of a browser header and referrer, using the
        # same alphabetic canary, identify the scanner's baseline header too.
        variants = defaultdict(set)
        for r in visits:
            base, marker, suffix = r.agent.partition("Safari/537.36")
            if marker and suffix and re.fullmatch(r"""[abcd'"().,]+""", suffix.replace("\\x22", '"')):
                variants[base + marker].add(suffix)
        for prefix, suffixes in variants.items():
            if len(suffixes) >= 3 and any(all(c in suffix for c in "abcd") for suffix in suffixes):
                agents = {prefix, prefix + "xh3test"} | {prefix + suffix for suffix in suffixes}
                header_agents.update(agents)
                found.update(r.id for r in visits if r.agent in agents)
        labels = [r for r in visits if not r.referrer and not r.query and _BROWSER_LABEL.search(r.agent)]
        if len({r.agent for r in labels}) >= 3 and visits[-1].ts - visits[0].ts <= 15:
            labeled_ids = {r.id for r in labels}
            found.update(labeled_ids)
            for a, b, c in zip(visits, visits[1:], visits[2:]):
                if (a.id in labeled_ids and c.id in labeled_ids and b.ts - a.ts == c.ts - b.ts == 1
                        and not b.referrer and not b.query):
                    found.add(b.id)
    for visits in parameters.values():
        marked = [r for r in visits if _QUERY_PROBE.search(unquote(r.query))]
        if len({r.query for r in marked}) >= 3 and len({r.agent for r in marked}) >= 2:
            agents = {m.agent for m in marked}
            marked_queries = {unquote(r.query) for r in marked}
            baselines = {unquote(r.query) for r in visits
                         if re.fullmatch(r"[\w-]+=[\w-]+", unquote(r.query))}
            stems = {q for q in baselines if sum(m.startswith(q) for m in marked_queries) >= 2}
            for r in visits:
                query = unquote(r.query)
                if query in marked_queries or query in stems:
                    found.add(r.id)
                elif r.agent in agents and any(query.startswith(stem) and
                        query[len(stem):1+len(stem)] in (" ", "'", '"', "%", "`", ")", "(") for stem in stems):
                    found.add(r.id)
        for agent in header_agents:
            related = [r for r in visits if r.agent == agent]
            punctuation = {unquote(r.query)[-1:] for r in related}
            if len({r.query for r in related}) >= 5 and len(punctuation & set("'\")(")) >= 2:
                found.update(r.id for r in related)
    return found


def behavioral_crawl_ids(conn, start_day, end_day, already_excluded, classification, is_probe_path):
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(requests)")}
    mime = "content_type" if "content_type" in columns else "NULL"
    rows = conn.execute(
        f"""SELECT day, s.name, ip_hash, r.id, ts, path, user_agent, method, status,
                  referrer, query, is_asset, is_bot, bytes, {mime}
           FROM requests r JOIN sites s ON s.id=r.site_id WHERE day BETWEEN ? AND ?
           ORDER BY day, r.site_id, ip_hash, ts, r.id""", (start_day, end_day))
    found = set()
    for (_, site), site_day in groupby(rows, itemgetter(0, 1)):
        sweeps = []
        for source, client in groupby(site_day, itemgetter(2)):
            rows = [_Hit(*r[3:]) for r in client]
            if len(rows) >= 6:
                found.update(single_agent_ids(site, rows, classification, is_probe_path) - already_excluded)
            for run in _short_runs(rows):
                found.update(_run_ids(site, source, run, already_excluded, classification, is_probe_path, sweeps))
        found.update(_confirmed_navigation(sweeps))
    return found


def _run_ids(site, source, run, already_excluded, classification, is_probe_path, sweeps):
    if len(run) < 3 or run[-1].ts - run[0].ts > 300 or len({r.agent for r in run}) < 2:
        return set()
    pages = [r for r in run if r.id not in already_excluded and r.method == "GET"
             and r.status == 200 and not r.bot and not r.asset
             and classification(r.method, r.status, r.bot, r.asset, r.path, r.mime,
                                site_name=site, response_bytes=r.size,
                                user_agent=r.agent) in {"observed", "estimated"}]
    if not pages:
        return set()
    sweeps.extend(_navigation_sweeps(site, source, run, pages))
    return _repeated_asset_pairs(run, pages) | _scan_ids(site, run, pages, is_probe_path) | _diagnostic_ids(pages)
