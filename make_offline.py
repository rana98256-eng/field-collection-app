#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build a ready-to-use offline app: the Excel data is embedded inside the HTML file.

Put the Excel files in the 'excel' folder, then run:   python make_offline.py
Result: output/field_collection_offline.html  (copy this ONE file to phones)

Options (all optional):
  --samitee 125475,125476      only members of these samitee codes (one file per collector)
  --collector "Name" --designation "Title" --id "E-445"   pre-fill collector details
  --bank "Name" --branch "Katiadi" --district "Kishoreganj"
  --out output/rana.html       output file name
"""
import argparse, glob, json, os, sys, time
import fc_engine as E

HERE = os.path.dirname(os.path.abspath(__file__))


def render(members, u):
    """Return the full offline HTML with the given members/defaults embedded."""
    data = json.dumps({'v': time.strftime('%Y%m%d%H%M%S'), 'm': members, 'u': u},
                      ensure_ascii=False, separators=(',', ':'))
    data = data.replace('<', '\\u003c').replace('\u2028', '\\u2028').replace('\u2029', '\\u2029')
    path = next((os.path.join(HERE, n) for n in ('field_collection_offline.html', 'index.html')
                 if os.path.exists(os.path.join(HERE, n))), None)
    if not path:
        return None
    tpl = open(path, encoding='utf-8').read()
    mark = 'window.EMBED=null;/*EMBED_DATA*/'
    if tpl.count(mark) != 1:
        return None
    return tpl.replace(mark, 'window.EMBED=' + data + ';')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--excel', default=os.path.join(HERE, 'excel'))
    ap.add_argument('--out', default=os.path.join(HERE, 'output', 'field_collection_offline.html'))
    ap.add_argument('--samitee', default='')
    for k in ('bank', 'branch', 'district', 'collector', 'designation', 'id'):
        ap.add_argument('--' + k, default='')
    a = ap.parse_args()

    files = sorted(glob.glob(os.path.join(a.excel, '*.xlsx')) + glob.glob(os.path.join(a.excel, '*.csv')))
    if not files:
        print('\n  No Excel files found in: %s\n  Copy the 3 Excel files there and run again.\n' % a.excel)
        return 1
    place = {}
    for p in files:
        try:
            kind, recs, pl = E.parse_file(os.path.basename(p), open(p, 'rb').read())
        except Exception as e:
            print('  SKIPPED %s : %s' % (os.path.basename(p), e))
            continue
        E.ingest(recs, kind)
        place.update(pl)
        print('  OK  %-60s %6d rows (%s)' % (os.path.basename(p)[:60], len(recs), kind))

    used, total = E.link()
    if total:
        print('  Member report: %d of %d people matched to accounts' % (used, total))
    members = list(E.MEMBERS.values())
    if a.samitee:
        keep = {x.strip() for x in a.samitee.split(',') if x.strip()}
        members = [m for m in members if m['sc'] in keep]
    if not members:
        print('\n  No members found (check the samitee codes).\n')
        return 1

    u = {'bank': a.bank, 'br': a.branch or place.get('br', ''), 'dist': a.district or place.get('dist', ''),
         'name': a.collector, 'des': a.designation, 'id': a.id}
    u = {k: v for k, v in u.items() if v}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    html = render(members, u)
    if html is None:
        print('  ERROR: template marker not found')
        return 1
    with open(a.out, 'w', encoding='utf-8') as f:
        f.write(html)
    acc = sum(len(m['ac']) for m in members)
    print('\n  DONE: %d members, %d accounts' % (len(members), acc))
    print('  File: %s  (%.1f MB)' % (a.out, os.path.getsize(a.out) / 1048576))
    print('  Copy this single file to the phones and open it with Chrome.\n')
    return 0


if __name__ == '__main__':
    code = main()
    if os.name == 'nt' and sys.stdin.isatty() and not any(x.startswith('--') for x in sys.argv[1:]):
        input('  Press Enter to close...')
    sys.exit(code)
