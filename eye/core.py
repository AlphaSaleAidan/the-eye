"""The Eye's five rules in one place. On most Linux machines a small program answers, built from Rattle code whose rules are proved (see
core/README.md). Anywhere else, or if that program does not run, the same rules in Python answer. `eye core` says which one is running."""
import functools
import os
import platform
import subprocess
from pathlib import Path

PROGRAM = Path(__file__).parent.parent / 'core' / 'bin' / 'eyecore-linux-x86_64'
KINDS = ('look', 'wording', 'build', 'plan', 'process')      # what may ever be earned; every other kind is the person's
BAR, NEED, NEED_HELD = 900, 50, 10
ASK, SHADOW, GO = 0, 1, 2


class Failed(RuntimeError):
    """the core broke in the middle of its work: nothing is chosen, the person is asked"""


def _run(lines):
    try:
        r = subprocess.run([PROGRAM], input='\n'.join(lines) + '\n', capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise Failed('the core did not run') from e
    out = r.stdout.split('\n')[:-1]
    if r.returncode or len(out) != len(lines) or 'bad' in out:
        raise Failed('the core gave no clear answer')
    return out


def should_run():
    """Linux on x86-64 with AVX2, so most processors since 2013"""
    try:
        return platform.system() == 'Linux' and platform.machine() == 'x86_64' and {'avx2', 'bmi2'} <= set(Path('/proc/cpuinfo').read_text().split())
    except OSError:
        return False


@functools.cache
def proved():
    """is the proved program answering? Asked once, with a question whose answer is known. EYE_CORE=python turns it off."""
    if os.environ.get('EYE_CORE') == 'python' or not should_run():
        return False
    try:
        return _run(['l 0 0 1', 'l 0 0 0']) == ['0 0 0', '1 1 0']
    except Failed:
        return False


def visible(rows, record, gone=()):
    """Rules 2 and 5. For each row: which decisions on record its guess may be shown. Only earlier ones, no other part of the
    same reply, nothing the person told it to forget. -> one list of true/false per row"""
    if not rows or not record:
        return [[] for _ in rows]
    if not proved():
        return [[p['t'] < r['t'] and p['reply'] != r['reply'] and p['reply'] not in gone for p in record] for r in rows]
    when = {t: i for i, t in enumerate(sorted({x['t'] for x in [*rows, *record]}))}            # only the order of moments matters
    who = {x: i for i, x in enumerate({x['reply'] for x in [*rows, *record]} | set(gone))}
    past = ','.join(f"{when[p['t']]}:{who[p['reply']]}" for p in record)
    out = _run([f"v {when[r['t']]} {who[r['reply']]} {','.join(str(who[g]) for g in gone) or '-'} {past}" for r in rows])
    return [[c == '1' for c in line[1:]] for line in out]


def log_step(locked, opened, open_it):
    """Rule 1. May this guess be locked (open_it false) or its answer opened (open_it true)? -> allowed, locked, opened"""
    if proved():
        return tuple(x == '1' for x in _run([f'l {locked:d} {opened:d} {open_it:d}'])[0].split())
    ok = locked and not opened if open_it else not locked
    return ok, locked or ok, opened or (ok and open_it)


def _digits(cases):
    return ''.join(f"{16 * c['held'] + 8 * c['acts'] + 4 * c['ok'] + 2 * c['always_yes'] + c['recent']:02}" for c in cases) or '-'


def earned(cases):
    """Rule 3. cases: one kind's blind record, oldest first, each with held, acts, ok, always_yes, recent (true or false)
    -> how many it was sure of and right about since the last miss, and whether the kind is earned"""
    if proved():
        since, yes = _run(['e ' + _digits(cases)])[0].split()
        return int(since), yes == '1'
    since = 0
    for c in cases:
        if c['acts'] and not c['held']:
            since = since + 1 if c['ok'] else 0
    n = lambda f: sum(map(f, cases))
    sure, wrong = n(lambda c: c['held'] and c['acts']), n(lambda c: c['held'] and c['acts'] and not c['ok'])
    beats = all(n(lambda c: c['held'] == h and c['ok']) > n(lambda c: c['held'] == h and c['always_yes']) for h in (False, True))
    return since, since >= NEED and beats and sure >= NEED_HELD and wrong * 10 <= sure and n(lambda c: c['acts'] and not c['ok'] and c['recent']) < 2


def answer(off, kind, subject, can_act, sure, on, cases):
    """Rules 3 and 4. subject: what the choice touches on the never list, '' for nothing -> ASK, SHADOW (ask, and say its pick) or GO"""
    k, sure = KINDS.index(kind) if kind in KINDS else 99, round(sure * 1000)
    if proved():
        return int(_run([f'a {off:d} {k} {bool(subject):d} {can_act:d} {sure} {on:d} {_digits(cases)}'])[0])
    if off or k == 99 or subject or not can_act or sure < BAR:
        return ASK
    return GO if on and earned(cases)[1] else SHADOW


def which():
    return 'the proved core (Rattle)' if proved() else 'the same rules in Python, not proved'
