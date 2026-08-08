#!/usr/bin/env bash
set -euo pipefail

BIN="${BIB_CLI:-./bibcli}"

echo "== branches =="
"$BIN" branches --lib aclibrary | python3 -c "
import json,sys
d=json.load(sys.stdin)
frm=[b for b in d['branches'] if b['code']=='FRM']
assert frm and frm[0]['name']=='Fremont', frm
print('ok:', len(d['branches']), 'branches')
"

echo "== search =="
"$BIN" search "the manager's path" --lib aclibrary | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['count']>=1
r=d['results'][0]
assert r['record_id'].startswith('S'), r
assert 'availability' in r and 'copies' in r['availability']
print('ok:', r['title'], '|', r['record_id'], '|', r['availability']['status'])
"

echo "== status =="
"$BIN" status S163C2272584 --lib aclibrary | python3 -c "
import json,sys
a=json.load(sys.stdin)['availability']
frm=[c for c in a['copies'] if c['code']=='FRM']
assert frm, 'no fremont copy'
print('ok: fremont =', frm[0]['status'], 'due', frm[0]['due'])
"

echo "== branch facet (available at fremont) =="
"$BIN" search dune --lib aclibrary --branch fremont | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['branch']=='FRM'
assert d['count']>=1
print('ok:', d['count'], 'results, branch facet FRM')
"

echo "== sfpl cross-library =="
"$BIN" search dune --lib sfpl --size 1 | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['library']=='sfpl'
print('ok: sfpl', d['count'], 'results,', d['results'][0]['title'])
"

echo "ALL SMOKE TESTS PASSED"
