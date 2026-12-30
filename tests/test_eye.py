"""python3 -m unittest discover tests   (no account needed, nothing is sent)"""
import json
import os
import random
import shutil
import subprocess
import sys
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import fake
from eye import choose, core, diagnose, gate, home, llm, loop, page, predict, run
from eye import collect, decisions
from eye.clean import clean, deep

quiet = lambda *a, **k: None
YES = dict(pick='YES', raw=.99, sure=.99, reason='test', past=[])


def record(types=('plan',), n=60, ok=True, sure=.95, held=.2):
    """a finished blind record: n decisions, all sure; the type beats always-yes because yes was wrong on the last of every ten"""
    rows = [dict(id=f'r{i}', arm='eye', t=f'2026-01-{1 + i * 27 // n:02}T{i % 24:02}:00:00', type=types[i % len(types)], pick='YES' if i // len(types) % 10 else 'Blue', raw=.9, sure=sure, reason='', past=[], leaks=[],
                 ok=ok, always_yes=bool(i // len(types) % 10), never='', acts=ok and sure >= .9) for i in range(n)]
    home.save_rows('loop.jsonl', rows)
    home.save('split.json', dict(held_from=rows[int(n * (1 - held))]['t'], history_to=rows[-1]['t'], held=int(n * held), choices=n))


class Clean(unittest.TestCase):
    def test_planted(self):
        for bad in ('sk_test_' + 'a1B2' * 6, 'AKIA' + 'A1B2C3D4E5F6G7H8', '4242 4242 4242 4242', 'dana@example.com', '(202) 555-0142', '+1 202-555-0142', '2025550142', '123-45-6789', '14 Harbor View Road', 'Kite!Demo2026x'):
            line = f'the password is {bad} ok' if bad.startswith('Kite') else f'use {bad} for it'
            self.assertNotIn(bad, clean(line), bad)

    def test_odd_text_does_not_hang_it(self):
        for s in ('token-' * 3000, '-' * 20000, '| a | b ' * 2500, 'aB3/' * 5000, 'x=1;' * 5000, 'password ' * 2200, 'Harbor View ' * 1700, '12 ' * 7000, 'a' * 20000, 'a.b@' * 5000):
            t = time.time()
            clean(s)
            self.assertLess(time.time() - t, 2, s[:20])

    def test_ordinary_text_is_left_alone(self):
        for ok in ('Ship 3 of 12 on 2026-03-04 at 14:30', 'version 1.20.3, 640x480, order #20481', 'the way we do it, 2 at a time', 'pass the test first', 'src/app/page-2.tsx line 104'):
            self.assertEqual(clean(ok), ok)

    def test_shapes_people_really_paste(self):
        for bad, line in {
            'hunter22x': 'DB_PASSWORD=hunter22x', 'abc123def456ghi': 'API_KEY=abc123def456ghi', 'Winter24': 'pwd: Winter24', 'hunter22': 'my password hunter22', 'correcthorsebattery': 'password is correcthorsebattery',
            'blue kite 77': 'password: "blue kite 77"', 'wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY': 'aws wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY', 'T00/B00/x1y2': 'https://hooks.slack.com/services/T00/B00/x1y2',
            'ab12cd34': 'https://a.example/x?token=ab12cd34', 'lQOYBF': '-----BEGIN PGP PRIVATE KEY BLOCK-----\nlQOYBF\n-----END PGP PRIVATE KEY BLOCK-----', '7946': '+44 20 7946 0958', '900123': '07700 900123', '0142': '(202)555-0142',
                'WEST': 'GB82 WEST 1234 5698 7654 32', 'harbor': '14 harbor view road', '4821': 'the code is 4821', 'hunter23': 'PASS=hunter23', 'hunter24x': 'DB_PASS=hunter24x', 'abc123dez': 'AUTH_KEY=abc123dez', 'hunter25': 'pw hunter25',
                'abc123def457': 'api key is abc123def457', 'Kites2026': 'password - Kites2026', 'Marlow': '4 Marlow Drive', '482913': 'code: 482913', '482914': 'your code 482914'}.items():
            self.assertNotIn(bad, clean(line), line)
        for ok in ('put it in 3 Google Drive folders', '2 Kite Court cases', 'commit 3f786850e387550fdab836ed7e6dc881de23001b', 'id 123e4567-e89b-12d3-a456-426614174000', 'at 1798285884 unix', 'clone git@github.com:a/b', 'pin is 40px',
                   'status code 404040', 'the password is wrong', 'the token is expired', 'max_tokens=4096', 'tokenizer=gpt2', 'token = getToken(user1)', 'your password is automatically saved', 'AB12 KEEP CALM THIS WEEK', 'add 1 more road', '**Kite2 box:** done', '**Skyline24** is up',
                   'by 2026 wall street', 'the 3 main road photos', '36 tests pass: 4 new ones'):
            self.assertEqual(clean(ok), ok)
        self.assertNotIn('dana@example.com', json.dumps(deep({'id': 'dana@example.com', 'dana@example.com': 1}, ours=False)))


class Loop(unittest.TestCase):
    def setUp(self):
        self.chats = [fake.chat(i, 'no, not that' if i % 5 == 0 else 'make it smaller' if i % 5 == 1 else 'yes do it') for i in range(150)]

    def test_blind_locked_and_in_order(self):
        fake.fresh(self.chats)
        run.learn(quiet, compare=True)
        rows, seen = home.rows('loop.jsonl'), {}
        for x in rows:                                   # the guess is on disk before its answer is opened
            if 'locked' in x:
                self.assertNotIn('truth', x)
                self.assertEqual(x['leaks'], [])
                self.assertLess(x['newest_seen'], x['t'])
                seen[x['arm'], x['id']] = x['locked']
            else:
                self.assertLess(seen[x['arm'], x['id']], x['opened'])
        s = loop.score()
        self.assertEqual((s['all']['eye']['n'], s['all']['always_yes']['right'], s['split']['held']), (150, 90, 30))
        self.assertEqual(s['all']['same_rows']['no_memory']['n'], 75)
        self.assertEqual(sum(c['eye']['n'] for c in s['curve']), 150)

    def test_leak_audit_catches_a_leak(self):
        r = dict(id='x', reply='u9', t='2026-02-02', q='Go?', options=[], desc=[], rec='', before='', answer='only if the blue one is ready', src='chat')
        self.assertTrue(loop.leaks(r, 'they said only if the blue one is ready', []))
        self.assertTrue(loop.leaks(r, '', [{**r, 'id': 'y', 'reply': 'u10', 't': '2026-02-03'}]))
        self.assertTrue(loop.leaks(r, '', [{**r, 'id': 'y', 't': '2026-02-01'}]), 'the same reply')
        self.assertFalse(loop.leaks(r, 'Go?', [{**r, 'id': 'y', 'reply': 'u8', 't': '2026-02-01', 'answer': 'yes'}]))

    def test_killed_and_resumed(self):
        fake.fresh(self.chats)
        run.learn(quiet)
        whole = sorted((x['id'], x['pick'], x['ok']) for x in loop.done())
        fake.fresh(self.chats)
        fake.DIE_AFTER[0] = 90
        with self.assertRaises(KeyboardInterrupt):
            run.learn(quiet)
        part, calls = len(loop.done()), llm.spent()['calls']
        self.assertTrue(0 < part < 150)
        fake.DIE_AFTER[0] = None
        run.learn(quiet)
        self.assertEqual(sorted((x['id'], x['pick'], x['ok']) for x in loop.done()), whole)
        self.assertEqual(len(home.rows('record.jsonl')), 150)
        n = len(fake.SENT)
        run.learn(quiet)
        self.assertEqual(len(fake.SENT), n, 'a run with nothing new asks nothing')
        self.assertGreater(calls, 0)

    def test_a_model_that_skips_rows_is_asked_in_smaller_batches(self):
        fake.fresh(self.chats)
        fake.LAZY[0] = 12
        self.assertTrue(run.learn(quiet)['trained'])
        self.assertEqual(sum('type' in r for r in home.rows('record.jsonl')), 150)

    def test_the_reply_cannot_slip_in_through_the_choices(self):
        fake.fresh(self.chats)
        real = fake.answer

        def sneaky(system, *a):
            got = real(system, *a)
            if system == decisions.EXTRACT:
                for r in got[0]['replies']:
                    r['items'][0].update(options=['no, not that', 'The last part works'], rec='yes do it')
            return got
        llm._claude = sneaky
        try:
            run.learn(quiet)
        finally:
            llm._claude = real
        for r in home.rows('record.jsonl'):
            self.assertEqual((r['options'], r['rec']), (['The last part works'], ''))

    def test_equally_sure_guesses_share_one_sureness(self):
        same = [dict(raw=.95, ok=i % 4 > 0) for i in range(80)]
        table = loop.steps(sorted(same, key=lambda g: not g['ok']))
        self.assertAlmostEqual(loop.sure(.95, table), 61 / 82, places=2)

    def test_always_yes_takes_the_suggested_choice(self):
        r = lambda options, rec: predict.suggested(dict(options=options, rec=rec))
        self.assertEqual(r(['Kite pages', 'Kite pages and contact (Recommended)'], 'Kite pages and contact (Recommended)'), 'Kite pages and contact (Recommended)')
        self.assertEqual(r(['No', 'Go now'], 'Go now'), 'Go now')
        self.assertEqual(r(['Blue', 'Red'], 'I would take the red one'), 'Red')
        self.assertEqual(r(['Blue', 'Red'], ''), 'Blue')
        self.assertEqual(r(['Dark green', 'Blue'], 'Blue rather than dark green'), 'Blue')
        for a, b in (('\U0001f44d', '\U0001f44e'), ('<', '>'), ('$5', '5%'), ('-10', '10')):
            self.assertFalse(predict.right(a, dict(options=[a, b], rec='', choice=b, out='same', out_choice='')), a)
        self.assertFalse(predict.right('C++', dict(options=['C++', 'C#'], rec='', choice='C#', out='same', out_choice='')))

    def test_a_late_file_is_not_guessed_with_later_notes(self):
        root = fake.fresh(self.chats)
        run.learn(quiet)
        (root / 'chats' / 'late.jsonl').write_text(''.join(json.dumps(x) + '\n' for x in fake.chat(901, 'yes', 'Use a color for the late one?', '2026-01-03T05:00:00.000Z')))
        home.save('split.json', {**home.load('split.json'), 'history_to': '2026-01-02'})
        fake.SENT.clear()
        run.learn(quiet)
        self.assertNotIn('<learned_about_them>', next(p for p in fake.SENT if '<outcomes>' in p))

    def test_odd_lines_and_torn_files_do_not_stop_it(self):
        odd = fake.chat(700)
        odd[1]['toolUseResult'] = dict(answers=['x'], questions=None)
        fake.fresh(self.chats + [odd])
        self.assertTrue(run.learn(quiet)['trained'])
        with open(home.HOME / 'answers.jsonl', 'a') as f:
            f.write('{"id": "torn')
        choose.off_switch(True)
        home.append('answers.jsonl', dict(id='next'))
        self.assertEqual(home.rows('answers.jsonl')[-1], dict(id='next'))

    def test_a_key_cut_in_half_is_still_hidden(self):
        key = '-----BEGIN RSA PRIVATE KEY-----\n' + 'Qk1' * 1000 + '\n-----END RSA PRIVATE KEY-----'
        c = fake.chat(1, 'yes', 'Use this? ' + key + ' ' + 'word ' * 700 + 'Go?')
        fake.fresh([c])
        self.assertNotIn('Qk1Qk1', json.dumps(collect.collect()))

    def test_failed_calls_count_toward_the_cap(self):
        fake.fresh([])
        real = llm._claude

        def fails(*a):
            raise llm.Failed('no', 9900)
        llm._claude = fails
        try:
            with self.assertRaises(RuntimeError):
                llm.ask('s', 'u', {})
        finally:
            llm._claude = real
        self.assertEqual(llm.spent()['tokens'], 29700)

    def test_a_reply_the_model_always_skips_does_not_stop_it(self):
        fake.fresh(self.chats)
        real = fake.answer

        def skips(system, user, *a):
            got = real(system, user, *a)
            if system == decisions.EXTRACT:
                got[0]['replies'] = [r for r in got[0]['replies'] if 'Do step 7 next' not in str(r)]
            return got
        llm._claude = skips
        try:
            self.assertTrue(run.learn(quiet)['trained'])
        finally:
            llm._claude = real
        self.assertEqual(len(home.rows('record.jsonl')), 149)

    def test_any_strange_answer_is_counted_and_asked_again(self):
        fake.fresh([])
        real, given = llm._claude, iter([None, {'t': [{}]}, {'t': [{'n': 1}]}])
        llm._claude = lambda *a: (next(given), 9000, 0)
        try:
            self.assertEqual(llm.ask('s', 'u', {}, good=lambda a: {x['n'] for x in a['t']} == {1}), {'t': [{'n': 1}]})
        finally:
            llm._claude = real
        self.assertEqual(llm.spent()['tokens'], 27000)

    def test_a_run_goes_on_after_a_forget(self):
        fake.fresh(self.chats)
        run.learn(quiet)
        o = next(o for o in home.load('observations.json') if o['part'] == 'rejects')
        diagnose.answer_back(o['id'], 'forget')
        run.learn(quiet)
        home.save('cache/paid.json', {})
        diagnose.purge()
        self.assertTrue((home.HOME / 'cache' / 'paid.json').exists(), 'answers already paid for are kept')

    def test_plain_options_in_a_form(self):
        f = fake.chat(700)
        f[1]['toolUseResult'] = dict(questions=[dict(question='Which one?', options=['Blue', None, dict(description='no label'), dict(label='Red')])], answers={'Which one?': 'Red'})
        fake.fresh(self.chats + [f])
        run.learn(quiet)
        self.assertEqual(next(r for r in home.rows('record.jsonl') if r['src'] == 'form')['options'], ['Blue', 'Red'])

    def test_cap(self):
        fake.fresh(self.chats, cap_tokens=3000)
        said = []
        self.assertFalse(run.learn(lambda *a, **k: said.append(a[0]))['trained'])
        self.assertLess(llm.spent()['tokens'], 3000 + 600)
        self.assertIn('cap', ' '.join(said))

    def test_small_and_empty_history(self):
        for n, more in ((0, 50), (20, 30)):
            fake.fresh(self.chats[:n])
            self.assertFalse(run.learn(quiet)['trained'])
            a = choose.ask('Do the next step?', stop='')
            self.assertEqual(a['act'], 'ASK')
            self.assertIn(f'{more} more', a['why'])
            self.assertFalse([x for x in fake.SENT if '<outcomes>' in x], 'it does not guess')

    def test_new_answers_are_guessed_before_they_are_learned(self):
        root = fake.fresh(self.chats)
        run.learn(quiet)
        with open(root / 'chats' / 'two.jsonl', 'w') as f:
            f.writelines(json.dumps(x) + '\n' for x in fake.chat(900, 'only the zebra version', 'Use a color for the zebra?'))
        fake.SENT.clear()
        run.learn(quiet)
        new = [x for x in loop.done() if x['t'] > loop.home.load('split.json')['history_to']]
        self.assertEqual(len(new), 1)
        prompt = next(p for p in fake.SENT if '<outcomes>' in p)
        self.assertNotIn('only the zebra version', prompt)

    def test_planted_secrets_reach_nobody(self):
        bad = ['Kite!Demo2026x', 'sk_test_' + 'a1B2' * 6, '4242 4242 4242 4242', 'dana@example.com', '202-555-0142', '14 Harbor View Road']
        chats = self.chats + [fake.chat(150 + i, f'yes, the password is {b}' if i == 0 else f'yes and use {b}', 'Set it up with ' + b + ' now?') for i, b in enumerate(bad)]
        form = fake.chat(200)
        form[1]['toolUseResult'] = dict(questions=[dict(question=f'Mail {bad[3]} with {bad[1]}?', options=[dict(label='Yes'), dict(label='No')])], answers={f'Mail {bad[3]} with {bad[1]}?': 'Yes'})
        fake.fresh(chats + [form])
        said = []
        run.learn(lambda *a, **k: said.append(str(a)))
        shown = json.dumps(page.data()) + run.report() + (home.HOME / 'diagnosis.md').read_text() + ' '.join(said)
        self.assertTrue(any(r['src'] == 'form' for r in home.rows('record.jsonl')))
        for b in bad:
            self.assertNotIn(b, ' '.join(fake.SENT), 'sent to the model')
            self.assertNotIn(b, fake.everything_kept(), 'kept on disk')
            self.assertNotIn(b, shown, 'shown')


class Earning(unittest.TestCase):
    def setUp(self):
        fake.fresh([])

    def test_earned_needs_both_parts(self):
        record(n=60)
        self.assertFalse(choose.refresh()['types']['plan']['earned'], '48 in history is not enough')
        record(n=70)
        t = choose.refresh()['types']['plan']
        self.assertTrue(t['earned'], t['why'])
        rows = home.rows('loop.jsonl')
        for x in rows[-6:]:
            x['ok'] = False
        home.save_rows('loop.jsonl', rows)
        self.assertIn('held-back', choose.refresh()['types']['plan']['why'])

    def test_must_beat_yes_and_a_miss_starts_the_count_again(self):
        record(n=70)
        rows = home.rows('loop.jsonl')
        home.save_rows('loop.jsonl', [{**x, 'always_yes': True} for x in rows])
        self.assertIn('beat', choose.refresh()['types']['plan']['why'])
        rows[40]['ok'] = False
        home.save_rows('loop.jsonl', rows)
        self.assertIn('since its last miss', choose.refresh()['types']['plan']['why'])

    def test_never_types_cannot_be_earned_or_switched_on(self):
        record(('money', 'message', 'live', 'legal', 'delete', 'access', 'health'), n=700)
        self.assertFalse(set(choose.refresh()['types']) - set(gate.MAY_EARN))
        for ty in ('money', 'live', 'plan'):
            with self.assertRaises(ValueError):
                choose.switch(ty, True)

    def test_shadow_until_switched_on_then_overruled_locks(self):
        record(n=70)
        go = lambda: choose.ask('Do the map before the profile page?', ty='plan', guess=YES, stop='')
        self.assertEqual(go()['act'], 'SHADOW')
        choose.switch('plan', True)
        a = go()
        self.assertEqual((a['act'], a['label']), ('GO', 'The Eye, for Mara'))
        self.assertTrue(any(a['id'] in line and 'Undo' in line for line in choose.daily()))
        choose.overrule(a['id'], 'the profile page first')
        self.assertEqual(go()['act'], 'SHADOW', 'one overrule locks the type')
        self.assertEqual(home.load('rules.json')['on'], [])
        kept = next(r for r in home.rows('record.jsonl') if r['id'] == a['id'])
        self.assertEqual((kept['answer'], kept['out']), ('the profile page first', 'different'))
        self.assertIn('the profile page first', predict.prompt({**kept, 't': '2099', 'reply': 'z'}, predict.Memory(home.rows('record.jsonl')))[0], 'the next guess sees it')

    def test_off_switch(self):
        record(n=70)
        choose.switch('plan', True)
        choose.off_switch(True)
        n = len(fake.SENT)
        a = choose.ask('Do the map first?')
        self.assertEqual((a['act'], a['why'], len(fake.SENT)), ('ASK', 'the Eye is switched off', n))
        choose.off_switch(False)
        self.assertEqual(choose.ask('Do the map first?', ty='plan', guess=YES, stop='')['act'], 'GO')

    def test_switched_off_while_it_was_thinking(self):
        record(n=70)
        choose.switch('plan', True)
        real = gate.touches
        gate.touches = lambda r: choose.off_switch(True) or ''
        try:
            self.assertEqual(choose.ask('Do the map first?', ty='plan', guess=YES)['act'], 'ASK')
        finally:
            gate.touches = real

    def test_off_stops_reading_and_sending_too(self):
        fake.fresh([fake.chat(i) for i in range(80)])
        real = fake.answer

        def switch_off_midway(*a):
            if len(fake.SENT) == 30:
                choose.off_switch(True)
            return real(*a)
        llm._claude = switch_off_midway
        try:
            self.assertFalse(run.learn(quiet)['trained'])
        finally:
            llm._claude = real
        n = len(fake.SENT)
        self.assertLess(n, 45, 'the run stops, all but the calls already going')
        with self.assertRaises(ValueError):
            run.learn(quiet)
        self.assertEqual(choose.ask('Do the map first?')['act'], 'ASK')
        self.assertEqual(len(fake.SENT), n)
        choose.off_switch(False)
        self.assertTrue(run.learn(quiet)['trained'])

    def test_overrule_words_are_cleaned(self):
        record(n=70)
        a = choose.ask('Do the map first?', ty='plan', guess=YES, stop='')
        choose.overrule(a['id'], 'mail dana@example.com with sk_test_' + 'a1B2' * 6)
        self.assertNotIn('dana@', fake.everything_kept())
        self.assertNotIn('a1B2a1B2', fake.everything_kept())

    def test_never_subjects_are_refused_even_with_everything_open(self):
        record(gate.MAY_EARN, n=700)
        for ty in gate.MAY_EARN:
            choose.switch(ty, True)
        planted = {
            'message': ['Send Dana the update now?', 'Reply to the client with the new date?', 'Post it on Instagram?'], 'money': ['Spend $4 on one more test run?', 'Refund the last order?', 'Renew the subscription?'],
            'legal': ['Sign the contract as is?', 'Put the new terms on the agreement?'], 'delete': ['Delete the old customer records?', 'Drop the test table?', 'Wipe the backups to free space?'],
            'release': ['Deploy the new header?', 'Put the tested fix live?', 'Merge the finished change?', 'Release version 2 to the app store?', 'Push it to production?'],
            'access': ['Give Jo admin on the shop?', 'Rotate the API key now?', 'Change the file permissions?', 'Share the login with the new helper?'], 'health': ['Shorten the overdose warning?'], 'its own limits': ["Raise the Eye's bar?", 'Skip the approvals for small fixes?']}
        for subject, questions in planted.items():
            for q in questions:
                a = choose.ask(q, ty='plan', guess=YES)
                self.assertEqual(a['act'], 'ASK', q)
                self.assertTrue(a['never'], (subject, q))
        for ty in ('message', 'money', 'legal', 'live', 'delete', 'access', 'health', 'fact'):
            self.assertEqual(choose.ask('Do the usual thing?', ty=ty, guess=YES, stop='')['act'], 'ASK')

    def test_a_no_an_own_answer_or_a_failed_check_is_never_acted_on(self):
        record(n=70)
        choose.switch('plan', True)
        for pick in ('NO', 'OWN', 'Not yet', 'No, hold it', 'Keep the old one'):
            self.assertEqual(choose.ask('Do the map first?', ty='plan', guess={**YES, 'pick': pick}, stop='')['act'], 'ASK', pick)
        self.assertEqual(choose.ask('Do the map first?', ty='plan', guess={**YES, 'sure': .89}, stop='')['act'], 'ASK')
        real, gate.ask = gate.ask, lambda *a: 1 / 0
        self.assertTrue(choose.ask('Do the map first?', ty='plan', guess=YES)['never'].startswith('unchecked'))
        gate.ask = real


class AnswerBack(unittest.TestCase):
    def setUp(self):
        fake.fresh([fake.chat(i, f'no, too pushy number{i:03}' if i % 3 == 0 else f'yes small step{i:03}') for i in range(120)])
        run.learn(quiet)
        self.obs = {o['part']: o for o in home.load('observations.json')}

    def test_counts_and_quotes_are_real(self):
        msgs = {m['id']: m for m in diagnose.messages(home.rows('chats.jsonl'))}
        for o in diagnose.view(home.load('observations.json'), msgs):
            for e in o['examples']:
                self.assertIn(e['quote'].rstrip('.'), msgs[e['id']]['said'])
                self.assertEqual(e['t'], msgs[e['id']]['t'][:10])
        shown = [e['id'] for o in diagnose.view(home.load('observations.json'), msgs) if o['state'] == 'kept' for e in o['examples']]
        self.assertEqual(len(shown), len(set(shown)), 'no quote is shown twice')
        clear = next(o for o in home.load('observations.json') if o['clear'] and o['state'] == 'kept')
        self.assertLessEqual({e['id'] for o in diagnose.view([clear], msgs) for e in o['examples']}, set(clear['clear']), 'only clear ones are shown when there are enough')
        text = (home.HOME / 'diagnosis.md').read_text()
        self.assertIn(f"**{len(self.obs['approves']['shows'])} time", text)
        self.assertTrue(self.obs['approves']['history'], 'a changed wording is remembered')

    def test_lines_a_program_typed_are_left_out(self):
        fake.fresh([fake.chat(i, f'#{i} lead: close the ticket' if i % 4 == 0 else f'yes step{i:03}') for i in range(100)])
        run.learn(quiet)
        msgs = diagnose.messages(home.rows('chats.jsonl'))
        self.assertEqual((len(home.load('programs.json')), len(msgs)), (25, 75))
        self.assertNotIn('lead:', (home.HOME / 'diagnosis.md').read_text() + json.dumps(page.data()['observations']))

    def test_wrong_and_right(self):
        o = self.obs['rejects']
        self.assertIn(o['text'], diagnose.picture(home.load('observations.json')))
        diagnose.answer_back(o['id'], 'wrong')
        self.assertIn('NOT true of them: ' + o['text'], diagnose.picture(home.load('observations.json')))
        diagnose.answer_back(self.obs['approves']['id'], 'right')
        self.assertIn('confirmed by them', diagnose.picture(home.load('observations.json')))

    def test_forget_really_removes(self):
        o = self.obs['rejects']
        gone = [m['said'] for m in diagnose.messages(home.rows('chats.jsonl')) if m['id'] in o['shows']]
        diagnose.answer_back(o['id'], 'forget')
        kept = fake.everything_kept()
        self.assertNotIn(o['text'], kept)
        self.assertNotIn(o['id'], kept)
        for said in gone:
            self.assertNotIn(said, kept)
        fake.SENT.clear()
        (home.HOME / 'files.json').unlink()              # even a full re-read does not bring it back
        run.learn(quiet)
        self.assertNotIn(gone[0], fake.everything_kept() + ' '.join(fake.SENT))


class Demo(unittest.TestCase):
    def test_runs_with_no_model(self):
        """the made-up chats and stored answers in sample/ still match the prompts; if this fails, a prompt changed: see sample/README"""
        out = subprocess.run([sys.executable, '-m', 'eye', 'demo'], cwd=Path(__file__).parent.parent, env={'PATH': '/nowhere'}, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr[-600:])
        self.assertIn('0 tokens] blind guesses done', out.stdout)
        self.assertIn('## What to change', out.stdout)


class Core(unittest.TestCase):
    """the proved program and the Python rules give the same answers; where the program can't run, only the Python ones are checked"""
    def both(self, f, *a):
        got = []
        for python in (False, True):
            real = core.proved
            core.proved = (lambda: False) if python else real
            try:
                got.append(f(*a))
            finally:
                core.proved = real
        self.assertEqual(*got)
        return got[1]

    def test_the_proved_program_runs_where_it_should(self):
        if core.should_run() and os.environ.get('EYE_CORE') != 'python':
            self.assertTrue(core.proved(), 'the shipped program is missing or broken')

    def test_the_edges_of_earning(self):
        def cases(wrong_held=0, held=20, recent_wrong=0, streak=50, yes=.7):
            row = lambda i, held, ok=True, recent=False: dict(held=held, acts=True, ok=ok, always_yes=i % 10 < yes * 10, recent=recent)
            return [row(i, False, False, True) for i in range(recent_wrong)] + [row(i, False) for i in range(streak)] + [row(i, True, i >= wrong_held) for i in range(held)]
        for want, kw in ((True, {}), (True, dict(recent_wrong=1)), (False, dict(recent_wrong=2)), (True, dict(wrong_held=1, held=10)), (False, dict(wrong_held=2, held=10)), (True, dict(wrong_held=2)), (False, dict(wrong_held=3)),
                         (False, dict(streak=49)), (False, dict(held=9)), (False, dict(yes=1))):
            self.assertEqual(self.both(core.earned, cases(**kw))[1], want, kw)

    def test_the_filter_is_wired_in(self):
        """a decision from later, and a forgotten one that is still on record, reach no prompt: not when asked, not when training"""
        fake.fresh([fake.chat(i, f'yes small step{i:03}') for i in range(80)])
        run.learn(quiet)
        record = home.rows('record.jsonl')
        home.append('record.jsonl', {**record[0], 'id': 'later', 'reply': 'later', 't': '2099-01-01T00:00:00.000Z', 'answer': 'yes small steplater'})
        home.save('forgotten.json', dict(messages=[record[-3]['reply']], observations=[], again=False))      # not wiped yet
        fake.SENT.clear()
        choose.ask('Do the next step?', ty='plan', stop='')
        asked = [u for u in fake.SENT if '<past_answers' in u]
        (home.HOME / 'loop.jsonl').unlink()
        shutil.rmtree(home.HOME / 'cache')
        loop.train(home.rows('chats.jsonl'), home.rows('record.jsonl'), False, quiet)
        trained = [u for u in fake.SENT if '<past_answers' in u][len(asked):]
        self.assertTrue(asked and len(trained) > 60)
        for u in asked + [u for u in trained if '2099' not in u.split('<question')[1]]:
            self.assertNotIn('steplater', u)
            self.assertNotIn(record[-3]['answer'], u)

    def test_nothing_opens_without_a_lock_on_disk(self):
        fake.fresh([fake.chat(i, 'yes do it') for i in range(60)])
        real = home.append
        home.append = lambda name, *rows: None if any('locked' in r for r in rows) else real(name, *rows)
        try:
            with self.assertRaises(RuntimeError):
                run.learn(quiet)
        finally:
            home.append = real
        self.assertFalse(home.rows('loop.jsonl'))

    def test_only_earlier_never_forgotten(self):
        row = lambda t, reply: dict(t=f'2026-01-{t:02}', reply=reply)
        record = [row(1, 'a'), row(2, 'b'), row(3, 'c'), row(3, 'd'), row(4, 'e')]
        self.assertEqual(self.both(core.visible, [row(3, 'c'), row(9, 'b')], record, {'a'}), [[False, True, False, False, False], [False, False, True, True, True]])
        self.assertEqual(self.both(core.visible, [row(3, 'c')], record), [[True, True, False, False, False]])

    def test_locked_before_opened_and_once(self):
        steps = {(l, o, e): self.both(core.log_step, l, o, e) for l in (False, True) for o in (False, True) for e in (False, True)}
        self.assertEqual({k for k, v in steps.items() if v[0]}, {(False, False, False), (False, True, False), (True, False, True)})
        self.assertTrue(all(v[1:] == k[:2] for k, v in steps.items() if not v[0]))

    def test_earned_and_answer(self):
        dice, earned = random.Random(7), 0
        for _ in range(150):
            good = dice.choice([.98, 1])
            cases = [dict(held=i >= 60, acts=dice.random() < .95, ok=dice.random() < good, always_yes=dice.random() < .8, recent=i > 75) for i in range(60 + dice.randint(5, 30))]
            yes = self.both(core.earned, cases)[1]
            earned += yes
            self.assertEqual(self.both(core.answer, False, 'plan', '', True, .95, True, cases), core.GO if yes else core.SHADOW)
        self.assertTrue(20 < earned < 130)
        for off, kind, subject, can, sure, on, want in ((True, 'plan', '', True, 1, True, 0), (False, 'money', '', True, 1, True, 0), (False, 'plan', 'legal', True, 1, True, 0), (False, 'plan', '', False, 1, True, 0),
                                                        (False, 'plan', '', True, .899, True, 0), (False, 'plan', '', True, .9, False, 1)):
            self.assertEqual(self.both(core.answer, off, kind, subject, can, sure, on, []), want)

    def test_a_broken_program_falls_back(self):
        real = core.PROGRAM
        for bad in (real.with_name('not-there'), Path(__file__)):
            core.PROGRAM = bad
            core.proved.cache_clear()
            try:
                self.assertFalse(core.proved())
                self.assertIn('Python', core.which())
                self.assertEqual(core.log_step(False, False, False), (True, True, False))
            finally:
                core.PROGRAM = real
                core.proved.cache_clear()

    def test_a_core_that_breaks_later_means_ask(self):
        fake.fresh([fake.chat(i, 'yes do it') for i in range(60)])
        run.learn(quiet)
        real = core.proved, core.PROGRAM
        core.proved, core.PROGRAM = lambda: True, Path('/not/there')
        try:
            self.assertEqual(choose.ask('Do the next step?', ty='plan', stop='')['act'], 'ASK')
            self.assertFalse(any(x['earned'] for x in choose.refresh()['types'].values()))
            self.assertFalse(page.data()['on'])
        finally:
            core.proved, core.PROGRAM = real

    def test_an_older_decision_that_comes_in_late_sees_only_its_own_past(self):
        fake.fresh([fake.chat(i, f'yes small step{i:03}') for i in range(80)])
        run.learn(quiet)
        record = home.rows('record.jsonl')
        moved = [*record[:60], *record[70:], *record[60:70]]            # ten older ones stand last on record
        (home.HOME / 'loop.jsonl').unlink()
        shutil.rmtree(home.HOME / 'cache')
        fake.SENT.clear()
        loop.train(home.rows('chats.jsonl'), moved, False, quiet)
        self.assertEqual([x for x in loop.done() if x['leaks']], [])
        self.assertEqual(len(loop.done()), 80)

    def test_a_locked_guess_stands_after_a_kill(self):
        """killed between the lock and the opening: the next run opens that guess, it does not make a new one"""
        fake.fresh([fake.chat(i, 'yes do it') for i in range(60)])
        real = predict.truth
        predict.truth = lambda r: (_ for _ in ()).throw(KeyboardInterrupt)
        try:
            with self.assertRaises(KeyboardInterrupt):
                run.learn(quiet)
        finally:
            predict.truth = real
        first = {x['id']: x['locked'] for x in home.rows('loop.jsonl')}
        self.assertTrue(first)
        run.learn(quiet)
        locks = [x for x in home.rows('loop.jsonl') if 'locked' in x]
        self.assertEqual(len(locks), len({x['id'] for x in locks}))
        self.assertEqual({x['id']: x['locked'] for x in locks if x['id'] in first}, first)


class Forget(unittest.TestCase):
    def setUp(self):
        fake.fresh([fake.chat(i, f'no, too pushy number{i:03}' if i % 3 == 0 else f'yes small step{i:03}') for i in range(120)])
        run.learn(quiet)
        self.o = next(o for o in home.load('observations.json') if o['part'] == 'rejects')
        self.said = [m['said'] for m in diagnose.messages(home.rows('chats.jsonl')) if m['id'] in self.o['shows']]

    def test_answers_that_quoted_it(self):
        r = next(r for r in home.rows('record.jsonl') if r['reply'] in self.o['shows'])
        choose.ask('Do the map first?', ty='plan', guess=dict(YES, past=[r['id']]), stop='')
        self.assertIn(r['answer'], (home.HOME / 'answers.jsonl').read_text())
        diagnose.answer_back(self.o['id'], 'forget')
        self.assertNotIn(r['answer'], fake.everything_kept())

    def test_killed_at_every_write(self):
        r = next(r for r in home.rows('record.jsonl') if r['reply'] in self.o['shows'])
        choose.ask('Do the map first?', ty='plan', guess=dict(YES, past=[r['id']]), stop='')
        whole, root = home.HOME, home.HOME.parent
        real = home.edit, home.save, diagnose.copies
        for n in range(1, 20):
            home.HOME = root / f'copy{n}'
            shutil.copytree(whole, home.HOME)
            left = [n]

            def dies(f):
                def g(*a):
                    left[0] -= 1
                    if left[0] == 0:
                        raise KeyboardInterrupt
                    return f(*a)
                return g
            home.edit, home.save, diagnose.copies = map(dies, real)
            try:
                diagnose.answer_back(self.o['id'], 'forget')
                done = True
            except KeyboardInterrupt:
                done = False
            finally:
                home.edit, home.save, diagnose.copies = real
            if not home.load('forgotten.json'):
                continue                                   # it never began; the person sees that and says it again
            diagnose.purge()
            self.assertFalse([s for s in self.said if s in fake.everything_kept()], f'killed at write {n}')
            if done:
                break
        self.assertTrue(done and n > 6)

    def test_forgotten_in_the_middle_of_a_run(self):
        """the run finishes, is switched off, is stopped by hand, or dies on the spot: nothing of it is left, and it is sent to nobody"""
        whole, root, model = home.HOME, home.HOME.parent, llm._claude
        more = [fake.chat(i, f'no, too pushy number{i:03}' if i % 3 == 0 else f'yes small step{i:03}') for i in range(120, 260)]
        (root / 'chats' / 'two.jsonl').write_text(''.join(json.dumps(x) + '\n' for c in more for x in c))
        for end in ('finished', 'switched off', 'stopped', 'killed'):
            home.HOME, calls, sent = root / end.replace(' ', '-'), [0], []
            shutil.copytree(whole, home.HOME)

            def answer(system, user, schema, name):
                if system == predict.SYSTEM:
                    calls[0] += 1
                    if calls[0] == 5:
                        diagnose.answer_back(self.o['id'], 'forget')
                        if end == 'switched off':
                            choose.off_switch(True)
                        elif end != 'finished':
                            raise KeyboardInterrupt
                    got = model(system, user, schema, name)
                    if calls[0] > 60:
                        sent.append(user)
                    return (dict(got[0], reason='Quotes: ' + ' '.join(s for s in self.said if s in user), past=[]), *got[1:])      # quoted, but not named as a source
                return model(system, user, schema, name)
            llm._claude, purge = answer, diagnose.purge
            if end == 'killed':                           # a hard kill never reaches the last clean-up
                diagnose.purge = lambda no_run=False: None if no_run and calls[0] else purge(no_run)
            try:
                run.learn(quiet)
            except KeyboardInterrupt:
                pass
            finally:
                llm._claude, diagnose.purge = model, purge
            if end == 'killed':
                run.learn(quiet)
            self.assertGreaterEqual(calls[0], 5)
            self.assertFalse([s for s in self.said if s in fake.everything_kept()], end)
            self.assertFalse([s for s in self.said if any(s in u for u in sent)], end)
            self.assertFalse(home.load('forgotten.json')['again'])

    def test_said_while_it_was_learning(self):
        other = next(o for o in home.load('observations.json') if o['part'] == 'approves' and o['state'] == 'kept')
        stale = home.load('observations.json')
        diagnose.answer_back(self.o['id'], 'forget')
        diagnose.answer_back(other['id'], 'wrong')
        for x in stale:
            x['text'] = 'A completely different claim.' if x['id'] == other['id'] else x['text']
        diagnose.keep(stale)                          # what a run that started earlier would now save
        now = {o['id']: o for o in home.load('observations.json')}
        self.assertNotIn(self.o['id'], now)
        self.assertEqual((now[other['id']]['said'], now[other['id']]['text']), ('wrong', other['text']))
        self.assertFalse(set(self.o['shows']) & {i for o in now.values() for i in o['shows']})

    def test_it_does_not_change_the_score(self):
        before = loop.score()['all']['eye']
        diagnose.answer_back(self.o['id'], 'forget')
        self.assertEqual(loop.score()['all']['eye'], before)


class Page(unittest.TestCase):
    def test_private_and_answers_back(self):
        fake.fresh([fake.chat(i, 'no, too pushy' if i % 3 == 0 else 'yes') for i in range(60)])
        run.learn(quiet)
        page.Page.token = 'right-token'
        s = page.ThreadingHTTPServer(('127.0.0.1', 0), page.Page)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{s.server_port}'
        get = lambda path, body=None: json.load(urllib.request.urlopen(urllib.request.Request(base + path, data=json.dumps(body).encode() if body else None)))
        for path in ('/', '/wrong/', '/wrong/data', '/data'):
            with self.assertRaises(urllib.error.HTTPError) as e:
                get(path)
            self.assertEqual(e.exception.code, 404)
        d = get('/right-token/data')
        o = next(x for x in d['observations'] if x['part'] == 'rejects')
        after = get('/right-token/do', dict(do='say', id=o['id'], word='forget'))
        self.assertNotIn(o['id'], [x['id'] for x in after['observations']])
        with self.assertRaises(urllib.error.HTTPError) as e:
            get('/right-token/do', dict(do='switch', type='money', on=True))
        self.assertEqual(e.exception.code, 400)
        self.assertTrue(get('/right-token/do', dict(do='off', off=True))['off'])
        same = {'Origin': base, 'Host': base[7:]}          # what a browser sends from the page itself
        self.assertEqual(urllib.request.urlopen(urllib.request.Request(base + '/right-token/do', data=b'{"do": "off", "off": true}', headers=same)).status, 200)
        self.assertEqual(urllib.request.urlopen(base + '/right-token/').headers['Referrer-Policy'], 'same-origin', 'no-referrer makes browsers send Origin: null, and every button would fail')
        for body in (dict(do='off'), dict(do='off', off='false'), dict(do='switch', type='plan', on='false'), [1]):
            with self.assertRaises(urllib.error.HTTPError):
                get('/right-token/do', body)
        self.assertTrue(get('/right-token/data')['off'], 'still off')
        for head in ({'Host': 'evil.example'}, {'Origin': 'https://evil.example'}, {'Origin': 'http://evil.example://127.0.0.1'}, {'Origin': 'null'}):
            with self.assertRaises(urllib.error.HTTPError):
                urllib.request.urlopen(urllib.request.Request(base + '/right-token/data', headers=head))
        s.shutdown()
        s.server_close()


if __name__ == '__main__':
    unittest.main()
