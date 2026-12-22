#!/usr/bin/env python3
"""Build the DNFM subscription calendar (docs/dnfm.ics) from downloaded board data.

Included: 공지사항 > 점검, 이벤트 (진행중 + 종료), 칸나의 상점 (판매중 + 판매종료).
Usage:
  python3 scripts/build.py --data data --out docs --plan   # write data/view_jobs.json (posts to download)
  python3 scripts/build.py --data data --out docs          # build the calendar
"""
import argparse, datetime, html, json, os, re, sys
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from periods import parse_range, DATE, TIME
from bodyperiod import flat_body, candidates
from bodytext import body_html

KST = ZoneInfo('Asia/Seoul')
BASE = 'https://dnfm.nexon.com'
# Keep only items still ongoing on or after this date (inclusive end date >= cutoff).
CUTOFF = datetime.date(2026, 10, 1)
CATS = {
    'maintenance': ('점검', 'Notice'),
    'event_ongoing': ('이벤트', 'Event'),
    'event_ended': ('이벤트', 'Event'),
    'store_selling': ('상점', 'Store'),
    'store_ended': ('상점', 'Store'),
}
WD = '월화수목금토일'

def clean(s):
    return re.sub(r'\s+', ' ', html.unescape(s or '').replace('\xa0', ' ')).strip()

def kst_date(ts):
    return datetime.datetime.fromtimestamp(ts, KST).date()

def view_path(board, tid):
    return f'{BASE}/News/{board}/View/{tid}'

def tag_text(t):
    return ' '.join(clean(x) for x in (t.get('tags') or []))

def needs_view(key, t):
    cat, board = CATS[key]
    if cat == '점검':
        return not re.search(r'\d{1,2}/\d{1,2}\s*\([' + WD + r']\)', clean(t['title']))
    s = tag_text(t)
    return '~' not in s or s.startswith('~')

# ---------- maintenance (점검) ----------
KD = re.compile(r'(?:(\d{4})\s*년\s*)?(\d{1,2})\s*월\s*(\d{1,2})\s*일\s*(?:\([' + WD + r']\))?')
SCHED_TIME = r'(\d{1,2}:\d{2}|(?:오전|오후|낮)\s*\d{1,2}\s*시(?:\s*\d{1,2}\s*분)?(?:\s*\d{1,2}\s*분)?(?:경)?)'

def infer_year(mo, ref):
    return ref.year + (1 if mo < ref.month - 6 else 0) - (1 if mo > ref.month + 6 else 0)

def maintenance_period(t, view_file):
    title = clean(t['title'])
    ref = kst_date(t['createDate'])
    flat = flat_body(view_file) if view_file and os.path.exists(view_file) else ''
    date = None
    source = None
    m = re.search(r'(\d{1,2})/(\d{1,2})\s*\(([' + WD + r'])\)', title)
    if m:
        mo, da = int(m.group(1)), int(m.group(2))
        try:
            date = datetime.date(infer_year(mo, ref), mo, da); source = 'title'
        except ValueError:
            date = None
    if date is None and flat:
        m = KD.search(flat)
        if m:
            mo, da = int(m.group(2)), int(m.group(3))
            y = int(m.group(1)) if m.group(1) else infer_year(mo, ref)
            try:
                date = datetime.date(y, mo, da); source = 'body'
            except ValueError:
                date = None
    if date is None:
        return None
    # schedule text (time of day) for the description
    sched = ''
    if flat:
        ms = re.search(r'(일정|시간|적용\s*날짜)\s*[:：]?\s*(.{0,90})', flat)
        if ms:
            sched = ms.group(2)
            sched = re.split(r'\s*(대상|내용|점검\s*내용|영향)\s*[:：]?', sched)[0].strip(' ◾■✔-')
    if not sched:
        mt = re.search(r'\((\d{1,2}:\d{2}\s*[~～]\s*\d{1,2}:\d{2})', title) or re.search(r'(\d{1,2}:\d{2})', title)
        if mt:
            sched = mt.group(1)
    return dict(start=date, end=date, open_ended=False, schedule=sched, source=source,
                period_text=(f"{date.isoformat()} {sched}").strip())

# ---------- events / store ----------
def choose_body_period(flat, ref):
    cands = candidates(flat, ref)
    parsed = [c for c in cands if c.get('r')]
    if parsed:
        pri = [c for c in parsed if re.search(r'이벤트|판매|진행|운영', c['kw'])]
        pick = (pri or parsed)[0]
        r = dict(pick['r'])
        others = []
        for c in parsed:
            if c is pick:
                continue
            o = c['r']
            if (o['start'], o['end']) != (r['start'], r['end']):
                others.append(o)
        r['others'] = others
        r['source'] = 'body'
        return r
    # end date only ("이벤트 기간 - 2025년 9월 25일(목) 오전 6시까지") with no start given
    return None

def event_period(key, t, view_file):
    ref = kst_date(t['createDate'])
    s = tag_text(t)
    if '~' in s and not s.startswith('~'):
        r = parse_range(s, ref)
        if r:
            r['source'] = 'list'; r['others'] = []
            r['period_text'] = s
            return r
    if view_file and os.path.exists(view_file):
        flat = flat_body(view_file)
        r = choose_body_period(flat, ref)
        if r:
            r['period_text'] = r['text']
            return r
        # end-only: start not stated anywhere -> cannot place a span
        m = re.search(r'(이벤트|판매|진행)\s*기간\s*[:：]?\s*[-~～]?\s*(' + DATE + r')', flat)
        if m or s.startswith('~'):
            return dict(error='시작일 미기재(종료일만 안내됨)', period_text=s or (m.group(0) if m else ''))
    return None

def fmt_t(tm):
    return f'{tm[0]:02d}:{tm[1]:02d}' if tm else ''

def build_items(data_dir):
    snap = json.load(open(os.path.join(data_dir, 'threads.json'), encoding='utf-8'))
    items, skipped = [], []
    seen = set()
    for key, b in snap['boards'].items():
        cat, board = CATS[key]
        for t in b['threads']:
            tid = t['threadId']
            if (board, tid) in seen:
                continue
            seen.add((board, tid))
            vf = os.path.join(data_dir, 'views', f'{board}_{tid}.html')
            if cat == '점검':
                p = maintenance_period(t, vf)
            else:
                p = event_period(key, t, vf)
            title = clean(t['title'])
            url = t.get('externalLink') or view_path(board, tid)
            base = dict(cat=cat, board=board, id=tid, title=title, url=url, label=b['label'],
                        created=kst_date(t['createDate']).isoformat())
            if not p or p.get('error'):
                skipped.append({**base, 'reason': (p or {}).get('error') or '기간 정보를 찾지 못함', 'period_text': (p or {}).get('period_text', tag_text(t))})
                continue
            items.append({**base, **p})
    return snap, items, skipped

# ---------- ICS ----------
def esc(s):
    return s.replace('\\', '\\\\').replace(';', '\\;').replace(',', '\\,').replace('\n', '\\n')

def fold(line):
    out, cur, size = [], '', 0
    for ch in line:
        w = len(ch.encode('utf-8'))
        if size + w > 74:
            out.append(cur); cur, size = ' ', 1
        cur += ch; size += w
    out.append(cur)
    return '\r\n'.join(out)

def dt(d):
    return d.strftime('%Y%m%d')

def make_ics(items, generated):
    L = ['BEGIN:VCALENDAR', 'VERSION:2.0', 'PRODID:-//t2block//dnfm-calendar//KO',
         'CALSCALE:GREGORIAN', 'METHOD:PUBLISH',
         'X-WR-CALNAME:던파모바일 점검·이벤트·상점',
         'X-WR-TIMEZONE:Asia/Seoul',
         'X-WR-CALDESC:' + esc('던전앤파이터 모바일 공지사항(점검), 이벤트, 칸나의 상점 일정 (2026년 10월 이후 진행분)'),
         'REFRESH-INTERVAL;VALUE=DURATION:PT6H', 'X-PUBLISHED-TTL:PT6H']
    order = {'점검': 0, '이벤트': 1, '상점': 2}
    for it in sorted(items, key=lambda x: (x['start'], order[x['cat']], x['id'])):
        start = it['start']
        end = it['end'] if it['end'] else start  # no end date -> single day on the start date
        if end < start:
            end = start
        summary = f"[{it['cat']}] {it['title']}"
        desc = []
        if it['cat'] == '점검':
            desc.append(f"점검일: {start.isoformat()}" + (f" ({it['schedule']})" if it.get('schedule') else ''))
        else:
            pt = it.get('period_text', '')
            desc.append(f"기간: {pt}" if pt else f"기간: {start.isoformat()} ~ {end.isoformat()}")
            if it.get('open_ended'):
                desc.append(f"※ 종료일 미정({it.get('open_text') or '상시'}) → 시작일 하루만 등록")
            for o in it.get('others') or []:
                desc.append(f"기타 기간: {o['text']}")
        desc.append(f"게시글: {it['url']}")
        L += ['BEGIN:VEVENT',
              f"UID:{it['board'].lower()}-{it['id']}@dnfm-calendar.t2block",
              f"DTSTAMP:{generated.astimezone(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
              f"DTSTART;VALUE=DATE:{dt(start)}",
              f"DTEND;VALUE=DATE:{dt(end + datetime.timedelta(days=1))}",
              f"SUMMARY:{esc(summary)}",
              f"DESCRIPTION:{esc(chr(10).join(desc))}",
              f"URL:{it['url']}",
              f"CATEGORIES:{it['cat']}",
              'TRANSP:TRANSPARENT',
              'END:VEVENT']
    L.append('END:VCALENDAR')
    return '\r\n'.join(fold(x) for x in L) + '\r\n'

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='data')
    ap.add_argument('--out', default='docs')
    ap.add_argument('--plan', action='store_true')
    a = ap.parse_args()
    if a.plan:
        snap = json.load(open(os.path.join(a.data, 'threads.json'), encoding='utf-8'))
        jobs = []
        for key, b in snap['boards'].items():
            for t in b['threads']:
                if needs_view(key, t):
                    jobs.append([CATS[key][1], t['threadId']])
        json.dump(jobs, open(os.path.join(a.data, 'view_jobs.json'), 'w'))
        print('posts needing body:', len(jobs))
        return
    snap, items, skipped = build_items(a.data)
    before = {c: sum(1 for i in items if i['cat'] == c) for c in ('점검', '이벤트', '상점')}
    def inclusive_end(i):
        e = i['end'] if i['end'] else i['start']  # open-ended items are placed on their start day
        return max(e, i['start'])
    excluded_by_cutoff = [i for i in items if inclusive_end(i) < CUTOFF]
    items = [i for i in items if inclusive_end(i) >= CUTOFF]
    if len(items) < 10:
        sys.exit(f'Only {len(items)} items parsed; refusing to overwrite calendar')
    generated = datetime.datetime.now(datetime.timezone.utc)
    os.makedirs(a.out, exist_ok=True)
    ics = make_ics(items, generated)
    open(os.path.join(a.out, 'dnfm.ics'), 'w', encoding='utf-8', newline='').write(ics)
    counts = {c: sum(1 for i in items if i['cat'] == c) for c in ('점검', '이벤트', '상점')}
    report = dict(generatedAt=generated.isoformat(), fetchedAt=snap.get('fetchedAt'), counts=counts,
                  total=len(items), cutoff=CUTOFF.isoformat(),
                  cutoffRule='inclusive end date >= cutoff (open-ended items: start date)',
                  countsBeforeCutoff=before,
                  excludedByCutoff=len(excluded_by_cutoff),
                  excludedOpenEndedStillListed=[dict(cat=i['cat'], label=i['label'], id=i['id'], title=i['title'], url=i['url'], start=i['start'].isoformat(), text=i.get('period_text')) for i in excluded_by_cutoff if i.get('open_ended') and i['label'] in ('진행중이벤트', '판매중')],
                  skipped=skipped,
                  openEnded=[dict(cat=i['cat'], id=i['id'], title=i['title'], url=i['url'], start=i['start'].isoformat(), text=i.get('period_text')) for i in items if i.get('open_ended')])
    json.dump(report, open(os.path.join(a.out, 'report.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1, default=str)
    print(json.dumps(dict(counts=counts, total=len(items), skipped=len(skipped), beforeCutoff=before, excludedByCutoff=len(excluded_by_cutoff)), ensure_ascii=False))

if __name__ == '__main__':
    main()
