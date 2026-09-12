# Spike: BiblioCommons JSON API

**Date:** 2026-08-08
**Status:** ✅ RESOLVED — public, unauthenticated JSON API confirmed. Cross-library verified (ACLibrary + SFPL).

## Result

The thread's gating unknown — "the BiblioCommons availability JSON endpoint" — is solved. No auth, no browser needed. Two hosts:

| Host | Purpose |
|---|---|
| `{library}.bibliocommons.com` | Search (SSR HTML + embedded JSON state) |
| `gateway.bibliocommons.com` | Bib details + availability (pure JSON API) |

## Endpoints

### 1. Search — `GET https://{lib}.bibliocommons.com/v2/search`

Params:
- `query` — search term
- `searchType` — `smart` (default), `title`, `author`, `subject`, `keyword`, `tag`, `series`, `user`, `userlist`
- `size` — results per page (tested `3`)
- `f_STATUS={BRANCH_CODE}` — **branch filter** (facet). Verified: `f_STATUS=FRM` returns only Fremont items. Branch codes live in the `STATUS` facet + availability `branch.code`.

Response: HTML. Extract one script tag:

```html
<script type="application/json" data-iso-key="_0"> {...} </script>
```

Parsed shape:
- `/search/catalogSearch/results` → `[{ "representative": "S163C2272584", "manifestations": ["S163C2475461", "S163C2272584"] }]` (grouped results — ebook + print collapse under one representative)
- `/entities/bibs/{metadataId}/briefInfo` → `title`, `subtitle`, `authors[]`, `callNumber`, `format`, `superFormats[]`, `jacket`
- `/search/catalogSearch/` → `scope` (`"CA-ALAMEDA"`), `activeFilters`, `pagination` `{count,page,pages}`, `sortBys` (`relevancy`,`newly_acquired`,`title`,`author`,`published_date`,`ugc_rating`), `fields[]` (facets: FORMAT, TOPIC_HEADINGS, GENRE_HEADINGS, PUBLISHED_DATE, CIRC, STATUS, NEWLY_ACQUIRED)
- `/search/catalogSearch/fields[].fieldFilters` → STATUS facet maps branch code → label (`FRM`→Fremont, `CSV`→Castro Valley, `SLZ`→San Lorenzo)

### 2. Bib details — `GET https://gateway.bibliocommons.com/v2/libraries/{lib}/bibs?metadataIds={id1,id2}`

Requires `metadataIds` (comma-separated) — 422 otherwise. Public, no auth. Returns `entities.bibs.{id}` with full `briefInfo` (title, authors, callNumber, format, description, subjectHeadings, genreForm, jacket).

### 3. Availability — `GET https://gateway.bibliocommons.com/v2/libraries/{lib}/bibs/{metadataId}/availability`

**The find.** Public, no auth, 200. Cross-library verified (`aclibrary` + `sfpl` same shape).

Physical (`bibType: PHYSICAL`):
```json
{
  "availability": {
    "metadataId": "S163C2272584",
    "items": ["5992101", "5992103", ...],
    "digitalFormats": [],
    "holdings": []
  },
  "entities": {
    "availabilities": {
      "S163C2272584": {
        "status": "UNAVAILABLE", "bibType": "PHYSICAL",
        "availableCopies": 0, "totalCopies": 4, "heldCopies": 0
      }
    },
    "bibItems": {
      "5992101": {
        "collection": "Castro Valley",
        "callNumber": "658.3044 FOURNIER",
        "branch": { "name": "Castro Valley", "code": "CSV" },
        "dueDate": "2026-08-25",
        "availability": {
          "status": "UNAVAILABLE",
          "libraryStatus": "Checked out",
          "group": "NOT_AVAILABLE_ITEMS"
        }
      }
    }
  }
}
```

`availability.status` — `AVAILABLE` / `UNAVAILABLE`. `bibItems.{item}.availability.libraryStatus` — human string (`"Checked out"`, presumably `"Available"`/`"On shelf"` for available items).

Digital (`bibType: DIGITAL`):
- `availability.digitalFormats[]` → `{name: "OVERDRIVE_LISTEN", ...}`
- `availability.holdings[]` + `entities.holdings.{id}` → `resourceURIs` (OverDrive link), description
- `availabilities.{id}.availableCopies/totalCopies/heldCopies`

## Reproducibility

```bash
# search (returns HTML w/ data-iso-key blob)
curl -A "Mozilla/5.0" "https://aclibrary.bibliocommons.com/v2/search?query=the%20manager%27s%20path&searchType=smart&size=3&f_STATUS=FRM"

# availability
curl -A "Mozilla/5.0" "https://gateway.bibliocommons.com/v2/libraries/aclibrary/bibs/S163C2272584/availability"
```

## Confirmed facts

- No auth/cookies needed for search, bibs, or availability. Login path exists (`{host}/user/login`, `name`+`user_pin`, sets `bc_access_token`/`session_id` cookies → `X-Access-Token`/`X-Session-Id` headers) — only needed for v2 holds/checkouts (ref: `python-bibliocommons` PyPI source).
- The thread's `api/v1/records/{id}/availability` → 500 was a legacy/dead path. Modern path is `/v2/libraries/{lib}/bibs/{id}/availability` on the gateway.
- The thread's manual browser result (Fremont checked out, due Aug 18) reproduced exactly via JSON — confirms data parity.

## Implications for bibcli

- **BiblioCommons backend alone covers AC Library + all BiblioCommons libraries** — search, details, and per-branch availability. The `iii-webpac` resolver is demoted to optional fallback (only if the gateway API breaks or for non-BiblioCommons III libraries).
- Branch filter for `--branch` = `f_STATUS={code}` on search + filter `bibItems` by `branch.code`.
- HTML parsing is limited to ONE script tag extraction; everything else is JSON.
