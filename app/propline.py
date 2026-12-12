"""Optional documented PropLine API. Additional boards are audit-only.
No site scraping, login, geolocation spoofing, or automatic odds requests.
Docs: https://prop-line.com/docs ; terms: https://prop-line.com/terms
"""
from datetime import datetime, timedelta, timezone
import math

SPORTS={'icehockey_nhl':'hockey_nhl','basketball_nba':'basketball_nba',
        'americanfootball_nfl':'football_nfl','baseball_mlb':'baseball_mlb'}
BOOK='theScore Bet'
KEY='thescorebet'
REGION='Provider-described Ontario board; settlement unverified'
MARKETS={'h2h','spreads','totals'}
# Provider-described Canada/ON only; never infer region from a brand name.
CANADIAN_KEYS={KEY,'bet99','tonybet'}
# Exact documented keys only. International or foreign boards are never eligible.
AUDIT_BOOKS={
    KEY:(BOOK,REGION),
    'bet99':('Bet99','Canadian board; province and settlement unverified'),
    'tonybet':('TonyBet','Canadian board; province and settlement unverified'),
    'sport888':('888 Sport','Region unverified; audit only'),
    'ballybet':('Bally Bet','Region unverified; audit only'),
    'draftkings':('DraftKings','US catalogue; audit only'),
    'fanduel':('FanDuel','US catalogue; audit only'),
    'betmgm':('BetMGM','New Jersey board; audit only'),
    'betrivers':('BetRivers','US catalogue; audit only'),
    'pinnacle':('Pinnacle','International board; audit only'),
    'hardrock':('Hard Rock Bet','US board; audit only'),
    'betvictor':('BetVictor','UK board per provider; audit only'),
    'betway':('Betway','Region unverified; audit only'),
}


def stamp(v):
    if not isinstance(v,str): return None
    try: d=datetime.fromisoformat(v.replace('Z','+00:00'))
    except ValueError: return None
    return d.astimezone(timezone.utc) if d.tzinfo else None

def american(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)): return None
    if not math.isfinite(v) or abs(v)<100 or v!=int(v): return None
    return 1+v/100 if v>0 else 1+100/abs(v)

def parse(data,sport,market,now=None,audit=False):
    if sport not in SPORTS or market not in MARKETS: raise ValueError('Unsupported PropLine selection')
    if not isinstance(data,list): raise ValueError('Expected an event array from PropLine')
    now=now or datetime.now(timezone.utc)
    rows=[]
    for e in data:
        if not isinstance(e,dict) or e.get('sport_key')!=SPORTS[sport]: continue
        if e.get('live') or e.get('completed') or e.get('status') in ('final','in_progress','cancelled','postponed'): continue
        start=stamp(e.get('commence_time'))
        h,a,eid=e.get('home_team'),e.get('away_team'),e.get('id')
        if not start or start<=now or not isinstance(h,str) or not isinstance(a,str) or not h.strip() or not a.strip() or h==a or not eid: continue
        for b in e.get('bookmakers',[]):
            key=b.get('key')
            if key not in (AUDIT_BOOKS if audit else {KEY: (BOOK,REGION)}): continue
            book,region=AUDIT_BOOKS[key]
            for m in b.get('markets',[]):
                if m.get('key')!=market or m.get('period') is not None or m.get('team') is not None or m.get('suspended_at') or m.get('suspended'): continue
                # Full-game totals must have explicit scope, not an omitted team marker.
                if market=='totals' and 'team' not in m: continue
                if m.get('line_type') not in (None,'main','alternate'): continue
                delivery=stamp(m.get('last_update'))
                if not delivery or not timedelta(0)<=now-delivery<=timedelta(minutes=10): continue
                for o in m.get('outcomes',[]):
                    seen=stamp(o.get('last_seen_at'))
                    if not seen or seen!=delivery or o.get('suspended') or o.get('suspended_at') or o.get('description') or o.get('player_id') or o.get('restricted'): continue
                    if o.get('line_type') not in (None,'main','alternate'): continue
                    price=american(o.get('price')); name=o.get('name'); point=o.get('point')
                    if not price or not isinstance(name,str) or not name.strip(): continue
                    if market=='h2h':
                        if point is not None: continue
                    elif isinstance(point,bool) or not isinstance(point,(int,float)) or not math.isfinite(point): continue
                    if market=='totals' and name not in ('Over','Under'): continue
                    if market!='totals' and name in ('Over','Under','Draw'): continue
                    rows.append(dict(book=book,book_key=key,event_name=a+' @ '+h,event_id=str(eid),sport=sport,competition=sport,home=h,away=a,market=market,outcome=name,odds=price,point=point,updated=seen.isoformat(),commence=start.isoformat(),region=region))
    return rows


def response_counts(data, rows, requested, markets):
    """Count raw outcome records versus accepted records, without retaining raw prices."""
    if not isinstance(data,list): raise ValueError('Expected an event array from PropLine')
    result=[]
    for key in requested:
        for market in markets:
            boards=events=raw=0
            for event in data:
                if not isinstance(event,dict): continue
                seen=False
                for b in event.get('bookmakers') or []:
                    if not isinstance(b,dict) or b.get('key')!=key: continue
                    boards+=1
                    for m in b.get('markets') or []:
                        if not isinstance(m,dict) or m.get('key')!=market: continue
                        seen=True
                        raw+=len(m.get('outcomes') or [])
                events+=int(seen)
            accepted=sum(r.get('book_key')==key and r.get('market')==market for r in rows)
            result.append(dict(book=AUDIT_BOOKS[key][0],key=key,market=market,boards=boards,events=events,raw=raw,accepted=accepted,filtered=max(0,raw-accepted)))
    return result


def market_coverage(data,sport):
    """Provider-reported coverage, not proof of live or Ontario prices."""
    if not isinstance(data,dict) or data.get('sport_key')!=SPORTS[sport] or not isinstance(data.get('bookmakers'),list):
        raise ValueError('Unexpected coverage response')
    result=[]
    for key,(name,region) in AUDIT_BOOKS.items():
        boards=[b for b in data['bookmakers'] if isinstance(b,dict) and b.get('key')==key]
        counts={}
        if len(boards)==1:
            for m in boards[0].get('game_lines') or []:
                if not isinstance(m,dict) or m.get('period') is not None or m.get('market') not in MARKETS: continue
                n=m.get('events')
                if type(n) is int and n>=0: counts[m['market']]=max(counts.get(m['market'],0),n)
        result.append(dict(book=name,key=key,region=region,present=len(boards)==1,ambiguous=len(boards)>1,markets=counts))
    return result
