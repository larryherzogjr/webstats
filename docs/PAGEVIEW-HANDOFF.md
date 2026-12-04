# Codex handoff for Webstats readership metrics

Prepared December 4, 2026, against repository commit `fa5693d`. Sources include the owner's attachment, *stats.herzogenclave.com UI UX Audit.md*, repository inspection, and read-only production checks. All reporting dates use America/Chicago. The implementation and local acceptance results are recorded below.

## Checkout implementation and acceptance

The checkout implements schema v10, compatible nginx collection, a separate readership API, and a Page views / Requests selector on Overview, Site detail, and Page detail. Local checks exercised mixed formats across rotation, archive replay, API reconciliation across paginated results, an interrupted v9 migration and retry, preservation of sealed history, and suppression of uncorroborated Pick5 discoveries. Browser checks exercised all three pages and the metric switch. The full Python suite passed all 131 tests on Python 3.12. The dashboard JavaScript syntax check and Git whitespace check also passed.

A disposable copy of the September 27–28 demo database produced the following comparison. Both days were rebuilt. All seven qualifying views used the historical estimate because the demo predates MIME capture.

| Demo site | Filtered requests | Estimated page views | Example |
| --- | ---: | ---: | --- |
| ad-fontes.app | 3 | 2 | Included `/reader/mark` and `/reader/matthew`. Excluded the extensionless data endpoint `/api/passage`. |
| herzogenclave.com | 2 | 2 | Included `/services` and `/contact`. |
| larryherzogjr.com | 4 | 3 | Included `/essays/beauty`. Excluded the 404 for `/old-essay`. |

### All retained dates, September 28–December 4, 2026

The December 4 snapshot contains 1,642,389 requests on 68 consecutive Central dates. Raw counts matched the retention ledger and the all-request rollups on every date. The first recorded request was September 28 at 6:41 p.m. CDT and the last was December 4 at 6:20 a.m. CST. Both boundary dates are partial. Ordinary Means Radio first appears November 11 (24 dates). Ordinary Means (.org) and iMav first appear November 26 (nine dates each). The other seven sites have rows on all 68 dates. The daily export leaves counts blank before a site's first recorded date. [Daily comparison by site](retained-pageviews-2026-09-28-to-2026-12-04.csv)

The seven-day rules initially counted 133,919 estimated page views across 2,689 distinct site/path pairs. The wider audit checked 656 additional pairs and reviewed client and response evidence for previously seen routes. The revised estimate is **89,644**. The change removed **44,275** previously counted requests, including **38,578 outside the original week**. All views use the historical estimate because schema v9 lacks response media types.

| Site | Filtered requests | Previous estimate | Revised estimate | Removed | Revised Nov 27–Dec 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ad-fontes.app | 152,266 | 33,822 | 14,475 | 19,347 | 1,587 |
| alexis.tips | 49,994 | 7,053 | 4,440 | 2,613 | 403 |
| euphonium.studio | 82,716 | 23,271 | 18,292 | 4,979 | 3,869 |
| hdu.ospdy.com | 19,544 | 540 | 324 | 216 | 55 |
| herzogenclave.com | 56,066 | 4,733 | 3,068 | 1,665 | 503 |
| imav.org | 7,044 | 326 | 296 | 30 | 271 |
| larryherzogjr.com | 138,198 | 60,969 | 46,173 | 14,796 | 5,355 |
| ordinarymeans.live | 43,263 | 2,131 | 1,714 | 417 | 327 |
| ordinarymeans.org | 2,818 | 190 | 155 | 35 | 147 |
| pick5.ospdy.com | 9,937 | 884 | 707 | 177 | 36 |
| **All sites** | **561,846** | **133,919** | **89,644** | **44,275** | **12,553** |

**What changed**

- **20,156 named automated requests** fetched otherwise eligible pages. The user agents identified 17,647 as GoogleOther, 1,210 as Meta ExternalAgent, 814 as CensysInspect, and 485 as other named automated products. Product matching uses the logged name. It does not authenticate the organization behind a request. Ordinary browser signatures and Google Read Aloud remain eligible.
- **267 additional requests occurred inside short probe sequences.** The rule uses the same site, reporting day, daily client hash and exact user agent. At least 20 distinct known probe paths must occur within 20 seconds. On HDU, an explicit nonexistent-route test accompanied by at least nine other distinct 404s in the same window also qualifies. Only successful requests bracketed by the probe timestamps are affected. The HDU documentation UI and the Pick5 admin screen remain valid pages for other requests. [Readership rules](STORAGE.md)
- **156 Alexis requests** came from the November 5 crawl that rotated browser signatures. [Crawl counts and evidence](#november-5-alexis-crawl)
- **3,030 additional requests** came from rotating crawlers across the ten sites. Of these, 2,516 came in runs with no HTTP redirect. [All-site crawl audit](#rotating-crawls-across-all-ten-sites)
- **2,363 previously counted requests on larryherzogjr.com** belonged to the distributed Hebrew catalog passes and a separate November 30 bulk fetch. [Hebrew Word Explorer review](#november-12-hebrew-word-explorer)
- **18,250 additional requests** remained excluded after the single-agent review restored one book-page visit. [Bulk fetch audit](#single-agent-bulk-fetches) · [Reader visit review](#reader-visit-review-of-the-18251-removals)
- **47 requests on five sites** fetched ACME domain-validation tokens for TLS certificates. Each returned 87 bytes to a client identifying itself as the Let's Encrypt validation server. Seven other validation requests had already fallen outside the previous estimate.
- **Five responses** at the Mark 16 study alias matched the compressed redirect to its earlier session 06 destination. The November 28 course revision changed the destination to session 10. **One response** matched the 4,047-byte Markdown license shipped with the Ad Fontes Hebrew glosses. [Redirect sizes](../webstats/hugo_redirects.py) · [License packaging](https://github.com/larryherzogjr/ad-fontes-nt/blob/34617f9e7e25b5195caf154c871776852e16fb1b/scripts/import_hebrew_glosses.py#L106)

**Historical routes retained.** Ad Fontes had a working account page before its October 7 retirement. Bel and the Dragon chapter 1 is present in the Septuagint edition. The two retired essays and the weekly studies resource on larryherzogjr.com were published during the dates they received requests. The radio site's morning and evening prayer routes served dated HTML. All twelve requested Pick5 week IDs had successful games API responses in the snapshot.

**Reconciliation.** The Nov 27–Dec 3 rerun reduced the earlier 18,250 estimate by 5,697, comprising 1,343 named automated clients, 49 requests during the earlier scan review, 370 from the rotating-crawl review, 1,243 from the Hebrew follow-up, and a net 2,692 from the single-agent audit after the reader visit review. A separate local v9-to-v10 rebuild matched the raw comparison for all 37,866 nonzero date/site/path combinations and the daily site and filtered-request totals. SQLite's quick check passed. The source snapshot retained its original SHA-256 checksum.

### False-negative review of the December 4 snapshot

The review reproduced all 18,639 Ad Fontes removals and found no confirmed page views to restore. Each request appears once in this breakdown.

| Reason for exclusion | Ad Fontes requests | Evidence |
| --- | ---: | --- |
| GoogleOther | 17,299 | The client identified itself as GoogleOther on 682 paths across 31 dates. |
| Meta ExternalAgent | 1,210 | All were on December 2. The client fetched 66 paths, including 850 requests to `/library`. |
| CensysInspect and other named automated clients | 122 | 73 identified as CensysInspect. The other 49 carried explicit product names, including BuiltWith and l9scan. |
| Homepage requests during scans | 7 | Each shared a daily client hash and exact user agent with requests to 20–38 distinct known probe paths within 20 seconds of the homepage request. The November 7 client also fetched nine JavaScript bundles, received 81 responses with status 404 in 21 seconds, and made no successful corpus fetch in that sequence. |
| Hebrew glosses license | 1 | The path and 4,047-byte response matched the Markdown license shipped with the corpus. |

The classifier still counted 32 eligible Ad Fontes page requests from Google Read Aloud. The historical frontend also supported the account page while it was published. Six successful requests to lowercase chapter URLs failed the frontend's case-sensitive route match. The snapshot records neither response media types nor Ad Fontes referrers, so it cannot establish what a person saw after a fallback or a client-side navigation.

Across the other nine sites, the review found no confirmed page view among the remaining 1,837 removals. It also checked earlier exclusions. All 154 otherwise eligible requests excluded as Hugo redirects matched the sizes of generated redirect responses for their paths. The review checked the Pick5 router, the HDU documentation route, and client activity surrounding scan exclusions. Ten otherwise eligible requests outside Ad Fontes identified as legacy Opera and had been excluded by the existing bot filter. Their individual records follow below.

Before the Alexis crawl correction, both local comparisons reproduced the then-current estimates. A migration of a disposable copy agreed with the raw comparison on all 47,407 nonzero date/site/path counts in that run. The original snapshot's SHA-256 remained `97dc33b334f8d550f983bc8b78bb87422b597f6dc0e4ee5f1b5d04b7b1d9ea07`.

#### Ten legacy Opera requests

All ten were successful GETs to real pages. The stored bot flag excluded them because the user-agent strings began with `Opera/`. The earlier review overlooked three same-site referrers. The parser omits internal hosts from `referrer_host`, while the original `referrer` field preserves the referring URL. That field identified both Alexis article requests and the November 30 Euphonium redirect. None of the ten had a successful asset fetch from the same daily address hash and exact user agent. [Referrer handling](../webstats/parser.py)

The review checked the 15 minutes on either side of each request, then all ten sites for the full reporting day. A daily hash represents a network address that multiple clients might share. All times below are local to Chicago in 2026.

| Date and time | Site | Requested page | Surrounding traffic and assessment |
| --- | --- | --- | --- |
| Oct 9 21:15:41 | larryherzogjr.com | `/` | Android Dalvik fetched the homepage 4m 40s before Opera and the favicon 2m 43s after. Opera appeared once. The favicon offers no independent evidence for the Opera visit. |
| Oct 13 02:09:37 | herzogenclave.com | `/` | No other request from that hash within 15 minutes. Nearly 15 hours later, another agent on the hash requested `/.env` here, then on another site. The homepage visit is unresolved. |
| Oct 20 16:33:18 | larryherzogjr.com | `/greek/presbyteros/` | The hash's only request on any site that day. A plausible direct article visit. |
| Oct 25 23:12:47 | larryherzogjr.com | `/under-the-word/handbook/the-three-most-dangerous-words-i-think-that/` | The hash's only request on any site that day. A plausible direct article visit. |
| Nov 5 08:55:52 | alexis.tips | `/tips/practice-across-week/` | Referred by `/tips/` during a crawl from one hash that made 318 requests for 153 paths with 66 user agents in 4m 04s. Strong evidence of automation. |
| Nov 5 08:58:07 | alexis.tips | `/tips/scales-as-music/` | The same crawl and `/tips/` referrer. Other browser signatures fetched different tips in the same second. Strong evidence of automation. |
| Nov 12 13:30:09 | ordinarymeans.live | `/` | The hash made 11 homepage and favicon requests with four user agents in 8m 06s. Opera appeared once. This pattern favors automation. |
| Nov 16 22:25:49 | ordinarymeans.live | `/` | The closest requests from that hash were a Dalvik homepage fetch 40m 38s earlier and a Chrome homepage fetch 18m 48s later. Opera appeared once. The visit is unresolved. |
| Nov 28 03:02:58 | euphonium.studio | `/tags/spanish/` | The hash's only request on any site that day. A plausible direct visit to the tag page. |
| Nov 30 06:08:19 | euphonium.studio | `/tags/practice/` | The referrer was the same URL without the trailing slash. In the same second, the hash used Opera and Chrome to follow separate redirects on two pages. This pattern favors automation. |

The three isolated requests resemble traffic already counted on those exact paths. Among eligible Chrome, Safari, Firefox, Edge or Opera requests with an empty referrer, 19 of 36 for the Greek article, 4 of 7 for the handbook article, and 6 of 10 for the Spanish tag were also the address hash's only request anywhere in the snapshot that day. These comparisons make direct visits plausible. They cannot establish who made the three Opera requests. No request was restored. Including just those three in the current estimate would give 89,647 views over the retained dates and 12,554 for November 27–December 3.

#### November 5 Alexis crawl

From 08:54:14 through 08:58:18 CST, one daily address hash made 318 GETs. Every one of the 159 HTTP 301 redirects had a matching HTTP 200 within one second, with the same path, query, user agent, and raw referrer. Two successful Opera page requests and one successful stylesheet fetch were already excluded. The other 156 successes had counted as page views across 150 paths. These comprised one homepage view, seven tips-index views, and 148 individual tip views.

| Recorded browser family | User-agent strings contributing views | Views removed |
| --- | ---: | ---: |
| Chrome | 25 | 65 |
| Firefox | 24 | 50 |
| Other browser | 10 | 27 |
| Safari | 6 | 14 |
| **Total** | **65** | **156** |

The initial Alexis-specific correction identified exactly those 156 request IDs across the snapshot. On November 5, Alexis kept 62 of its previous 218 estimated views from 546 filtered requests. Across the 68 retained dates, Alexis moved from 6,870 to 6,714 and the all-site total from 113,443 to 113,287. All nine other sites reproduced their previous totals, as did all ten sites for November 27–December 3. [Crawl classification](STORAGE.md#page-views-and-historical-coverage)

#### Rotating crawls across all ten sites

The starting estimate was 113,287 views after the November 5 Alexis correction. Across 1,642,389 retained requests, the review identified 3,800 site, date, and address-hash combinations containing both a counted view and multiple user agents. Together they accounted for 12,814 previously counted views. The review compared whole-day histories with short bursts and inspected raw referrers, request methods, statuses, repeated routes, and browser signatures. The classifier removed 3,030 views from 291 runs on 62 dates. Of these, 2,516 views came from 156 runs with no HTTP redirect. The prior Alexis correction is excluded from these figures.

| Site | Prior full estimate | Newly removed | Estimate after this audit | Newly removed Nov 27–Dec 3 | Week after this audit |
| --- | ---: | ---: | ---: | ---: | ---: |
| ad-fontes.app | 15,183 | 84 | 15,099 | 13 | 1,658 |
| alexis.tips | 6,714 | 540 | 6,174 | 7 | 462 |
| euphonium.studio | 22,933 | 1,295 | 21,638 | 25 | 3,953 |
| hdu.ospdy.com | 379 | 14 | 365 | 5 | 57 |
| herzogenclave.com | 4,558 | 126 | 4,432 | 10 | 533 |
| imav.org | 307 | 9 | 298 | 9 | 273 |
| larryherzogjr.com | 60,272 | 930 | 59,342 | 293 | 8,974 |
| ordinarymeans.live | 1,922 | 7 | 1,915 | 2 | 360 |
| ordinarymeans.org | 169 | 5 | 164 | 5 | 154 |
| pick5.ospdy.com | 850 | 20 | 830 | 1 | 64 |
| **All sites** | **113,287** | **3,030** | **110,257** | **370** | **16,488** |

The 3,030 removals break down into 1,253 requests from crawls through published pages, 1,393 associated with endpoint discovery, 379 from repeated parameter or browser-header checks, and five from a repeated homepage and stylesheet check. Each request appears once. The full-period denominator remained 561,846 filtered requests and the seven-day denominator remained 83,452.

- On October 28, two Euphonium Studio crawls used the same pool of eight browser signatures and repeatedly supplied the homepage as the referrer. They contributed 279 and 270 views.
- On November 11, a separate Alexis crawl contributed 140 views in 46 seconds. Three simultaneous groups added another 16. Those groups fetched multiple tip pages with the same homepage referrer and used signatures from the eight-agent pool. Two isolated requests in the same interval lacked enough evidence for attribution.
- On November 30, an address requested the Greek index 240 times in 121 seconds while rotating through eight signatures and systematically varying a query parameter. All 240 had counted as views.

On November 12, 220 successful GETs to Hebrew-section pages on larryherzogjr.com passed the stored bot filter and reported the homepage as their referrer. They were spread across 132 daily address hashes and 41 browser signatures over several hours. The subsequent page-order review below traced all 220 to catalog fetches.

The raw comparison and a local migration of a disposable copy agreed at the date, site, and path level. The daily export changed for 158 site/date combinations. [Daily export](retained-pageviews-2026-09-28-to-2026-12-04.csv) · [Classifier](../webstats/rotating_crawls.py)

#### November 12 Hebrew Word Explorer

All 220 homepage-referred successes on November 12 had counted as estimated views. They belonged to two overlapping word-page passes and the start of a tag-filter sequence that continued on November 13. The table follows the reviewed requests across midnight. Times below use Central time.

| Date | Word after a matching 301 | Word fetched directly | Tag filter fetched directly |
| --- | ---: | ---: | ---: |
| Nov 10 | 0 | 2 | 2 |
| Nov 11 | 137 | 66 | 2 |
| Nov 12 | 81 | 137 | 2 |
| Nov 13 | 0 | 32 | 112 |
| Nov 14 | 0 | 3 | 116 |
| Nov 15 | 1 | 0 | 101 |
| Nov 16 | 1 | 0 | 71 |

The redirected pass went from `/hebrew/lehem/` at 11:56 p.m. November 11 to `/hebrew/eden/` at 12:00 a.m. November 12. Its last success that morning was `/hebrew/anan/` at 6:29 a.m. The 137 and 81 successes on the two dates covered 218 different words. Each address hash made just two requests to this site that day, a GET for the slashless URL and a successful GET with the slash, both carrying the same browser signature and homepage referrer. On November 12 the redirect took zero to three seconds. The median gap between successive word successes was 3 minutes 16 seconds. None of the 80 consecutive transitions followed the site's Previous or Next word link.

The direct pass went from `/hebrew/dabar/` at 11:58 p.m. November 11 to `/hebrew/zera/` at 12:04 a.m. November 12, and continued to `/hebrew/ashre/` at 11:00 p.m. Its median gap on November 12 was 7 minutes 16 seconds. Only one of 136 successive words was a Previous or Next neighbor. The two passes shared just one ordered pair of consecutive words that day. At 11:34 and 11:36 p.m., two of the direct-fetch address hashes requested the `hermeneutics` and `patriarchs` tag filters. Both had already requested word pages. The next day brought 112 more distinct tag filters.

The contemporary site source contained 250 published word pages and 410 distinct tags. Across November 4–14, the direct traffic fetched 247 of those words exactly once each. Across November 10–16, it fetched 406 different tags exactly once each. These requests used the homepage referrer. On those site/days their source hashes requested only Hebrew or Greek pages, with no assets. The site placed individual tag links on word pages and sorted its Previous and Next links by word slug. The source geography and browser signatures helped reconstruct the passes. The nearly complete, duplicate-free coverage, the fixed referrer and the switch from words to tags supplied the evidence of automation. [Historical word navigation and tag links](https://github.com/larryherzogjr/larryherzogjr.com/blob/bdaf8be5438d75da4c892c5f21ff0011a493b576/layouts/partials/word-entry.html)

Across the retained snapshot, 533 eligible word requests had the exact two-request redirect pattern. The first 228 covered 228 distinct words through November 12. All 305 later pairs used browser signatures from the same 18-signature pool. The November 15–19 pairs covered 100 different words in 100 successes and November 20–24 covered 104 in 104. The comparison week contained 66 more pairs across 66 words. Direct one-off requests outside the catalog passes remained eligible. On November 12 the Hebrew section retained 557 of its 777 previous estimated views, including eight with referrers in the Hebrew section. The whole site went from 1,864 to 1,644.

Checking the comparison week also identified a separate, single-agent bulk fetch on November 30. One address fetched 1,091 distinct URLs in ten seconds, all with the homepage referrer. Of these, 1,086 had counted as views. Two earlier groups from the same address and browser enumerated 35 and 59 distinct URLs with a fixed Genesis or Studies referrer, contributing 34 and 57 views. The correction covers those three groups. Visits outside them, including the earlier visit to the Genesis landing page, retained their prior classification.

| Evidence | Newly removed over 68 dates | Newly removed Nov 27–Dec 3 |
| --- | ---: | ---: |
| Redirect followed by a word-page success | 533 | 66 |
| Direct word-page catalog pass | 247 | 0 |
| Direct tag-filter catalog pass | 406 | 0 |
| Separate Nov 30 bulk fetch | 1,177 | 1,177 |
| **Total** | **2,363** | **1,243** |

The correction matches the reviewed original log-line fingerprints by site and reporting date. This lets daily and full-period rebuilds reproduce the audit after neighboring days leave raw retention. New traffic, including an otherwise identical browser visit to the same URL, needs its own evidence. The historical comparison moved from 110,257 to **107,894** for all ten sites and from 16,488 to **15,245** for November 27–December 3. Only larryherzogjr.com changed. [Daily export](retained-pageviews-2026-09-28-to-2026-12-04.csv)

#### Single-agent bulk fetches

The next review traced individual requests behind the 107,894 remaining estimated views. It examined all 1,642,389 raw rows across all ten sites and all 68 retained dates. The initial single-agent correction removed 18,251 views on 67 dates, affecting 309 site/day totals. The previously reviewed 1,177 views from the November 30 bulk fetch were already excluded when this comparison began.

| Site | Previous estimate | Newly removed | Revised estimate | Newly removed Nov 27–Dec 3 | Revised Nov 27–Dec 3 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ad-fontes.app | 15,099 | 624 | 14,475 | 71 | 1,587 |
| alexis.tips | 6,174 | 1,734 | 4,440 | 59 | 403 |
| euphonium.studio | 21,638 | 3,346 | 18,292 | 84 | 3,869 |
| hdu.ospdy.com | 365 | 41 | 324 | 2 | 55 |
| herzogenclave.com | 4,432 | 1,364 | 3,068 | 30 | 503 |
| imav.org | 298 | 2 | 296 | 2 | 271 |
| larryherzogjr.com | 56,979 | 10,807 | 46,172 | 2,377 | 5,354 |
| ordinarymeans.live | 1,915 | 201 | 1,714 | 33 | 327 |
| ordinarymeans.org | 164 | 9 | 155 | 7 | 147 |
| pick5.ospdy.com | 830 | 123 | 707 | 28 | 36 |
| **All sites** | **107,894** | **18,251** | **89,643** | **2,693** | **12,552** |

The audit grouped requests by site, Central date, daily address hash and exact user-agent string. It considered distinct paths and query variants, 10- and 60-second windows, longer runs, and whole-day totals. It compared successes with nearby redirects, failed requests, referrers and asset loads. The audit also checked whether a redirect and its destination used the same browser signature on different addresses. Only previously counted successes contribute to the removals above.

- On October 28 a single larryherzogjr.com client made 2,044 requests in 6 minutes 49 seconds, including repeated passes over published pages and 42 failed requests. Its 813 distinct counted paths contributed 1,922 false views.
- On Euphonium Studio, a browser signature fetched the same 485 paths on October 24, November 6 and twice on November 24. Each pass contributed 524 views, or 2,096 in total.
- On December 3 one browser signature on larryherzogjr.com followed 668 distinct slashless word and article URLs to their canonical destinations. For 637 of the 668 successes, a different daily address hash issued the preceding redirect request. The two requests matched on target, query and browser signature, and the success reported the slashless URL as its referrer. Across the traced dates the review attributed 760 successes to this pattern. The seven unpaired December 3 Greek tag requests supplied insufficient evidence for individual attribution.
- On HDU a single client tested URL parameters on the homepage and contributed 13 views in six seconds. On Pick5 a client enumerated locale variants while checking for translation software and contributed 61 views in four seconds. A single-site homepage can receive a counted success during a bulk survey even when the other requests return errors.
- On October 21 the Ad Fontes reader made chapter-specific corpus requests alongside 29 counted page requests for 18 paths in 106 seconds. The correction retained all 29. The November 30 Genesis landing-page visit also remained eligible.

Behavioral rules account for 17,278 of the new removals. The remaining 973 use the original log-line fingerprints scoped to site and date. They comprise 760 paired redirects, 196 successes in independently repeated batches of the same links, five Pick5 requests accompanying literal router placeholders, and 12 requests to a redirected alias carrying version-control discovery URLs as referrers. Matching fingerprints allow daily rebuilds to reproduce these cross-session findings after neighboring dates leave retention. Slow, uncorroborated requests remain estimates. [Classifier](../webstats/bulk_crawls.py) · [Daily totals](retained-pageviews-2026-09-28-to-2026-12-04.csv)

#### Reader visit review of the 18,251 removals

One request qualified for restoration as an estimated page view. On November 29 at 8:37:38 a.m. Central, larryherzogjr.com served `/books/with-these-words/` during a burst of study and book URLs. At 8:51:31 the same daily address hash and exact browser signature fetched three different cover images. All three returned 200 and named that exact book page as their referrer. There was no intervening GET for the page. A PDF fetch 21 seconds after the original request named the Studies index as its referrer, so it supplies no additional evidence for the book page. The images establish that the client loaded resources from this particular document. The snapshot cannot identify who was looking at it.

The review reproduced the 18,251 request IDs from the classifiers on either side of the original correction. It checked the 10,807 removals on larryherzogjr.com first, then all 7,444 on the other nine sites. For each request, it examined the site's chronological traffic from the same daily address hash and browser signature, including redirects, reloads, asset referrers, form submissions, and page-specific data or downloads. It also checked apparent follow-ups from a different browser on the same address and from the same signature on another address around the time of the request.

- On larryherzogjr.com, five homepage requests supplied the referrer for `/robots.txt` before the same clients traversed the site. Eleven other pages appeared to supply fonts or styles to a browser on the same address. The later headless browser issued its own GETs for those pages on November 28 and December 2.
- On Alexis, 42 removed tip and topic requests occurred alongside form submissions. They came from three batches of 18 requests lasting 7–17 seconds. Each batch fetched 14 tips or topic filters, submitted the homepage form, then followed its redirect. The form activity was attributable to the homepage.
- Ad Fontes omits referrers at collection. For the October 7 and 12 candidates near chapter data, the browser fetched the John 1 data with an earlier homepage load. The removed requests included batches of navigation links. The snapshot supplied no new chapter-specific fetch attributable to those requests. On Ordinary Means Radio, one client fetched six section pages in the same second along with playlist, status and stream URLs. The logs provide no separate page-view evidence for those six.

| Scope | Previous estimated views | Restored | Revised estimated views |
| --- | ---: | ---: | ---: |
| larryherzogjr.com, all retained dates | 46,172 | 1 | 46,173 |
| larryherzogjr.com, Nov 27–Dec 3 | 5,354 | 1 | 5,355 |
| All ten sites, all retained dates | 89,643 | 1 | 89,644 |
| All ten sites, Nov 27–Dec 3 | 12,552 | 1 | 12,553 |

Only the November 29 row for larryherzogjr.com changed, from 635 to 636 views. The other 18,250 removals stand. A local v9-to-v10 rebuild reproduced all 37,866 nonzero date/site/path counts. [Daily comparison](retained-pageviews-2026-09-28-to-2026-12-04.csv) · [Attribution rule](STORAGE.md)

#### Delayed asset loads after earlier crawl exclusions

The December 4 snapshot contained 5,549 crawl exclusions from before the single-agent audit. These comprised 156 from the November 5 Alexis crawl, 3,030 from the rotating-crawl audit, and 2,363 from the Hebrew catalog and November 30 bulk fetches. Of the 5,549, 1,613 fell in November 27–December 3. The review also checked all 273 otherwise eligible pages excluded by the separate scan rule, including the six already excluded in the original comparison. **No additional page view qualified for restoration.**

| Site | Earlier crawl exclusions checked | Scan exclusions checked |
| --- | ---: | ---: |
| ad-fontes.app | 84 | 7 |
| alexis.tips | 696 | 55 |
| euphonium.studio | 1,295 | 63 |
| hdu.ospdy.com | 14 | 35 |
| herzogenclave.com | 126 | 38 |
| imav.org | 9 | 5 |
| larryherzogjr.com | 3,293 | 63 |
| ordinarymeans.live | 7 | 4 |
| ordinarymeans.org | 5 | 0 |
| pick5.ospdy.com | 20 | 3 |
| **All sites** | **5,549** | **273** |

The review matched the request IDs against the earlier audit records and compared all subsequent requests that reporting day from the same daily address hash and exact browser signature. It credited an asset referrer to the latest GET of its document, accounting for reloads and query strings. The November 29 book page reproduced all three cover loads after 13 minutes 53 seconds. None of the earlier excluded pages supplied a matching referrer for even one subsequent successful asset GET. A wider check examined assets without referrers, URL variants, and loads within 30 minutes that shared only the browser signature or address. Ad Fontes omits referrers at collection, so its attribution relies on timing, route order and the resources requested.

- **Larry Herzog Jr., November 30.** Two cover images named the Genesis landing page. Its successful GET at 4:30:40 p.m. Central already counted. The first cover arrived in the same second and the second 15 seconds later. Neither cover referred to any of the 1,177 excluded pages.
- **Euphonium Studio, October 25.** Five assets named the homepage after four excluded homepage GETs on the same address. A different browser signature made its own successful homepage GET immediately before fetching the five assets. That visit already counted.
- **Ad Fontes and iMav.** On November 7 an Ad Fontes client fetched bundles 5 minutes 10 seconds after an excluded homepage request, having fetched the homepage again nine seconds after the first GET. On November 30 an iMav client fetched JavaScript and CSS nearly nine hours after a scan. A later homepage GET already counted and preceded that asset load by 11 minutes 27 seconds.

The read-only comparisons again produced **89,644 estimated page views from 561,846 filtered requests** for all 68 retained dates, and **12,553 from 83,452** for November 27–December 3. All ten site totals and all 680 daily export rows matched the preceding run. [Daily comparison](retained-pageviews-2026-09-28-to-2026-12-04.csv)

### Production snapshot comparison, November 27–December 3, 2026

This earlier route audit counted **18,250 estimated page views from 83,452 filtered requests**. The all-dates audit above supersedes this estimate with 12,553 for the same week. Checking the other nine sites removed 231 from the previous estimate of 18,481. The filtered-request column uses the production dashboard defaults, which exclude recognized bots and static assets. The reduction column compares estimated page views with those filtered requests. All seven days predate response-type logging.

| Site | Filtered requests | Estimated page views | Reduction | Example included | Example excluded |
| --- | ---: | ---: | ---: | --- | --- |
| larryherzogjr.com | 19,091 | 9,314 | 51.2% | `/greek/` (527) | HTML redirect files (64) |
| euphonium.studio | 11,067 | 3,994 | 63.9% | `/instruments/` (126) | Pagefind search files (128) |
| ad-fontes.app | 27,719 | 2,889 | 89.6% | `/library` (914) and `/read/JHN/1` (98) | Binary search files (19) and installer downloads (2) |
| herzogenclave.com | 5,752 | 550 | 90.4% | `/guides/` (43) | Successful GETs during one verified automated scan (6) |
| alexis.tips | 5,179 | 507 | 90.2% | `/tips/` (55) | Homepage redirects (143) |
| ordinarymeans.live | 2,901 | 375 | 87.1% | Homepage (287) and `/main/` (13) | `/radio-events` now-playing stream (7) |
| imav.org | 5,584 | 300 | 94.6% | Homepage (300) | `/assets/emergent-loop.m4a` file-type exclusions (25) |
| ordinarymeans.org | 2,414 | 178 | 92.6% | Homepage (178) | Homepage redirects (132) |
| hdu.ospdy.com | 2,963 | 72 | 97.6% | Homepage (72) | `/healthz` JSON liveness response (1) |
| pick5.ospdy.com | 782 | 71 | 90.9% | Homepage (49) | `/auth/me` (15) and `/admin/login` (8) |
| **All sites** | **83,452** | **18,250** | **78.1%** | | |

Of the 65,202 exclusions, 39,133 were GETs with a status other than 200. The existing rules also removed 23,697 by file type, 1,530 by method, 373 by Pick5 route, 140 by known data route, and 98 by probe path. The nine-site review accounts for the remaining 231. Each request contributes to its first applicable exclusion reason.

**Pick5 route check.** The JavaScript entry point served on December 4 was the same versioned asset requested successfully during the reporting week. Its router declares six fixed paths and one parameterized week page. nginx proxies authentication, API, avatar and health requests to the backend and serves the application shell for unmatched paths. Webstats now checks the requested path against the frontend routes for both historical estimates and observed HTML. Update this rule when Pick5 changes its router. [Frontend routes](https://github.com/larryherzogjr/nfl-pick5/blob/9b851e4f6c7451b96c8afd4b3c9e29e06cfa6765/frontend/src/App.jsx#L28-L71) · [Week ID handling](https://github.com/larryherzogjr/nfl-pick5/blob/9b851e4f6c7451b96c8afd4b3c9e29e06cfa6765/frontend/src/pages/WeekView.jsx#L23-L25) · [nginx routing](https://github.com/larryherzogjr/nfl-pick5/blob/9b851e4f6c7451b96c8afd4b3c9e29e06cfa6765/deploy/nginx-pick5.conf) · [Public frontend bundle](https://pick5.ospdy.com/assets/index-iqodnZJG.js)

| Verified Pick5 route | Estimated page views |
| --- | ---: |
| `/` | 49 |
| `/login` | 8 |
| `/week/:weekId` | 6 (4 for week 12, 2 for week 13) |
| `/profile` | 4 |
| `/admin` | 4 |
| `/leaderboard` | 0 |
| `/rules` | 0 |
| **Total** | **71** |

The route check removed 373 of the previous 444 estimated views across 127 paths, including 15 requests to the authentication endpoint `/auth/me` and four each to `/wishlist`, `/cadastro` and `/painel`. Both counted week IDs had successful games API responses in the snapshot. Protected paths count eligible requests for the page shell. The logs cannot establish whether the visitor passed the sign-in or admin check or navigated between screens within the app. Pick5 produced zero new-page discoveries under the existing sitemap rule.

**Nine-site route review.** The audit checked all 2,170 distinct site/path pairs that previously qualified on the nine sites. It matched the paths against generated HTML, search files, application routes, or server configuration. The following findings account for all 231 removed views.

- **Euphonium Studio (128).** All 92 affected paths matched generated Pagefind files. They accounted for 102 fragment requests, 16 index requests, five metadata requests, and five search-runtime requests. Each of the remaining 502 distinct paths matched a published HTML page. [Search build](https://github.com/larryherzogjr/euphonium-studio/blob/a918ae8ebe28eb729e63f7d20302a7ebcebf2a39/package.json#L10)
- **larryherzogjr.com (64).** Twenty-six URLs served Hugo HTML files containing an immediate redirect to the canonical article or study. The November 28 course release converted some former articles to aliases. Matching the URL and the logged size against the generated redirect file, plain or gzip-compressed with applicable HTTP framing, preserved eight full article responses at those same URLs. [Course revision](https://github.com/larryherzogjr/larryherzogjr.com/commit/b3ee4b88b63f375dbe78de90867e57b07cb0628e) · [Redirect file sizes](../webstats/hugo_redirects.py)
- **Ad Fontes (25).** Nineteen requests fetched binary library-search data and two downloaded desktop installers. Four requested lowercase chapter URLs, including `/read/jhn/1`. The standard reader rejects these and the edition-specific readers also use uppercase book codes. All 171 distinct remaining chapter paths matched published chapters. Library, search and download landing pages still count. [Search worker](https://github.com/larryherzogjr/ad-fontes-nt/blob/34617f9e7e25b5195caf154c871776852e16fb1b/app/library/search.worker.ts) · [Installer configuration](https://github.com/larryherzogjr/ad-fontes-nt/blob/34617f9e7e25b5195caf154c871776852e16fb1b/deployment/nginx.conf#L28) · [Reader routing](https://github.com/larryherzogjr/ad-fontes-nt/blob/34617f9e7e25b5195caf154c871776852e16fb1b/app/reader/reader.tsx#L267)
- **Ordinary Means Radio (7).** The exact `/radio-events` location in `24-7-Radio/deploy/ordinarymeans.live.conf` proxies now-playing updates over server-sent events. All ten remaining paths, including the player pages and Broadcast Manager terms and privacy pages, matched published HTML.
- **Herzog Enclave (6).** On November 28, the same daily client hash and user agent made 441 requests in eleven seconds. The sequence included 432 HTTP 404s and 63 distinct failed known probe paths. Six requests returned HTML during that scan, three for the homepage and one each for `/contact/`, `/.`, and `/%2f`. Only successes inside the corroborated scan interval were removed. The homepage and contact page remain eligible for other visitors and visits.
- **HDU (1).** `/healthz` returns a JSON status object for the liveness check. All 72 remaining views requested the game homepage. [Liveness handler](https://github.com/larryherzogjr/hot-death-uno/blob/bef8d10c4d2fd796b947e3451c7cb398fb5db669/server/app.py#L142)
- **Alexis Tips, iMav and Ordinary Means (.org).** All 122 Alexis paths matched published HTML, including the form confirmation and error pages. The only qualifying path on each of the latter two sites was its published homepage.

**Snapshot and reconciliation.** SQLite's online backup API captured schema v9 at 6:23:13 a.m. Central on December 4 (12:23:13 UTC). Production remained online. The local read-only file is `.snapshots/webstats-production-20261204T122313Z.db`, 1,232,896,000 bytes, SHA-256 `97dc33b334f8d550f983bc8b78bb87422b597f6dc0e4ee5f1b5d04b7b1d9ea07`. Source and local hashes matched. SQLite integrity and foreign-key checks passed. The 332,027 raw requests across these seven open days matched both the retention ledger and the all-request aggregates on each day.

The read-only comparison ran against the v9 snapshot. A separate disposable local copy went through the checkout’s normal v10 migration, rebuilding 68 days from September 28 through December 4. Weekly totals from both the site and per-path rollups matched the comparison on every site. The production schema, nginx format, and services were not changed. The comparison command is documented in [Storage](STORAGE.md).

## Start here

The owner uses Webstats to see which pages attract readers across ten sites and whether anything needs attention. Overview currently calls its default series “Humans, pages only.” That series includes failed requests, redirects, application data fetches, and media. Those same requests can produce “new page” alerts. The first release should give the owner a defensible **Page views** number, a useful **Top pages** list, and discoveries they can trace to actual content.

**First implementation task** — Add response content type to the collection pipeline, introduce a separately named page-view metric, and compare it with the existing request metric for November 27–December 3. Use the same classification in Overview, Top pages, and content discoveries. Keep the existing request figures available for investigating errors, crawlers, and traffic volume.

**Deadline** — Finish rebuilding the available history by **December 27, 2026, Central time** to cover the entire collection period. September 28 is the first collection day. It reaches age 90 on December 27 and becomes eligible for pruning at the first ingest on December 28. If this handoff is picked up later, read Health and inspect the open/sealed ledger to establish what can still be rebuilt. [Live Health](https://stats.herzogenclave.com/api/health) · [Storage lifecycle](STORAGE.md)

## What production established

The December 4 UI/UX audit used November 28–December 4, including a partial Friday. Its ten site rows total 75,752 default-filter requests, approximately 33.3% of which were 4xx responses. The follow-up below used **seven completed days, November 27–December 3**, with bots and assets excluded. Use the latter window for before/after checks.

| Production observation | Why it matters |
| --- | --- |
| Ad Fontes recorded 27,719 default-filter requests. JSON paths in the top 100 alone accounted for 19,278, or 69.5% of the total. The five busiest paths were all JSON. | 19,278 is a lower bound for JSON traffic. A chapter can load several dictionaries or indexes. Subtracting that bound does not yield a reader count. [Top 100 paths](https://stats.herzogenclave.com/api/site/ad-fontes.app/pages?from=2026-11-27&to=2026-12-03&limit=100) · [Status totals](https://stats.herzogenclave.com/api/site/ad-fontes.app/status?from=2026-11-27&to=2026-12-03) |
| Ordinary Means Radio recorded 2,901 default-filter requests. Of those, 2,128 returned 404 (73.4%) and 470 returned 200. Its top paths included the homepage, player pages, MP3s, and six now-playing JSON endpoints. | Cross-tabulate path, method, and status before interpreting any particular request as a successful play. The path ranking alone cannot establish stream starts. [Top paths](https://stats.herzogenclave.com/api/site/ordinarymeans.live/pages?from=2026-11-27&to=2026-12-03&limit=100) · [Status totals](https://stats.herzogenclave.com/api/site/ordinarymeans.live/status?from=2026-11-27&to=2026-12-03) |
| On December 4, Health reported 1,625,769 raw requests, 68 open days, and zero sealed days. The signed-in timeseries honored hourly detail for September 5, then returned daily granularity for September 4. | The API switches granularity at the configured raw-retention cutoff, even on dates before collection began. This adjacent-day check verified the production setting of **90 days**. [September 5](https://stats.herzogenclave.com/api/site/ordinarymeans.org/timeseries?from=2026-09-05&to=2026-09-05&interval=hour) · [September 4](https://stats.herzogenclave.com/api/site/ordinarymeans.org/timeseries?from=2026-09-04&to=2026-09-04&interval=hour) · [Timeseries implementation](../webstats/api.py) |

## Counting rules for the first release

These are proposed implementation defaults. The owner has not selected a definition for a chapter open or a listening session.

| Case | Proposed treatment |
| --- | --- |
| Browser-like client, `GET`, status 200, HTML response | Count one page view. Normalize the media type so case and charset parameters have no effect. Apply the existing known-bot classifier and known probe-path rules. Describe readership as an estimate in the UI. |
| JSON, XML, feed, manifest, PDF, audio, or static asset | Keep as a request. A chapter HTML page and its supporting JSON fetches should produce one page view when only one qualifying HTML request occurs. |
| Redirect, `HEAD`, 304, 4xx, 5xx, or an audio range response | Keep the request and status for diagnostics. A redirect followed by a successful HTML GET contributes one page view. A browser cache hit may produce no qualifying server response. Count the delivered HTML at its actual path. Combine path aliases only when the site's routing establishes that they are equivalent. |
| Pre-rollout row or missing content type | Estimate from the available method, status, client, and path. Exclude known data, media, asset, and probe paths. Check legitimate routes, including any real PHP content, before applying extension rules. Make estimated coverage visible for historical and mixed ranges. A sealed day without qualifying detail has unavailable coverage, which is distinct from zero views. |
| Unknown path served a successful HTML app shell | A 200 HTML response can still be a soft 404. Pick5 counts only verified frontend routes and requires sitemap evidence for a content discovery. A missing sitemap is an unknown, especially for sites with no usable sitemap. |
| Visitor and source labels | The existing identifier is a daily rotating IP hash. If reporting average daily visitors, use only qualifying views, state the period and site scope, and account for cross-site duplication in site totals. Ad Fontes suppresses referrers at collection. Display its source as **unavailable**. |

Keep reader intent separate from transport. For **Ad Fontes**, determine whether an actual chapter navigation generates a distinguishable server request, including navigation inside the running app. For **Ordinary Means Radio**, distinguish a player page, metadata polling, and a media request. Range requests and reconnects can multiply media requests. Use the observable unit until a more specific metric is supported. The initial page-view release can ship with both product questions open.

Use known path evidence to exclude individual probes first. Similar country totals or absence of asset requests are weak evidence for classifying an entire visitor-day as automated. The existing daily hashes, query-free Ad Fontes paths, and suppressed Ad Fontes referrers are enough for this work. [Collection and privacy rules](STORAGE.md)

## Implementation sequence

### 1. Capture response type across log rotation

- Append a quoted `$sent_http_content_type` field to both nginx formats. Keep Ad Fontes on its privacy-reduced format. Its request line uses `$uri` and its referrer is a literal dash. Preserve the existing request-time field. [nginx log formats](../deploy/nginx-webstats-log.conf)
- Teach the parser to handle legacy host-prefixed lines, lines with timing, and lines with timing plus content type. Exercise built-in formats and explicit format strings. A missing field or nginx dash should become unknown. [Log format compiler](../webstats/logformat.py) · [Request parser](../webstats/parser.py)
- Carry the field through `ParsedRequest`, `_record_tuple`, and `insert_requests`. Add a nullable column through the existing versioned migration system. At the recorded commit the schema is v9 and the insert path accepts 19- and 20-field tuples. Check both existing databases and fresh installs. The live ingest and archive importer share the record builder. [Ingest](../webstats/ingest.py) · [SQLite schema and migrations](../webstats/db.py) · [Archive importer](../scripts/backfill.py)

### 2. Compute and expose the new metric

- Define the qualifying rule once. Keep existing request aggregates and API fields meaningful for their current consumers. Add explicitly named page-view fields or a metric selector and return enough coverage information to label estimates. A successful file transfer can remain valuable in an operations report.
- Store daily site and path page-view totals that survive raw-row pruning. Make their sums reconcile for the same date range and site. Trace the selected metric through the Overview cards, headline, chart, Site detail Top pages, and its Page detail drill-down. Today's partial traffic needs a visible label or a comparison through the same elapsed time. [Daily rollups](../webstats/rollup.py) · [API](../webstats/api.py) · [Dashboard rendering](../webstats/static/dashboard.js)
- Align `new_page` and `content_resurfaced` with the qualifying content rule. For discovery, prefer a known content route, a sitemap entry, or corroborating eligible visits. Document the chosen evidence and use a regression case for a successful catch-all route. Page views and “newly discovered content” answer different questions.
- Reconcile the permanent `pages` registry and prior content events as part of the migration. Existing upserts can retain an earlier, invalid first sighting after daily counters change. Rebuild eligible sightings in chronological order, respect older sealed history, and preserve unrelated AI, referrer, and feed events. Check the first discovery date and the resurfacing baseline after a repeated run. [Registry and event generation](../webstats/rollup.py)

### 3. Compare one week, then rebuild retained days

Use a consistent SQLite copy for the comparison. This read-only query works against the v9 schema and puts the two verified sites on the same denominator. The JSON column includes **every** matching path, so its Ad Fontes result may exceed 19,278. Counts across columns can overlap.

```sql
SELECT s.name AS site,
       COUNT(*) AS default_requests,
       SUM(r.status = 200) AS status_200,
       SUM(r.status = 404) AS status_404,
       SUM(lower(r.path) LIKE '%.json') AS json_requests
FROM requests AS r
JOIN sites AS s ON s.id = r.site_id
WHERE r.day BETWEEN '2026-11-27' AND '2026-12-03'
  AND r.is_bot = 0
  AND r.is_asset = 0
  AND s.name IN ('ad-fontes.app', 'ordinarymeans.live')
GROUP BY s.name
ORDER BY s.name;
```

For all ten sites, report the original request count, proposed page views, portion estimated from legacy rows, and the leading paths removed or retained with reasons. Spot-check a real article, a chapter route, a radio player, a redirect pair, a known missing page, and a soft 404. For the historical week, corrected page views will be estimates. Separately validate observed media types on post-rollout traffic.

Recompute only days with complete retained rows. The existing backfill command imports log files and deduplicates rows. Replaying archives alone does not establish complete historical coverage or remove obsolete discoveries. Use the open/sealed ledger and retain the prior aggregates for periods that cannot be reconstructed. Exercise interruption and retry on a copy. Readers should see a consistent metric and coverage description during cutover. [Backfill implementation](../scripts/backfill.py) · [Storage and recovery](STORAGE.md)

## Acceptance and production rollout

| Check | Passing result |
| --- | --- |
| Mixed logs and privacy | Old and new lines in the same rotation ingest once each. Missing content type leaves timing intact. Ad Fontes contributes neither query strings nor referrers. |
| Classification | One HTML page plus supporting JSON produces one observed view. A redirect chain counts its qualifying destination once. Known crawlers, probe paths, audio, and errors contribute zero reader page views. An older eligible row is labeled estimated. |
| Cross-view agreement | For the same completed range, the Overview site value equals the sum of its chart days and the total across all eligible paths, including paths beyond the first table page. Page detail agrees with its Top pages row. Status and error totals still reconcile with requests. |
| Rebuild and migration | Fresh install and upgrade from v9 both work. Running the rebuild twice gives identical totals, event keys, and first/last sightings. A partial archive cannot overwrite a sealed day. Mixed-coverage ranges disclose their estimated portion. |
| Production spot check | The two baseline request totals reproduce on a complete copy. After the format change, actual HTML and JSON acquire the expected media types. The next completed ingest has no new format-related parse failures. |

Run the existing CI checks from the repository root. Add regression cases to the existing parser, deployment-config, ingest, database, rollup, backfill, and API test modules where those behaviors change.

```sh
python -m unittest discover -s tests -v
node --check webstats/static/dashboard.js
```

For deployment, take a restorable database and ingest-state backup using the storage runbook. Deploy the backward-compatible reader before switching nginx to emit the new suffix. Validate nginx with `nginx -t`, reload it, and verify that both log formats arrive and parse. Complete the historical comparison and rebuild before switching the dashboard default. If parsing fails, restore the previous nginx format while the compatible reader is still running. A database rollback requires a matching application version, database, and ingest state so offsets and stored rows agree. [Deployment instructions](../README.md) · [Backup and recovery](STORAGE.md) · [CI checks](../.github/workflows/tests.yml)

## UX work after the numbers reconcile

1. Put totals and a full-day trend first on Overview. Use one sortable row per site. Move Top pages above the event journal on Site detail. Show the comparison dates beside each change and make Traffic Detective reachable from an unusual value.
2. Carry the selected site and date range through navigation and deep links. Label Live's rolling 60-minute window explicitly. Give long-running panels distinct loading, empty, and error states.
3. Evaluate the audit's six proposed destinations (Overview, Live, Content, Sources, Bots and AI, Problems) with corrected data. Preserve useful drill-downs and bookmarked routes as navigation is simplified. Review the value of Almanac, Galaxy, and Reading Paths after the corrected data is visible.

The implementation handback should include the code changes, test results, the ten-site comparison, representative paths whose classification changed, the oldest rebuilt day, and the coverage still estimated or unavailable. State which deployment and live verification steps actually ran.
