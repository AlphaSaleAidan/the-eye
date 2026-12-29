"""Where one person's Eye lives. Everything it keeps is in this one folder, readable only by them. Nothing is written anywhere else."""
import datetime as dt
import fcntl
import json
import os
import uuid
from contextlib import contextmanager
from pathlib import Path

HOME = Path(os.environ.get('EYE_HOME') or '~/.the-eye').expanduser()
DEFAULTS = {'name': 'the owner', 'transcripts': ['~/.claude/projects'], 'since': '', 'ignore': [], 'cap_tokens': 30_000_000, 'at_once': 5,
            'models': {'small': 'claude-haiku-5-5', 'main': 'claude-sonnet-5-6', 'big': 'claude-opus-5-6'}}


def path(name):
    os.umask(0o077)
    p = HOME / name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def load(name, default=None):
    p = HOME / name
    return json.loads(p.read_text()) if p.exists() else default


def save(name, data):
    for again in (True, False):
        p = path(name)
        tmp = p.with_name(f'{p.name}.{uuid.uuid4().hex[:8]}.new')
        try:
            tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1))
            tmp.replace(p)
            return
        except FileNotFoundError:            # a forget emptied the folder at that very moment
            if not again:
                raise


def rows(name):
    """a line cut short by a crash is skipped, not fatal"""
    p, out = HOME / name, []
    for line in p.read_text(errors='replace').split('\n') if p.exists() else []:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def append(name, *data):
    with locked(name), open(path(name), 'a+b') as f:
        end = f.seek(0, os.SEEK_END)
        if end:
            f.seek(end - 1)
            if f.read(1) != b'\n':
                f.write(b'\n')
        f.write(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in data).encode())


def edit(name, change):
    """rewrite a file of rows; nothing appended meanwhile is lost"""
    with locked(name):
        p = path(name)
        tmp = p.with_name(f'{p.name}.{uuid.uuid4().hex[:8]}.new')
        tmp.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in change(rows(name))))
        tmp.replace(p)


def save_rows(name, data):
    edit(name, lambda _: data)


@contextmanager
def locked(name):
    """one at a time: training, learning and changing the rules never overlap themselves"""
    with open(path(name + '.lock'), 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        yield


def config():
    return {**DEFAULTS, **load('config.json', {})}


def now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.%fZ')
