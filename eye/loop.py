"""The learning loop. Walks the person's decisions in time order: guess blind, lock the guess in the log, open the real answer, learn it,
go on. The newest 20% is held back: nothing is ever tuned on it, and a type must pass on it as well."""
import collections
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed

from . import core, diagnose, gate, home, predict
from .decisions import is_choice, plain

BATCH = 50            # decisions per batch; sureness is worked out again after each one
MIN_CHOICES = 50      # fewer real choices than this and it doesn't guess at all
REFRESH = (0, 50, 100, 200, 400, 800, 1600, 3200, 6400)   # what it has learned is written up again at these points
HELD = .20


# ---- honest sureness ----
def steps(done, least=40):
    """how often guesses this sure were really right so far: steps of 40+ guesses that only go up, leaning low"""
    done, s, i = sorted(done, key=lambda g: -g['raw']), [], 0
    while i < len(done):
        j = i + least
        while j < len(done) and done[j]['raw'] == done[j - 1]['raw']:      # guesses that were equally sure stay together
            j += 1
        part, i = done[i:j], j
        if len(part) < least and s:
            s[-1] = [s[-1][0] + len(part), s[-1][1] + sum(g['ok'] for g in part), part[-1]['raw']]
        else:
            s.append([len(part), sum(g['ok'] for g in part), part[-1]['raw']])
    i = 0
    while i < len(s) - 1:
        if s[i][1] / s[i][0] < s[i + 1][1] / s[i + 1][0]:
            s[i:i + 2] = [[s[i][0] + s[i + 1][0], s[i][1] + s[i + 1][1], s[i + 1][2]]]
            i = max(0, i - 1)
        else:
            i += 1
    return [dict(n=n, right=r, from_raw=low, sure=round((r + 1) / (n + 2), 3)) for n, r, low in s]


def sure(raw, table):
    return next((s['sure'] for s in table if raw >= s['from_raw']), table[-1]['sure']) if table else 0


# ---- the log ----
def log():
    """guesses joined with their answers, by decision and arm"""
    out = {}
    for x in home.rows('loop.jsonl'):
        out.setdefault((x['arm'], x['id']), {}).update(x)
    return out


def done(arm='eye'):
    return sorted((x for (a, _), x in log().items() if a == arm and 'ok' in x), key=lambda x: (x['t'], x['id']))


def split(choices):
    """fixed once: decisions from this time on are held back"""
    s = home.load('split.json')
    if not s:
        s = dict(made=home.now(), held_from=choices[int(len(choices) * (1 - HELD))]['t'], history_to=choices[-1]['t'], choices=len(choices), held_share=HELD)
        s['held'] = sum(r['t'] >= s['held_from'] for r in choices)
        s['trained_on'] = s['choices'] - s['held']
        home.save('split.json', s)
    return s


def part_of(t, s):
    return 'history' if t < s['held_from'] else 'held' if t <= s['history_to'] else 'live'


def leaks(r, u, shown):
    """what must never be in a prompt: anything from this moment on, or the answer itself"""
    out = [f"later decision {x['id']}" for x in shown if x['t'] >= r['t'] or x['reply'] == r['reply']]
    said = plain(r['answer'])
    if len(said) >= 15 and r['answer'] not in r['options'] and said in plain(u) and said not in plain(' '.join([r['before'], r['q'], *(r['options'] + r['desc'] if r['src'] == 'form' else [])])) \
            and not any(said in plain(x['answer']) for x in shown):
        out.append('the answer itself')
    return out


def _on_disk(r, arm):
    """what the log itself says of this guess: is it locked, is its answer open. shortcut: reads the whole log, 20 ms at 4,000 lines"""
    x = log().get((arm, r['id']), {})
    return 'locked' in x, 'ok' in x


def _one(r, arm, u, near, shown, table, lock=None):
    """guess, lock, open. lock: a guess an earlier run locked and never opened; it stands, whatever the model would say now."""
    if core.log_step(*_on_disk(r, arm), False)[0]:
        lock = _lock(r, arm, u, near, shown, table)
    lock = lock or log().get((arm, r['id']))                      # locked by another run since this one started
    if not core.log_step(*_on_disk(r, arm), True)[0]:
        raise RuntimeError('an answer was about to be opened without a locked guess, or twice')
    truth, ok = predict.truth(r), predict.right(lock['pick'], r)          # opened only after the guess is on disk
    # a choice the gate would have stopped can't earn anything; a miss still counts unless the words alone stop it
    never = gate.by_words(r) or (gate.touches(r, strict=True) if ok and arm == 'eye' and r['type'] in gate.MAY_EARN and lock['sure'] >= gate.BAR else '')
    open_ = dict(id=r['id'], arm=arm, opened=home.now(), truth=truth, ok=ok, always_yes=predict.right(predict.suggested(r), r), never=never, acts=gate.would_act(lock['pick'], lock['sure']) and not never)
    home.append('loop.jsonl', open_)
    return {**lock, **open_}


def _lock(r, arm, u, near, shown, table):
    g = predict.ask_guess(r, u, near)
    lock = dict(id=r['id'], reply=r['reply'], arm=arm, t=r['t'], type=r['type'], pick=g['pick'], raw=g['raw'], sure=sure(g['raw'], table), reason=g['reason'], past=g['past'], saw=[x['id'] for x in shown],
                locked=home.now(), prompt=hashlib.sha256(u.encode()).hexdigest()[:16], newest_seen=max((x['t'] for x in shown), default=''), leaks=leaks(r, u, shown))
    home.append('loop.jsonl', lock)
    return lock


def pictures(chats, marks, times):
    """what it had learned at each refresh point, from messages before that moment only"""
    kept = home.load('pictures.json', {})
    obs, last = [], ''
    for m in marks:
        if m == 0:
            continue
        when = times[m]
        if when not in kept:
            obs = diagnose.build([c for c in chats if c['t'] < when], obs, last, when, checked=False)
            kept[when] = obs
            home.save('pictures.json', kept)
        obs, last = kept[when], when
    return kept


def train(chats, record, compare=True, say=print):
    """walk every decision not guessed yet. Safe to kill at any moment: locked guesses are kept and the rest continue."""
    choices = [r for r in record if is_choice(r)]
    if len(choices) < MIN_CHOICES:
        say(f'Only {len(choices)} real choices found. It needs {MIN_CHOICES} before it starts guessing: {MIN_CHOICES - len(choices)} more.')
        return False
    s, had = split(choices), log()
    marks, times = [m for m in REFRESH if m < len(choices)], [r['t'] for r in choices]
    seen_to = home.load('observed.json', {}).get('to', '')
    for b in range(0, len(choices), BATCH):
        batch = choices[b:b + BATCH]
        gone, learned = set(home.load('forgotten.json', {}).get('messages', [])), diagnose.picture(home.load('observations.json', []))      # they can forget something while this runs
        todo = [(r, arm) for i, r in enumerate(batch) for arm in (['eye', 'blank'] if compare and (b + i) % 2 == 0 else ['eye']) if r['reply'] not in gone and 'ok' not in had.get((arm, r['id']), {})]
        if not todo:
            continue
        # sureness only ever comes from earlier answers, and never from the held-back part
        before = [x for x in done() if x['t'] < min(batch[0]['t'], s['held_from'])]
        table = steps(before) if len(before) >= BATCH else []
        mark = max(m for m in marks if m <= b)
        # history: what it had learned by then. New decisions: what it had learned before they came in.
        old = diagnose.picture(pictures(chats, [m for m in marks if m <= mark], times)[times[mark]]) if mark and batch[0]['t'] <= s['history_to'] else ''
        memory, jobs, learnt = predict.Memory(), [], [False] * len(record)
        with ThreadPoolExecutor(home.config()['at_once']) as ex:
            for (r, arm), shown in zip(todo, core.visible([r for r, _ in todo], record, gone)):
                if any(had_it and not ok for had_it, ok in zip(learnt, shown)):      # an older decision that came in late: start its past afresh
                    memory, learnt = predict.Memory(), [False] * len(record)
                for i, ok in enumerate(shown):                            # learn everything that was answered before this one
                    if ok and not learnt[i]:
                        learnt[i] = True
                        memory.add(record[i])
                picture = old if r['t'] <= s['history_to'] else learned if seen_to < r['t'] else ''      # never notes made after this moment
                u, near, late = predict.prompt(r, memory, picture) if arm == 'eye' else predict.prompt(r)
                jobs.append(ex.submit(_one, r, arm, u, near, near + late, table, had.get((arm, r['id']))))
            for j in as_completed(jobs):
                j.result()
        d = done()
        say(f"{min(b + BATCH, len(choices))}/{len(choices)} decisions, right so far {sum(x['ok'] for x in d)}/{len(d)}, always-yes {sum(x['always_yes'] for x in d)}/{len(d)}", flush=True)
    home.save('sureness.json', steps([x for x in done() if x['t'] < s['held_from']]))
    return True


# ---- what the log shows ----
def between(right, n):
    """the range the true rate is in, 19 times in 20 (Wilson)"""
    if not n:
        return 0, 1
    p, z = right / n, 1.96
    mid, half = p + z * z / (2 * n), z * ((p * (1 - p) + z * z / (4 * n)) / n) ** .5
    return (mid - half) / (1 + z * z / n), (mid + half) / (1 + z * z / n)


def tally(xs, k='ok'):
    return dict(right=sum(x[k] for x in xs), n=len(xs))


def score():
    """by type, part, and per 50 decisions, always beside always-yes and the same model with no memory"""
    s, d, blank = home.load('split.json'), done(), {x['id']: x for x in done('blank')}
    if not s or not d:
        return None
    d = [dict(x, part=part_of(x['t'], s)) for x in d]
    both = lambda xs: dict(eye=tally(xs), always_yes=tally(xs, 'always_yes'), same_rows=dict(eye=tally([x for x in xs if x['id'] in blank]), no_memory=tally([blank[x['id']] for x in xs if x['id'] in blank])))
    types = collections.defaultdict(dict)
    for ty in sorted({x['type'] for x in d}):
        for part in ('history', 'held', 'live'):
            types[ty][part] = both([x for x in d if x['type'] == ty and x['part'] == part])
    return dict(all=both(d), named=both([x for x in d if x['pick'] != predict.OWN]), other=both([x for x in d if x['pick'] == predict.OWN]), parts={p: both([x for x in d if x['part'] == p]) for p in ('history', 'held', 'live')}, types=types,
                curve=[dict(to=min(i + 50, len(d)), t=d[min(i + 49, len(d) - 1)]['t'][:10], **both(d[i:i + 50])) for i in range(0, len(d), 50)],
                sureness=[dict(says=v, **tally([x for x in d if x['part'] == 'held' and x['sure'] == v])) for v in sorted({x['sure'] for x in d if x['part'] == 'held'}, reverse=True)],
                leaks=sum(bool(x['leaks']) for x in d), split=s)
