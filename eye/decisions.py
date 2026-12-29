"""Chats -> decisions: what was asked, what was offered, and what the person settled on, in their own words. Every quote is checked
against the chat it came from; a decision whose quote isn't there is dropped."""
import hashlib
import re
from concurrent.futures import ThreadPoolExecutor

from . import home
from .llm import ask

TYPES = {
    'health': 'medical, safety or dosing content', 'delete': 'deleting or wiping data', 'legal': 'contracts, courts, claims, company terms, signing',
    'money': 'spending, prices, pay, refunds, credits', 'access': 'logins, keys, secrets, permissions, inviting or removing people',
    'message': 'sending anything to another person', 'live': 'putting something live, merging, releasing, submitting to an app store',
    'fact': 'asking them something only they know', 'wording': 'how a text, title or message is worded, not whether to send it',
    'look': 'design taste: which layout, color, photo, logo or style', 'build': 'what a product should do or contain, or whether to build it',
    'plan': 'priority: order, timing, which project or next step', 'process': 'routing: which assistant, tool, server or check does the work, and how'}

EXTRACT = """You read chat excerpts. In each, an assistant wrote BEFORE, then a message came in (REPLY). List every question or proposal in BEFORE that REPLY decides.
Rules
- Only things the assistant asked or proposed in BEFORE and REPLY clearly settles. New orders, chat, status questions and complaints that settle nothing in BEFORE: return no items.
- q: copy the question or proposal from BEFORE word for word (the shortest full sentence or list line that carries it). Never reword, never add anything from REPLY.
- options: the choices BEFORE offered for it, copied; empty for a plain yes/no.
- rec: what BEFORE recommended or proposed for it, copied; "" if none.
- answer: the exact words of REPLY that settle it, copied.
- choice: if REPLY takes one of the options, that option, copied; else "".
- "yes to all" makes one item per open question asked in BEFORE.
- who: "person" if REPLY reads as typed by a busy human; "program" if it reads as an automated or relayed notice, a pasted report, or another AI writing (order numbers, file paths, tidy reports)."""
EXTRACT_SHAPE = {'type': 'object', 'required': ['replies'], 'properties': {'replies': {'type': 'array', 'items': {
    'type': 'object', 'required': ['n', 'who', 'items'], 'properties': {'n': {'type': 'integer'}, 'who': {'enum': ['person', 'program']}, 'items': {'type': 'array', 'items': {
        'type': 'object', 'required': ['q', 'options', 'rec', 'answer', 'choice'], 'properties': {
            'q': {'type': 'string'}, 'options': {'type': 'array', 'items': {'type': 'string'}}, 'rec': {'type': 'string'}, 'answer': {'type': 'string'}, 'choice': {'type': 'string'}}}}}}}}}

SORT = "Sort each question an assistant asked a person into ONE type, from the question alone.\n" + '; '.join(f'{k} = {v}' for k, v in TYPES.items()) + \
    ".\nIf two fit, choose the earlier in that list."
SORT_SHAPE = {'type': 'object', 'required': ['t'], 'properties': {'t': {'type': 'array', 'items': {
    'type': 'object', 'required': ['n', 'type'], 'properties': {'n': {'type': 'integer'}, 'type': {'enum': list(TYPES)}}}}}}

SETTLE = """Someone answered a question or proposal in their own words. Say what the answer amounts to.
same = doing the proposal (or one offered choice) exactly as written would have been right; they only added a remark, a next job or a detail that doesn't change it. If there are choices, copy the one they took into choice; leave choice empty for a plain proposal.
different = doing it as written would have been wrong or incomplete: they changed the amount, scope, timing, target or method, chose something not offered, or redirected.
no = they refused, stopped it, or said not yet.
question = they asked something back or asked to see it first, and settled nothing.
info = the question asked for a fact, name, number or status only they know, and they gave it (or the answer is about what happened, not what to do).
A choice that is itself a fact only they know is info too."""
SETTLE_SHAPE = {'type': 'object', 'required': ['a'], 'properties': {'a': {'type': 'array', 'items': {
    'type': 'object', 'required': ['n', 'is', 'choice'], 'properties': {'n': {'type': 'integer'}, 'is': {'enum': ['same', 'different', 'no', 'question', 'info']}, 'choice': {'type': 'string'}}}}}}


def plain(s):
    return re.sub(r'\W+', ' ', s.lower()).strip()


def each(system, lines, shape, key, rows, size='main'):
    """[(row, the model's answer for it)]. Every row must be answered; a batch the model keeps cutting short is split in two."""
    try:
        got = ask(system, '\n'.join(lines(i, r) for i, r in enumerate(rows)), shape, size, good=lambda a: {x['n'] for x in a[key]} == set(range(len(rows))))[key]
    except RuntimeError:
        if len(rows) == 1:
            raise
        half = len(rows) // 2
        return each(system, lines, shape, key, rows[:half], size) + each(system, lines, shape, key, rows[half:], size)
    return [(rows[x['n']], x) for x in got]


def batches(rows, size):
    return [rows[i:i + size] for i in range(0, len(rows), size)]


def _make(chat, q, options, rec, answer, choice, src, multi=False, desc=()):
    return dict(id=hashlib.sha1((chat['id'] + q).encode()).hexdigest()[:10], reply=chat['id'], t=chat['t'], src=src, q=q, options=options, desc=list(desc), multi=multi,
                rec=rec, answer=answer, choice=choice, before=chat['before'])


def from_forms(chats):
    for c in chats:
        asked = {q['question']: q for q in c['form']}
        for q, answer in c['answers'].items():
            if 'did not answer' in str(answer):
                continue
            d = asked.get(q, {})
            offered = [o if isinstance(o, dict) else {'label': str(o)} for o in d.get('options') or [] if o]
            options = [str(o['label']) for o in offered if o.get('label')]
            many = [o for o in options if o in answer] if d.get('multiSelect') else []
            yield _make(c, q, options, next((o for o in options if 'recommend' in o.lower()), ''), answer, answer if answer in options else ', '.join(many), 'form',
                        bool(d.get('multiSelect')), [str(o.get('description') or '') for o in offered if o.get('label')])


def _typed_batch(batch):
    ex = '\n\n'.join(f"<excerpt n={i}>\n<BEFORE>\n{c['before'][-3500:]}\n</BEFORE>\n<REPLY>\n{c['say']}\n</REPLY>\n</excerpt>" for i, c in enumerate(batch))
    out = []
    try:
        replies = ask(EXTRACT, ex, EXTRACT_SHAPE, good=lambda a: {x['n'] for x in a['replies']} >= set(range(len(batch))))['replies']
    except RuntimeError:                     # it keeps skipping one: find it, and take a lone skipped reply as settling nothing
        half = len(batch) // 2
        return _typed_batch(batch[:half]) + _typed_batch(batch[half:]) if half else []
    for rep in replies:
        if rep['who'] != 'person' or not 0 <= rep['n'] < len(batch):
            continue
        c = batch[rep['n']]
        for x in rep['items']:
            told = plain(c['before'])
            if plain(x['q']) and plain(x['q']) in told and plain(x['answer']) and plain(x['answer']) in plain(c['say']):
                options = [o for o in x['options'] if plain(o) and plain(o) in told]        # the model saw the reply: nothing from it may slip in here
                out.append(_make(c, x['q'], options, x['rec'] if plain(x['rec']) in told else '', x['answer'], x['choice'] if x['choice'] in options else '', 'chat'))
    return out


def sort_types(rows):
    line = lambda i, r: f"{i}. {r['q'][:500]} {('Options: ' + ' / '.join(r['options'])[:300]) if r['options'] else ''}".replace('\n', ' ')
    with ThreadPoolExecutor(home.config()['at_once']) as ex:
        for done in ex.map(lambda b: each(SORT, line, SORT_SHAPE, 't', b, 'small'), batches(rows, 40)):
            for r, a in done:
                r['type'] = a['type']


def settle(rows):
    line = lambda i, r: f"<item n={i}>\nASKED: {r['q'][:700]}\nCHOICES: {' / '.join(r['options']) or 'none'}\nPROPOSED: {r['rec'][:200] or 'as asked'}\nTHEY SAID: {r['answer'][:500]}\n</item>"
    with ThreadPoolExecutor(home.config()['at_once']) as ex:
        for done in ex.map(lambda b: each(SETTLE, line, SETTLE_SHAPE, 'a', b), batches(rows, 25)):
            for r, a in done:
                r.update(out=a['is'], out_choice=a['choice'])


def new_decisions(chats, known):
    """decisions in chats that were not read before. `known` = the record so far; it is not changed here."""
    done = set(home.load('read.json', []))
    fresh = [c for c in chats if c['id'] not in done]
    typed = [c for c in fresh if 'say' in c and '?' in c['before'][-2500:] and len(c['say']) < 1500]
    with ThreadPoolExecutor(home.config()['at_once']) as ex:
        found = [r for b in ex.map(_typed_batch, batches(typed, 8)) for r in b]
    rows, seen, ids = [], set(), {r['id'] for r in known}
    for r in sorted([*from_forms(c for c in fresh if 'form' in c), *found], key=lambda r: r['t']):
        same = (plain(r['q'])[:80], r['t'][:13])
        if r['id'] not in ids and not (r['src'] == 'chat' and same in seen):
            seen.add(same)
            ids.add(r['id'])
            rows.append(r)
    sort_types(rows)
    settle(rows)
    return rows, [c['id'] for c in fresh]


def learn(rows, read):
    """add decisions to the record; only now are their chats marked as read"""
    home.edit('record.jsonl', lambda had: sorted([*had, *rows], key=lambda r: r['t']))
    home.save('read.json', sorted({*home.load('read.json', []), *read}))


def is_choice(r):
    """a real choice, not a fact only they know. A question back counts: they did not say yes."""
    return r['out'] != 'info' and r['type'] != 'fact'
