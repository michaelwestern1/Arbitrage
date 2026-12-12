"""Optional documented PropLine API, restricted to its explicitly Ontario theScore board.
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

def stamp(v):
    if not isinstance(v,str): return None
    try: d=datetime.fromisoformat(v.replace('Z','+00:00'))
    except ValueError: return None
    return d.astimezone(timezone.utc) if d.tzinfo else None

def american(v):
    if isinstance(v,bool) or not isinstance(v,(int,float)): return None
    if not math.isfinite(v) or abs(v)<100 or v!=int(v): return None
    return 1+v/100 if v>0 else 1+100/abs(v)

def parse(data,sport,market,now=None):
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
            if b.get('key')!=KEY: continue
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
                    rows.append(dict(book=BOOK,book_key=KEY,event_name=a+' @ '+h,event_id=str(eid),sport=sport,competition=sport,home=h,away=a,market=market,outcome=name,odds=price,point=point,updated=seen.isoformat(),commence=start.isoformat(),region=REGION))
    return rows
