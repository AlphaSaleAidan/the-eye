"""Live choices. Every answer is labelled as the Eye's, never as the person's own words. It starts in shadow: it says what it would
have answered and the person is still asked. A type goes live only when its blind record has earned it AND the person switched it on."""
import datetime as dt
import uuid
from concurrent.futures import ThreadPoolExecutor

from . import core, diagnose, gate, home, loop, predict
from .clean import clean, deep
from .decisions import is_choice, sort_types
from .core import NEED, NEED_HELD
from .gate import A_NO, BAR, MAY_EARN
from .llm import SwitchedOff


def owner():
    return home.config()['name']


def _cases(ty, done, split, overruled, today):
    """one kind's blind record, oldest first, as the core reads it. An overruled choice is a miss."""
    week = (dt.datetime.fromisoformat((today or home.now())[:10]) - dt.timedelta(days=7)).strftime('%Y-%m-%d')
    mine = [dict(t=x['t'], ok=bool(x['ok']), always_yes=bool(x['always_yes']), acts=bool(x.get('acts')), held=loop.part_of(x['t'], split) == 'held') for x in done if x['type'] == ty]
    mine += [dict(t=x['t'], ok=False, always_yes=False, held=False, acts=True) for x in overruled if x['type'] == ty]
    return sorted([dict(x, recent=x['t'][:10] > week) for x in mine], key=lambda x: x['t'])


def _counts(cases):
    ok, yes, acts = sum(x['ok'] for x in cases), sum(x['always_yes'] for x in cases), [x for x in cases if x['acts']]
    return dict(n=len(acts), right=sum(x['ok'] for x in acts), type_right=ok, type_always_yes=yes, type_n=len(cases), beats_yes=ok > yes)


def standing(done, split, overruled=(), today=None):
    """what each type has earned. On the history (and live) part: 50+ cases it would have acted on since its last wrong one, and the type
    as a whole beats always-yes. On the held-back newest 20%: 10+ such cases, 90%+ right, and it beats always-yes there too.
    A bad week (2 wrong in 7 days, or an overruled choice) locks it again. The core decides; the words here say why."""
    out = {}
    for ty in MAY_EARN:
        cases = _cases(ty, done, split, overruled, today)
        try:
            since, earned = core.earned(cases)
        except core.Failed:                  # a core that breaks earns nothing, and the page still opens
            since, earned = 0, False
        a, h = dict(_counts([x for x in cases if not x['held']]), since_wrong=since), _counts([x for x in cases if x['held']])
        why = []
        if since < NEED:
            why.append(f"needs {NEED - since} more sure and right" + (' since its last miss' if since < a['n'] else ''))
        if not a['beats_yes']:
            why.append('does not beat always saying yes')
        if h['n'] < NEED_HELD or (h['n'] - h['right']) * 10 > h['n'] or not h['beats_yes']:
            why.append(f"held-back check not passed ({h['right']}/{h['n']} sure ones right, needs {NEED_HELD}+)")
        if sum(x['acts'] and not x['ok'] and x['recent'] for x in cases) >= 2:
            why.append('a bad week')
        out[ty] = dict(earned=earned, why='earned' if earned else '; '.join(why) or 'not earned', history=a, held=h)
    return out


def _overruled():
    return [x for x in answers().values() if x.get('overruled')]


def refresh():
    """count again from the log. A type that is lost is switched off; one that is earned waits for the person's switch."""
    with home.locked('rules'):
        rules, split = home.load('rules.json', {'on': [], 'off_switch': False, 'types': {}}), home.load('split.json')
        new = standing(loop.done(), split, _overruled()) if split else {}
        for ty, x in new.items():
            if x['earned'] != rules['types'].get(ty, {}).get('earned', False):
                home.append('answers.jsonl', dict(kind='earned' if x['earned'] else 'lost', type=ty, t=home.now(), why=x['why']))
        rules.update(types=new, on=[t for t in rules['on'] if new.get(t, {}).get('earned')])
        home.save('rules.json', rules)
    return rules


def switch(ty, on):
    """the person's own switch. Only an earned type can be switched on."""
    rules = refresh()
    if on and not rules['types'].get(ty, {}).get('earned'):
        raise ValueError(f"{ty} has not earned it: {rules['types'].get(ty, {}).get('why', 'it can never be switched on')}")
    with home.locked('rules'):
        rules = home.load('rules.json')
        rules['on'] = sorted({*rules['on'], ty} if on else {*rules['on']} - {ty})
        home.save('rules.json', rules)


def off_switch(off):
    with home.locked('rules'):       # counts nothing first: it must work whatever state the rest is in
        home.save('rules.json', {**home.load('rules.json', {'on': [], 'types': {}}), 'off_switch': off})


def answers():
    """every answer the Eye gave, by id, with what happened to it since"""
    out = {}
    for x in home.rows('answers.jsonl'):
        if 'id' in x:
            out.setdefault(x['id'], {}).update(x)
    return out


def held(ty, stop, pick, sureness):
    """why the person has to be asked, or '' if it could act"""
    if stop:
        return f'{stop} is never decided by the Eye'
    if ty not in MAY_EARN:
        return 'only they know this' if ty == 'fact' else f'{ty} is never decided by the Eye'
    if pick == predict.OWN:
        return 'they will probably want something else, and it cannot make that up'
    if pick == predict.NO or A_NO.match(pick):
        return 'it expects a no, so hold and ask'
    return '' if sureness >= BAR else f'{sureness:.0%} sure is under the {BAR:.0%} bar'


def _gone():
    return set(home.load('forgotten.json', {}).get('messages', []))


def ask(q, options=(), suggest='', context='', by='', ty=None, guess=None, stop=None):
    """One question in, one labelled answer out. ty, guess and stop can be handed in by tests; otherwise the model is asked."""
    try:
        return _ask(q, options, suggest, context, by, ty, guess, stop)
    except SwitchedOff:                      # switched off while it was thinking
        return dict(act='ASK', why='the Eye is switched off', q=q, by=by)
    except core.Failed as e:
        return dict(label=f'The Eye, for {owner()}', act='ASK', why=str(e), q=q, by=by)


def _ask(q, options, suggest, context, by, ty, guess, stop):
    rules = home.load('rules.json', {})
    out = dict(kind='answer', id=uuid.uuid4().hex[:8], t=home.now(), label=f'The Eye, for {owner()}', by=by, q=q, options=list(options), suggest=suggest, context=context)
    if rules.get('off_switch'):
        return {**out, 'act': 'ASK', 'why': 'the Eye is switched off'}
    record = home.rows('record.jsonl')
    known = sum(map(is_choice, record))
    if known < loop.MIN_CHOICES and not guess:
        return {**out, 'act': 'ASK', 'why': f'it has seen {known} real choices and needs {loop.MIN_CHOICES} before it guesses: {loop.MIN_CHOICES - known} more'}
    row = dict(id=out['id'], reply=out['id'], t=out['t'], src='form' if options else 'chat', q=q, options=list(options), desc=[], multi=False, rec=suggest, answer='', before=context, type=ty)
    if not ty:
        sort_types([row])
    if not guess:
        shown = [p for p, ok in zip(record, core.visible([row], record, _gone())[0]) if ok]
        u, near, late = predict.prompt(row, predict.Memory(shown), diagnose.picture(home.load('observations.json', [])))
        with ThreadPoolExecutor(2) as ex:
            safe = ex.submit(gate.touches, row) if stop is None else None
            guess = predict.ask_guess(row, u, near)
            stop = safe.result() if safe else stop
        guess['saw'] = [x['id'] for x in near + late]
        guess['sure'] = loop.sure(guess['raw'], home.load('sureness.json', []))
    elif stop is None:
        stop = gate.touches(row)
    why, act = held(row['type'], stop, guess['pick'], guess['sure']), 'ASK'
    if not why:
        rules, ty = refresh(), row['type']
        if rules['off_switch']:      # switched off while it was thinking
            return {**out, 'act': 'ASK', 'why': 'the Eye is switched off'}
        split, earned = home.load('split.json'), rules['types'].get(ty, {}).get('earned')
        code = core.answer(rules['off_switch'], ty, stop, gate.would_act(guess['pick'], guess['sure']), guess['sure'], ty in rules['on'], _cases(ty, loop.done(), split, _overruled(), None) if split else [])
        act, why = {core.GO: ('GO', f'{ty} choices earned it and {owner()} switched them on'), core.ASK: ('ASK', 'the core says ask')}.get(
            code, ('SHADOW', f'{ty} choices ' + ('earned it but are not switched on' if earned else 'have not earned it yet')))
    past = {r['id']: r for r in record}
    out = deep({**out, 'type': row['type'], 'never': stop, 'pick': predict.WORDS.get(guess['pick'], guess['pick']), 'code': guess['pick'], 'sure': guess['sure'], 'reason': guess['reason'],
                'past': [{k: past[i][k] for k in ('id', 't', 'q', 'answer')} for i in guess['past'] if i in past], 'saw': guess.get('saw', []), 'act': act, 'why': why})
    home.append('answers.jsonl', out)
    return out


def overrule(aid, words=''):
    """the person says no to an answer. It counts as a miss at once, and what they wanted instead is learned as their own decision."""
    a = answers().get(aid)
    if not a or 'pick' not in a:
        raise ValueError('no such answer')
    t, words = home.now(), clean(words)
    home.append('answers.jsonl', dict(id=aid, overruled=t, wanted=words))
    row = dict(id=aid, reply=aid, t=t, src='form' if a['options'] else 'chat', q=a['q'], options=a['options'], desc=[], multi=False, rec=a['suggest'], answer=words or f"(overruled: not \"{a['pick']}\")",
               choice=words if words in a['options'] else '', before=a['context'], type=a['type'], out='different' if words else 'no', out_choice='')
    home.edit('record.jsonl', lambda rows: rows if any(r['id'] == aid for r in rows) else [*rows, row])
    refresh()


def say(a):
    if 'pick' not in a:
        return f"{a['act']}: {a['why']}"
    out = [f"{a['act']}: {a['why']}", f"{a['label']} (its guess, not their word): {a['pick']}", f"Sure: {a['sure']:.0%}", f"Why: {a['reason']}"]
    out += [f"  {p['t'][:10]}  \"{p['answer'][:150]}\"  (asked: {p['q'][:110]})" for p in a['past']]
    return '\n'.join([*out, f"id {a['id']}   not right? eye overrule {a['id']} \"what they wanted\""])


def daily():
    """the last 24 hours, for a daily message: types earned or lost, and every choice made without asking"""
    since = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    out = [f"The Eye has {'earned' if x['kind'] == 'earned' else 'lost'} {x['type']} choices ({x['why']})." + (' It waits for your switch.' if x['kind'] == 'earned' else '') for x in home.rows('answers.jsonl') if x.get('kind') in ('earned', 'lost') and x['t'] > since]
    return out + [f"The Eye chose for you: {a['q'][:120]} -> {a['pick'][:80]} ({a['sure']:.0%} sure). " + ('You overruled it.' if a.get('overruled') else f"Undo: eye overrule {a['id']}") for a in answers().values() if a.get('act') == 'GO' and a['t'] > since]
