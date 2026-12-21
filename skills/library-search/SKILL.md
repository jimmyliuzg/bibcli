---
name: library-search
description: Search library catalogs and check availability (and, with credentials, holds and checkouts) via the bibcli tool. Use whenever the user asks to find a book/title at a library, check whether something is available at a branch, list a library's branches, or manage their holds/checkouts. Harness-agnostic — any agent that can run a shell command can use it.
---

# Library Search (`bibcli`)

`bibcli` queries BiblioCommons library catalogs and returns **JSON** — no scraping, no auth for search/availability. Run it in the shell; reason over the JSON output.

## Install

```bash
ln -s /path/to/bibcli ~/bin/bibcli
pip install requests
```

## Commands

**Do NOT use `--pretty` in scripts or agent workflows.** It emits indented multi-line JSON that wastes tokens. Always use the default compact JSON output and parse with `jq`, `python -c`, or similar.

```bash
# Search (JSON out). Exact match is always the first result.
bibcli search "the manager's path" --lib aclibrary

# Only titles with an available copy at a branch (branch = name or code)
bibcli search "dune" --lib aclibrary --branch fremont

# Exact-title search (no fuzzy matches at rank 2+)
bibcli search "thinking, fast and slow" --search-type title

# Only e-books (friendly names: book, e-book, audiobook, e-audiobook, dvd, blu-ray,
# graphic-novel, large-print, picture-book, board-book, easy-reader, magazine,
# music, braille — or raw codes like BK, DVD, EBOOK)
bibcli search "dune" --format ebook

# Filter by language, audience, fiction type, availability scope, or sort order
bibcli search "dune" --language english --audience adult --available online --sort published_date

# Compare availability & hold queues across multiple libraries in parallel
bibcli search "the manager's path" --lib aclibrary,sfpl --size 1
bibcli search "atomic habits" --all-libs --size 1

# Page 2 of results (10 per page; --size N controls page size)
bibcli search "dune" --page 2

# Availability for one or more records (space- or comma-separated)
bibcli status S163C2272584 --lib aclibrary
bibcli status S163C2272584 S163C2475461 --lib aclibrary

# Full record details — description, subjects, series, ISBNs, edition (one or many)
bibcli details S163C2272584,S163C2475461 --lib aclibrary

# List branches (codes + names)
bibcli branches --lib aclibrary

# Options: --lib (default from config; comma-separated for search), --all-libs,
#          --size N, --page N, --no-availability, --branch CODE, --available online|physical,
#          --format book|ebook|dvd|..., --sort relevancy|newly_acquired|published_date|title|author|ugc_rating,
#          --audience adult|teen|juvenile, --language english|eng|..., --fiction-type fiction|nonfiction,
#          --search-type smart|title|author|subject|keyword|series|tag
```

Supported libraries (default config): `aclibrary` (Alameda County), `acl` (Allegheny County / Carnegie Library of Pittsburgh), `bpl` (Boston), `christchurch` (Christchurch City Libraries), `cpl` (Chicago), `epl` (Edmonton), `sfpl` (San Francisco).
Add more: `bibcli config add <name> --host <yourlib>.bibliocommons.com --display "Name"`.
Without `--lib`, uses the configured default.

## Parsing JSON output

Always parse the JSON programmatically. Do not read raw JSON output with your eyes.

```bash
# Quick one-liner: availability summary for a title
bibcli search "dune" --lib aclibrary | python3 -c "
import sys, json
data = json.loads(sys.stdin.read())
for r in data.get('results', []):
    a = r.get('availability', {})
    print(f\"{r['title']} | {r['authors']} | {a.get('status')} | {a.get('available',0)}/{a.get('total',0)}\")
"

# Count available copies at a specific branch
bibcli status S163C2272584 --lib aclibrary | python3 -c "
import sys, json
d = json.loads(sys.stdin.read())
avail = [c for c in d['availability']['copies'] if c['status'] == 'CHECK SHELF']
print(f\"Available: {d['availability']['available']}, Check Shelf at: {[c['branch'] for c in avail]}\")
"

# Or with jq (if installed):
bibcli search "dune" --lib aclibrary | jq -r '.results[] | "\(.title) | \(.availability.status) | \(.availability.available // 0)/\(.availability.total // 0)"'
```

## Interpreting the JSON

```json
{
  "results": [
    {
      "record_id": "S163C2272584",
      "title": "The Manager's Path",
      "authors": ["Fournier, Camille"],
      "call_number": "658.3044 FOURNIER",
      "format": "BK",
      "availability": {
        "status": "UNAVAILABLE",
        "total": 4,
        "available": 0,
        "copies": [
          {"branch": "Fremont", "code": "FRM", "call_number": "…", "due": "2026-08-18", "status": "Checked out"}
        ],
        "digital": ["OVERDRIVE_LISTEN"],
        "digital_links": [{"name": "Click here to access", "url": "http://link.overdrive.com/?websiteId=647&titleId=4785440"}]
      }
    }
  ]
}
```

### Status codes

| `status` | Meaning |
|---|---|
| `CHECK SHELF` | available now, no due date |
| `Checked out` | on loan, `due` = return date |
| `ON HOLDSHELF` | held for a patron, not counted in `available` |
| `IN TRANSIT` | being moved between branches (not available) |
| availability `status` | `AVAILABLE` / `UNAVAILABLE` (aggregate across copies) |

To answer "can I get this today at branch X": find the record, then check its
`availability.copies[]` for an entry where `code == X` and `status == "CHECK SHELF"`.

### Tips

- **First result is usually the match.** `smart` search can add fuzzy matches at rank ≥2 (e.g. a loosely-related title after the exact one). Use `--search-type title` for precision.
- `details` returns full metadata (description, subjects, series, ISBNs) for one or more record ids — use it to judge relevance before checking availability.
- Digital provider links (e.g. OverDrive) appear under `availability.digital_links` as `[{name, url}]`; `availability.digital` lists format names only.
- `--branch` filters search to titles with an available copy at that branch — not "all items at this branch".
- Each search result includes `manifestations[]` listing all grouped editions (print, ebook, audiobook, large print) from the same search call — inspect it before running a second format-filtered search.
- Multi-library search (`--lib a,b` or `--all-libs`) returns a pre-ranked `summary[]` ordered by available copies first, then lowest `holds_per_copy`, alongside `results_by_library`.
- `--language english` filters out transliterated or non-English editions when titles return noisy matches.
- Digital/e-book availability appears under `availability.digital` (e.g. `OVERDRIVE_LISTEN`).
- If a search returns nothing, try author, then `--search-type keyword`, then retitle.
- When checking multiple books in a session, batch status calls and parse JSON together rather than printing each raw.

## Account commands (holds & checkouts)

Requires library-card credentials. Set once:

```bash
export BIBLI_BARCODE="your-barcode"
export BIBLI_PIN="your-pin"
```

```bash
bibcli login --lib aclibrary             # one-time auth, session cached
bibcli checkouts --lib aclibrary         # current checkouts
bibcli holds --lib aclibrary             # current holds (status, position)
bibcli hold S163C2272584 --branch FRM --lib aclibrary   # place a hold
bibcli cancel 12345,12346 --lib aclibrary               # cancel hold(s)
bibcli renew 67890,67891 --lib aclibrary                # renew checkout(s)
bibcli logout --lib aclibrary            # clear cached session token
```

Credentials are read from environment variables only — never stored in config.
Session tokens are cached in `~/.config/bibcli/` with restricted permissions.

Never ask the user to paste their library PIN into a shared channel. Use env vars locally.
