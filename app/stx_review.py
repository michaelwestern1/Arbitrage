"""Metadata-only inspection of STX boards already present in relay responses.
Presence is not validation of semantics, units, market availability or province.
Do not retain raw metadata values, links, prices, or produce comparison rows.
"""
from collections import Counter

# Known possible field spellings, not a claim about OddsRelay's exchange schema.
FIELDS = {
    'back': {'back','backprice','backodds','backoffers','availabletoback'},
    'lay': {'lay','layprice','layodds','layoffers','availabletolay'},
    'liquidity': {'liquidity','availableliquidity','availableamount','availablevolume','matchedvolume','size','depth'},
    'commission': {'commission','commissionrate','commissionpct','commissionpercent'},
    'direction': {'betside','exchangeside','ordertype','direction','islay'},
}

def inspect_stx(data, now):
    from .combined import stamp
    counts = Counter()
    seen = {name: set() for name in FIELDS}
    def observe(obj, level, flags):
        if not isinstance(obj, dict):
            return
        for key, value in obj.items():
            if value is None or value == '' or value == [] or value == {}:
                continue
            norm = ''.join(c for c in str(key).lower() if c.isalnum())
            for name, variants in FIELDS.items():
                if norm in variants:
                    flags.add(name)
                    seen[name].add(level + '.' + norm)
    for event in data.get('data', []):
        for book in event.get('bookmakers', []):
            if book.get('key') != 'stx_ca':
                continue
            counts['boards'] += 1
            bflags=set()
            observe(book, 'board', bflags)
            for market in book.get('markets', []):
                flags=bflags.copy()
                observe(market, 'market', flags)
                for outcome in market.get('outcomes', []):
                    counts['outcomes'] += 1
                    oflags=flags.copy()
                    observe(outcome, 'outcome', oflags)
                    if not isinstance(outcome, dict):
                        counts['malformed_outcomes'] += 1
                        continue
                    for name in oflags:
                        counts[name+'_present'] += 1
                    if outcome.get('suspended') or market.get('suspended') or book.get('suspended'):
                        counts['suspended_outcomes'] += 1
                    ts=stamp(outcome.get('last_update') or market.get('last_update') or book.get('last_read'))
                    counts['timestamp_missing_or_invalid' if ts is None else 'timestamp_future' if ts>now else 'timestamp_not_future'] += 1
    keys=('boards','outcomes','malformed_outcomes','suspended_outcomes','timestamp_missing_or_invalid','timestamp_future','timestamp_not_future',*(name+'_present' for name in FIELDS))
    return {**{key: counts[key] for key in keys}, 'field_names':{name:sorted(vals) for name,vals in seen.items()}, 'status':'metadata presence only; exchange semantics unverified'}
