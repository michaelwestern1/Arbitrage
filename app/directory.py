"""Canadian book catalogue; a brand identity is not a feed jurisdiction."""
import re
from functools import lru_cache
from datetime import datetime, timedelta, timezone
from .coverage import ODDS_BOOKS, RELAY_BOOKS, PING_BOOKS
from .propline import BOOK as PROPLINE_BOOK, AUDIT_BOOKS, CANADIAN_KEYS


@lru_cache(maxsize=2048)
def book_id(name):
    name = re.sub(r'\s*\(CA\s*-\s*ON\)\s*$', '', name, flags=re.I)
    name = re.sub(r'(?:\s+(?:Ontario|CA))+$', '', name, flags=re.I)
    key = re.sub(r'[^a-z0-9]', '', name.lower())
    return {'prolineplus':'proline', 'partysports':'partysports',
            'ballybetuscanada':'ballybet', 'ballybetusandcanada':'ballybet'}.get(key,key)


# Dated iGaming Ontario sports-betting directory (Dec 9, 2026), plus OLG PROLINE+.
# A directory entry is NOT an available data feed. STX exchange is listed only.
ONTARIO_SITES = ('Bet99','Caesars','Bally Bet','Monopoly','BetMGM','ComeOn!',
    'BetVictor','Betway','Betinia','Swiper','ToonieBet','DraftKings','DAZN Bet',
    'Bwin','PartySports','Sports Interaction','FanDuel','BetNova','Hard Rock Bet',
    'Bet365','Betano','TonyBet','Play Fallsview','NorthStar Bets','Pinnacle',
    'PointsBet','NeoBet','BetRivers','theScore Bet','Titan Play','STX','LeoVegas',
    'PowerPlay','888 Sport','PROLINE+')


@lru_cache(maxsize=16384)
def _timestamp_text(value):
    try: parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
    except (ValueError, TypeError): return None
    return parsed.astimezone(timezone.utc) if parsed.tzinfo is not None and parsed.utcoffset() is not None else None


def _timestamp(value):
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc) if value.tzinfo is not None and value.utcoffset() is not None else None
    return _timestamp_text(str(value))


def directory(configured, observed, now=None, max_age=timedelta(minutes=10)):
    """Dated Ontario list plus explicit simulation rows; timestamps describe stored rows only."""
    now = now or datetime.now(timezone.utc)
    result = {book_id(name):{'id':book_id(name),'name':name,'sources':{},'listed_ontario':True} for name in ONTARIO_SITES}
    latest = {}
    def add(name, source, actual=False, region=None, updated=None, commence=None):
        k = book_id(name)
        if k not in result and not (actual and region == 'Simulated' and name.lower().startswith('demo book ')): return
        entry = result.get(k)
        if entry is None:
            entry = result[k] = {'id':k,'name':name.replace(' (CA - ON)',''), 'sources':{},'listed_ontario':False}
        if k == 'neobet': entry['name']='NeoBet'
        if k == 'proline': entry['name']='PROLINE+'
        if k == 'ballybet': entry['name']='Bally Bet'
        item = entry['sources'].get(source)
        if item is None:
            item = entry['sources'][source] = {'configured':bool(configured.get(source)), 'returned':False,'names':[], 'freshness':{'stored':0,'fresh':0,'stale':0,'future':0,'missing_time':0,'started':0,'unknown_start':0,'latest_update':None}, 'region':region or ('Ontario-labelled catalogue' if source=='oddsapi' else 'Provider-described Ontario board' if source=='propline' else 'Canadian catalogue; verify province')}
        if actual:
            item['returned']=True
            if name not in item['names']: item['names'].append(name)
            if region: item['region']=region
            f = item['freshness']; f['stored'] += 1
            u, start = _timestamp(updated), _timestamp(commence)
            if u is not None and u <= now:
                previous = latest.get((k, source))
                if previous is None or u > previous:
                    latest[(k, source)] = u
                    f['latest_update'] = u.isoformat()
            if u is None: status = 'missing_time'
            elif u > now: status = 'future'
            elif start is None: status = 'unknown_start'
            elif start <= now: status = 'started'
            elif now-u > max_age: status = 'stale'
            else: status = 'fresh'
            f[status] += 1
    for p,names in [('oddsapi',ODDS_BOOKS),('oddsrelay',RELAY_BOOKS),('pingodds',list(PING_BOOKS.values())),('propline',[PROPLINE_BOOK])]:
        for name in names: add(name,p)
    for key,(name,region) in AUDIT_BOOKS.items():
        if name!=PROPLINE_BOOK and configured.get('propline'):
            add(name,'propline',region=region)
            result[book_id(name)]['sources']['propline']['audit_only']=key not in CANADIAN_KEYS
    for p,rows in observed.items():
        for observation in rows: add(observation[0],p,True,*observation[1:])
    return sorted(result.values(),key=lambda x:x['name'].lower())
