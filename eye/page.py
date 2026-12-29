"""The insights page. Served on this machine only (127.0.0.1), behind a long random path, with no outside scripts, fonts or pictures."""
import hmac
import json
import secrets
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import choose, diagnose, home, loop
from .clean import deep
from .decisions import is_choice

HERE = Path(__file__).parent


def data():
    """everything the page shows, cleaned once more on the way out"""
    msgs = {m['id']: m for m in diagnose.messages(home.rows('chats.jsonl'))}
    rules, score, record = choose.refresh(), loop.score(), home.rows('record.jsonl')
    latest = [a for a in choose.answers().values() if 'pick' in a][-20:][::-1]
    seen = sorted(diagnose.view(home.load('observations.json', []), msgs), key=lambda o: (o['updated'], o['count']), reverse=True)
    return deep(dict(name=home.config()['name'], off=rules['off_switch'], on=rules['on'], types=rules['types'], never=[t for t in loop_types(score) if t not in rules['types']], need=choose.NEED, bar=choose.BAR,
                     score=score, messages=len(msgs), decisions=len(record), choices=sum(map(is_choice, record)), min_choices=loop.MIN_CHOICES, observations=seen,
                     answers=[{k: a.get(k) for k in ('id', 't', 'label', 'by', 'q', 'type', 'pick', 'sure', 'reason', 'act', 'why', 'overruled', 'wanted', 'past')} for a in latest]))


def loop_types(score):
    return list(score['types']) if score else []


def act(d):
    do = d.get('do')
    if any(k in d and not isinstance(d[k], bool) for k in ('on', 'off')) or do == 'switch' and 'on' not in d or do == 'off' and 'off' not in d:
        raise ValueError('on and off must be true or false')
    if do == 'say':
        diagnose.answer_back(str(d.get('id')), d.get('word'))
    elif do == 'overrule':
        choose.overrule(str(d.get('id')), str(d.get('wanted') or '')[:500])
    elif do == 'switch':
        choose.switch(str(d.get('type')), d['on'])
    elif do == 'off':
        choose.off_switch(d['off'])
    else:
        raise ValueError('unknown action')


class Page(BaseHTTPRequestHandler):
    server_version, sys_version, token = 'eye', '', ''

    def log_message(self, *a):
        pass                                   # the path is the secret: never logged

    def out(self, code, body=b'', kind='text/plain; charset=utf-8', csp="default-src 'none'"):
        self.send_response(code)
        for k, v in {'Content-Type': kind, 'Content-Length': len(body), 'Cache-Control': 'no-store', 'X-Robots-Tag': 'noindex, nofollow', 'Referrer-Policy': 'same-origin', 'X-Content-Type-Options': 'nosniff',
                     'X-Frame-Options': 'DENY', 'Content-Security-Policy': csp}.items():
            self.send_header(k, str(v))
        self.end_headers()
        self.wfile.write(body)

    def route(self):
        port = self.server.server_port
        mine = {f'127.0.0.1:{port}', f'localhost:{port}'}
        if self.headers.get('Host') not in mine or self.headers.get('Origin', f'http://127.0.0.1:{port}') not in {f'http://{x}' for x in mine}:
            return None                        # another website in the same browser gets nothing
        first, _, rest = self.path.split('?')[0].lstrip('/').partition('/')
        return rest if hmac.compare_digest(first.encode(), self.token.encode()) else None

    def do_GET(self):
        r = self.route()
        if r == '':
            n = secrets.token_urlsafe(12)
            return self.out(200, (HERE / 'page.html').read_text().replace('__NONCE__', n).encode(), 'text/html; charset=utf-8',
                            f"default-src 'none'; script-src 'nonce-{n}'; style-src 'nonce-{n}'; img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'")
        if r == 'data':
            return self.out(200, json.dumps(data()).encode(), 'application/json')
        if r == 'cover.jpg' and (HERE / 'cover.jpg').exists():
            return self.out(200, (HERE / 'cover.jpg').read_bytes(), 'image/jpeg')
        self.out(404)

    def do_POST(self):
        size = int(self.headers.get('Content-Length', '')) if self.headers.get('Content-Length', '').isdigit() else 0
        if self.route() != 'do' or not 0 < size < 5000:
            return self.out(404)
        try:
            d = json.loads(self.rfile.read(size))
            act(d if isinstance(d, dict) else {})
        except ValueError as e:
            return self.out(400, json.dumps({'error': str(e)}).encode(), 'application/json')
        self.out(200, json.dumps(data()).encode(), 'application/json')


def serve(port=4911):
    Page.token = home.load('page.json', {}).get('token') or secrets.token_urlsafe(24)
    home.save('page.json', {'token': Page.token})
    s = ThreadingHTTPServer(('127.0.0.1', port), Page)
    print(f'Your page, on this machine only: http://127.0.0.1:{s.server_port}/{Page.token}/\nCtrl-C to close it.', flush=True)
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
