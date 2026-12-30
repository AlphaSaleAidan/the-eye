"""What the Eye has learned about a person, from their own chats. Reads everything in time order, writes notes on each stretch, folds
them into a short list of observations, then checks every message behind every observation. Counts are counted, never written by the
model, and every quote is cut from the real message. The person can answer back: right, wrong, or forget this."""
import hashlib
import shutil
import time
from concurrent.futures import ThreadPoolExecutor

from . import home
from .llm import ask

SECTIONS = {
    'decides': 'How they decide', 'approves': 'What they approve, and why', 'rejects': 'What they reject, and why', 'repeats': 'What they keep repeating',
    'frustrates': 'What frustrates them', 'ai_fails': 'Where the AI keeps failing them', 'contradicts': 'Where they contradict themselves', 'change': 'What to change'}
STRETCH = 150   # messages per stretch of notes
PER_SECTION = 3

ABOUT = """decides = how they reach a decision: speed, what they look at, when they leave the suggestion and where they go instead.
approves / rejects = what they say yes or no to, and the reason that shows. repeats = an order, rule or complaint they had to give again.
frustrates = what annoys them, in their own words. ai_fails = something the AI keeps getting wrong for them. contradicts = they said or chose one thing and later the opposite about the same matter."""
RULES = """Plain words a ten-year-old can follow, one sentence each, about this person and nobody else. Specific enough to predict their next answer: say when, and what they do instead.
Only what the messages show. Never guess about health, family or relationships, never judge anyone's faith or character, never flatter. Leave out names of private people, and anything marked hidden."""

NOTES = f"""You read a stretch of one person's messages to their AI assistant, numbered, with what the assistant had just said. Write notes on what they show about the person.
{ABOUT}
{RULES}
For each note list the numbers of every message in this stretch that shows it. For contradicts, put one side in shows and the other side in against. Up to 14 notes; skip a part that shows nothing.
program: the numbers of messages the person did not type themselves: another AI or a script typed them into the same box. Signs: job tickets and order numbers with instructions, status notices, test prompts, pasted questions with ready answers, tidy reports, talk about the person by name. A person's own words are casual and about what they want. Never use such a message in a note."""
_ints = {'type': 'array', 'items': {'type': 'integer'}}
_names = {'type': 'array', 'items': {'type': 'string'}}
NOTES_SHAPE = {'type': 'object', 'required': ['notes', 'program'], 'properties': {'program': _ints, 'notes': {'type': 'array', 'items': {
    'type': 'object', 'required': ['part', 'text', 'shows', 'against'], 'properties': {'part': {'enum': list(SECTIONS)[:-1]}, 'text': {'type': 'string'}, 'shows': _ints, 'against': _ints}}}}}

FOLD = f"""You keep a short list of observations about one person, for them to read and for a tool that predicts their next answer. New notes have come in. Return the whole updated list.
{ABOUT}
{RULES}
- was: the id of the old observation this one continues, or "" if it is new. Keep the old wording unless the new notes really change it. Leave an old one out only if the new notes show it is no longer true.
- from: the ids of the new notes behind it. against: for contradicts only, the ids of notes that show the other side, when the two sides sit in different notes.
- At most {PER_SECTION} per part, the most useful and best supported ones. Merge near-duplicates.
- change: up to 5 things the person or their AI should do differently, each a direct instruction, with because = the ids (old) or note ids (new) it rests on."""
FOLD_SHAPE = {'type': 'object', 'required': ['observations', 'change'], 'properties': {
    'observations': {'type': 'array', 'items': {'type': 'object', 'required': ['was', 'part', 'text', 'from', 'against'], 'properties': {
        'was': {'type': 'string'}, 'part': {'enum': list(SECTIONS)[:-1]}, 'text': {'type': 'string'}, 'from': _names, 'against': _names}}},
    'change': {'type': 'array', 'items': {'type': 'object', 'required': ['text', 'because'], 'properties': {'text': {'type': 'string'}, 'because': _names}}}}}

CHECK = """You check evidence. You get one observation about a person and numbered messages they sent. For each message, does it, on its own and read with what came just before it, clearly show the observation? Be strict: a message that only shares the topic does not count.
side: "shows" if it shows it, "against" if it clearly shows the opposite, "no" for everything else. If the observation says they contradict themselves, "shows" is for its first side and "against" for its other side.
clearest: the numbers of up to 3 messages from each side that a stranger would understand at once as an example of it, best first."""
CHECK_SHAPE = {'type': 'object', 'required': ['m', 'clearest'], 'properties': {'clearest': _ints, 'm': {'type': 'array', 'items': {
    'type': 'object', 'required': ['n', 'side'], 'properties': {'n': {'type': 'integer'}, 'side': {'enum': ['shows', 'against', 'no']}}}}}}


def messages(chats):
    """everything the person said, typed or picked in a form, as one list; lines a program typed, and forgotten ones, are left out"""
    out, programs = [], {*home.load('programs.json', []), *home.load('forgotten.json', {}).get('messages', [])}
    for c in chats:
        if c['id'] in programs:
            continue
        if 'say' in c:
            out.append(dict(id=c['id'], t=c['t'], said=c['say'], before=c['before'][-250:], typed=True))
        else:
            out.append(dict(id=c['id'], t=c['t'], said='; '.join(f'{a}' for a in c['answers'].values()), before=' / '.join(c['answers'])[:250]))
    return out


def line(i, m, said=300):
    return f"{i}. [{m['t'][:10]}] (just before: {m['before']!r}) They said: {m['said'][:said]!r}"


def _notes(job):
    k, stretch = job
    got = ask(NOTES, '\n'.join(line(i, m) for i, m in enumerate(stretch)), NOTES_SHAPE)
    program = {stretch[n]['id'] for n in got['program'] if 0 <= n < len(stretch) and stretch[n].get('typed')}      # an answered form is always the person
    pick = lambda ns: [stretch[n]['id'] for n in dict.fromkeys(ns) if 0 <= n < len(stretch) and stretch[n]['id'] not in program]
    return program, [dict(id=f'n{k}.{i}', part=x['part'], text=x['text'], shows=pick(x['shows']), against=pick(x['against'])) for i, x in enumerate(got['notes'])]


def fold(old, notes, when):
    """old observations + new notes -> the updated list. Remembers what each one used to say."""
    live = [o for o in old if o['state'] != 'dropped' and o['said'] != 'wrong']
    told = [f"NOT TRUE, they said so themselves; never bring it back: {o['text']}" for o in old if o['said'] == 'wrong']
    u = '<old>\n' + '\n'.join(f"{o['id']} [{o['part']}] {o['text']} ({len(o['shows'])} messages{', they confirmed it' if o['said'] == 'right' else ''})" for o in live if o['part'] != 'change') + '\n'.join(['', *told]) + '\n</old>\n<new_notes>\n'
    u += '\n'.join(f"{n['id']} [{n['part']}] {n['text']} ({len(n['shows'])} messages)" for n in notes) + '\n</new_notes>'
    got = ask(FOLD, u, FOLD_SHAPE, 'big')
    by, was = {n['id']: n for n in notes}, {o['id']: o for o in live}
    union = lambda *lists: list(dict.fromkeys(x for l in lists for x in l))
    out = []
    for x in got['observations']:
        new, prev = [by[i] for i in x['from'] if i in by], was.pop(x['was'], None)
        far = [by[i] for i in x['against'] if i in by]
        shows = union(prev['shows'] if prev else [], *[n['shows'] for n in new])
        against = union(prev['against'] if prev else [], *[n['against'] for n in new], *[n['shows'] for n in far])
        if not shows:
            continue
        o = prev or dict(id=hashlib.sha1((x['text'] + when).encode()).hexdigest()[:8], part=x['part'], first=when, history=[], said='')
        if prev and prev['said'] != 'right' and prev['text'] != x['text']:
            o['history'].append(dict(t=when, text=prev['text'], count=len(prev['shows'])))
        if prev and o['said'] != 'right' and prev['text'] != x['text']:
            o['checked'], o['clear'] = {}, []          # new wording: every message behind it is checked again
        out.append({**o, 'text': prev['text'] if prev and prev['said'] == 'right' else x['text'], 'shows': shows, 'against': against, 'updated': when, 'state': 'kept', 'by': union(prev.get('by', []) if prev else [], x['from'])})
    alias = {n: o['id'] for o in out for n in [*o['by'], o['id']]}
    for x in got['change'][:5]:
        because = list(dict.fromkeys(alias[i] for i in x['because'] if i in alias))
        if because:
            out.append(dict(id=hashlib.sha1((x['text'] + when).encode()).hexdigest()[:8], part='change', first=when, updated=when, history=[], said='', text=x['text'], because=because, shows=[], against=[], state='kept'))
    # confirmed ones stay; the rest that were left out are kept as a record of a changed mind
    out += [o if o['said'] == 'right' else {**o, 'state': 'dropped', 'updated': when} for o in was.values() if o['part'] != 'change']
    return out + [o for o in old if o['said'] == 'wrong' or o['state'] == 'dropped']


def check(o, by):
    """read every message behind an observation again and keep only the ones that show it"""
    if o['part'] == 'change' or o['state'] == 'dropped':
        return o
    ids = [i for i in dict.fromkeys([*o['shows'], *o['against']]) if i in by and i not in o.get('checked', {})]
    seen, clear = dict(o.get('checked', {})), list(o.get('clear', []))
    for k in range(0, len(ids), 40):
        part = ids[k:k + 40]
        got = ask(CHECK, f"<observation>{o['text']}</observation>\n" + '\n'.join(line(i, by[x], 700) for i, x in enumerate(part)), CHECK_SHAPE)
        clear += [part[n] for n in got['clearest'] if 0 <= n < len(part)]
        seen.update({part[a['n']]: a['side'] for a in got['m'] if 0 <= a['n'] < len(part)})
    return {**o, 'checked': seen, 'clear': [i for i in dict.fromkeys(clear) if seen.get(i) != 'no'], 'shows': [i for i in seen if seen[i] == 'shows'], 'against': [i for i in seen if seen[i] == 'against']}


def strength(o, by):
    """weak = under 5 messages or fewer than 3 different days; a contradiction needs both sides"""
    days = {by[i]['t'][:10] for i in o['shows'] if i in by}
    if o['said'] == 'right':
        return 'you confirmed it'
    if len(o['shows']) < 5 or len(days) < 3 or o['part'] == 'contradicts' and len(o['against']) < 2:
        return 'weak'
    return 'strong' if len(o['shows']) >= 12 and len(o['against']) * 4 <= len(o['shows']) else 'fair'


def build(chats, old, since, when, checked=True):
    """observations after reading the chats from `since` on"""
    msgs = messages(chats)
    by, fresh = {m['id']: m for m in msgs}, [m for m in msgs if m['t'] >= since]
    if not fresh:
        return old
    with ThreadPoolExecutor(home.config()['at_once']) as ex:
        read = list(ex.map(_notes, [(k, fresh[i:i + STRETCH]) for k, i in enumerate(range(0, len(fresh), STRETCH))]))
        notes = [n for _, ns in read for n in ns if n['shows']]
        obs = fold([dict(o) for o in old], notes, when)
        if checked:
            obs = list(ex.map(lambda o: check(o, by), obs))
    home.save('programs.json', sorted({*home.load('programs.json', []), *(i for program, _ in read for i in program)}))      # last: saved earlier, a killed run would cut other stretches and pay twice
    for o in obs:
        o.pop('by', None)
    alive = {o['id'] for o in obs if o['state'] == 'kept' and (o['shows'] or o['said'] == 'right')}
    return [o for o in obs if o['part'] != 'change' and (o['shows'] or o['said']) or o['part'] == 'change' and any(i in alive for i in o['because'])]


def picture(obs):
    """the observations as the predictor reads them"""
    kept = [o for o in obs if o['state'] == 'kept' and o['said'] != 'wrong' and o['part'] != 'change']
    out = [f"- [{SECTIONS[o['part']]}] {o['text']} ({len(o['shows'])} times{', against: ' + str(len(o['against'])) if o['against'] else ''}{', confirmed by them' if o['said'] == 'right' else ''})" for o in kept]
    return '\n'.join(out + [f"- They said this is NOT true of them: {o['text']}" for o in obs if o['said'] == 'wrong'])


def quotes(ids, by, n=2, clear=(), used=()):
    """the clearest messages on different days, cut from the real text; then ones long enough to mean something, newest first"""
    out, days = [], set()
    for m in sorted((by[i] for i in ids if i in by), key=lambda m: (m['id'] not in used, m['id'] in clear, len(m['said']) >= 25, m['t']), reverse=True):
        if m['t'][:10] not in days and len(out) < n:
            days.add(m['t'][:10])
            said = ' '.join(m['said'].split())
            out.append(dict(id=m['id'], t=m['t'][:10], quote=said if len(said) <= 130 else said[:127].rsplit(' ', 1)[0] + '...'))
    return out


def view(obs, by):
    """ready to show: observations with counts, strength and dated examples"""
    out, used = [], set()
    for o in obs:
        examples, other = quotes(o['shows'], by, 2, o.get('clear', []), used), quotes(o['against'], by, 1, o.get('clear', []), used)
        used |= {e['id'] for e in examples + other}
        days = sorted({by[i]['t'][:10] for i in o['shows'] if i in by})
        out.append(dict(id=o['id'], part=o['part'], title=SECTIONS[o['part']], text=o['text'], said=o['said'], state=o['state'], first=o['first'][:10], updated=o['updated'][:10], history=o['history'],
                        count=len(o['shows']), days=len(days), against=len(o['against']), because=o.get('because', []), strength='' if o['part'] == 'change' else strength(o, by),
                        examples=examples, against_examples=other))
    return out


def many(n, word):
    return f"{n} {word}{'' if n == 1 else 's'}"


def page(obs, by, name):
    """the one-page diagnostic, as text"""
    rank = lambda x: (['weak', 'fair', 'strong', 'you confirmed it', ''].index(x['strength']), x['count'])
    every = sorted((x for x in view(obs, by) if x['state'] == 'kept' and x['said'] != 'wrong'), key=rank, reverse=True)
    v = [x for part in SECTIONS for x in [y for y in every if y['part'] == part][:5 if part == 'change' else 2]]      # one page: the two best supported of each
    num = {x['id']: i + 1 for i, x in enumerate(x for x in v if x['part'] != 'change')}
    out = [f'# What the Eye sees in {name}\'s chats', '', f"From {len(by):,} messages, {min((m['t'][:10] for m in by.values()), default='-')} to {max((m['t'][:10] for m in by.values()), default='-')}. Private. Counts are messages that were found and checked, so the real number can be higher."]
    for part, title in SECTIONS.items():
        some = [x for x in v if x['part'] == part]
        if some:
            out += ['', f'## {title}']
        for x in some:
            if part == 'change':
                rests = ', '.join(str(num[i]) for i in x['because'] if i in num)
                out.append(f"- {x['text']}" + (f' (from {rests})' if rests else ''))
                continue
            eg = '; '.join(f"{e['t'][5:]}: \"{e['quote']}\"" for e in x['examples'])
            other = ''.join(f" The other way {many(x['against'], 'time')} ({e['t'][5:]}: \"{e['quote']}\")." for e in x['against_examples'])
            out.append(f"{num[x['id']]}. {x['text']} **{many(x['count'], 'time')} on {many(x['days'], 'day')}{', WEAK' if x['strength'] == 'weak' else ''}.** {eg}.{other}")
    return '\n'.join(out) + '\n'


# ---- the person answers back ----
def answer_back(oid, word):
    """right, wrong or forget. Takes effect on the very next guess, also while a training run is going on. Forget removes the
    observation, what it used to say, and the messages behind it, everywhere the Eye keeps them; they are not read again."""
    if word not in ('right', 'wrong', 'forget'):
        raise ValueError('say right, wrong or forget')
    with home.locked('observations'):
        obs = home.load('observations.json', [])
        o = next((x for x in obs if x['id'] == oid), None)
        if not o:
            raise ValueError('no such observation')
        if word != 'forget':
            o['said'] = word
            home.save('observations.json', obs)
            return
        f = home.load('forgotten.json', {'messages': [], 'observations': []})      # written first: from here on a crash can't bring it back
        home.save('forgotten.json', {**f, 'messages': sorted({*f['messages'], *o['shows'], *o['against']}), 'observations': sorted({*f['observations'], oid}), 'again': True})
    purge()


def keep(new):
    """save freshly made observations without losing what the person said about them meanwhile"""
    with home.locked('observations'):
        now = {o['id']: o for o in home.load('observations.json', [])}
        # what they answered while this was being worked out was about the words they saw: keep those
        home.save('observations.json', [{**o, 'said': now[o['id']]['said'], 'text': now[o['id']]['text']} if o['id'] in now and now[o['id']]['said'] != o['said'] else o for o in new])
    purge()


def copies():
    """kept model answers and finished write-ups can repeat it: they go first, so a crash can't leave them, and again at the end"""
    shutil.rmtree(home.HOME / 'cache', ignore_errors=True)
    for name in ('pictures.json', 'diagnosis.md'):
        (home.HOME / name).unlink(missing_ok=True)


def purge(no_run=False):
    """take everything forgotten out of every file. Safe to run again at any time. A run that was going on may write some of it
    again, so `again` stays set until a pass is finished with no run at work: every run does one when it starts and when it ends."""
    f = home.load('forgotten.json')
    if not f:
        return
    gone, dead = set(f['messages']), set(f['observations'])
    recorded = {r['id'] for r in home.rows('record.jsonl') if r['reply'] in gone}
    lost = {*f.get('decisions', []), *recorded, *(x['id'] for x in home.rows('loop.jsonl') if x.get('reply') in gone)}
    word = lambda v: v if v in ('YES', 'NO', 'OWN') else '(forgotten)'

    def wipe(x):
        """its hits and misses still count, so forgetting can't make a score look better; the words go"""
        return {**x, **{k: word(x[k]) for k in ('pick', 'truth') if k in x and x['id'] in lost}, **({'reason': '', 'past': []} if 'reason' in x and (x['id'] in lost or lost & {*x['past'], *x.get('saw', [])}) else {})}      # it may quote what it saw without saying so
    found = recorded or any(wipe(x) != x for x in home.rows('loop.jsonl')) or any(c['id'] in gone for c in home.rows('chats.jsonl')) or any(o['id'] in dead for o in home.load('observations.json', []))
    if not found and not (no_run and f.get('again', True)):
        return                                                  # nothing of it is left: don't throw away answers a run still needs
    with home.locked('observations'):
        home.save('forgotten.json', {**home.load('forgotten.json'), 'decisions': sorted(lost)})      # a run may still log guesses on them
    copies()
    home.edit('answers.jsonl', lambda rows: [{**x, 'reason': '', 'past': []} if lost & {*(p['id'] for p in x.get('past', [])), *x.get('saw', [])} else x for x in rows])
    home.edit('loop.jsonl', lambda rows: [wipe(x) for x in rows])
    with home.locked('observations'):
        left = []
        for x in home.load('observations.json', []):
            x['checked'] = {i: s for i, s in x.get('checked', {}).items() if i not in gone}
            x['clear'] = [i for i in x.get('clear', []) if i not in gone]
            for k in ('shows', 'against'):
                x[k] = [i for i in x[k] if i not in gone]
            x['because'] = [i for i in x.get('because', []) if i not in dead]
            if x['id'] not in dead and (x['because'] if x['part'] == 'change' else x['shows'] or x['said']):
                left.append(x)
        home.save('observations.json', left)
    home.edit('chats.jsonl', lambda rows: [c for c in rows if c['id'] not in gone])
    home.edit('record.jsonl', lambda rows: [r for r in rows if r['id'] not in lost])
    copies()
    for left_over in home.HOME.glob('*.new'):                    # from a run that was killed; newer ones are being written right now
        if left_over.stat().st_mtime < time.time() - 3600:
            left_over.unlink(missing_ok=True)
    if no_run:
        with home.locked('observations'):
            now = home.load('forgotten.json')
            if now['messages'] == f['messages']:                 # else something was forgotten during this pass
                home.save('forgotten.json', {**now, 'again': False})
