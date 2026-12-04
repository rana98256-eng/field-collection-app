#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Master system: load the Excel files, add collectors, choose their samitees, build one pack per collector.

Run:  python master.py      (Windows: double-click master.bat)  -> your browser opens by itself.
Only this computer can open it (it listens on 127.0.0.1).
"""
import argparse, glob, json, os, re, subprocess, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import fc_engine as E
import make_offline as M

HERE = os.path.dirname(os.path.abspath(__file__))
EXCEL = os.path.join(HERE, 'excel')
OUT = os.path.join(HERE, 'output')
CFG = os.path.join(E.DATA, 'master.json')
PLACE = {}


def read_cfg():
    try:
        with open(CFG, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {'office': {'bank': '', 'br': '', 'dist': ''}, 'collectors': []}


def write_cfg(cfg):
    os.makedirs(E.DATA, exist_ok=True)
    clean = {'office': {k: str(cfg.get('office', {}).get(k, '')).strip() for k in ('bank', 'br', 'dist')},
             'collectors': [{'name': str(c.get('name', '')).strip(), 'des': str(c.get('des', '')).strip(),
                             'id': str(c.get('id', '')).strip(), 'sc': [str(x) for x in c.get('sc', [])]}
                            for c in cfg.get('collectors', [])]}
    with open(CFG, 'w', encoding='utf-8') as f:
        json.dump(clean, f, ensure_ascii=False)
    return clean


def samitees():
    d = {}
    for m in E.MEMBERS.values():
        x = d.setdefault(m['sc'], {'sc': m['sc'], 'sn': '', 'o': E.SAM.get(m['sc'], {}).get('o', ''), 'n': 0, 'a': 0})
        x['n'] += 1
        x['a'] += len(m['ac'])
        x['sn'] = x['sn'] or m['sn']
    return sorted(d.values(), key=lambda x: x['sc'])


def state():
    cfg = read_cfg()
    if not cfg['office']['br'] and PLACE.get('br'):
        cfg['office']['br'] = PLACE['br']
    if not cfg['office']['dist'] and PLACE.get('dist'):
        cfg['office']['dist'] = PLACE['dist']
    st = E.status()
    return {'members': st['members'], 'accounts': st['accounts'], 'with_nid': st['with_nid'],
            'samitees': samitees(), 'office': cfg['office'], 'collectors': cfg['collectors']}


def scan():
    files = sorted(glob.glob(os.path.join(EXCEL, '*.xlsx')) + glob.glob(os.path.join(EXCEL, '*.csv')))
    if not files:
        raise ValueError('excel ফোল্ডারে কোনো এক্সেল ফাইল নেই')
    first = True
    for p in files:
        with open(p, 'rb') as f:
            _, _, pl = E.handle_upload(os.path.basename(p), f.read(), first)
        PLACE.update(pl)
        first = False
    return len(files)


def slug(t, i):
    s = re.sub(r'[^A-Za-z0-9]+', '-', t).strip('-')
    return '%02d-%s' % (i, s or 'collector')


def build(cfg, which):
    cfg = write_cfg(cfg)
    o = cfg['office']
    base = {k: v for k, v in {'bank': o['bank'], 'br': o['br'] or PLACE.get('br', ''),
                              'dist': o['dist'] or PLACE.get('dist', '')}.items() if v}
    os.makedirs(OUT, exist_ok=True)
    jobs = []
    if which == 'master':
        jobs.append(('সব সদস্য (মাস্টার)', list(E.MEMBERS.values()), dict(base), '00-master-all'))
    else:
        for i, c in enumerate(cfg['collectors']):
            if which != 'all' and which != i:
                continue
            keep = set(c['sc'])
            u = dict(base)
            for k in ('name', 'des', 'id'):
                if c[k]:
                    u[k] = c[k]
            jobs.append((c['name'] or ('আদায়কারী %d' % (i + 1)), [m for m in E.MEMBERS.values() if m['sc'] in keep],
                         u, slug(c['name'] or c['id'], i + 1)))
    res = []
    for label, members, u, fn in jobs:
        if not members:
            res.append({'label': label, 'error': 'কোনো সমিতি বাছা হয়নি, তাই প্যাক হয়নি'})
            continue
        html = M.render(members, u)
        if html is None:
            raise ValueError('অ্যাপের মূল ফাইল (index.html / field_collection_offline.html) পাওয়া যায়নি')
        fn += '.html'
        with open(os.path.join(OUT, fn), 'w', encoding='utf-8') as f:
            f.write(html)
        res.append({'label': label, 'file': fn, 'members': len(members),
                    'accounts': sum(len(m['ac']) for m in members), 'mb': round(len(html.encode('utf-8')) / 1048576, 1)})
    return res


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, b, ctype, code=200, extra=None):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(b)

    def out(self, obj, code=200):
        self.send(json.dumps(obj, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8', code)

    def body(self):
        return self.rfile.read(int(self.headers.get('Content-Length', 0)))

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ('/', '/index.html'):
            with open(os.path.join(HERE, 'master.html'), 'rb') as f:
                self.send(f.read(), 'text/html; charset=utf-8')
        elif u.path == '/api/state':
            self.out(state())
        elif u.path.startswith('/pack/'):
            fn = os.path.basename(u.path[6:])
            p = os.path.join(OUT, fn)
            if not os.path.isfile(p):
                return self.out({'error': 'ফাইল নেই'}, 404)
            with open(p, 'rb') as f:
                self.send(f.read(), 'text/html; charset=utf-8',
                          extra={'Content-Disposition': 'attachment; filename="%s"' % fn})
        else:
            self.out({'error': 'পাওয়া যায়নি'}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        try:
            if u.path == '/api/upload':
                qs = parse_qs(u.query)
                _, _, pl = E.handle_upload(qs.get('name', ['f.xlsx'])[0], self.body(), qs.get('fresh', ['0'])[0] == '1')
                PLACE.update(pl)
                self.out(state())
            elif u.path == '/api/scan':
                scan()
                self.out(state())
            elif u.path == '/api/save':
                write_cfg(json.loads(self.body() or b'{}'))
                self.out({'ok': True})
            elif u.path == '/api/build':
                d = json.loads(self.body() or b'{}')
                self.out({'packs': build(d.get('cfg', {}), d.get('which', 'all'))})
            elif u.path == '/api/open':
                os.makedirs(OUT, exist_ok=True)
                if os.name == 'nt':
                    os.startfile(OUT)
                elif sys.platform == 'darwin':
                    subprocess.Popen(['open', OUT])
                else:
                    subprocess.Popen(['xdg-open', OUT])
                self.out({'ok': True})
            else:
                self.out({'error': 'পাওয়া যায়নি'}, 404)
        except Exception as e:
            self.out({'error': str(e) or 'ত্রুটি'}, 400)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8100)
    ap.add_argument('--excel', default=EXCEL)
    ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args()
    EXCEL = a.excel
    E.load()
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), H)
    url = 'http://localhost:%d' % a.port
    print('\n  Master system is running: %s' % url)
    print('  (the browser opens automatically; keep this window open; Ctrl+C to stop)\n')
    if not a.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\n  Stopped')
