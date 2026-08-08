# bibcli

> Library catalog CLI — search, availability, and holds from your terminal. Works with AC Library (Alameda County) and any other BiblioCommons library.

**Project:** `bibcli`
**Status:** design + spike done — BiblioCommons JSON API confirmed (no auth)
**Created:** 2026-08-08

---

## Table of Contents

1. [Background](#background)
2. [Architecture](#architecture)
3. [CLI Surface](#cli-surface)
4. [Config Schema](#config-schema)
5. [Backends](#backends)
6. [Agent Integration](#agent-integration)
7. [Open Questions / Spike](#open-questions--spike)
8. [Implementation Plan](#implementation-plan)
9. [Known Facts & Constraints](#known-facts--constraints)

---

## Background

Origin: Hermes Discord thread `20260808_131054` ("Personalized Book Recommendation"). Book rec → tested AC Library catalog → user asked for an unofficial-API / CLI path, generalized to "works for AC Library **and** other BiblioCommons libraries."

Empirical findings from the thread:

| Endpoint | Result |
|---|---|
| Z39.50 `alam1.aclibrary.org:210` | Port open, **Init rejected** — dead for external access |
| SRU `alam1.aclibrary.org/sru` | 404 |
| Sierra REST API | 401 (no auth) |
| BiblioCommons `/v2/search` | HTML only; availability async (empty `availabilities:{}`) |
| BiblioCommons `/api/v1/records/{id}/availability` | 500 w/o auth |
| III WebPAC `alam1.aclibrary.org/search~S{scope}/` | ✅ Works; real-time DUE/CHECK SHELF; branch scope IDs; URL pattern standardized across III/Sierra libraries |

**Core insight:** BiblioCommons and III WebPAC are not competing strategies — they are **layers**.

- BiblioCommons is a **platform** (`{library}.bibliocommons.com` + `gateway.bibliocommons.com`) shared by hundreds of libraries. One generic backend covers AC Library + every other BiblioCommons library (SFPL, SJPL, LAPL, ...). Host is the only per-library difference.
- III WebPAC is an **AC-Library-specific ILS** (Sierra). Now **optional** — the BiblioCommons gateway JSON API already returns per-branch availability (spike verified). WebPAC stays as a fallback resolver only.

**Spike outcome (docs/spike-bibliocommons-api.md):** public, unauthenticated JSON API found. Search via SSR HTML + `data-iso-key` JSON blob; details + availability via `gateway.bibliocommons.com/v2/libraries/{lib}/...`. Cross-library verified on SFPL.

## Architecture

```
bibcli
├── backend: bibliocommons        # platform-generic (PRIMARY)
│   ├── search                    # {lib}.bibliocommons.com/v2/search + ISO blob
│   ├── record                    # gateway .../bibs?metadataIds=
│   ├── branches                  # STATUS facet + availability branch codes
│   └── availability              # gateway .../bibs/{id}/availability
└── (fallback) resolver: iii-webpac  # AC Sierra ILS — only if gateway API breaks
```

Rule: **one BiblioCommons backend serves every BiblioCommons library.** AC Library needs no special resolver today.

## CLI Surface

JSON by default (agent-friendly), `--pretty` for humans.

```bash
bibcli search "the manager's path" --lib aclibrary --branch fremont
# --branch = "available at branch" (STATUS facet): only titles w/ a CHECK SHELF copy there
# → [{title, author, record_id, formats, call_number, availability: {status, total, available, copies: [{branch, code, call_number, due, status}]}}]

bibcli status S163C2272584 --lib aclibrary
# → per-branch availability for a record

bibcli branches --lib aclibrary

bibcli config add <lib> --host <host> [--display "Human Name"]
bibcli config set-default <lib> --name <lib>
bibcli config show

# v2 (auth required):
bibcli hold <record_id> --lib aclibrary --branch fremont
bibcli checkouts --lib aclibrary
```

## Config Schema

`~/.config/bibcli/libraries.json`:

```json
{
  "default_library": "aclibrary",
  "default_branch": "fremont",
  "libraries": {
    "aclibrary": {
      "name": "Alameda County Library",
      "host": "aclibrary.bibliocommons.com",
      "resolver": {
        "type": "iii-webpac",
        "host": "alam1.aclibrary.org",
        "branches": { "fremont": 15, "dublin": 4, "castro valley": 2 },
        "note": "optional fallback; not needed while gateway API works"
      }
    },
    "sfpl": {
      "name": "San Francisco Public Library",
      "host": "sfpl.bibliocommons.com"
    }
  }
}
```

## Backends

### BiblioCommons (generic — primary)

Proven end-to-end (see `docs/spike-bibliocommons-api.md`):

- **Search:** `GET {host}/v2/search?query=Q&searchType={smart|title|author|subject|keyword}&size=N[&f_STATUS={BRANCH}]` → HTML, extract `<script type="application/json" data-iso-key="_0">`. Results at `/search/catalogSearch/results` (grouped `representative` + `manifestations`), bib metadata at `/entities/bibs/{id}/briefInfo`.
- **Branch filter:** `f_STATUS={branch_code}` facet — **semantics: "currently available at branch"** (only titles with a CHECK SHELF copy there). Branch codes from `entities.libraries[{id}].branches` + STATUS facet (maps `FRM`→Fremont, etc.). Per-branch status for exact pick-up decisions lives in availability `copies[]`.
- **Details:** `GET gateway.bibliocommons.com/v2/libraries/{lib}/bibs?metadataIds={id1,id2}`
- **Availability:** `GET gateway.bibliocommons.com/v2/libraries/{lib}/bibs/{metadataId}/availability` — per-item branch, callNumber, dueDate, `AVAILABLE`/`UNAVAILABLE`, `libraryStatus`. Digital formats → `digitalFormats` + OverDrive `holdings`.
- **Auth:** none needed for search/details/availability. Login (`{host}/user/login` → `X-Access-Token`/`X-Session-Id`) only for v2 holds/checkouts.

### III WebPAC resolver (AC fallback)

Kept as fallback only. URL pattern (standardized across III/Sierra libraries):

```
https://{host}/search~S{scope}/?searchtype=X&searcharg={query}&searchscope={branch_id}&SORT=D
```

- `searchtype`: X keyword, T title, A author, S subject, C call#, I ISBN
- `searchscope`: branch id (15=Fremont, 30=all)
- HTML holdings table → parse with BeautifulSoup
- Proven working in-thread (browser + scripted).

## Agent Integration

- CLI owns all scraping/parsing complexity.
- Agent (Hermes / opencode) just runs `bibcli search ...` and reasons over JSON.
- Thin skill wrapper (~20 lines SKILL.md): flags, default lib/branch, status-code semantics, `hold` availability.
- No logic in the skill.

## Open Questions

- ~~BiblioCommons availability endpoint~~ → **RESOLVED** in spike: `gateway.bibliocommons.com/v2/libraries/{lib}/bibs/{id}/availability`, public.
- Pagination: search `pagination` supports `page`; verify `page` URL param (`size` + page beyond 1).
- Holds require auth (login flow) — defer to Phase 5.
- Smart-search noise at rank ≥2 (fuzzy matches, transliterated editions) — exact match ranks #1; `--search-type title` is precise. Consider `--format`/`--super-format` filter in a later phase.

## Implementation Plan

**Phase 1 — Spike** ✅ (this sprint): BiblioCommons availability endpoint found + cross-library verified. Notes: `docs/spike-bibliocommons-api.md`.

**Phase 2 — Core CLI** ✅: Python (stdlib + requests), `~/bin/bibcli` standalone script, config registry, `search`/`status`/`branches` via BiblioCommons backend. Smoke tests in `tests/smoke.sh`.

**Phase 3 — Verify against AC reality** ✅: The Manager's Path @ Fremont reproduces thread's result (checked out, due Aug 18). ISBN/author/multi-format/digital/AVAILABLE paths verified. Notes: `docs/phase3-verification.md`. Known quirk: smart-search noise at rank ≥2 (use `--search-type title` for precision); status codes incl. `CHECK SHELF`/`ON HOLDSHELF`/`Checked out`.

**Phase 4 — Agent skill**: thin `library-search` SKILL.md for Hermes/opencode.

**Phase 5 — Holds** (auth): login flow, place holds, checkouts. Needs library-card creds handling.

## Known Facts & Constraints

- ACLibrary Z39.50 is dead externally. No Z39.50, PyZ3950, catmandu, yaz — wrong tool for patron-facing availability anyway (MARC ≠ live status).
- **BiblioCommons gateway JSON API is public and cross-library** — the clean path. III WebPAC scraping is fallback only.
- Availability is the killer feature: "can I pick this up at Fremont today?"
- Keep output stable JSON so agent tooling doesn't churn on backend changes.
