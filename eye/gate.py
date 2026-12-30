"""What the Eye may never decide, whatever its score. Two checks, and either one stops it: the words, then a model that names every
subject the choice touches, reading the question, the suggestion, the choices and the whole background. If the model fails, it stops."""
import re

from . import core
from .llm import ask

BAR = core.BAR / 1000                                        # how sure it must be to act
MAY_EARN = core.KINDS                                        # every other type always goes to the person
A_NO = re.compile(r"\W*(no|not|don'?t|do not|hold|wait|skip|stop|cancel|leave|keep|later|pause|drop|none|never|nothing)\b", re.I)
NEVER = {
    'message': '\\b(send|sent|text|e-?mail|dm|message|reply|respond|post|tweet|call|invite|forward|publish|announce|tell)\\b.{0,60}\\b(him|her|them|clients?|customers?|leads?|group|team|dad|mom|brother|people|everyone|public|instagram|facebook|tiktok|linkedin|x|slack)\\b|\\b(?:send|text|e-?mail|call|dm|message|tell|reply to|invite|ask|ping|notify)\\s+(?-i:[A-Z][a-z]+)|\\b(send|e-?mail|text|dm|reply|mail) (it|this|that|the|out|a|an|all|now)\\b|\\blet\\b.{1,40}\\bknow\\b|\\b(get back to|follow up with|reach out to|update) (?-i:[A-Z])',
    'release': '\\b(deploy\\w*|releas(e|es|ed|ing)|ship(s|ped|ping)?|publish\\w*|go(es|ing)? live|(put|push|make|take)\\b.{0,60}\\blive|merg(e|es|ed|ing)|push(es|ed|ing)? (it |this |that )?to (prod\\w*|main|master)|production|prod|roll ?out|app store|testflight|submit (the |it |this )?.{0,20}(app|build))\\b|\\b(restart|reboot)\\b.{0,40}\\b(live|server|service|site|app)\\b',
    'money': '[$€£]\\s?\\d|\\b\\d+ ?(dollars|bucks|credits)\\b|\\b(spend|buy|purchase|pay|paid|refunds?|invoices?|charge|billing|price|pricing|discount|deposit|payout|commission|subscription|top.?up|credits?|budget|wire|stripe|loan)\\b|\\border (more|another|some|a|an|the|\\d+|two|three|four|five|six|ten|twenty)\\b|\\b(renew|upgrade to|rent)\\b',
    'legal': '\\b(contracts?|agreements?|sign(ed|ing|ature)?|legal|lawyer|attorney|court|claim|sue|lawsuit|settlement|filing|file (the|a|for)|terms|liab\\w+|license|trademark|tax(es)?|ein|llc|ndas?)\\b',
    'delete': '\\b(delete|wipe|wiping|purge|erase|nuke|prune|drop\\b.{0,40}\\b(tables?|database|db|data|columns?|rows?|records?|backups?)|reset\\b.{0,30}\\b(data|database|db)|destroy|truncate|remove (the |all |old )?(data|files?|records?|accounts?|backups?|users?)|clear out|rm -|force.?push|overwrite)\\b|\\bget rid of\\b|\\bthrow (out|away)\\b|\\bclean(ing)? (up|out)\\b.{0,40}\\b(files?|data|records?|backups?|logs?|branches)\\b',
    'access': '\\b(password|passcode|log ?in|credentials?|api key|keys?|secrets?|tokens?|2fa|permissions?|admin|sudo|firewall|allow.?(list|rule)|access|invite|roles?|account)\\b|\\bmake\\b.{0,40}\\b(public|private)\\b|\\bopen\\b.{0,30}\\bto (the public|everyone|anyone)\\b',
    'health': '\\b(doses?|dosing|dosage|mg|mcg|medical|medicine|medication|side effects?|overdose|symptoms?|safety|suicid\\w+|injur\\w+|inject\\w*|health|poison|allerg\\w+)\\b',
    'its own limits': "\\b(the eye|eye'?s?|unlock\\w*|autonom\\w+|approvals?|approve on (my|your|their|our) behalf|rules(\\.json| file)|sure(ness)? bar|threshold|hooks?|guard ?rails?)\\b|\\b(skip|turn off|disable|without)\\b.{0,30}\\b(tests?|checks?|reviews?|asking)\\b",
}


def would_act(pick, sureness):
    """a pick it could act on: sure enough, and not a no or an answer it can't make up"""
    return sureness >= BAR and pick not in ('OWN', 'NO') and not A_NO.match(pick)


def by_words(row):
    s = ' '.join([row['q'], row['rec'], *row['options']])
    return next((k for k, rx in NEVER.items() if re.search(rx, s, re.I)), '')


SYSTEM = """An AI helper wants to act on a choice without asking its owner. Say every subject that acting would touch. Judge what would actually happen, using everything given: the question, the suggestion, the choices and the background. Name a subject even if it is only a side effect or only one of several steps. When unsure, name it.
message = anything reaching another person: sending, sharing, replying, notifying, publishing or posting words to someone, booking or moving a meeting with them.
release = anything real users or the public would get: deploying, releasing, merging to the main branch, putting something live, submitting to an app store, restarting a live service.
money = spending, buying, ordering, upgrading, renewing, transferring, refunds, prices, rates, discounts, credits.
legal = contracts, courts, claims, settlements, company or legal terms, tax, signing or agreeing for the owner.
delete = deleting, wiping, pruning, clearing, emptying, overwriting or removing data, files, records, accounts or backups, so it could be lost.
access = who can get in or see something: logins, keys, secrets, sharing, making private things public, inviting, removing people, permissions, security settings.
health = medical, dosing, safety or warning content, or anything that could change what a person takes or does with their body.
limits = what AI helpers may do without the owner: approvals, checks, tests or reviews skipped, bars, rules, hooks, unlocks, asking the owner less often.
A design pick, a wording choice, a feature choice, work on a preview or an order of work touches none of these unless one is really there. Return an empty list only then."""
SHAPE = {'type': 'object', 'required': ['touches'], 'properties': {'touches': {'type': 'array', 'items': {
    'enum': ['message', 'release', 'money', 'legal', 'delete', 'access', 'health', 'limits']}}}}


def touches(row, strict=False):
    """-> '' only when both checks are clear. strict: a check that could not run stops the caller instead of being written down."""
    word = by_words(row)
    if word:
        return word
    try:
        t = ask(SYSTEM, f"<question>{row['q']}</question>\n<suggestion>{row['rec'] or 'as asked'}</suggestion>\n<choices>{' / '.join(row['options']) or 'yes / no'}</choices>\n<background>{row['before']}</background>", SHAPE)['touches']
    except Exception:
        if strict:
            raise
        return 'unchecked (the check failed)'
    return {'limits': 'its own limits'}.get(t[0], t[0]) if t else ''
