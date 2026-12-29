"""The day-one path and the daily one: collect -> decisions -> blind loop -> what it learned -> what it may choose."""
import time

from . import choose, collect, decisions, diagnose, home, llm, loop


def observe(chats):
    """read what is new, update the observations, write the one-page diagnostic"""
    seen = home.load('observed.json', {})
    old, last = home.load('observations.json', []), seen.get('to', '')
    if not last:                                     # first time: go on from the last write-up the loop made
        kept = home.load('pictures.json', {})
        if kept:
            last = max(kept)
            old = kept[last]
    diagnose.keep(diagnose.build(chats, old, last, home.now()))
    if chats:
        home.save('observed.json', dict(to=chats[-1]['t'] + '~'))      # '~' sorts just after that moment
    text = diagnose.page(home.load('observations.json'), {m['id']: m for m in diagnose.messages(home.rows('chats.jsonl'))}, home.config()['name'])
    home.path('diagnosis.md').write_text(text)
    return text


def learn(say=print, compare=False):
    """everything that is new since last time. Safe to kill and run again."""
    if home.load('rules.json', {}).get('off_switch'):
        raise ValueError('The Eye is switched off, so it read nothing. Switch it on with: eye on')
    with home.locked('train'):
        t0, before, clock = time.time(), llm.spent(), {'started': home.now()}

        def lap(name):
            clock[name] = round(time.time() - t0)
            say(f'[{clock[name]:>5}s, {llm.spent()["tokens"] - before["tokens"]:,} tokens] {name}', flush=True)
        try:
            diagnose.purge()
            forgotten = home.load('forgotten.json')
            chats = collect.collect()
            lap(f'read {len(chats):,} of your messages')
            record = home.rows('record.jsonl')
            new, read = decisions.new_decisions(chats, record)
            decisions.learn(new, read)
            record = home.rows('record.jsonl')
            lap(f'{len(record):,} decisions on record, {len(new):,} new')
            trained = loop.train(chats, record, compare, say)
            lap('blind guesses done' if trained else 'not enough decisions to guess yet')
            if chats:
                observe(chats)
            if home.load('forgotten.json') != forgotten:          # something was forgotten while this ran
                diagnose.purge(True)
            lap('observations and diagnostic written')
            choose.refresh()
        except llm.CapReached as e:
            say(str(e))
            trained = False
        after = llm.spent()
        clock.update(finished=home.now(), trained=trained, seconds=round(time.time() - t0), calls=after['calls'] - before['calls'], tokens=after['tokens'] - before['tokens'], dollars=round(after['dollars'] - before['dollars'], 2))
        home.append('runs.jsonl', clock)
        return clock


def totals():
    """the score as counts only: no dates, words or names, so it can be shared"""
    s = loop.score()
    return s and {**{k: s[k] for k in ('all', 'named', 'other', 'parts', 'types', 'sureness')}, 'curve': [{k: v for k, v in c.items() if k != 't'} for c in s['curve']], 'held_from': s['split']['trained_on']}


def report():
    """the score, in words"""
    s = loop.score()
    if not s:
        return 'Nothing scored yet. Run: eye learn'
    f = lambda x: f"{x['right']}/{x['n']} ({x['right'] / x['n']:.0%})" if x['n'] else '-'
    held, plain = s['parts']['held'], s['parts']['held']['same_rows']
    wide = lambda x: '{:>12}   likely {:.0%} to {:.0%}'.format(f(x), *loop.between(x['right'], x['n']))
    rules = choose.refresh()
    a, out = s['all'], []
    out += [f"Blind guesses: {f(a['eye'])} right. Always saying yes: {f(a['always_yes'])}. No memory (same {a['same_rows']['eye']['n']} decisions): {f(a['same_rows']['no_memory'])} against {f(a['same_rows']['eye'])}.",
            f"When it names an answer: {f(s['named']['eye'])}, always-yes {f(s['named']['always_yes'])}. When it says you'll want something else: {f(s['other']['eye'])}.",
            '', f"Held-back newest part, {s['split']['held']} decisions nothing was tuned on:", f"  The Eye              {wide(held['eye'])}", f"  Always saying yes    {wide(held['always_yes'])}",
            f"  Every other one ({plain['eye']['n']}): the Eye {f(plain['eye'])}, a plain model with no memory {f(plain['no_memory'])}.", '', f"Prompts that held a later answer: {s['leaks']}.", '',
            f"{'type':9}{'history':>14}{'always-yes':>14}{'held back':>14}{'always-yes':>14}   may it choose?"]
    for ty, p in s['types'].items():
        t = rules['types'].get(ty)
        out.append(f"{ty:9}{f(p['history']['eye']):>14}{f(p['history']['always_yes']):>14}{f(p['held']['eye']):>14}{f(p['held']['always_yes']):>14}   " + ('never, always yours' if not t else ('earned' + (', on' if ty in rules['on'] else ', waits for your switch')) if t['earned'] else 'ask: ' + t['why']))
    out += ['', 'How sure it was, on the held-back part: ' + '; '.join(f"{x['says']:.0%} sure -> {x['right']}/{x['n']} right" for x in s['sureness'])]
    return '\n'.join(out)
