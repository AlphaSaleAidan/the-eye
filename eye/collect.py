"""Reads a person's own past AI chats (Claude Code transcripts): what they typed, what the assistant had just said, and the question
forms they answered. Secrets and contact details are hidden here, before anything is kept."""
import collections
import datetime as dt
import glob
import io
import json
import os
import re
import subprocess
from concurrent.futures import ProcessPoolExecutor

from . import home
from .clean import clean, deep

NOT_TYPED = re.compile(r'^\s*(<(command|local-command|bash|task-|system-|pasted)|/|\[Request interrupted|\[SYSTEM|\[Image)|API Error|session is being continued', re.I)


def text(content):
    if isinstance(content, str):
        return content
    return '\n'.join(b.get('text', '') for b in content or [] if isinstance(b, dict) and b.get('type') == 'text')


def _lines(file):
    if not file.endswith('.zst'):
        with open(file, errors='replace') as f:
            yield from f
        return
    p = subprocess.Popen(['zstd', '-dcq', file], stdout=subprocess.PIPE)
    yield from io.TextIOWrapper(p.stdout, errors='replace')
    p.wait()


def read_file(job):
    """one transcript -> what was typed, and the forms that were answered"""
    file, since = job
    out, before = [], ''
    for line in _lines(file):
        if '"type":"user"' not in line.replace('": "', '":"') and '"type":"assistant"' not in line.replace('": "', '":"'):
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get('isSidechain') or d.get('type') not in ('user', 'assistant') or not isinstance(d.get('message'), dict):
            continue
        said = text(d['message'].get('content'))
        if d['type'] == 'assistant':
            before = said if said.strip() else before
            continue
        if d.get('timestamp', '') < since or d.get('isMeta') or d.get('isCompactSummary'):
            continue
        told = lambda n: clean(before[-20000:])[-n:]          # cleaned before it is cut, so a secret is never cut in half
        base, result = dict(id=d.get('uuid', ''), t=d['timestamp']), d.get('toolUseResult')
        if isinstance(result, dict) and isinstance(result.get('answers'), dict) and isinstance(result.get('questions'), list):
            answers = {q: a if isinstance(a, str) else ', '.join(map(str, a)) if isinstance(a, list) else str(a) for q, a in result['answers'].items()}
            form = [q for q in result['questions'] if isinstance(q, dict) and isinstance(q.get('question'), str)]
            out.append({**base, **deep({'form': form, 'answers': answers}, ours=False), 'before': told(1500)})
        elif said.strip() and (d.get('origin') or {'kind': 'human'}).get('kind') == 'human' and not result and not NOT_TYPED.search(said) and len(said) <= 2500:
            out.append({**base, 'say': clean(said), 'before': told(5000)})
    return out


def collect():
    """-> all chat lines so far, oldest first. Only files that changed since last time are read again."""
    c, seen = home.config(), home.load('files.json', {})
    since = c['since'] or '2000'
    files = {}
    for folder in c['transcripts']:
        for f in glob.glob(os.path.join(glob.escape(os.path.expanduser(folder)), '**', '*.jsonl*'), recursive=True):
            real = os.path.realpath(f)
            if dt.datetime.fromtimestamp(os.path.getmtime(real)).isoformat() >= since:
                files[real] = os.path.getmtime(real)
    todo = sorted((f for f, m in files.items() if seen.get(f) != m), key=os.path.getsize, reverse=True)
    gone = set(home.load('forgotten.json', {}).get('messages', []))
    chats = {r['id']: r for r in home.rows('chats.jsonl') if r['id'] not in gone}
    with ProcessPoolExecutor(min(5, os.cpu_count() or 1)) as ex:
        for found in ex.map(read_file, [(f, since) for f in todo]):
            for r in found:
                if r['id'] not in gone:
                    chats.setdefault(r['id'], r)
    # programs type into the same box: drop the person's own ignore patterns, and long lines repeated across many chats
    ignore = [re.compile(x, re.I) for x in c['ignore']]
    same = lambda r: re.sub(r'[\d#]+', '', r['say'].lower())[:70]
    often = collections.Counter(same(r) for r in chats.values() if 'say' in r and len(r['say']) > 40)
    keep = [r for r in chats.values() if 'say' not in r or not (often[same(r)] > 3 or any(x.search(r['say']) for x in ignore))]
    keep.sort(key=lambda r: r['t'])
    home.save_rows('chats.jsonl', keep)
    home.save('files.json', files)
    return keep
