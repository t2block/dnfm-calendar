import re, datetime
WD = '월화수목금토일'
DATE = r'(?:(?<!\d)(\d{4}|\d{2})\s*[./년]\s*)?(?<!\d)(\d{1,2})\s*[./월]\s*(\d{1,2})\s*일?\s*(?:\([' + WD + r']\))?'
TIME = r'(?:\s*(오전|오후|낮|밤)?\s*(\d{1,2})\s*시(?:\s*(\d{1,2})\s*분)?|\s*(?<!\d)(\d{1,2}):(\d{2})|\s*(점검\s*(?:종료\s*)?후|점검\s*전))?'
OPEN = r'(상시|별도\s*안내\s*시\s*까지|별도\s*안내\s*시|추후\s*안내\s*시?\s*까지)'
RANGE = re.compile(r'(?P<s>' + DATE + TIME + r')\s*(?:부터|정식\s*출시|업데이트\s*후|점검\s*후|점검\s*종료\s*후)?\s*[~～]\s*(?:(?P<e>' + DATE + TIME + r')|(?P<o>' + OPEN + r'))?')
ENDONLY = re.compile(r'[~～]\s*(' + DATE + TIME + r')')

def _year_fix(y):
    if y is None: return None
    y = int(y)
    return y + 2000 if y < 100 else y

def _time(ap, h, mi, hh, mm, chk):
    if h is not None:
        h = int(h); mi = int(mi or 0)
        if ap in ('오후', '밤') and h < 12: h += 12
        if ap == '오전' and h == 12: h = 0
        if ap == '낮' and h < 12 and h < 7: h += 12
        return (h, mi)
    if hh is not None:
        return (int(hh), int(mm))
    return None

def parse_range(text, ref_date):
    """Parse a period string. Returns dict(start, end, start_time, end_time, open_ended, text) or None.
    ref_date: date used to infer missing years."""
    s = re.sub(r'\s+', ' ', text.replace('\xa0', ' ')).strip()
    m = RANGE.search(s)
    if not m or m.start('s') is None:
        return None
    g = m.groupdict()
    # groups: s -> y,mo,d, ap,h,mi, hh,mm, chk ; e similarly
    gs = m.groups()
    # locate by index
    idx = {name: i for i, name in enumerate(m.re.groupindex)}
    def grp(name):
        return gs[idx[name]] if name in idx else None
    sy, smo, sd = _year_fix(grp('s_year')), None, None
    # simpler: use positional slices
    names = list(m.re.groupindex.keys())
    return _build(m, s, ref_date)

def _build(m, s, ref):
    gd = m.groupdict()
    # python names duplicate groups automatically as numbered; use positions instead
    groups = m.groups()
    # Layout: 0 s-text, s: 1..9 (y, mo, d, ap, h, mi, hh, mm, chk) ; 10 e-text, e: 11..19 ; 20 open
    sy, smo, sd = groups[1], groups[2], groups[3]
    st = _time(*groups[4:10])
    s_chk = groups[9]
    ey, emo, ed = groups[11], groups[12], groups[13]
    et = _time(*groups[14:20])
    e_chk = groups[19]
    op = groups[20]
    try:
        smo, sd = int(smo), int(sd)
    except Exception:
        return None
    sy = _year_fix(sy)
    if sy is None:
        sy = _infer_year(smo, sd, ref)
    try:
        start = datetime.date(sy, smo, sd)
    except ValueError:
        return None
    end = None
    open_ended = False
    if emo is not None:
        emo, ed = int(emo), int(ed)
        ey = _year_fix(ey)
        if ey is None:
            ey = start.year + (1 if emo < smo else 0)
        try:
            end = datetime.date(ey, emo, ed)
        except ValueError:
            return None
    else:
        open_ended = True
    return dict(start=start, end=end, start_time=st, end_time=et, open_ended=open_ended,
                open_text=(op or '').strip() if op else ('종료일 미기재' if open_ended else ''),
                start_check=bool(s_chk), end_check=bool(e_chk), text=m.group(0).strip())

def _infer_year(mo, d, ref):
    best = None
    for y in (ref.year - 1, ref.year, ref.year + 1):
        try:
            cand = datetime.date(y, mo, d)
        except ValueError:
            continue
        diff = abs((cand - ref).days)
        if best is None or diff < best[0]:
            best = (diff, y)
    return best[1]
