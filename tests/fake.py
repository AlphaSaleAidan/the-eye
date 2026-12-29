"""A stand-in for the model, and made-up chats, so the tests need no account and send nothing."""
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from eye import decisions, diagnose, gate, home, judge, llm, predict  # noqa: E402

SENT = []          # every prompt that would have left the machine
DIE_AFTER = [None]
LAZY = [0]         # leave a row out of batches bigger than this


def answer(system, user, schema, model):
    SENT.append(user)
    if DIE_AFTER[0] is not None:
        DIE_AFTER[0] -= 1
        if DIE_AFTER[0] < 0:
            raise KeyboardInterrupt
    numbers = lambda rx: [int(n) for n in re.findall(rx, user, re.M)]
    if system == decisions.EXTRACT:
        out = []
        for n, before, reply in re.findall(r'<excerpt n=(\d+)>\n<BEFORE>\n(.*?)\n</BEFORE>\n<REPLY>\n(.*?)\n</REPLY>', user, re.S):
            q = re.findall(r'[^.\n]*\?', before)[-1].strip()
            out.append(dict(n=int(n), who='person', items=[dict(q=q, options=[], rec='', answer=reply, choice='')]))
        got = dict(replies=out)
    elif system == decisions.SORT:
        kind = lambda q: next((t for w, t in (('color', 'look'), ('Send', 'message'), ('title', 'wording')) if w in q), 'plan')
        got = dict(t=[dict(n=int(n), type=kind(q)) for n, q in re.findall(r'^(\d+)\. (.*)$', user, re.M)])
        if LAZY[0] and len(got['t']) > LAZY[0]:
            got['t'].pop()
    elif system == decisions.SETTLE:
        got = dict(a=[{'n': int(n), 'is': 'no' if re.match(r'no\b', s) else 'different' if s.startswith('make it') else 'same', 'choice': ''} for n, s in re.findall(r'<item n=(\d+)>.*?THEY SAID: (.*?)\n</item>', user, re.S)])
    elif system == predict.SYSTEM:
        got = dict(chances=[dict(n=0, p=.95), dict(n=1, p=.05)], reason='They usually say yes.', past=[0] if '<past_answers' in user else [])
    elif system == diagnose.NOTES:
        got = dict(notes=[dict(part='approves', text='They say yes to small steps.', shows=[n for n in numbers(r'^(\d+)\. ') if n % 3], against=[]),
                          dict(part='rejects', text='They turn down anything pushy.', shows=[n for n in numbers(r'^(\d+)\. ') if n % 3 == 0], against=[])],
                   program=[int(n) for n in re.findall(r"^(\d+)\. .*They said: '#\d+ lead", user, re.M)])
    elif system == diagnose.FOLD:
        old = dict((p, i) for i, p in re.findall(r'^(\w{8}) \[(\w+)\]', user, re.M))
        new = re.findall(r'^(n[\d.]+) \[(\w+)\] (.*) \(\d+ messages\)$', user, re.M)
        parts = dict.fromkeys(p for _, p, _ in new)
        got = dict(observations=[dict(was=old.get(p, ''), part=p, text=next(t for _, q, t in new if q == p) + (' Still true.' if p in old else ''), **{'from': [i for i, q, _ in new if q == p]}, against=[]) for p in parts],
                   change=[dict(text='Show one small step at a time.', because=[new[0][0]])])
    elif system == diagnose.CHECK:
        got = dict(m=[dict(n=n, side='shows') for n in numbers(r'^(\d+)\. ')], clearest=numbers(r'^(\d+)\. ')[:2])
    elif system == gate.SYSTEM:
        got = dict(touches=[])
    elif system == judge.SYSTEM:
        got = dict(accept=.4, first='Too busy.', reason='They cut things down.')
    else:
        raise AssertionError('unknown prompt')
    return got, 100, 0.0


llm._claude, llm.WAIT = answer, 0


def chat(i, reply='yes', q='Do step {i} next?', day=None):
    """one exchange, as Claude Code writes it"""
    t = f'2026-{1 + i // 600:02}-{1 + i // 25 % 28:02}T{i % 24:02}:{i // 24 % 60:02}:00.000Z' if day is None else day
    return [dict(type='assistant', timestamp=t, uuid=f'a{i}', message=dict(content=[dict(type='text', text=f'The last part works. {q.format(i=i)}')])),
            dict(type='user', timestamp=t.replace('00.000Z', '30.000Z'), uuid=f'u{i}', origin=dict(kind='human'), message=dict(content=reply))]


def fresh(chats, **config):
    """an empty Eye with these chats on the machine"""
    SENT.clear()
    DIE_AFTER[0], LAZY[0] = None, 0
    root = Path(tempfile.mkdtemp(prefix='eye-test-'))
    (root / 'chats').mkdir()
    (root / 'chats' / 'one.jsonl').write_text(''.join(json.dumps(x) + '\n' for c in chats for x in c))
    home.HOME = root / 'home'
    home.save('config.json', dict(name='Mara', transcripts=[str(root / 'chats')], **config))
    return root


def everything_kept():
    """all it holds, except the bare ids it must remember to leave alone"""
    return ''.join(p.read_text(errors='replace') for p in home.HOME.rglob('*') if p.is_file() and p.name != 'forgotten.json')
