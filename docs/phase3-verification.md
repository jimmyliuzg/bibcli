# Phase 3 — Verify Against AC Reality

**Date:** 2026-08-08
**Result:** ✅ all thread ground-truth facts reproduced; all status paths rendered

## Ground truth vs CLI output

| Fact (from Hermes thread `20260808_131054`) | CLI output | Match |
|---|---|---|
| "The Manager's Path" @ Fremont: checked out, due **Aug 18** | `bibcli status S163C2272584` → FRM `Checked out`, due `2026-08-18` | ✅ |
| Castro Valley copy due Aug 25 | FRM/CSV/DUB/NWK copies w/ due dates (Aug 17–25) | ✅ |
| eAudiobook via OverDrive | manifestation `S163C2475461` → `digital: ["OVERDRIVE_LISTEN"]`, `holdings` w/ OverDrive URI | ✅ |
| WebPAC call# `658.3044 FOURNIER` | `call_number: "658.3044 FOURNIER"` | ✅ |

## Search paths

| Query | Result | Notes |
|---|---|---|
| `9781491973899` (ISBN, smart) | 1 → "The Manager's Path" | ISBN lookup works |
| `camille fournier` (smart) | 1 → "The Manager's Path" | author search works |
| `fournier, camille` (searchType=author) | 1 → exact | |
| `dune` (smart) | 106, formats BK/DVD/GRAPHIC_NOVEL | multi-format, realistic |
| `atomic habits` (smart) | 6, exact match #1 | transliterated non-EN editions also ranked |

## Status codes observed (real catalog)

| `libraryStatus` | Meaning | due |
|---|---|---|
| `Checked out` | on loan | populated (real, incl. stale `2025-02-19` — catalog quirk) |
| `ON HOLDSHELF` | held for patron, not counted as available | null |
| `CHECK SHELF` | available now | null |

`global=AVAILABLE 4/7` path verified on "Dune" (Fremont copy CHECK SHELF → pick up today). `UNAVAILABLE` path verified on Atomic Habits (38 copies, 0 avail, 18 held).

## Known quirks (not CLI bugs — upstream data/behavior)

1. **Smart-search noise at rank ≥2**: "the manager's path" → #1 correct, #2 "HBR Guide to Changing your Career" (unrelated). "thinking fast and slow" → #2 "Bright Kids Who Can't Keep up". BiblioCommons fuzzy matching; exact match always ranks #1. `searchType=title` returns exactly 1 for title queries (cleaner). **Recommendation: default `smart` for recall; use `--search-type title` for precision.** Agent skill should say "first result is usually the match."
2. **Transliterated editions**: "atomic habits" includes "Aṭāmik hābiṭs" (Arabic transliteration). Harmless but noisy; filter by format/`super_formats` if needed.
3. **Stale due dates**: some copies show `2025-02-19` (a year+ old) — catalog data, possibly claimed-returned/lost items.
4. **`ON HOLDSHELF` copies excluded from `available`** — BiblioCommons counts them as held, even though physically on shelf. Faithful reproduction.
5. **Branch facet `f_STATUS=FRM`** = "available at Fremont" (only titles with ≥1 CHECK SHELF copy there). Not a location filter for all items.

## Conclusion

CLI is a faithful, verified mirror of BiblioCommons/AC Library catalog. Reproduces the thread's manual browser result exactly via the public JSON API. Ready for Phase 4 (agent skill).
