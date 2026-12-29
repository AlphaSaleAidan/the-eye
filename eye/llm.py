"""One question to Claude, one answer in a fixed shape. Uses the `claude` command already on this machine, with no tools, no memory
and no saved session. Counts every token and stops at the cap the person set."""
import hashlib
import json
import os
import subprocess
import tempfile
import time

from . import home
from .clean import clean

QUIET = ['CLAUDE_MDS', 'AUTO_MEMORY', 'ORG_MEMORY', 'BUNDLED_SKILLS', 'CLAUDE_API_SKILL', 'CLAUDE_CODE_SKILL', 'GIT_INSTRUCTIONS', 'NONESSENTIAL_TRAFFIC']


KEEP = ('CLAUDE_CONFIG_DIR', 'CLAUDE_CODE_OAUTH_TOKEN', 'CLAUDE_CODE_USE_BEDROCK', 'CLAUDE_CODE_USE_VERTEX', 'CLAUDE_CODE_USE_FOUNDRY')   # how the person signs in
WAIT = 5   # seconds before the second try; six times that before the third


class CapReached(Exception):
    pass


class SwitchedOff(CapReached):
    """the person's off switch: nothing is sent while it is off, also in the middle of a run"""


def spent():
    rows = home.rows('usage.jsonl')
    return dict(calls=len(rows), tokens=sum(r['tokens'] for r in rows), dollars=round(sum(r['dollars'] for r in rows), 2))


class Failed(RuntimeError):
    """a call that gave no usable answer; what it used still counts"""

    def __init__(self, why, tokens=0, dollars=0):
        super().__init__(why)
        self.used = tokens, dollars


def _claude(system, user, schema, model):
    env = {k: v for k, v in os.environ.items() if not k.startswith('CLAUDE') or k in KEEP}
    env.update({f'CLAUDE_CODE_DISABLE_{k}': '1' for k in QUIET})
    cmd = ['claude', '-p', '--model', model, '--setting-sources', '', '--strict-mcp-config', '--mcp-config', '{"mcpServers":{}}', '--no-session-persistence',
           '--tools', '', '--system-prompt', system, '--json-schema', json.dumps(schema), '--output-format', 'json']
    try:
        r = subprocess.run(cmd, input=user, capture_output=True, text=True, env=env, cwd=tempfile.gettempdir(), timeout=600)
        d = json.loads(r.stdout)
    except subprocess.TimeoutExpired:
        raise Failed('the model took over 10 minutes', (len(system) + len(user)) // 3 + 5000) from None      # an estimate: a stopped call reports nothing
    except ValueError:
        raise Failed('the claude command gave no answer', (len(system) + len(user)) // 3) from None
    if not isinstance(d, dict):
        raise Failed('the claude command gave no answer', (len(system) + len(user)) // 3)
    u = d.get('usage') or {}
    used = sum(u.get(k) or 0 for k in ('input_tokens', 'output_tokens', 'cache_creation_input_tokens', 'cache_read_input_tokens')), d.get('total_cost_usd') or 0
    if d.get('is_error'):
        raise Failed(clean(str(d.get('result')))[:200], *used)
    try:
        return (d.get('structured_output') or json.loads(d['result']), *used)
    except (ValueError, KeyError, TypeError):
        raise Failed('the answer was not in the right shape', *used) from None


def ask(system, user, schema, size='main', good=lambda answer: isinstance(answer, dict)):
    """Answers are kept in the cache folder, so a run that is killed picks up where it stopped without paying twice.
    An answer that is not `good` is never kept: it is asked again, and after three tries this raises RuntimeError."""
    c = home.config()
    model, user = c['models'][size], clean(user)
    key = hashlib.sha256('\0'.join([system, user, json.dumps(schema), model]).encode()).hexdigest()[:32]
    kept = home.load(f'cache/{key}.json')
    if kept is not None and good(kept):
        return kept
    for attempt in range(3):
        if home.load('rules.json', {}).get('off_switch'):
            raise SwitchedOff('The Eye is switched off, so it sent nothing. Switch it on with: eye on')
        if spent()['tokens'] >= c['cap_tokens']:   # shortcut: calls already in flight can overshoot by a few; fine for a cap in the millions
            raise CapReached(f"stopped at your cap of {c['cap_tokens']:,} tokens; raise it with `eye cap <tokens>` and run again")
        try:
            answer, tokens, dollars = _claude(system, user, schema, model)
            failed = ''
        except Failed as e:
            (tokens, dollars), failed = e.used, str(e)
        home.append('usage.jsonl', dict(t=home.now(), model=model, tokens=tokens, dollars=dollars))      # counted before anything can go wrong with it
        try:
            failed = failed or ('' if good(answer) else 'the model left something out')
        except (KeyError, TypeError, AttributeError):
            failed = 'the answer was not in the right shape'
        if not failed:
            home.save(f'cache/{key}.json', answer)
            return answer
        if attempt < 2:
            time.sleep(WAIT * 6 ** attempt)
    raise RuntimeError(failed)
