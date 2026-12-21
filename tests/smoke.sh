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

echo "== sfpl cross-library (including global --lib before subcommand) =="
"$BIN" --lib sfpl search dune --size 1 | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['library']=='sfpl', d
assert 'availability' in d['results'][0] and 'error' not in d['results'][0]['availability'], d['results'][0]
print('ok: sfpl', d['count'], 'results,', d['results'][0]['title'])
"

echo "== cpl gateway slug (chipublib) availability =="
"$BIN" search dune --lib cpl --size 1 | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['library']=='cpl', d
av=d['results'][0]['availability']
assert 'error' not in av and av.get('status') is not None, av
print('ok: cpl availability', av['status'], f\"{av.get('available')}/{av.get('total')}\")
"

echo "== all bundled libraries reachable =="
for lib in aclibrary acl bpl christchurch cpl epl sfpl; do
    "$BIN" search dune --lib "$lib" --size 1 --no-availability | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['library']=='$lib'
assert d['pagination']['count'] >= 1
print('ok: $lib', d['pagination']['count'], 'results')
"
done

echo "== pagination (page 2 differs) =="
p1=$("$BIN" search dune --lib aclibrary --size 5 --no-availability | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['pagination']['page']==1 and len(d['results'])==5
print(d['pagination']['pages'], d['results'][0]['record_id'])
")
p2=$("$BIN" search dune --lib aclibrary --size 5 --page 2 --no-availability | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['pagination']['page']==2
print(d['results'][0]['record_id'])
")
first=$(echo "$p1" | cut -d' ' -f2)
pages=$(echo "$p1" | cut -d' ' -f1)
[ "$first" != "$p2" ] && [ "$pages" -ge 2 ]
echo "ok: page 2 of $pages, different first result"

echo "== format filter =="
"$BIN" search dune --lib aclibrary --format ebook --no-availability | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['format']=='EBOOK'
assert d['pagination']['count'] >= 1
fmts=set(r['format'] for r in d['results'])
assert fmts <= {'EBOOK'}, fmts
print('ok:', d['pagination']['count'], 'ebooks')
"

echo "== manifestations, sort, and facets =="
"$BIN" search dune --lib aclibrary --size 2 --no-availability --sort published_date --language english --audience adult --available online | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['sort']=='published_date' and d['language']=='eng' and d['audience']=='adult' and d['available']=='online', d
assert d['count'] >= 1 and d['results'][0]['manifestations'], d['results']
print('ok:', d['count'], 'online adult eng results, first has', len(d['results'][0]['manifestations']), 'manifestations')
"

echo "== multi-library search fan-out =="
"$BIN" search "the manager's path" --lib aclibrary,sfpl --size 1 | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['libraries']==['aclibrary','sfpl'], d
assert len(d['summary'])==2 and set(d['results_by_library'])=={'aclibrary','sfpl'}, d
print('ok: multi-lib summary ->', [(s['library'], s.get('status'), s.get('available'), s.get('holds_per_copy')) for s in d['summary']])
"

echo "== details (full record) =="
"$BIN" details S163C2272584 --lib aclibrary | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['count']==1
det=d['details']['S163C2272584']
assert 'Manager' in det['title'], det
assert det['description'] and len(det['description'])>50
assert det['subjects'] and det['isbns']
print('ok:', det['title'], '| desc', len(det['description']), 'chars |', len(det['subjects']), 'subjects')
"

echo "== details multi-id =="
"$BIN" details S163C2272584,S163C2475461 --lib aclibrary | python3 -c "
import json,sys
d=json.load(sys.stdin)
assert d['count']==2 and set(d['details'])=={'S163C2272584','S163C2475461'}
assert 'ELECTRONIC_FORMATS' in d['details']['S163C2475461']['super_formats']
print('ok: 2 records, digital manifestation', d['details']['S163C2475461']['format'], '/', d['details']['S163C2475461']['super_formats'])
"

echo "== digital provider links =="
"$BIN" status S163C2475461 --lib aclibrary | python3 -c "
import json,sys
a=json.load(sys.stdin)['availability']
assert 'OVERDRIVE_LISTEN' in a['digital'], a
assert a['digital_links'] and any('overdrive.com' in l['url'] for l in a['digital_links']), a['digital_links']
print('ok:', a['digital_links'][0]['url'])
"

echo "== version =="
"$BIN" --version | grep -qE '^bibcli [0-9]+\.[0-9]+' && echo "ok: $("$BIN" --version)"

echo "ALL SMOKE TESTS PASSED"
