#!/usr/bin/env python3
"""Compare default-filter requests and readership on a read-only v9/v10 snapshot."""

import argparse
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from webstats.db import connect
from webstats.pageviews import classification, crawl_request_ids, scan_request_ids


def compare(conn, start, end):
    dates = (start.isoformat(), end.isoformat())
    ledger = dict(conn.execute(
        "SELECT day,raw_requests FROM rollup_days WHERE state='open' AND day BETWEEN ? AND ?", dates
    ))
    counts = dict(conn.execute(
        "SELECT day,COUNT(*) FROM requests WHERE day BETWEEN ? AND ? GROUP BY day", dates
    ))
    day = start
    while day <= end:
        key = day.isoformat()
        if key not in ledger or counts.get(key, 0) < ledger[key]:
            raise ValueError(f"Complete retained rows unavailable for {key}")
        day += timedelta(days=1)
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(requests)")}
    mime = "content_type" if "content_type" in columns else "NULL"
    scan_ids = scan_request_ids(conn, *dates)
    crawl_ids = crawl_request_ids(conn, *dates, scan_ids)
    for site in conn.execute("SELECT id,name FROM sites ORDER BY name"):
        reasons = Counter()
        kept = Counter()
        removed = Counter()
        for row in conn.execute(
            f"""SELECT id,method,status,path,{mime},bytes,user_agent FROM requests
                WHERE is_bot=0 AND is_asset=0 AND day BETWEEN ? AND ? AND site_id=?""",
            (*dates, site["id"]),
        ):
            request_id, method, status, path, content_type, response_bytes, agent = row
            reason = classification(method, status, False, False, path, content_type,
                                    site_name=site["name"], response_bytes=response_bytes,
                                    in_scan=request_id in scan_ids, user_agent=agent,
                                    in_crawl=request_id in crawl_ids)
            reasons[reason] += 1
            if reason in {"observed", "estimated"}:
                kept[path, reason] += 1
            else:
                removed[path, str(status) if reason == "status" else reason] += 1
        yield site["name"], reasons, kept, removed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    parser.add_argument("--from", dest="start", type=date.fromisoformat, required=True)
    parser.add_argument("--to", dest="end", type=date.fromisoformat, required=True)
    args = parser.parse_args()
    if args.end < args.start:
        parser.error("End date precedes start date")
    with connect(args.database, readonly=True) as conn:
        conn.execute("BEGIN")
        try:
            rows = list(compare(conn, args.start, args.end))
        except ValueError as exc:
            parser.exit(1, f"{exc}\n")
    print("Site\tFiltered requests\tPage views\tEstimated views\tObserved views")
    for site, reasons, _, _ in rows:
        print(site, reasons.total(), reasons["observed"] + reasons["estimated"],
              reasons["estimated"], reasons["observed"], sep="\t")
    for site, _, kept, removed in rows:
        print(f"\n{site}")
        for kind, paths in (("Included", kept), ("Excluded", removed)):
            for (path, reason), count in paths.most_common(5):
                print(kind, path, count, reason, sep="\t")


if __name__ == "__main__":
    main()
