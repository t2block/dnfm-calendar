import re, html
def _extract_div(t, start):
    # start points at '<div class="board__post-contents"'
    depth = 0
    for m in re.finditer(r'<div\b|</div\s*>', t[start:]):
        if m.group(0).startswith('<div'): depth += 1
        else:
            depth -= 1
            if depth == 0:
                return t[start:start + m.end()]
    return t[start:]
def body_html(path_or_html):
    if '<' in path_or_html:
        t = path_or_html
    else:
        t = open(path_or_html, encoding='utf-8').read()
    i = t.find('<div class="board__post-contents"')
    return _extract_div(t, i) if i >= 0 else ''
def body_text(path):
    seg = body_html(path)
    seg = re.sub(r'<script.*?</script>|<style.*?</style>', '', seg, flags=re.S)
    # drop struck-through text (previous values kept visible with a line through them)
    seg = re.sub(r'<(s|strike|del)\b[^>]*>.*?</\1\s*>', ' ', seg, flags=re.S | re.I)
    seg = re.sub(r'<span\b[^>]*line-through[^>]*>[^<]*</span>', ' ', seg, flags=re.I)
    seg = re.sub(r'<br\s*/?>|</p>|</div>|</li>|</tr>|</td>|</h\d>|</table>', '\n', seg)
    txt = html.unescape(re.sub(r'<[^>]+>', '', seg)).replace('\xa0', ' ')
    txt = re.sub(r'[ \t]+', ' ', txt)
    txt = re.sub(r'\n\s*(\n\s*)+', '\n', txt)
    return txt
