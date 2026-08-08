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
- **Branch filter** — `--branch` shows only titles with an available copy at that branch
- **Digital formats** — e-book / e-audiobook surface with provider links (e.g. OverDrive)
- **Multi-library** — one config entry per library; defaults ship for Alameda County (AC Library) and San Francisco (SFPL)
- **Agent-friendly** — stable JSON output, no interactive prompts, no auth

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

# per-branch availability for a specific record
bibcli status S163C2272584 --pretty

# list branches
bibcli branches
```

### Flags

| Flag | Default | Description |
|---|---|---|
| `--lib` | config default | library key (`aclibrary`, `sfpl`, ...) |
| `--search-type` | `smart` | `smart`, `title`, `author`, `subject`, `keyword` |
| `--branch` | — | branch name or code; filters to titles available there |
| `--size` | `10` | results per page |
| `--no-availability` | off | skip availability lookups (faster bulk search) |
| `--pretty` | off | indented human-readable JSON |

### Search output

```json
{
  "library": "aclibrary",
  "query": "atomic habits",
  "pagination": {"count": 6, "page": 1, "pages": 1},
  "results": [
    {
      "record_id": "S163C2272584",
      "title": "The Manager's Path",
      "authors": ["Fournier, Camille"],
      "format": "BK",
      "call_number": "658.3044 FOURNIER",
      "availability": {
        "status": "UNAVAILABLE",
        "total": 4,
        "available": 0,
        "held": 0,
        "copies": [
          {"branch": "Fremont", "code": "FRM", "call_number": "658.3044 FOURNIER",
           "due": "2026-08-18", "status": "Checked out"}
        ],
        "digital": ["OVERDRIVE_LISTEN"]
      }
    }
  ]
}
```

## Configuration

`bibcli` reads `~/.config/bibcli/libraries.json`. First run uses built-in defaults; `config` commands write the file for you.

```bash
bibcli config add sjpl --host sjpl.bibliocommons.com --display "San Jose Public Library"
bibcli config set-default sjpl
bibcli config show
```

```json
{
  "default_library": "aclibrary",
  "libraries": {
    "aclibrary": {"name": "Alameda County Library", "host": "aclibrary.bibliocommons.com"},
    "sfpl":    {"name": "San Francisco Public Library", "host": "sfpl.bibliocommons.com"}
  }
}
```

To add any BiblioCommons library, look up its catalog host (`{yourlib}.bibliocommons.com`) and add one entry — search, details, and availability all come from the same platform API.

## How it works

Two public, unauthenticated endpoints:

| Step | Endpoint |
|---|---|
| Search | `GET {host}/v2/search?query=…&searchType=…` — server-rendered HTML with an embedded JSON state blob (`data-iso-key`) that carries results, bib metadata, facets, and pagination |
| Bib details | `GET gateway.bibliocommons.com/v2/libraries/{lib}/bibs?metadataIds=…` |
| Availability | `GET gateway.bibliocommons.com/v2/libraries/{lib}/bibs/{id}/availability` — per-copy branch, call number, due date, status |
| Branches | from the search page's library entity (`entities.libraries.{id}.branches`) |

No session, no cookies, no auth for any of it. Availability reflects live circulation status.

### Notes on search semantics

- `--branch` maps to the catalog's **STATUS** facet: results are limited to titles with at least one `CHECK SHELF` copy at that branch.
- Default `smart` search may include fuzzy matches at rank ≥2 (e.g. a query can surface a loosely-related title after the exact match). Use `--search-type title` for exact-title precision.
- Availability counts are reported as the catalog provides them (`ON HOLDSHELF` copies are held for patrons and excluded from `available`).

## Roadmap

- [x] Search, status, branches, config
- [x] Multi-library (BiblioCommons platform)
- [ ] Holds & checkouts (requires library-card login)
- [ ] Pagination for deep result sets
- [ ] `--format` filter (book / e-book / audiobook / DVD)

## License

MIT
