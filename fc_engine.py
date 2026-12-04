#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""মাঠ আদায় ও রিপোর্ট — পাইথন সার্ভার (শুধু স্ট্যান্ডার্ড লাইব্রেরি, কিছু ইনস্টল করতে হয় না)

চালানো:   python app.py            (Windows: run.bat  |  Termux/Linux: sh start.sh)
PIN সহ:   python app.py --pin 1234
"""
import argparse, csv, hmac, io, json, os, re, socket, threading, time, zipfile
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from xml.etree import ElementTree as ET

BASE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(BASE, 'data')
DBF = os.path.join(DATA, 'members.json')
NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
RID = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
LOCK = threading.Lock()
MEMBERS = {}          # সদস্য কোড -> সদস্য
INDEX = []            # (সদস্য, সব-লেখা, পুরনো-কোড-লেখা, টাইটেল-লেখা)
META = {'updated': ''}
PIN = ''
BN = str.maketrans('০১২৩৪৫৬৭৮৯', '0123456789')


def cell(v):
    return '' if v is None else str(v).strip()


# ---------------------------------------------------------------- এক্সেল পড়া
def num_text(v):
    if re.search(r'[eE]', v):
        try:
            d = format(Decimal(v), 'f')
            return d.rstrip('0').rstrip('.') if '.' in d else d
        except Exception:
            return v
    return re.sub(r'^(-?\d+)\.0+$', r'\1', v)


def colnum(ref):
    n = 0
    for ch in re.match(r'[A-Z]+', ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(raw):
    """প্রথম শিটের সব সারি (তালিকার তালিকা)। বড় ফাইলেও কাজ করে।"""
    z = zipfile.ZipFile(io.BytesIO(raw))
    names = set(z.namelist())
    ss = []
    if 'xl/sharedStrings.xml' in names:
        for _, el in ET.iterparse(z.open('xl/sharedStrings.xml')):
            if el.tag == NS + 'si':
                ss.append(''.join(t.text or '' for t in el.iter(NS + 't')))
                el.clear()
    path = 'xl/worksheets/sheet1.xml'
    try:
        rid = ET.fromstring(z.read('xl/workbook.xml')).find(NS + 'sheets')[0].get(RID)
        for r in ET.fromstring(z.read('xl/_rels/workbook.xml.rels')):
            if r.get('Id') == rid:
                t = r.get('Target')
                p = t.lstrip('/') if t.startswith('/') else 'xl/' + t
                if p in names:
                    path = p
    except Exception:
        pass
    rows = []
    for _, el in ET.iterparse(z.open(path)):
        if el.tag == NS + 'row':
            cur = {}
            for c in el.iter(NS + 'c'):
                v, t = c.find(NS + 'v'), c.get('t')
                if t == 'inlineStr':
                    val = ''.join(x.text or '' for x in c.iter(NS + 't'))
                elif v is None or v.text is None:
                    continue
                elif t == 's':
                    val = ss[int(v.text)]
                elif t in ('str', 'e', 'b'):
                    val = v.text
                else:
                    val = num_text(v.text)
                cur[colnum(c.get('r'))] = val
            if cur:
                rows.append([cur.get(i, '') for i in range(max(cur) + 1)])
            el.clear()
    return rows


# ---------------------------------------------------------------- মেলানো
def new_member(mc):
    return {'sc': '', 'sn': '', 'mc': mc, 'name': '', 'at': '', 'fn': '', 'mn': '', 'nid': '',
            'mob': '', 'nc': '', 'om': '', 'ac': []}


def fix_mobile(b):
    if re.fullmatch(r'1\d{9}', b):
        b = '0' + b
    return '' if re.fullmatch(r'0*', b) else b


def ac_kind(no, typ, cl):
    t = typ.lower()
    if no[:1] == '1':
        return 'loan'
    if no[:1] == '5':
        return 'spec' if 'special' in t else 'gen' if re.match(r'savings account', t) else ''
    if cl:
        return 'loan'
    return 'spec' if 'special' in t else 'gen' if 'saving' in t else 'loan' if ('mfs' in t or 'loan' in t) else ''


MEMX = {}   # পুরনো কোড (CBS/MFS) -> সদস্য রিপোর্টের তথ্য
SAM = {}    # সমিতি কোড -> সমিতির নাম ইত্যাদি


def good_nid(n):
    return bool(re.fullmatch(r'\d{10,}', n))


def ingest(recs, kind):
    if kind == 'mem2':      # সদস্য রিপোর্ট: নতুন কোড নেই, পুরনো কোড দিয়ে জোড়া লাগে
        for r in recs:
            rec = {'name': cell(r.get('Member Name')), 'nid': cell(r.get('NID No')), 'fn': cell(r.get('Father Name')),
                   'mn': cell(r.get('Mother Name')), 'mob': fix_mobile(cell(r.get('Mobile No')))}
            for k in (cell(r.get('Old Member Code CBS')), cell(r.get('Old Member Code MFS'))):
                if k:
                    o = MEMX.get(k)
                    if o is None or (not good_nid(o['nid']) and good_nid(rec['nid'])):
                        MEMX[k] = rec
        return
    if kind == 'sam':
        for r in recs:
            c = cell(r.get('Samitee Code'))
            if c:
                SAM[c] = {'n': cell(r.get('Samitee Name')), 'o': cell(r.get('Old Samitee Code')), 'v': cell(r.get('Village Name'))}
        return
    for r in recs:
        mc = re.sub(r'^0+(?=\d)', '', cell(r.get('Member Code')))
        if not mc:
            continue
        m = MEMBERS.get(mc)
        if m is None:
            m = MEMBERS[mc] = new_member(mc)
        m['sc'] = cell(r.get('Samitee Code')) or m['sc']
        if kind == 'mem':
            m['name'] = cell(r.get('Member Name')) or m['name']
            m['nid'] = cell(r.get('NID No'))
            m['nc'] = cell(r.get('Old Member Code'))
            m['fn'] = cell(r.get('Father Name'))
            m['mn'] = cell(r.get('Mother Name'))
            b = fix_mobile(cell(r.get('Mobile No')))
            if b:
                m['mob'] = b
        else:
            st = cell(r.get('A/C Status')).upper()
            if st == 'CLS' or cell(r.get('Close Date')):
                continue            # বন্ধ হিসাব বাদ; ACT/DMT/INO/DEF সব থাকবে
            m['sn'] = cell(r.get('Samitee Name')) or m['sn']
            t = cell(r.get('Ac Title'))
            if t and t not in m['at'].split(' | '):
                m['at'] = m['at'] + ' | ' + t if m['at'] else t
            if not m['name']:
                m['name'] = (cell(r.get('First Name')) + ' ' + cell(r.get('Last Name'))).strip()
            if not m['mob']:
                m['mob'] = fix_mobile(cell(r.get('Mobile No')))
            oc = cell(r.get('Old Member Code')) or cell(r.get('Old Member Code Cbs'))
            om = cell(r.get('Old MFS')) or cell(r.get('Old Member Code Mfs'))
            if not m['nc'] and oc:
                m['nc'] = oc
            if not m['om'] and om:
                m['om'] = om
            no = cell(r.get('Ac No'))
            if no:
                typ = cell(r.get('A/C Type'))
                old = cell(r.get('Old Ac No'))
                e = next((a for a in m['ac'] if a['no'] == no), None)
                if e:
                    e['o'] = e['o'] or old
                else:
                    m['ac'].append({'no': no, 'k': ac_kind(no, typ, cell(r.get('CL Status'))), 't': typ, 'o': old,
                                    's': st if st and st != 'ACT' else ''})


def link():
    """সদস্য রিপোর্ট <-> হিসাব রিপোর্ট (পুরনো কোড), সমিতি তালিকা <-> সমিতি কোড। (মিলেছে, মোট) ফেরত দেয়"""
    used = set()
    key = lambda x: (x['name'], x['nid'], x['fn'], x['mn'])
    for m in MEMBERS.values():
        x = MEMX.get(m['nc']) or MEMX.get(m['om'])
        if x:
            used.add(key(x))
            m['name'] = x['name'] or m['name']
            m['nid'], m['fn'], m['mn'] = x['nid'], x['fn'], x['mn']
            if x['mob']:
                m['mob'] = x['mob']
        s = SAM.get(m['sc'])
        if s and s['n']:
            m['sn'] = s['n']
    return len(used), len({key(v) for v in MEMX.values()})


def dir_rows(a):
    """বড় A-C_Details ফাইল: দুই-সারির হেডার"""
    g, c = [], ''
    for x in a[0]:
        if cell(x):
            c = cell(x)
        g.append(c)
    h = [cell(x) for x in a[1]]

    def col(gr, sb):
        for i, x in enumerate(h):
            if x == sb and (not gr or (i < len(g) and g[i] == gr)):
                return i
        return -1

    I = dict(sc=col('Samitee Code', 'New'), mc=col('Member Code', 'New'), oc=col('Member Code', 'Old'),
             nm=col('', 'Customer Name'), mob=col('', 'Mobile No'), sn=col('', 'New Samitee Name'),
             an=col('Account Number', 'New'), oa=col('Account Number', 'Old'), om=col('', 'Old MFS'),
             at=col('', 'Account Title'), ty=col('', 'Account Type'), st=col('', 'Account Status'))

    def at(r, k):
        i = I[k]
        return r[i] if 0 <= i < len(r) else ''

    out = []
    for r in a[2:]:
        if cell(at(r, 'mc')) and cell(at(r, 'an')):
            out.append({'Member Code': at(r, 'mc'), 'Samitee Code': at(r, 'sc'), 'Samitee Name': at(r, 'sn'),
                        'First Name': at(r, 'nm'), 'Last Name': '', 'Old Member Code': at(r, 'oc'),
                        'Old MFS': at(r, 'om'), 'Old Ac No': at(r, 'oa'), 'Mobile No': at(r, 'mob'),
                        'Ac No': at(r, 'an'), 'Ac Title': at(r, 'at'), 'A/C Type': at(r, 'ty'),
                        'A/C Status': at(r, 'st')})
    return out


def read_any(name, raw):
    if name.lower().endswith('.csv'):
        return list(csv.reader(io.StringIO(raw.decode('utf-8-sig', errors='replace'))))
    if raw[:2] == b'PK':
        return read_xlsx(raw)
    raise ValueError('শুধু .xlsx বা .csv ফাইল দিন (পুরনো .xls নয়)')


def parse_file(name, raw):
    """ফাইল পড়ে (ধরন, সারি-তালিকা, শাখা/জেলা) ফেরত দেয়"""
    rows = read_any(name, raw)
    if len(rows) < 2:
        raise ValueError('ফাইলে কোনো ডেটা নেই')
    h2 = [cell(x) for x in rows[1]]
    place = {}
    if 'Account Type' in h2 and 'Customer Name' in h2:
        return 'ac', dir_rows(rows), place
    h = [cell(x) for x in rows[0]]
    recs = [{h[i]: r[i] for i in range(min(len(h), len(r))) if h[i]}
            for r in rows[1:] if any(cell(c) for c in r)]
    if 'Ac No' in h and 'A/C Type' in h:
        kind = 'ac'
    elif 'Member Code' in h and ('NID No' in h or 'Mobile No' in h):
        kind = 'mem'
    elif 'Old Member Code CBS' in h and 'Member Name' in h:
        kind = 'mem2'
    elif 'Samitee Code' in h and 'Old Samitee Code' in h:
        kind = 'sam'
    else:
        raise ValueError('ফাইলের ধরন চেনা যায়নি (Member Code / Ac No কলাম নেই)')
    if recs:
        d = cell(recs[0].get('District Name'))
        p = re.split(r'\s{2,}', cell(recs[0].get('Branch Name')))
        if p[0]:
            place['br'] = p[0].title()
        if d or len(p) > 1:
            place['dist'] = (d or p[1]).title()
    return kind, recs, place


def handle_upload(name, raw, fresh):
    kind, recs, place = parse_file(name, raw)
    with LOCK:
        if fresh:
            MEMBERS.clear()
            MEMX.clear()
            SAM.clear()
        ingest(recs, kind)
        link()
        rebuild()
        save()
    return kind, len(recs), place


# ---------------------------------------------------------------- সংরক্ষণ ও সার্চ
def rebuild():
    INDEX.clear()
    for m in MEMBERS.values():
        olds = [a['o'] for a in m['ac']]
        allt = ' '.join(x for x in [m['name'], m['at'], m['nid'], m['mob'], m['mc'], m['nc'], m['om'],
                                    *[a['no'] for a in m['ac']], *olds] if x).lower()
        oldt = ' '.join(x for x in [m['nc'], m['om'], *olds] if x).lower()
        INDEX.append((m, allt, oldt, (m['at'] + ' ' + m['name']).lower()))


def save():
    os.makedirs(DATA, exist_ok=True)
    META['updated'] = time.strftime('%Y-%m-%d %H:%M')
    tmp = DBF + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump({'meta': META, 'members': list(MEMBERS.values()), 'memx': MEMX, 'sam': SAM}, f, ensure_ascii=False)
    os.replace(tmp, DBF)


def load():
    if os.path.exists(DBF):
        with open(DBF, encoding='utf-8') as f:
            d = json.load(f)
        META.update(d.get('meta', {}))
        for m in d.get('members', []):
            MEMBERS[m['mc']] = m
        MEMX.update(d.get('memx', {}))
        SAM.update(d.get('sam', {}))
    rebuild()


def search(k, q):
    q = q.translate(BN).strip().lower()
    if not q:
        return [], 0
    hits = []
    for m, allt, oldt, tt in INDEX:
        t = allt if k == 'all' else oldt if k == 'nc' else tt if k == 'at' else (m['mob'] if k == 'mob' else m['nid']).lower()
        if q in t:
            hits.append(m)

    def exact(m):
        keys = [m['mc'], m['nid'], m['mob'], m['nc'], m['om'], *[a['no'] for a in m['ac']], *[a['o'] for a in m['ac']]]
        return q in [x.lower() for x in keys if x]

    hits.sort(key=lambda m: not exact(m))
    return hits[:8], len(hits)


def status():
    ms = list(MEMBERS.values())
    return {'members': len(ms), 'accounts': sum(len(m['ac']) for m in ms),
            'with_nid': sum(1 for m in ms if m['nid'] or m['fn'] or m['mn']), 'updated': META.get('updated', '')}


# ---------------------------------------------------------------- HTTP
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def out(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(b)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(b)

    def ok(self):
        if PIN and not hmac.compare_digest(self.headers.get('X-PIN', ''), PIN):
            self.out({'error': 'PIN ভুল বা নেই'}, 401)
            return False
        return True

    def do_GET(self):
        u = urlparse(self.path)
        if u.path in ('/', '/index.html'):
            try:
                with open(os.path.join(BASE, 'static', 'index.html'), 'rb') as f:
                    b = f.read()
            except OSError:
                self.out({'error': 'static/index.html missing - extract the whole ZIP first'}, 500)
                return
            self.send_response(200)
            self.send_header('Content-Type', 'text/html; charset=utf-8')
            self.send_header('Content-Length', str(len(b)))
            self.send_header('Cache-Control', 'no-cache')
            self.end_headers()
            self.wfile.write(b)
        elif u.path == '/api/status' and self.ok():
            self.out(status())
        elif u.path == '/api/search' and self.ok():
            qs = parse_qs(u.query)
            items, total = search(qs.get('k', ['all'])[0], qs.get('q', [''])[0])
            self.out({'items': items, 'total': total})
        elif u.path.startswith('/api/'):
            pass
        else:
            self.out({'error': 'পাওয়া যায়নি'}, 404)

    def do_POST(self):
        u = urlparse(self.path)
        if not self.ok():
            return
        try:
            if u.path == '/api/upload':
                qs = parse_qs(u.query)
                n = int(self.headers.get('Content-Length', 0))
                if n > 300 * 1024 * 1024:
                    raise ValueError('ফাইল অনেক বড়')
                kind, rows, place = handle_upload(qs.get('name', ['f.xlsx'])[0], self.rfile.read(n), qs.get('fresh', ['0'])[0] == '1')
                self.out(dict(status(), kind=kind, rows=rows, place=place))
            elif u.path == '/api/reset':
                with LOCK:
                    MEMBERS.clear()
                    rebuild()
                    save()
                self.out(status())
            else:
                self.out({'error': 'পাওয়া যায়নি'}, 404)
        except Exception as e:
            self.out({'error': str(e) or 'ফাইলটি পড়া যায়নি'}, 400)


def lan_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('10.255.255.255', 1))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        ips.update(socket.gethostbyname_ex(socket.gethostname())[2])
    except Exception:
        pass
    return sorted(i for i in ips if not i.startswith('127.'))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--port', type=int, default=8000)
    ap.add_argument('--pin', default=os.environ.get('FC_PIN', ''))
    a = ap.parse_args()
    PIN = a.pin
    if not os.path.exists(os.path.join(BASE, 'static', 'index.html')):
        print('\n  ERROR: static\\index.html was not found.')
        print('  You started the program from INSIDE the ZIP file.')
        print('  Fix: right-click the ZIP > Extract All... > open the extracted')
        print('  folder (field_collection_server) > double-click run.bat\n')
        input('  Press Enter to close...')
        raise SystemExit(1)
    load()
    srv = ThreadingHTTPServer(('0.0.0.0', a.port), H)
    print('\n  Field Collection Server is running')
    print('  This device  : http://localhost:%d' % a.port)
    for ip in lan_ips():
        print('  Other phones : http://%s:%d   (same Wi-Fi only)' % (ip, a.port))
    print('  PIN          : %s' % (PIN or 'none'))
    print('  Members      : %d loaded' % len(MEMBERS))
    print('  Press Ctrl+C to stop\n')
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped')
