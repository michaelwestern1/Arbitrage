"""Conservative OddsRelay-only advanced comparisons. Unknown market/subject shapes
are counted and excluded; no equivalence with another provider is inferred."""
from collections import defaultdict, Counter
from datetime import datetime, timedelta, timezone
import math
import re
from arbcanada.engine import Quote, find_arbs, market_views
from .combined import resolve_league, nba_fixture_index, team, norm, stamp, convert_outcome
from .directory import book_id

from .relay_markets import kind, raw_keys

def parse(r, league, home, away, k):
    raw=str(r.get('outcome') or '').strip(); point=r.get('point'); subj=r.get('subject'); subject=''
    if isinstance(point,bool): return None
    if k=='winner':
        t=team(raw,league)
        if t in (home,away): return t,None,''
        if norm(raw) in ('draw','tie'): return 'Draw',None,''
        return None
    if k=='spread':
        # Do not assume Home/Away corresponds to the event's orientation.
        o=convert_outcome(r,league,home,away,'spreads')
        if not o: return None
        side,p=o
    elif k=='total':
        o=convert_outcome(r,league,home,away,'totals')
        if not o: return None
        side,p=o
    else:
        # Accept only an explicit named player/team or a full name preceding Over/Under.
        m=re.fullmatch(r'(?:(.+?)\s+[-–:]?\s*)?(over|under)(?:\s+([+-]?\d+(?:\.\d+)?)(?:\s+[a-zA-Z ]+)?)?',raw,re.I)
        if not m: return None
        embedded,side,line=m.groups(); side=side.title()
        if subj is not None and not isinstance(subj,str): return None
        if subj and embedded and norm(subj)!=norm(embedded): return None
        subject=norm(subj or embedded)
        if not subject or subject in ('home','away','over','under'): return None
        if k=='team':
            subject=team(subject,league)
            if subject not in (home,away): return None
        elif len(subject.split())<2: return None
        try:
            p=float(point if point is not None else line)
            if line is not None and float(line)!=p: return None
        except (ValueError,TypeError): return None
    if not math.isfinite(p) or not math.isclose(abs(p)%1,.5,abs_tol=1e-9): return None
    return side,p,subject

def analyze_relay(batches,selected=None,sports=None,max_age=timedelta(minutes=10),now=None,min_roi=0,market_keys=None,base=()):
    now=now or datetime.now(timezone.utc); groups=defaultdict(list); rejects=Counter(); events={}; conflicts=set(); nba_fixtures=nba_fixture_index(base,now)
    for batch in batches:
        if batch.get('provider')!='oddsrelay': continue
        selection=batch.get('summary',{}).get('market')
        if selection!='all' and not (isinstance(selection,str) and selection.startswith('raw:')): continue
        requested=raw_keys(selection) if selection!='all' else None
        for r in batch['rows']:
            key=r.get('market',''); k=kind(key)
            if key in ('h2h','handicap','over_under') or (market_keys is not None and key not in market_keys) or (requested is not None and key not in requested): continue
            if not k: rejects['Unsupported advanced market key']+=1; continue
            league,_=resolve_league(r,'oddsrelay',nba_fixtures); b=r.get('book',''); bid=book_id(b)
            if not league or (sports is not None and league not in sports) or (selected is not None and bid not in selected): continue
            if not bid or bid in {'playalberta','playnow','miseojeu','stx','stxca'} or r.get('source_region') not in (None,'ca','on'): continue
            start,updated=stamp(r.get('commence')),stamp(r.get('updated'))
            eid=r.get('event_id'); home,away=team(r.get('home'),league),team(r.get('away'),league)
            if not eid or not start or start<=now or not home or not away or home==away or not updated or not timedelta(0)<=now-updated<=max_age:
                rejects['Missing identity, started event or stale advanced quote']+=1; continue
            ident=(league,str(eid)); sig=(home,away,start)
            if ident in events and events[ident]!=sig: conflicts.add(ident)
            events[ident]=sig
            o=parse(r,league,home,away,k)
            if not o: rejects['Unrecognized subject, outcome or line']+=1; continue
            side,p,subject=o
            # A two-way period winner may push on a draw. Require a draw outcome.
            if k=='winner': shape={home,away,'Draw'}; line=None; mk='h2h'
            elif k=='spread': shape={home,away}; line=p if side==home else -p; mk='spreads'
            else: shape={'Over','Under'}; line=p; mk='totals'
            try: price=float(r['odds'])
            except (ValueError,TypeError,KeyError): continue
            if not math.isfinite(price) or price<=1: continue
            g=(ident,key,subject,line); q=Quote(str(eid),r['event_name'],league,mk,side,bid,price,updated,p,start)
            groups[g].append((q,b,shape))
    results=[]; comparisons=[]; usable=set(); prices=0; cov=defaultdict(lambda:{'events':set(),'books':set(),'prices':0})
    for (ident,key,subject,line), rows in groups.items():
        if ident in conflicts: continue
        bybook=defaultdict(dict); names={}; duplicate=set(); shape=rows[0][2]
        for q,b,_ in rows:
            old=bybook[q.book].get(q.outcome)
            if old and old.updated==q.updated and old.odds!=q.odds: duplicate.add(q.book)
            if old is None or old.updated<q.updated: bybook[q.book][q.outcome]=q; names[q.book]=b
        quotes=[q for b,outs in bybook.items() if b not in duplicate and set(outs)==shape for q in outs.values()]
        if not quotes: continue
        prices+=len(quotes); usable.update(q.book for q in quotes)
        c=cov[(ident[0],key)]; c['events'].add(ident); c['books'].update(q.book for q in quotes); c['prices']+=len(quotes)
        def leg(q): return dict(outcome=q.outcome,book=names[q.book],odds=q.odds,point=q.point,updated=q.updated.isoformat(),provider='oddsrelay',region='Canadian feed; province unverified')
        def common(q): return dict(event_id='relay-advanced:'+q.event_id,event_name=q.event_name,sport=q.sport,commence=q.commence.isoformat(),market=key,subject=subject,point=line,scope='Canadian research — settlement and province not verified')
        for v in market_views(quotes,max_age,now):
            comparisons.append({**common(v.picks[0]),'implied_pct':round(v.implied*100,4),'legs':[leg(q) for q in v.picks]})
        for a in find_arbs(quotes,100,min_roi,max_age,now):
            results.append({**common(quotes[0]),'roi_pct':a.roi_pct,'oldest_quote':a.oldest_quote.isoformat(),'legs':[leg(q) for q in a.legs]})
    return dict(results=results,comparisons=comparisons,usable_books=sorted(usable),candidate_prices=prices,rejection_reasons=dict(rejects),coverage=[dict(sport=s,market=m,events=len(c['events']),books=len(c['books']),prices=c['prices']) for (s,m),c in sorted(cov.items())])
