"""Hides passwords, codes, keys, cards and people's contact details. Runs on every message as it is read, again on everything
sent to the model, and again on everything shown. Names of people are not hidden: the Eye needs them to follow a conversation."""
import re


def _luhn(s):
    d = [int(c) for c in re.sub(r'\D', '', s)][::-1]
    return 13 <= len(d) <= 19 and sum(x if i % 2 == 0 else (x * 2 - 9 if x > 4 else x * 2) for i, x in enumerate(d)) % 10 == 0


_DATE = r'(?:\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}|\d{4}-\d{2}-\d{2}|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?,? \d{4})'
_UNIT = r'(?:,? (?i:apt|suite|unit|ste|#)\.? ?\w+)?'
_SECRET = r'(?<![\w-])[\w-]{0,40}(?:passw(?:or)?d|passcode|passphrase|pwd|secret|token(?!s|i[sz])|api[_ -]?key|access[_ -]?key|private[_ -]?key|auth[_-]?key)[\w-]{0,20}'
_NOT_ONE = r'(?!(?:required|requested|incorrect|correct|wrong|invalid|missing|expired|protected|different|changed|working|stored|hashed|hidden|optional|needed|visible|automatically|already|always|usually|generated)\b)'
RULES = [
    (r'-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----.*?(?:-----END [A-Z ]*PRIVATE KEY(?: BLOCK)?-----|\Z)', '[key hidden]', re.S),
    (r'(?i)hooks\.slack\.com/services/\S+', '[key hidden]', 0),
    (r'(?i)([?&](?:\w*token|\w*key|sig|signature|auth|secret|password)=)[^\s&"\']{6,}', r'\1[hidden]', 0),
    (r'(?i)\b(cvc|cvv|security code)\b(\W{0,4}(?:is )?)\d{3,4}\b', r'\1\2[hidden]', 0),
    (r'\b(?:sk|pk|rk|ghp|gho|xox[bap]|re|whsec|AKIA)[-_][A-Za-z0-9_-]{12,}', '[key hidden]', 0),
    (r'\bAKIA[A-Z0-9]{16}\b|\bAIza[\w-]{30,}|\bglpat-[\w-]{15,}|\beyJ[\w-]+\.[\w-]+\.[\w-]+', '[key hidden]', 0),
    (r'(://[^\s:/@]+:)[^\s@/]+@', r'\1[hidden]@', 0),
    (r'(?i)\b(bearer )[\w.~+/-]{12,}', r'\1[hidden]', 0),
    # NAME=value, name: "value", password is value, password value
    (r'(?i)(' + _SECRET + r'["\']?\s*(?:[=:]|\bis\b|\s-\s)\s*)(?:"[^"\n]{4,}"|\'[^\'\n]{4,}\'|(?=[^\s,;()]*\d)(?=[^\s,;()]*[a-z])[^\s,;"\'()]{4,}(?![(\w]))', r'\1[hidden]', 0),
    (r'(?i)(' + _SECRET + r'=)[^\s,;"\'&]{4,}', r'\1[hidden]', 0),
    (r'(?i)\b((?:pass(?:word|code|phrase)|pwd|pw)\s*(?:is|:|=)\s*[`"\'*]*)' + _NOT_ONE + r'(?=\S*[\d!#$%&@]|\w{10,})[^\s`"\'*]{4,}', r'\1[hidden]', 0),
    (r'\b((?:[A-Z]{1,20}_){0,4}PASS\s?[=:]\s?)[^\s,;"\'&]{4,}', r'\1[hidden]', 0),
    (r'(?i)\b((?:password|passcode|pwd|pw)\s+)(?=[^\s]*\d)(?=[^\s]*[a-z])[^\s,;]{5,}', r'\1[hidden]', 0),
    (r'(?i)\b(pin(?: code)?\s*(?:is|:|=)\s*)\d{4,8}\b', r'\1[hidden]', 0),
    (r'(?i)(?<!status )(?<!error )(?<!exit )(?<!area )(?<!zip )(?<!post )\b((?:code|otp|2fa)\b\W{0,4}(?:(?:is |was )(?=\d{4,8}\b)|(?=\d{6}\b)))\d{4,8}\b|(?<!status )(?<!error )\b((?:otp|2fa|sign-?in code|login code|verification code)\W{1,4})\d{4,8}\b', r'\1\2[code hidden]', 0),
    (r'\b\d{4,8}(?= is (?:the|my|your) .{0,20}code)', '[code hidden]', 0),
    (r'(?<![\w/+=])(?=[A-Za-z0-9/+]{40}(?![\w/+]))(?=[A-Za-z0-9/+]{0,39}\d)(?=[A-Za-z0-9/+]{0,39}[A-Z])(?=[A-Za-z0-9/+]{0,39}[a-z])(?=[A-Za-z0-9/+]{0,39}[+/])[A-Za-z0-9/+]{40}(?![\w/+])', '[key hidden]', 0),
    (r'(?<![\w/.-])(?![0-9a-f]{40}\b)(?![0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b)(?=[\w-]*[A-Za-z])(?=[\w-]*\d)[\w-]{32,}(?:#[\w-]+)?(?![\w/])', '[code hidden]', 0),
    (r'\b\d/0A[\w-]{20,}', '[code hidden]', 0),
    (r'(?<![^\s`"\'(*])(?=[^\s*]*[a-z])(?=[^\s*]*[A-Z])(?=\S*\d)(?=\S*[!#$%^&])[^\s/:.,()\[\]`"\'*]{8,32}(?![^\s`"\'.,?)*])', '[password hidden]', 0),
    (r'\A\s*[A-Z][a-z]+[A-Z][a-z]+\d{2,}\b(?=\s*(?:--|\Z))', '[password hidden]', re.S),
    (r'\A\s*\d{6}\s*\Z', '[code hidden]', 0),
    (r'(?<![\d-])\d{3}[- ]\d{2}[- ]\d{4}(?![\d-])', '[ID number hidden]', 0),
    (r'(?i)\b(ssn|ss#?|social security(?: number| no\.?)?)(\W{0,5}(?:is )?)\d{9}\b', r'\1\2[ID number hidden]', 0),
    (r'\b[A-Z]{2}\d{2}(?: ?[A-Z]{4})?(?: ?\d{4}){2,6}(?: ?[A-Z0-9]{1,4})?\b', '[bank account hidden]', 0),
    (r'(?i)\b(d\.?o\.?b\.?|date of birth|birth ?date|birthday|born(?: on)?)(\W{0,5}(?:is )?)' + _DATE, r'\1\2[birth date hidden]', 0),
    (r'(?<![\w.+-])(?!git@)[\w.+-]+@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}\b', '[email hidden]', 0),
    (r'(?<![\w.$/-])(?:\+\d{1,3}[ .-]?)?(?:\(\d{3}\) ?|\d{3}[ .-])\d{3}[ .-]?\d{4}(?![\w-])', '[phone hidden]', 0),
    (r'(?<![\w.$/+-])\+\d{1,3}(?:[ .-]?\(?\d{2,5}\)?){2,5}(?![\w-])|(?<![\w.$/-])0\d{2,4}[ -]\d{3,4}[ -]?\d{3,4}(?![\w-])', '[phone hidden]', 0),
    (r'(?<![\w.])[2-9]\d{2}[2-9]\d{6}(?![\w.])', '[phone hidden]', 0),
    (r'\b\d{1,6} (?:[NSEW]\.? )?(?:[A-Z][\w\'-]+ ){1,3}(?i:street|st|avenue|ave|road|rd|lane|ln|boulevard|blvd|parkway|pkwy|terrace|highway|hwy)\b\.?' + _UNIT, '[address hidden]', 0),
    (r'\b(?:\d{2,6} (?:[NSEW]\.? )?(?!Google |One |New York |Best )|\d (?!Google |One |New York |Best |Small |High )(?=[A-Z][\w\'-]+ (?:Drive|Court|Circle)\b(?! [a-z])))(?:[A-Z][\w\'-]+ ){1,3}(?:Drive|Dr|Court|Ct|Way|Place|Pl|Circle|Cir)\b\.?' + _UNIT, '[address hidden]', 0),
    (r'\b\d{1,6} (?!(?:more|new|main|of|the|miles?|minutes?)\b)[a-z\'-]+ (?!(?:road|street|lane|avenue) )(?!main )[a-z\'-]+ (?:street|road|avenue|lane|boulevard|blvd)\b(?! [a-z]+s\b)' + _UNIT, '[address hidden]', 0),
]
RULES = [(re.compile(rx, flags), new) for rx, new, flags in RULES]


def clean(s):
    if not s:
        return s
    s = re.sub(r'\b(?:\d[ -]?){12,18}\d\b', lambda m: '[card hidden]' if _luhn(m[0]) else m[0], s)
    for rx, new in RULES:
        s = rx.sub(new, s)
    return s


def deep(x, ours=True):
    """the same through lists and dicts, names included. Our own ids and times are left alone when `ours`."""
    if isinstance(x, str):
        return clean(x)
    if isinstance(x, list):
        return [deep(y, ours) for y in x]
    if isinstance(x, dict):
        return {clean(k): v if ours and k in ('id', 't', 'reply') else deep(v, ours) for k, v in x.items()}
    return x
