# bibcli

> Library catalog CLI — search, availability, and holds from your terminal. Works with AC Library (Alameda County) and any other BiblioCommons library.

**Project:** `bibcli`
**Status:** design + spike (availability endpoint TBD)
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

- BiblioCommons is a **platform** (`{library}.bibliocommons.com`) shared by hundreds of libraries. One generic backend covers AC Library + every other BiblioCommons library (SFPL, SJPL, LAPL, ...). Host is the only per-library difference.
- III WebPAC is an **AC-Library-specific availability resolver** (its underlying Sierra ILS).

So: one generic BiblioCommons backend, plus pluggable per-library availability resolvers.

## Architecture

```
bibcli
├── backend: bibliocommons        # platform-generic: {lib}.bibliocommons.com
│   ├── search                    # title/keyword/author/ISBN
│   ├── record                    # details by record id
│   ├── branches                  # canonical branch list
│   └── availability              # per-branch status (JSON endpoint — spike pending)
├── resolver: iii-webpac          # per-library adapter (AC today)
│   ├── host + branch scope map
│   └── real-time availability (DUE / CHECK SHELF / RECENTLY RETURNED)
└── (future) resolver: z3950, sierra-rest
```

Rule: **most libraries only need the BiblioCommons backend.** AC Library additionally wires the `iii-webpac` resolver. Adding a new BiblioCommons library = one config entry.

## CLI Surface

JSON by default (agent-friendly), `--pretty` for humans.

```bash
bibcli search "the manager's path" --lib aclibrary --branch fremont
# → [{title, author, record_id, formats, copies: [{branch, status, due}]}]

bibcli status <record_id> --lib aclibrary
# → per-branch availability

bibcli branches --lib aclibrary

bibcli config add <lib> --host <host> [--resolver iii-webpac]
bibcli config set-default <lib> [--branch <branch>]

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
        "branches": { "fremont": 15, "dublin": 4, "castro valley": 2 }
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

### BiblioCommons (generic)

- Search forms documented by BiblioCommons: `GET {host}/search?t=smart&q=...` (t: `smart` keyword, title, author, subject, tag...).
- Record pages embed a JSON config blob with branch codes + record metadata id, but availability is **async** — must reverse-engineer the XHR endpoint. This is the gating spike.
- `python-bibliocommons` (PyPI) is a 2.6 kB stub — inspect for endpoint hints, not a foundation.
- Old public API swagger: `api.bibliocommons.com` (Mermade/mashery) — check for legacy availability/record endpoints.

### III WebPAC resolver (AC-specific)

URL pattern (standardized across III/Sierra libraries):

```
https://{host}/search~S{scope}/?searchtype=X&searcharg={query}&searchscope={branch_id}&SORT=D
```

- `searchtype`: X keyword, T title, A author, S subject, C call#, I ISBN
- `searchscope`: branch id (15=Fremont, 30=all)
- HTML with holdings table → parse with BeautifulSoup
- Proven working in-thread (browser + scripted).

## Agent Integration

- CLI owns all scraping/parsing complexity.
- Agent (Hermes / opencode) just runs `bibcli search ...` and reasons over JSON.
- Thin skill wrapper (~20 lines SKILL.md): flags, default lib/branch, status-code semantics, `hold` availability.
- No logic in the skill.

## Open Questions / Spike

Gating unknown — **the BiblioCommons availability JSON endpoint**:

1. Capture HAR of a real BiblioCommons flow: search → record page → expand availability.
2. Identify the XHR that returns per-branch status JSON.
3. Confirm it works cross-library (same path on `sfpl.bibliocommons.com` vs `aclibrary.bibliocommons.com`).
4. Check legacy `api.bibliocommons.com` swagger for a supported endpoint.
5. Determine whether availability requires auth (the thread saw 500 w/o auth on `/api/v1/...`).

Spike notes → `docs/spike-bibliocommons-api.md`.

## Implementation Plan

**Phase 1 — Spike** (this sprint): pin the BiblioCommons availability endpoint. Output: confirmed request shape + JSON schema.

**Phase 2 — Core CLI**: Python (stdlib + requests + bs4), `~/bin/bibcli` standalone script, config registry, `search`/`status`/`branches` via BiblioCommons backend.

**Phase 3 — AC resolver**: wire `iii-webpac` availability resolver for aclibrary. Verify against thread's known results (The Manager's Path at Fremont).

**Phase 4 — Agent skill**: thin `library-search` SKILL.md for Hermes/opencode.

**Phase 5 — Holds** (auth): session cookie login, place holds. Optional; needs library-card creds handling.

## Known Facts & Constraints

- ACLibrary Z39.50 is dead externally. No Z39.50, PyZ3950, catmandu, yaz — wrong tool for patron-facing availability anyway (MARC ≠ live status).
- WebPAC scraping works today; BiblioCommons JSON (once found) is cleaner + cross-library.
- Availability is the killer feature: "can I pick this up at Fremont today?"
- Keep output stable JSON so agent tooling doesn't churn on backend changes.
