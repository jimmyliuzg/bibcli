# bibcli

> Search library catalogs and check availability — from your terminal, in JSON.

Wanted an easier way for an AI agent to search libraries. `bibcli` turns the public BiblioCommons catalog API into a single command: search, get per-branch availability, list branches. No scraping. No auth. Works with any BiblioCommons library.

```bash
bibcli search "the manager's path" --lib aclibrary
bibcli status S163C2272584 --lib aclibrary
bibcli branches --lib aclibrary
```

JSON by default, so agents can call it and reason over the result. `--pretty` for humans.

## Features

- **Search** — smart, title, author, subject, or keyword; ISBN works too
- **Availability** — per-copy branch, call number, due date, and status (`CHECK SHELF` / `Checked out` / `ON HOLDSHELF`)
- **Details** — full record metadata (description, subjects, series, ISBNs, edition, audience) for one or many records
- **Branch filter** — `--branch` shows only titles with an available copy at that branch
- **Digital formats** — e-book / e-audiobook surface with provider links (e.g. OverDrive)
- **Resilient** — retries with backoff on rate limits (429) and transient 5xx / network errors
- **Multi-library** — one config entry per library; defaults ship for AC Library, SFPL, Boston Public, Chicago Public, Edmonton Public, Carnegie Library of Pittsburgh (Allegheny County), and Christchurch City Libraries
- **Agent-friendly** — stable JSON output, no interactive prompts, no auth
- **Holds & checkouts** — list, place, cancel, and renew with a library card (session cached locally, PIN never stored)

## Requirements

- Python 3.8+
- `requests`

```bash
pip install requests
```

## Install

```bash
ln -s "$(pwd)/bibcli" ~/bin/bibcli        # or copy bibcli to anywhere on your PATH
bibcli --help
```

## Usage

```bash
# search, JSON out
bibcli search "atomic habits"

# human-readable
bibcli search "dune" --pretty

# only titles with an available copy at Fremont
bibcli search "dune" --branch fremont

# exact-mode search (no fuzzy matches)
bibcli search "thinking, fast and slow" --search-type title

# only e-books
bibcli search "dune" --format ebook

# only DVDs
bibcli search "dune" --format DVD

# page 2 of results
bibcli search "dune" --page 2

# per-branch availability for one or more records
bibcli status S163C2272584 --pretty
bibcli status S163C2272584 S163C2475461

# full record details — description, subjects, series, ISBNs (one or many)
bibcli details S163C2272584
bibcli details S163C2272584,S163C2475461

# list branches
bibcli branches
```

### Flags

| Flag | Default | Description |
|---|---|---|
| `--lib` | config default | library key (`aclibrary`, `bpl`, `cpl`, `epl`, `christchurch`, `acl`, `sfpl`, ...) |
| `--search-type` | `smart` | `smart`, `title`, `author`, `subject`, `keyword` |
| `--branch` | — | branch name or code; filters to titles available there |
| `--format` | — | format filter: `book`, `e-book`, `audiobook`, `e-audiobook`, `dvd`, `blu-ray`, `graphic-novel`, `large-print`, `picture-book`, `board-book`, `easy-reader`, `magazine`, `music`, `braille`, or a raw code (`BK`, `DVD`, `EBOOK`, ...) |
| `--page` | `1` | results page (default 10 per page) |
| `--size` | `10` | results per page |
| `--no-availability` | off | skip availability lookups (faster bulk search) |
| `--pretty` | off | indented human-readable JSON |

### Search output

```json
{
  "library": "aclibrary",
  "query": "atomic habits",
  "search_type": "smart",
  "branch": null,
  "format": null,
  "pagination": {"count": 6, "limit": 10, "page": 1, "pages": 1},
  "count": 6,
  "results": [
    {
      "record_id": "S163C2296785",
      "title": "Atomic Habits",
      "subtitle": "Tiny Changes, Remarkable Results : An Easy & Proven Way to Build Good Habits & Break Bad Ones",
      "authors": ["Clear, James"],
      "format": "BK",
      "super_formats": ["BOOKS", "MODERN_FORMATS"],
      "call_number": "155.24 CLEAR",
      "isbns": ["9780735211292", "0735211299"],
      "availability": {
        "status": "UNAVAILABLE",
        "total": 38,
        "available": 0,
        "held": 18,
        "copies": [
          {"branch": "Fremont", "code": "FRM", "call_number": "155.24 CLEAR",
           "due": "2025-02-19", "status": "Checked out"}
        ],
        "digital": [],
        "digital_links": []
      }
    }
  ]
}
```

## Account commands

Place holds, list checkouts/holds, renew, and cancel — needs a library card.

```bash
# creds via env (card barcode + PIN). Session + account id cached locally.
export BIBLI_BARCODE="1234567890"
export BIBLI_PIN="0000"
bibcli login --lib aclibrary

bibcli checkouts --lib aclibrary          # current checkouts + due dates
bibcli renew 1001 1002 --lib aclibrary    # renew by checkout id (space- or comma-separated)
bibcli holds --lib aclibrary              # current holds
bibcli hold S163C2272584 --branch FRM --lib aclibrary   # place a physical hold
bibcli hold S163C2475461 --material-type DIGITAL --lib aclibrary   # place a digital hold
bibcli cancel 5001 5002 --lib aclibrary   # cancel holds by id (space- or comma-separated)
bibcli logout --lib aclibrary             # clear cached session
```

How it works:

| Step | Endpoint |
|---|---|
| Login | `GET {host}/user/login` → grab `authenticity_token` from HTML → `POST {host}/user/login` with barcode/PIN |
| Session | `bc_access_token` + `session_id` cookies, sent as `X-Access-Token` / `X-Session-Id` headers |
| Account id | `GET gateway…/v2/libraries/{lib}/accounts/me` |
| Checkouts | `GET …/checkouts?accountId=…` |
| Renew | `POST …/checkouts/renewal` body `{accountId, checkoutIds}` |
| Holds | `GET …/holds?accountId=…` |
| Place hold | `POST …/holds` body `{accountId, metadataId, materialType, materialParams:{branchId}}` |
| Cancel holds | `DELETE …/holds` body `{accountId, holdIds}` |

Session is cached in `~/.config/bibcli/session.json` (chmod 600). PIN is never stored or logged. On 401/403 the session is re-fetched automatically.

## Configuration

`bibcli` reads `~/.config/bibcli/libraries.json`. First run uses built-in defaults; `config` commands write the file for you.

```bash
bibcli config add sjpl --host sjpl.bibliocommons.com --display "San Jose Public Library"
bibcli config set-default sjpl
bibcli config set-branch FRM --lib aclibrary   # default pickup branch for holds
bibcli config remove sjpl
bibcli config show
```

```json
{
  "default_library": "aclibrary",
  "default_branch": null,
  "libraries": {
    "aclibrary":     {"name": "Alameda County Library", "host": "aclibrary.bibliocommons.com"},
    "acl":           {"name": "Allegheny County Libraries", "host": "acl.bibliocommons.com"},
    "bpl":           {"name": "Boston Public Library", "host": "bpl.bibliocommons.com"},
    "christchurch":  {"name": "Christchurch City Libraries", "host": "christchurch.bibliocommons.com"},
    "cpl":           {"name": "Chicago Public Library", "host": "chipublib.bibliocommons.com"},
    "epl":           {"name": "Edmonton Public Library", "host": "epl.bibliocommons.com"},
    "sfpl":          {"name": "San Francisco Public Library", "host": "sfpl.bibliocommons.com"}
  }
}
```

To add any BiblioCommons library, look up its catalog host (`{yourlib}.bibliocommons.com`) and add one entry — search, details, and availability all come from the same platform API. For custom domains whose gateway slug differs from the subdomain, pass `--slug <gateway-slug>`.

## How it works

Public, unauthenticated endpoints:

| Step | Endpoint |
|---|---|
| Search | `GET {host}/v2/search?query=…&searchType=…` — server-rendered HTML with an embedded JSON state blob (`data-iso-key`) that carries results, bib metadata, facets, and pagination |
| Bib details | `GET gateway.bibliocommons.com/v2/libraries/{lib}/bibs?metadataIds=…` (`bibcli details`) |
| Availability | `GET gateway.bibliocommons.com/v2/libraries/{lib}/bibs/{id}/availability` — per-copy branch, call number, due date, status |
| Branches | from the search page's library entity (`entities.libraries.{id}.branches`) |

No session, no cookies, no auth for any of it. Availability reflects live circulation status.

### Notes on search semantics

- `--branch` maps to the catalog's **STATUS** facet: results are limited to titles with at least one `CHECK SHELF` copy at that branch.
- `--format` maps to the **FORMAT** facet (`f_FORMAT`); accepts a friendly name or raw code.
- `--page`/`--size` map to the search API's `page`/`limit` params (10/page by default).
- Default `smart` search may include fuzzy matches at rank ≥2 (e.g. a query can surface a loosely-related title after the exact match). Use `--search-type title` for exact-title precision.
- Availability counts are reported as the catalog provides them (`ON HOLDSHELF` copies are held for patrons and excluded from `available`).

## Roadmap

- [x] Search, status, branches, config
- [x] Multi-library (BiblioCommons platform)
- [x] Holds & checkouts (library-card login)
- [x] Pagination for deep result sets
- [x] `--format` filter (book / e-book / audiobook / DVD)
- [x] `details` — description, subjects, series, ISBNs for one/many records
- [x] Digital provider links (OverDrive) in availability output
- [x] Retry with backoff on 429/5xx and transient network errors

## License

MIT
