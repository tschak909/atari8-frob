#!/usr/bin/env python3
"""Stock for every assembled BOM line at JLCPCB (its own parts-library search API, the one jlcpcb.com/parts uses) and
at LCSC (wmsc.lcsc.com product detail), against the quantity for 5 boards; writes docs/sourcing.md and keeps the raw
answers in analysis/sourcing-<date>.json.

Usage: python3 tools/audit/sourcing.py
"""
import csv, datetime, json, os, sys, time, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__))
PRJ = os.path.dirname(os.path.dirname(HERE))
BOARDS = 5
UA = {'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/126 Safari/537.36'}


def jlc(code):
    body = json.dumps({'keyword': code, 'currentPage': 1, 'pageSize': 25, 'searchSource': 'search'}).encode()
    req = urllib.request.Request('https://jlcpcb.com/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList',
                                 data=body, headers=dict(UA, **{'Content-Type': 'application/json',
                                                                'Origin': 'https://jlcpcb.com',
                                                                'Referer': 'https://jlcpcb.com/parts'}))
    data = json.load(urllib.request.urlopen(req, timeout=30))
    for p in ((data.get('data') or {}).get('componentPageInfo') or {}).get('list') or []:
        if p.get('componentCode') == code:
            return {'stock': p.get('stockCount'), 'type': p.get('componentLibraryType'), 'model': p.get('componentModelEn')}
    return {'stock': None, 'type': None, 'model': None}


def lcsc(code):
    req = urllib.request.Request('https://wmsc.lcsc.com/ftps/wm/product/detail?productCode=' + code, headers=UA)
    d = json.load(urllib.request.urlopen(req, timeout=30)).get('result') or {}
    return {'stock': d.get('stockNumber'), 'model': d.get('productModel')}


def main():
    rows = list(csv.DictReader(open(os.path.join(PRJ, 'exports', 'jlcpcb', 'BOM-JLCPCB.csv'))))
    out, raw, short = [], {}, []
    for r in rows:
        code = r['LCSC Part #']
        qty = len(r['Designator'].split(',')) * BOARDS
        j, l = jlc(code), lcsc(code)
        raw[code] = {'jlc': j, 'lcsc': l}
        ok = (j['stock'] or 0) >= qty + max(5, qty // 10)
        if not ok:
            short.append(code)
        out.append((r['Designator'], r['Comment'], code, j['model'], j['type'], qty, j['stock'], l['stock'], ok))
        time.sleep(0.3)
    day = datetime.date.today().isoformat()
    os.makedirs(os.path.join(PRJ, 'analysis'), exist_ok=True)
    json.dump(raw, open(os.path.join(PRJ, 'analysis', 'sourcing-%s.json' % day), 'w'), indent=1)
    lines = ['# Sourcing (%s)' % day, '',
             'JLCPCB parts-library stock and LCSC stock for every assembled line, against %d boards (need = per board '
             'x %d; "ok" leaves 10%% or 5 parts spare). `python3 tools/audit/sourcing.py` refreshes it.' % (BOARDS, BOARDS), '',
             '| Refs | Value | LCSC | Part | JLC type | Need | JLC stock | LCSC stock | |', '|---|---|---|---|---|---|---|---|---|']
    for refs, val, code, model, kind, qty, js, ls, ok in out:
        lines.append('| %s | %s | %s | %s | %s | %d | %s | %s | %s |' % (refs, val, code, model, {'base': 'basic', 'expand': 'extended'}.get(kind, kind),
                                                                       qty, js, ls, 'ok' if ok else '**SHORT**'))
    open(os.path.join(PRJ, 'docs', 'sourcing.md'), 'w').write('\n'.join(lines) + '\n')
    print('sourcing: %d lines, %s' % (len(out), 'all in stock at JLCPCB for %d boards' % BOARDS if not short else 'SHORT: ' + ' '.join(short)))
    return 1 if short else 0


if __name__ == '__main__':
    sys.exit(main())
