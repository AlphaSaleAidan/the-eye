"""Draws the README pictures from counts only. python3 docs/pictures.py   (reads docs/results/*.json, writes docs/img/*.svg)
Make a results file from your own history with: bin/eye score --json   or from the made-up chats with: bin/eye demo --json"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent))
from eye.loop import between  # noqa: E402

NIGHT, BONE, ASH, LINE, EMBER, GREY = '#0b0c10', '#f3ede6', '#b9b1a6', '#2a2a30', '#f77f2f', '#8f98a8'
esc = lambda s: str(s).replace('&', '&amp;').replace('<', '&lt;')


def text(x, y, s, size=16, fill=BONE, anchor='start', weight=400, serif=False):
    font = 'Georgia,serif' if serif else 'Helvetica,Arial,sans-serif'
    return f'<text x="{x:.0f}" y="{y:.0f}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{esc(s)}</text>'


def picture(name, w, h, title, body):
    (HERE / 'img' / name).write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" role="img" aria-label="{esc(title)}"><rect width="{w}" height="{h}" rx="14" fill="{NIGHT}"/>{"".join(body)}</svg>\n')


def curve(r, name, title):
    """right answers so far, as it sees more decisions"""
    w, h, left, right, top, bottom = 1000, 480, 70, 210, 118, 66
    total, same = r['curve'][-1]['to'], r['all']['same_rows']
    X, Y = lambda n: left + (w - left - right) * n / total, lambda p: top + (h - top - bottom) * (1 - p)
    out = [text(36, 48, title, 26, serif=True), text(36, 74, 'Share of blind guesses that were right so far, from the first decision to the last', 15, ASH),
           text(36, 95, f"No memory: the same model without your history, on every other decision. On those same {same['eye']['n']}, the Eye got {same['eye']['right']} and it got {same['no_memory']['right']}.", 15, ASH)]
    for p in (0, .25, .5, .75, 1):
        out += [f'<path d="M{left} {Y(p):.1f}H{w - right}" stroke="{LINE}"/>', text(left - 12, Y(p) + 5, f'{p:.0%}', 14, ASH, 'end')]
    hx = X(r['held_from'])
    out += [f'<rect x="{hx:.1f}" y="{top}" width="{X(total) - hx:.1f}" height="{h - top - bottom}" fill="{BONE}" opacity=".06"/>', text(hx + 8, top + 20, 'held back', 14, ASH)]
    ends = []
    for key, color, label, dash in (('always_yes', GREY, 'Always yes', '7 6'), ('no_memory', BONE, 'No memory', '2 5'), ('eye', EMBER, 'The Eye', '')):
        ok = n = 0
        pts = []
        for c in r['curve']:
            part = c['same_rows']['no_memory'] if key == 'no_memory' else c[key]
            ok, n = ok + part['right'], n + part['n']
            pts.append((X(c['to']), Y(ok / n)))
        out.append(f'<path d="M{"L".join(f"{x:.1f} {y:.1f}" for x, y in pts)}" fill="none" stroke="{color}" stroke-width="{4 if key == "eye" else 2.5}" stroke-linejoin="round" stroke-dasharray="{dash}"/>')
        ends.append([pts[-1][1], f'{label} {ok / n:.0%}', color])
    ends.sort()
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 22)
    out += [text(w - right + 14, y + 5, label, 17, color, weight=700 if color == EMBER else 400) for y, label, color in ends]
    out += [text(X(n), h - 36, n, 14, ASH, 'middle') for n in range(0, total + 1, max(1, round(total / 5 / 50)) * 50 if total > 250 else 25)] + [text((left + w - right) / 2, h - 14, 'decisions seen', 14, ASH, 'middle')]
    picture(name, w, h, title, out)


def types(r, name, title):
    """by decision type on every blind guess, with the likely range"""
    rows = []
    for ty, parts in r['types'].items():
        add = lambda key: [sum(p[key][k] for p in parts.values()) for k in ('right', 'n')]
        rows.append((ty, *add('eye'), add('always_yes')[0]))
    rows.sort(key=lambda x: -x[2])
    label = {'live': 'going live', 'message': 'sending', 'process': 'routing', 'plan': 'priority', 'look': 'design taste'}
    w, step, left, right, top = 1000, 40, 170, 150, 112
    h = top + step * len(rows) + 40
    X = lambda p: left + (w - left - right) * p
    out = [text(36, 48, title, 26, serif=True), text(36, 74, 'Bar: the Eye. White mark: always saying yes. Thin line: where the true rate likely is (19 times in 20).', 15, ASH)]
    out += [f'<path d="M{X(p):.1f} {top - 8}V{h - 36}" stroke="{LINE}"/>' + text(X(p), h - 14, f'{p:.0%}', 14, ASH, 'middle') for p in (0, .25, .5, .75, 1)]
    for i, (ty, ok, n, yes) in enumerate(rows):
        y, (lo, hi) = top + step * i, between(ok, n)
        out += [text(left - 14, y + 19, label.get(ty, ty), 16, BONE, 'end'), f'<rect x="{left}" y="{y + 4}" width="{max(1, X(ok / n) - left):.1f}" height="20" rx="3" fill="{EMBER}" opacity="{1 if n >= 30 else .45}"/>',
                f'<path d="M{X(lo):.1f} {y + 14}H{X(hi):.1f}" stroke="{BONE}" stroke-opacity=".55" stroke-width="2"/>', f'<rect x="{X(yes / n) - 2:.1f}" y="{y}" width="4" height="28" fill="{BONE}"/>',
                text(w - right + 16, y + 19, f'{ok} of {n}' + (' (few)' if n < 30 else ''), 15, ASH)]
    picture(name, w, h, title, out)


def strip():
    """one real step of the made-up demo: guess, answer, lesson"""
    d = json.loads((HERE / 'results' / 'strip.json').read_text())
    w, h, box = 1000, 330, 296
    out = [text(36, 46, 'One step of the loop', 26, serif=True), text(36, 72, 'From the made-up demo. The guess is locked before the answer is opened.', 15, ASH)]
    for i, (head, color, lines) in enumerate((('1. It guesses, blind', EMBER, d['guess']), ('2. The real answer', BONE, d['answer']), ('3. What it now knows', EMBER, d['learned']))):
        x = 36 + i * (box + 20)
        out += [f'<rect x="{x}" y="94" width="{box}" height="206" rx="10" fill="#15161b" stroke="{LINE}"/>', text(x + 18, 126, head, 18, color, weight=700)]
        y = 156
        for para in lines:
            line = ''
            for word in [*para.split(), None]:
                if word is None or len(line + word) > 34:
                    out.append(text(x + 18, y, line.strip(), 15.5, BONE))
                    y, line = y + 21, ''
                line += (word or '') + ' '
            y += 7
    picture('loop.svg', w, h, 'Guess, real answer, what it learned', out)


if __name__ == '__main__':
    for f in sorted((HERE / 'results').glob('*.json')):
        if f.stem != 'strip':
            r, who = json.loads(f.read_text()), {'demo': 'the made-up demo', 'first-user': 'its first real user'}.get(f.stem, f.stem)
            curve(r, f'{f.stem}-curve.svg', f'Does more history help? On {who}')
            types(r, f'{f.stem}-types.svg', f'Where it is right, by kind of decision. On {who}')
    strip()
