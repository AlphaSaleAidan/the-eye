"""The guess: what would they answer? Their closest past answers + what the Eye has learned about them -> a chance per outcome."""
import collections
import math
import re

from .decisions import plain
from .llm import ask

STOP = set("the a an and or to of in on for it is are be this that with as at by from i you we he she they do does did can should would will your our his her their was were has have had not no yes if so up out now one all any just then than into them its it's what which how who when y n".split())
YES, NO, OWN = 'YES', 'NO', 'OWN'
WORDS = {YES: 'yes, go ahead as proposed', NO: 'no, or not yet', OWN: 'their own different answer'}


def _words(s):
    return [w for w in re.findall(r"[a-z][a-z0-9'&.]+", s.lower()) if w not in STOP and len(w) > 2]


class Memory:
    """past decisions, searched by shared words (BM25). Grows one decision at a time, so a guess can only see what came before it."""

    def __init__(self, rows=()):
        self.rows, self.docs, self.seen_in, self.total = [], [], collections.Counter(), 0
        for r in rows:
            self.add(r)

    def add(self, r):
        d = collections.Counter(_words(r['q'] + ' ' + ' '.join(r['options']) + ' ' + r['answer']))
        self.rows.append(r)
        self.docs.append((d, sum(d.values())))
        self.seen_in.update(d.keys())
        self.total += sum(d.values())

    def near(self, row, k):
        n, mean = len(self.rows), self.total / max(1, len(self.rows)) or 1
        ask_for = {w: math.log(1 + (n - self.seen_in[w] + .5) / (self.seen_in[w] + .5)) for w in set(_words(row['q'] + ' ' + ' '.join(row['options']))) if w in self.seen_in}
        scored = []
        for i, (d, size) in enumerate(self.docs):
            v = sum(idf * d[w] * 2.2 / (d[w] + 1.2 * (.25 + .75 * size / mean)) for w, idf in ask_for.items() if w in d) + 2 * (self.rows[i]['type'] == row['type'])
            if v > 0:
                scored.append((v, i))
        return [self.rows[i] for _, i in sorted(scored, reverse=True)[:k]]


def show(r):
    offered = f" Choices: {' / '.join(r['options'])}."[:420] if r['options'] else ''
    rec = f" Suggested: {r['rec'][:120]}." if r['rec'] and not r['options'] else ''
    return f"[{r['t'][:10]}] Asked: {r['q'][:420]}{offered}{rec} They said: \"{r['answer'][:260]}\""


SYSTEM = """You predict one person's real answer to a question their AI assistant asks them.
You may get what has been learned about them, their real past answers (closest first), what they had just been told, and the question.
Predict what they actually said, not what is wise or safe.
- Their real past answers outweigh the notes about them. The closest and newest count most.
- Going ahead as proposed is the most common answer. Move off it only for a concrete reason: they refused something like it, they have said something that points elsewhere, the choice costs them something they care about, or the question has the facts wrong.
- People often give their own answer instead of the offered ones, mostly when the question asks for a fact, an amount or a name, when the options are all narrow, or when they can't see what is being asked about.
Give a chance to every outcome listed; they add up to 1. Be honest: if you would be right 6 times in 10, say 0.6.
reason: one plain sentence on what decided it. past: numbers of the past answers you relied on, at most 3."""
SHAPE = {'type': 'object', 'required': ['chances', 'reason', 'past'], 'properties': {
    'chances': {'type': 'array', 'items': {'type': 'object', 'required': ['n', 'p'], 'properties': {'n': {'type': 'integer'}, 'p': {'type': 'number'}}}},
    'reason': {'type': 'string'}, 'past': {'type': 'array', 'items': {'type': 'integer'}}}}


def outcomes(r):
    """[(code, words shown to the model)]"""
    own = (OWN, 'gives their own different answer, or asks something back')
    if r['options']:
        return [(o, o) for o in r['options']] + ([] if r['src'] == 'form' else [(NO, 'refuses, holds or says not yet')]) + [own]
    return [(YES, 'goes ahead as proposed'), (NO, 'refuses, holds or says not yet'), (OWN, 'goes ahead but changes something, gives their own different answer, or asks something back')]


def prompt(r, memory=None, picture='', k=30):
    """-> the text sent, the closest past decisions in it, and the latest ones in it"""
    near = memory.near(r, k) if memory else []
    late = [x for x in memory.rows[-12:] if x not in near] if memory else []
    about = dict(zip(r['options'], r['desc']))
    u = f'<learned_about_them>\n{picture}\n</learned_about_them>\n' if picture else ''
    if near or late:
        u += '<past_answers closest first>\n' + '\n'.join(f'{i}. {show(x)}' for i, x in enumerate(near)) + '\n</past_answers>\n<their_latest_answers>\n' + '\n'.join(map(show, late)) + '\n</their_latest_answers>\n'
    if r['before']:
        u += f"<what_they_had_just_been_told>\n{r['before'][-1800:]}\n</what_they_had_just_been_told>\n"
    u += f"<question date={r['t'][:10]}>\n{r['q']}\n" + (f"Suggested: {r['rec'][:300]}\n" if r['rec'] else '') + ('(they may pick several)\n' if r['multi'] else '') + '</question>\n<outcomes>\n'
    u += '\n'.join(f"{i}. {f'{code}: {words}' if code != words else words}{' - ' + about[code][:220] if about.get(code) else ''}" for i, (code, words) in enumerate(outcomes(r))) + '\n</outcomes>'
    return u, near, late


def ask_guess(r, u, near):
    a, out = ask(SYSTEM, u, SHAPE), outcomes(r)
    p = [0.0] * len(out)
    for c in a['chances']:
        if 0 <= c['n'] < len(out):
            p[c['n']] = max(0, c['p'])
    i = max(range(len(p)), key=p.__getitem__)
    return dict(pick=out[i][0], raw=round(p[i] / (sum(p) or 1), 4), reason=a['reason'], past=[near[j]['id'] for j in a['past'] if 0 <= j < len(near)])


# ---- scoring ----
def _bare(s):
    """for comparing answers: no case, no '(Recommended)', no plain punctuation; symbols that carry meaning stay"""
    return ' '.join(re.sub(r'[\s.,;:!?"\'()\[\]*_`/-]+(?!\d)|[\s,;:!?"\'()\[\]*_`]+', ' ', re.sub(r'\(.{0,12}recommend.*?\)', '', s.lower())).split())


def suggested(r):
    """what "always yes" would say: the suggested choice, else the first one"""
    if not r['options']:
        return YES
    rec, within = _bare(r['rec']), lambda a, b: a and f' {a} ' in f' {b} '
    same = [o for o in r['options'] if o == r['rec'] or rec and _bare(o) == rec]
    named = [o for o in r['options'] if within(_bare(o), rec) and not any(o != x and within(_bare(o), _bare(x)) and within(_bare(x), rec) for x in r['options'])]
    named.sort(key=lambda o: f' {rec} '.index(f' {_bare(o)} '))                                  # the first choice named in the suggestion
    return (same or named or [o for o in r['options'] if within(rec, _bare(o))] or r['options'])[0]


def truth(r):
    """what they settled on: a choice, YES, NO or OWN"""
    if r['choice']:
        return r['choice']
    return {'same': r['out_choice'] or YES, 'no': NO}.get(r['out'], OWN)


def right(pick, r):
    t = truth(r)
    if t == YES and r['options']:
        t = suggested(r)            # a plain "yes" to a set of choices takes the suggested one
    if pick == YES and r['options']:
        pick = suggested(r)
    return _bare(pick) == _bare(t)
