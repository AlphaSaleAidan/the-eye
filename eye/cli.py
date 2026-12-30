"""eye - learns how you decide from your own AI chats, and says what you would pick.

  eye start                      set up and train on your past chats (safe to stop and run again)
  eye ask "question" [--options "a|b"] [--suggest "a"] [--context "what you'd have been told"] [--by who] [--json]
  eye judge FILE [--kind "home page"]     would you accept this work, and what would you say first?
  eye page                       what it learned about you, its score, its latest choices, your switches
  eye diagnose                   the one-page diagnostic of how you decide and where the AI fails you
  eye score [--json]             blind score by type, beside always-yes and a model with no memory (--json: counts only, safe to share)
  eye say ID right|wrong|forget  answer an observation back
  eye overrule ID ["what you wanted"]     say no to one of its answers; it learns from that
  eye allow TYPE | eye stop TYPE          switch an earned type on or off
  eye off | eye on               the off switch for everything
  eye learn                      read new chats (run it daily)
  eye core                       which core is running: the proved one, or the same rules in Python
  eye daily | eye answers | eye cap TOKENS | eye demo"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from . import choose, core, home, llm, run

SENT = """What happens to your chats:
- Read on this machine, from: {folders}
- Passwords, keys, card and ID numbers, emails, phones and street addresses are hidden first. Names of people are not.
- What is left goes to Claude through the `claude` command you already use, in small pieces. Nothing goes anywhere else.
- Everything the Eye keeps is in {home}. Delete that folder and it is gone.
- It stops at {cap:,} tokens. Change that any time with `eye cap <tokens>`."""


def ask_person(question, default):
    got = input(f'{question} [{default}]: ').strip() if sys.stdin.isatty() else ''
    return got or default


def start(a):
    c = home.config()
    if not home.load('config.json'):
        c['name'] = a.name or ask_person('Your name', os.environ.get('USER') or 'me')
        c['transcripts'] = a.chats or [ask_person('Folder with your Claude Code chats', c['transcripts'][0])]
        c['cap_tokens'] = a.cap or int(ask_person('Most tokens to use', c['cap_tokens']))
    given = dict(name=a.name, transcripts=a.chats, cap_tokens=a.cap, since=a.since, at_once=a.at_once)
    c.update({k: v for k, v in given.items() if v})
    print(SENT.format(folders=', '.join(c['transcripts']), home=home.HOME, cap=c['cap_tokens']))
    if not a.yes and ask_person('Start? (yes/no)', 'no').lower() not in ('y', 'yes'):
        sys.exit('Nothing was read or sent.')
    home.save('config.json', c)
    print(json.dumps(run.learn(compare=a.compare)))
    print(run.report())
    print('\nNext: eye page')


def demo():
    """the whole thing on made-up chats, with the model's answers already in the repo: no account needed, nothing sent"""
    sample = Path(__file__).parent.parent / 'sample'
    home.HOME = Path(tempfile.mkdtemp(prefix='eye-demo-'))
    home.save('config.json', {**home.load(sample / 'config.json'), 'transcripts': [str(sample / 'chats')]})
    for key, answer in home.load(sample / 'answers.json').items():
        home.save(f'cache/{key}.json', answer)
    def refuse(*_):
        raise SystemExit('The demo has no stored answer for this step, and it never asks the model.')
    llm._claude = refuse


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cmd, rest = (argv[0], argv[1:]) if argv else ('help', [])
    p = argparse.ArgumentParser(prog=f'eye {cmd}')
    flag = p.add_argument
    try:
        if cmd == 'start':
            flag('--name'), flag('--chats', action='append'), flag('--since'), flag('--cap', type=int), flag('--at-once', type=int, help='how many questions to the model at the same time (5)'), flag('--yes', action='store_true'), flag('--compare', action='store_true', help='also run a model with no memory on every other decision')
            start(p.parse_args(rest))
        elif cmd == 'ask':
            flag('question'), flag('--options', default=''), flag('--suggest', default=''), flag('--context', default=''), flag('--by', default=''), flag('--json', action='store_true')
            a = p.parse_args(rest)
            out = choose.ask(a.question, [x.strip() for x in a.options.split('|') if x.strip()], a.suggest, a.context, a.by)
            print(json.dumps(out) if a.json else choose.say(out))
        elif cmd == 'judge':
            from .judge import judge
            flag('file'), flag('--kind', default='')
            a = p.parse_args(rest)
            print(json.dumps(judge(Path(a.file).read_text(errors='replace'), a.kind), indent=1))
        elif cmd == 'core':
            print(f"Running on {core.which()}.")
        elif cmd == 'learn':
            print(json.dumps(run.learn()))
        elif cmd == 'diagnose':
            f = home.HOME / 'diagnosis.md'
            print(f.read_text() if f.exists() else run.learn() and f.read_text())
        elif cmd == 'score':
            print(json.dumps(run.totals(), indent=1) if '--json' in rest else run.report())
        elif cmd == 'say' and len(rest) == 2:
            from .diagnose import answer_back
            answer_back(*rest)
            print('Done. It counts from the next guess on.' if rest[1] != 'forget' else 'Forgotten, with the messages behind it.')
        elif cmd == 'overrule' and rest:
            choose.overrule(rest[0], ' '.join(rest[1:]))
            print('Overruled. It counts as a miss and it learned from it.')
        elif cmd in ('allow', 'stop') and len(rest) == 1:
            if cmd == 'allow' and (not sys.stdin.isatty() or ask_person(f'Let the Eye choose {rest[0]} for you without asking? (yes/no)', 'no').lower() not in ('y', 'yes')):
                sys.exit('Not switched on. Only you can do this, in your own terminal or on your page.')
            choose.switch(rest[0], cmd == 'allow')
            print(f"{rest[0]}: {'on' if cmd == 'allow' else 'off'}")
        elif cmd in ('off', 'on'):
            if cmd == 'on' and (not sys.stdin.isatty() or ask_person('Switch the Eye back on? (yes/no)', 'no').lower() not in ('y', 'yes')):
                sys.exit('Still off. Only you can switch it back on, in your own terminal or on your page.')
            choose.off_switch(cmd == 'off')
            print('The Eye is off. It reads, sends and answers nothing until you run: eye on' if cmd == 'off' else 'The Eye is on.')
        elif cmd == 'cap' and len(rest) == 1:
            home.save('config.json', {**home.config(), 'cap_tokens': int(rest[0])})
            print(f"Cap {int(rest[0]):,} tokens; used so far {llm.spent()['tokens']:,}.")
        elif cmd == 'daily':
            print('\n'.join(choose.daily()))
        elif cmd == 'answers':
            print('\n\n'.join(f"{a['t'][:16]} {a['q'][:200]}\n{choose.say(a)}" for a in list(choose.answers().values())[-5:] if 'act' in a) or 'Nothing asked yet.')
        elif cmd == 'demo':
            demo()
            run.learn(print if '--json' not in rest else lambda *a, **k: None, compare=True)
            print(json.dumps(run.totals(), indent=1)) if '--json' in rest else print(run.report(), (home.HOME / 'diagnosis.md').read_text(), sep='\n\n')
            if '--page' in rest:
                from .page import serve
                serve()
            shutil.rmtree(home.HOME)
        elif cmd == 'page':
            from .page import serve
            flag('--port', type=int, default=4911)
            serve(p.parse_args(rest).port)
        else:
            sys.exit(__doc__)
    except KeyboardInterrupt:
        sys.exit('\nStopped. Nothing is lost. Run the same command again to go on from here.')
    except (ValueError, llm.CapReached) as e:
        sys.exit(str(e))
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        sys.exit(f'Stopped: {e}\nNothing is lost. Run the same command again to go on from here.')
