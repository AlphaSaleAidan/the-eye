"""The Eye as one judge in a grading loop: would they accept this piece of work, and what would they say first? It sits beside the
normal grader; it never replaces it and its verdict is never written down as theirs."""
from . import diagnose, home
from .llm import ask
from .predict import Memory, show

SYSTEM = """You predict how one person would react to a finished piece of work their AI shows them. You get what has been learned about them, how they reacted to similar work before, and the piece (or a description of it).
accept: the chance, 0 to 1, that they take it as it is. Most people push back on something; use their own past reactions, not your taste.
first: the first thing they would say, in one short sentence of plain words, about the piece itself. reason: one sentence on what in their past decided it."""
SHAPE = {'type': 'object', 'required': ['accept', 'first', 'reason'], 'properties': {'accept': {'type': 'number'}, 'first': {'type': 'string'}, 'reason': {'type': 'string'}}}


def judge(piece, kind='', record=None, chats=None, obs=None):
    """record, chats and obs can be cut to an earlier moment for a blind replay"""
    if home.load('rules.json', {}).get('off_switch'):
        raise ValueError('the Eye is switched off')
    record = home.rows('record.jsonl') if record is None else record
    msgs = diagnose.messages(home.rows('chats.jsonl') if chats is None else chats)
    row = dict(q=f'{kind} {piece[:1500]}', options=[], type='look')
    near = Memory([dict(q=m['before'], options=[], answer=m['said'], type='', t=m['t'], rec='') for m in msgs]).near(row, 20)
    u = f"<learned_about_them>\n{diagnose.picture(home.load('observations.json', []) if obs is None else obs)}\n</learned_about_them>\n<their_decisions>\n" + '\n'.join(map(show, Memory(record).near(row, 12)))
    u += '\n</their_decisions>\n<their_reactions_to_similar_work>\n' + '\n'.join(f"[{r['t'][:10]}] shown: {r['q']!r} said: {r['answer'][:300]!r}" for r in near) + f'\n</their_reactions_to_similar_work>\n<piece kind="{kind}">\n{piece[:12000]}\n</piece>'
    a = ask(SYSTEM, u, SHAPE)
    return dict(label=f"The Eye, for {home.config()['name']}", accept=round(a['accept'], 2), verdict='accept' if a['accept'] >= .5 else 'push back', first=a['first'], reason=a['reason'])
