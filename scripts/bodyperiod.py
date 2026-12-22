import re, datetime
from bodytext import body_text
from periods import parse_range, DATE, TIME, ENDONLY

KW = re.compile(r'(이벤트|판매|진행|운영|교환|이용|점검|구매|할인|사전\s*등록|모집|응모|유지|수령|참여)?\s*(기간|일정)\s*[:：]?|(?<!\S)기간\s*[:：]')

def flat_body(path):
    return re.sub(r'\s+', ' ', body_text(path)).strip()

def candidates(flat, ref):
    out = []
    for m in KW.finditer(flat):
        window = flat[m.end(): m.end() + 110]
        r = parse_range(window, ref)
        if r and r['start'] and (window.find(r['text']) <= 3 or True):
            lead = window[:window.find(r['text'])] if r['text'] in window else ''
            if len(lead.strip()) <= 12:
                out.append(dict(kw=m.group(0).strip(), lead=lead.strip(), r=r, ctx=flat[max(0, m.start()-30): m.end()+110]))
                continue
        # end-only
        me = ENDONLY.search(window)
        if me and me.start() <= 3:
            out.append(dict(kw=m.group(0).strip(), lead='', r=None, endonly=me.group(0), ctx=flat[max(0, m.start()-30): m.end()+110]))
    return out
