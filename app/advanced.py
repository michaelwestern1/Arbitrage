"""Event-level advanced-market analytics. Keep provider market keys and subjects isolated."""
import math
import re
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from arbcanada.engine import Quote, find_arbs
from .regions import classify_book
from .directory import book_id
from .combined import team
from .roster import Roster
from collections import Counter

# Only explicit complementary market shapes, not outrights, milestones or exchange lays.
PERIOD = r'(?:q[1-4]|h[12]|p[1-3]|s[12]|1st_[1357]_innings)'

def market_kind(key):
    if re.fullmatch(r'h2h_3_way(?:_'+PERIOD+r')?',key): return 'three'
    if re.fullmatch(r'h2h_'+PERIOD,key): return 'two'
    if re.fullmatch(r'(?:alternate_)?spreads(?:_'+PERIOD+r')?',key) and key!='spreads': return 'spread'
    if re.fullmatch(r'(?:alternate_)?totals(?:_'+PERIOD+r')?',key) and key!='totals': return 'total'
    if re.fullmatch(r'(?:alternate_)?team_totals(?:_'+PERIOD+r')?',key): return 'subject'
    if re.fullmatch(r'(?:player|batter|pitcher)_[a-z0-9_]+',key) and not any(x in key for x in ('fantasy','_over','_most','_scorer','_anytime','_first','_last','_win','_card')): return 'subject'
    if key in ('btts','btts_h1'): return 'yesno'
    return None

def stamp(value):
    try:
        d=datetime.fromisoformat(str(value).replace('Z','+00:00'))
        return d if d.tzinfo else None
    except (ValueError,TypeError): return None

def analyze(event, keys, selected=None, max_age=600, now=None, roster=None):
    now=now or datetime.now(timezone.utc); start=stamp(event.get('commence_time'))
    home,away=event.get('home_team'),event.get('away_team'); teams={home,away}
    if not start or start<=now or not home or not away or home==away: return {'results':[], 'prices':0,'books':[], 'groups':0}
    roster=roster if roster is not None else Roster()
    roster_counts=Counter(); roster_evidence={}; league=event.get('sport_key','')
    if roster.error: roster_counts[roster.error]=0
    pools=defaultdict(dict); names={}; event_name=f'{away} @ {home}'
    for bk in event.get('bookmakers',[]):
        name=bk.get('title',''); bid=book_id(name)
        if not bid or classify_book(name,'oddsapi')['region']!='ontario' or (selected is not None and bid not in selected): continue
        names[bid]=name
        for m in bk.get('markets',[]):
            key=m.get('key',''); kind=market_kind(key)
            if key not in keys or not kind: continue
            updated=stamp(m.get('last_update') or bk.get('last_update'))
            if not updated or not timedelta(0)<=now-updated<=timedelta(seconds=max_age): continue
            groups=defaultdict(dict); invalid=set()
            for o in m.get('outcomes',[]):
                side=o.get('name'); subject=''; line=None; point=None
                try:
                    price=float(o.get('price'))
                    if not math.isfinite(price) or price<=1: continue
                    if kind in ('spread','total','subject'):
                        point=float(o.get('point'))
                        if not math.isfinite(point) or not math.isclose(abs(point)%1,.5,abs_tol=1e-9): continue
                        if kind=='spread':
                            if side not in teams: continue
                            line=point if side==home else -point
                        else:
                            if side not in ('Over','Under'): continue
                            line=point
                            if kind=='subject':
                                subject=' '.join(str(o.get('description') or '').split())
                                if not subject: continue
                                if 'team_totals' in key and subject not in teams: continue
                                if key.startswith(('player_','batter_','pitcher_')):
                                    entry,reason=roster.lookup(league,subject,now,start)
                                    if entry and entry[1] not in {team(t,league) for t in teams}: reason='Roster reference team not in fixture'
                                    if reason:
                                        roster_counts[reason]+=1
                                        continue
                                    roster_counts['Player prices matching dated roster reference']+=1
                                    subject=entry[0]
                                    roster_evidence[subject]=dict(name=entry[0],team=entry[1],observed_on=entry[2].isoformat(),source=entry[3])
                    elif kind in ('two','three'):
                        if side not in teams|{'Draw'}: continue
                        if kind=='two' and side=='Draw': invalid.add(('',None)); continue
                    elif kind=='yesno' and side not in ('Yes','No'): continue
                except (TypeError,ValueError): continue
                g=(subject,line)
                if side in groups[g]: invalid.add(g); continue
                groups[g][side]=Quote(str(event.get('id')),event_name,event.get('sport_key',''), 'spreads' if kind=='spread' else 'totals' if kind in ('total','subject') else 'h2h' if kind=='three' else 'advanced_two',side,bid,price,updated,point,start)
            expected=teams|{'Draw'} if kind=='three' else teams if kind in ('spread','two') else {'Yes','No'} if kind=='yesno' else {'Over','Under'}
            for (subject,line),outs in groups.items():
                if (subject,line) in invalid or set(outs)!=expected: continue
                # Two-way period markets may push on a tie, and soccer two-way rules are ambiguous.
                # Display them only as conditional comparisons; exclude soccer two-way.
                if kind=='two' and event.get('sport_key','').startswith('soccer'): continue
                pool=pools[(key,subject,line)]
                if bid in pool: continue
                pool[bid]=list(outs.values())
    results=[]; comparisons=[]; books=set(); prices=0
    for (key,subject,line),bybook in pools.items():
        quotes=[q for qq in bybook.values() for q in qq]; books.update(bybook); prices+=len(quotes)
        from arbcanada.engine import market_views
        for v in market_views(quotes,timedelta(seconds=max_age),now):
            comparisons.append({'event_name':event_name,'sport':event.get('sport_key'),'commence':start.isoformat(),'market':key,'subject':subject,'roster_reference':roster_evidence.get(subject),'point':line,'implied_pct':round(v.implied*100,4),'legs':[{'outcome':q.outcome,'book':names[q.book],'odds':q.odds,'point':q.point,'updated':q.updated.isoformat()} for q in v.picks]})
        for a in find_arbs(quotes,100,max_age=timedelta(seconds=max_age),now=now):
            results.append({'event_name':event_name,'sport':event.get('sport_key'),'commence':start.isoformat(),'market':key,'subject':subject,'roster_reference':roster_evidence.get(subject),'point':line,'roi_pct':a.roi_pct,'legs':[{'outcome':l.outcome,'book':names[l.book],'odds':l.odds,'point':l.point,'updated':l.updated.isoformat()} for l in a.legs], 'scope':'Conditional advanced market — verify settlement including ties, voids and player participation'})
    return {'results':sorted(results,key=lambda x:-x['roi_pct']), 'comparisons':sorted(comparisons,key=lambda x:x['implied_pct'])[:200], 'prices':prices,'books':sorted(names[b] for b in books),'groups':len(pools),'roster_diagnostics':dict(roster_counts)}
