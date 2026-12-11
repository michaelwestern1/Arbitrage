"""Conservative, conditional research comparisons. Never promote a CA feed to ON.
Only exact known leagues, matching two teams and an unambiguous start time are joined.
No live wagering or guarantee of regional prices / settlement equivalence.
"""
from collections import defaultdict, Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import re
import math
import unicodedata
from arbcanada.engine import Quote, find_arbs, market_views
from .directory import book_id
from .regions import classify_book

LEAGUES = {
 'ice_hockey_nhl':'icehockey_nhl', 'icehockey_nhl':'icehockey_nhl',
 'basketball_usa_nba':'basketball_nba', 'basketball_nba':'basketball_nba',
 'american_football_nfl':'americanfootball_nfl','americanfootball_nfl':'americanfootball_nfl',
 'baseball_mlb':'baseball_mlb','baseball_usa_mlb':'baseball_mlb',
 'american_football_ncaa':'americanfootball_ncaaf','american_football_ncaa_regular_season':'americanfootball_ncaaf','american_football_ncaaf':'americanfootball_ncaaf','americanfootball_ncaaf':'americanfootball_ncaaf',
 'basketball_ncaa_regular_season':'basketball_ncaab','basketball_ncaab':'basketball_ncaab','basketball_usa_ncaab':'basketball_ncaab',
 'soccer_english_premier_league':'soccer_epl','soccer_premier_league':'soccer_epl','soccer_epl':'soccer_epl',
 'soccer_usa_mls':'soccer_usa_mls', 'soccer_uefa_champs_league':'soccer_uefa_champs_league',
 'soccer_spain_la_liga':'soccer_spain_la_liga','soccer_germany_bundesliga':'soccer_germany_bundesliga',
 'soccer_italy_serie_a':'soccer_italy_serie_a','soccer_france_ligue_one':'soccer_france_ligue_one',
 'tennis_atp':'tennis_atp','tennis_wta':'tennis_wta',
}
# Explicit NHL aliases only; no fuzzy matching.
# Each record has a city, nickname, and recognized provider abbreviations.
NHL_TEAMS = (
    ('anaheim','ducks','ANA'), ('boston','bruins','BOS'),
    ('buffalo','sabres','BUF'), ('calgary','flames','CGY CAL'),
    ('carolina','hurricanes','CAR'), ('chicago','blackhawks','CHI'),
    ('colorado','avalanche','COL'), ('columbus','blue jackets','CBJ CLB'),
    ('dallas','stars','DAL'), ('detroit','red wings','DET'),
    ('edmonton','oilers','EDM'), ('florida','panthers','FLA'),
    ('los angeles','kings','LA LAK'), ('minnesota','wild','MIN'),
    ('montreal','canadiens','MTL MON'), ('nashville','predators','NSH NAS'),
    ('new jersey','devils','NJ NJD'), ('new york','islanders','NY NYI'),
    ('new york','rangers','NY NYR'), ('ottawa','senators','OTT'),
    ('philadelphia','flyers','PHI'), ('pittsburgh','penguins','PIT'),
    ('san jose','sharks','SJ SJS'), ('seattle','kraken','SEA'),
    ('st louis','blues','STL'), ('tampa bay','lightning','TB TBL'),
    ('toronto','maple leafs','TOR'), ('utah','mammoth','UTA UTH'),
    ('vancouver','canucks','VAN'), ('vegas','golden knights','VGK VGS'),
    ('washington','capitals','WSH WAS'), ('winnipeg','jets','WPG WIN'),
)

def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in unicodedata.normalize('NFKD',str(s or '').lower()) if not unicodedata.combining(c))))

def _nhl_aliases():
    candidates=defaultdict(set)
    for city,nickname,codes in NHL_TEAMS:
        canonical=f'{city} {nickname}'
        for alias in (canonical,city,nickname,*(f'{code} {nickname}' for code in codes.split())):
            candidates[norm(alias)].add(canonical)
    # A shared city (New York) is not a team identity.
    return {alias:next(iter(teams)) for alias,teams in candidates.items() if len(teams)==1}

NHL = _nhl_aliases()

def team(s,league):
    n=norm(s)
    return NHL.get(n,n) if league=='icehockey_nhl' else n

def stamp(s):
    try:
        x=datetime.fromisoformat(str(s).replace('Z','+00:00'))
        return x if x.tzinfo is not None else None
    except (ValueError,TypeError): return None

def teams_from_name(name):
    parts=name.split(' @ ')
    return (parts[1],parts[0]) if len(parts)==2 else ('','')

def convert_outcome(r,league,home,away,market,source=None):
    raw=str(r.get('outcome') or '').strip().replace('−','-'); point=r.get('point')
    if isinstance(point, str): point=point.strip().replace('−','-')
    if isinstance(point, bool): return None
    if market=='h2h':
        t=team(raw,league)
        if t in (home,away): return t,None
        if norm(raw) in ('draw','tie'): return 'Draw',None
        return None
    # Provider may embed the line in the outcome text rather than a numeric field.
    if market=='totals':
        m=re.fullmatch(r'(over|under)(?:\s+([+-]?\d+(?:\.\d+)?)(?:\s+(?:goals|points|runs))?)?',raw,re.I)
    else:
        m=re.fullmatch(r'(.+?)\s+([+-]?\d+(?:\.\d+)?)(?:\s+(?:goals|points|runs))?',raw,re.I)
        # An unsigned display line is only accepted with an agreeing structured point.
        if m and not m.group(2).startswith(('+','-')) and point is None: return None
        if not m and point is not None:
            t=team(raw,league)
            if t not in (home,away): return None
            try:
                p=float(point)
                return (t,p) if math.isfinite(p) else None
            except (ValueError,TypeError): return None
    if not m: return None
    label=m.group(1); line=m.group(2)
    try:
        p=float(point if point is not None else line)
        if not math.isfinite(p) or (line is not None and float(line)!=p): return None
    except (TypeError,ValueError): return None
    if market=='totals': return label.title(),p
    # Positional labels are enabled only for the recorded OddsRelay NHL format.
    # Require explicit ordered participants and an agreeing structured handicap.
    # Never infer a side from the handicap sign or from alphabetical ordering.
    if norm(label) in ('home','away'):
        if source!='oddsrelay' or league!='icehockey_nhl' or market!='spreads': return None
        if not re.fullmatch(r'(home|away)\s+[+-]\d+(?:\.\d+)?\s+goals',raw,re.I): return None
        if point is None or home==away or not home or not away: return None
        if home not in NHL.values() or away not in NHL.values(): return None
        # Reject conflicting event orientation when an explicit away @ home label is present.
        eh,ea=teams_from_name(str(r.get('event_name') or ''))
        if eh and ea and (team(eh,league),team(ea,league))!=(home,away): return None
        return (home if norm(label)=='home' else away),p
    t=team(label,league)
    if t not in (home,away): return None
    return t,p

def combined_research(base,batches,selected=None,sports=None,markets=None,max_age=timedelta(minutes=10),now=None,min_roi=0):
    now=now or datetime.now(timezone.utc)
    allowed=lambda b: selected is None or book_id(b) in selected
    groups={}; rejected=0; reasons=Counter(); exclusions=Counter(); reject_counts=Counter(); reject_samples=defaultdict(list)
    def add_event(source,eid,league,h,a,start,name):
        key=(source,str(eid),league)
        h,a=team(h,league),team(a,league)
        if not eid or not h or not a or h==a or not start or start<=now: return None
        signature=(league,tuple(sorted((h,a))))
        if key not in groups: groups[key]={'key':key,'signature':signature,'ordered_teams':(h,a),'start':start,'name':name,'rows':[],'bad':False}
        g=groups[key]
        if g['signature']!=signature or g['ordered_teams']!=(h,a) or g['start']!=start: g['bad']=True; return None
        return g
    for q in base:
        if not allowed(q.book) or classify_book(q.book,'oddsapi')['region']!='ontario': continue
        if (sports is not None and q.sport not in sports) or (markets is not None and q.market not in markets): continue
        if not q.commence or q.commence.tzinfo is None: continue
        h,a=teams_from_name(q.event_name); g=add_event('oddsapi',q.event_id,q.sport,h,a,q.commence,q.event_name)
        if g:
            o=convert_outcome({'outcome':q.outcome,'point':q.point},q.sport,team(h,q.sport),team(a,q.sport),q.market)
            if o: g['rows'].append((q,o,'Ontario-labelled','oddsapi'))
    for batch in batches:
        source=batch['provider']
        if source not in ('oddsrelay','pingodds'): continue
        for r in batch['rows']:
            b=r.get('book',''); region=r.get('region',''); raw_league=r.get('competition') or r.get('sport')
            league=LEAGUES.get(raw_league)
            if not league:
                exclusions['Unmapped league']+=1; continue
            if (sports is not None and league not in sports) or not allowed(b):
                exclusions['Outside selected league or sportsbook']+=1; continue
            if book_id(b) in {'playalberta','playnow','miseojeu','stx','stxca'}:
                exclusions['Other provincial feed']+=1; continue
            if source=='oddsrelay' and r.get('source_region') not in (None,'ca','on'):
                exclusions['Outside Canadian feed scope']+=1; continue
            if source=='pingodds' and region!='Ontario-labelled':
                exclusions['Unverified PingOdds feed']+=1; continue
            mk={'handicap':'spreads','over_under':'totals'}.get(r.get('market'),r.get('market'))
            if mk not in ('h2h','spreads','totals') or (markets is not None and mk not in markets):
                exclusions['Unsupported or unselected market']+=1; continue
            start,updated=stamp(r.get('commence')),stamp(r.get('updated'))
            if not updated or not start or not (timedelta(0)<=now-updated<=max_age):
                rejected+=1; reasons['Missing, future or stale timestamp']+=1; continue
            h,a=r.get('home'),r.get('away'); eid=r.get('event_id') or (f'{h}|{a}|{start.isoformat()}' if h and a else None)
            g=add_event(source,eid,league,h,a,start,r.get('event_name',''))
            if not g: rejected+=1; reasons['Invalid, conflicting or started event']+=1; continue
            o=convert_outcome(r,league,team(h,league),team(a,league),mk,source=source)
            if not o:
                rejected+=1; reasons['Unrecognized outcome or line']+=1
                reject_counts[(source,str(r.get('market','')),str(b))]+=1
                if len(reject_samples[mk])<50:
                    reject_samples[mk].append({'provider':source,'market':str(r.get('market',''))[:100], 'book':str(b)[:100], 'event':str(r.get('event_name',''))[:200], 'outcome':str(r.get('outcome',''))[:200], 'point':str(r.get('point'))[:80], 'reason':'Unrecognized outcome or line'})
                continue
            try: price=float(r['odds'])
            except (ValueError,TypeError,KeyError): continue
            if not math.isfinite(price) or price<=1: continue
            g['rows'].append((Quote(str(eid),g['name'],league,mk,o[0],b,price,updated,o[1],start),o,region,source))
    # A supplemental event can attach to a unique base fixture only. Ambiguous candidates stay separate.
    valid=[g for g in groups.values() if not g['bad']]; by_sig=defaultdict(list)
    for g in valid: by_sig[g['signature']].append(g)
    pools=[]; matched=0
    for same in by_sig.values():
        bases=[g for g in same if g['key'][0]=='oddsapi']; extras=[g for g in same if g['key'][0]!='oddsapi']; used=set()
        for b in bases:
            attach=[]
            for x in extras:
                near=[z for z in bases if abs(z['start']-x['start'])<=timedelta(minutes=10)]
                same_source=[z for z in extras if z['key'][0]==x['key'][0] and abs(z['start']-b['start'])<=timedelta(minutes=10)]
                if len(near)==1 and near[0] is b and len(same_source)==1:
                    attach.append(x);used.add(x['key']);matched+=1
            if attach: pools.append([b]+attach)
        pools.extend([x] for x in extras if x['key'] not in used)
    results=[]; comparisons=0; views=[]; usable_books=set(); usable_sources=Counter(); coverage=defaultdict(lambda: {'prices':0,'events':set(),'books':set()})
    for pool in pools:
        anchor=pool[0]; league,(home,away)=anchor['signature']; event_id='research:'+str(anchor['key']); start=min(g['start'] for g in pool)
        # Require a complete market at each source/book before combining. Keep sources separate until this step.
        shapes=defaultdict(dict)
        for g in pool:
            for q,(o,p),region,source in g['rows']:
                if q.updated.tzinfo is None or not timedelta(0)<=now-q.updated<=max_age:
                    exclusions['Stale or invalid quote in matched pool']+=1; continue
                if q.market=='spreads': line=p if o==home else -p if p is not None else None
                elif q.market=='totals': line=p
                else: line=None
                if q.market!='h2h' and (line is None or not math.isfinite(line) or abs(line)%1!=0.5):
                    exclusions['Unsupported or push-capable line']+=1; continue
                k=(source,q.book,q.market,line,region)
                old=shapes[k].get(o)
                if old is None or q.updated>old.updated: shapes[k][o]=q
        options=defaultdict(list)
        for (src,name,mk,line,region),outs in shapes.items():
            expected={'Over','Under'} if mk=='totals' else {home,away,'Draw'} if mk=='h2h' and league.startswith('soccer') else {home,away}
            if set(outs)!=expected:
                exclusions['Incomplete outcome set (prices)']+=len(outs); continue
            options[(mk,line,book_id(name))].append((src,region,outs))
        quotes=[]; metadata={}
        for (mk,line,b), candidates in options.items():
            # Prefer known Ontario data for a duplicate brand. Otherwise use freshest complete source.
            src,region,outs=max(candidates,key=lambda x:(x[0]=='oddsapi',min(q.updated for q in x[2].values())))
            for o,q in outs.items():
                # Preserve readable names from the original feed; canonical outcomes are used internally.
                nq=replace(q,event_id=event_id,event_name=anchor['name'],sport=league,book=b,outcome=o,commence=start)
                quotes.append(nq);metadata[(b,mk,o,q.point)]=(src,region,q.book)
        comparisons+=len(quotes)
        for q in quotes:
            src,region,name=metadata[(q.book,q.market,q.outcome,q.point)]
            usable_books.add(q.book); usable_sources[src]+=1
            c=coverage[(league,q.market)]; c['prices']+=1; c['events'].add(event_id); c['books'].add(q.book)
        for v in market_views(quotes,max_age,now):
            legs=[]
            for q in v.picks:
                src,region,name=metadata[(q.book,q.market,q.outcome,q.point)]
                legs.append(dict(outcome=q.outcome,book=name,odds=q.odds,point=q.point,provider=src,region=region,updated=q.updated.isoformat()))
            if all(l['provider']=='oddsapi' for l in legs): continue
            views.append(dict(event_id=event_id,event_name=anchor['name'],sport=league,market=v.picks[0].market,commence=start.isoformat(),implied_pct=round(v.implied*100,4),legs=legs))
        for arb in find_arbs(quotes,100,min_roi,max_age,now):
            legs=[]
            for l in arb.legs:
                src,region,name=metadata[(l.book,arb.market,l.outcome,l.point)]
                legs.append(dict(outcome=l.outcome if l.outcome in ('Draw','Over','Under') else l.outcome.title(),book=name,odds=l.odds,point=l.point,updated=l.updated.isoformat(),provider=src,region=region))
            if all(l['provider']=='oddsapi' for l in legs): continue
            results.append(dict(event_id=arb.event_id,event_name=arb.event_name,sport=arb.sport,market=arb.market,point=arb.point,commence=start.isoformat(),roi_pct=arb.roi_pct,oldest_quote=arb.oldest_quote.isoformat(),legs=legs,scope='Canadian research — settlement and province not verified'))
    return {'results':sorted(results,key=lambda x:-x['roi_pct']),'matched_events':matched,'candidate_prices':comparisons,'rejected_prices':rejected, 'rejection_reasons':dict(reasons), 'other_exclusions':dict(exclusions), 'usable_books':sorted(usable_books), 'usable_prices_by_source':dict(usable_sources), 'coverage':[dict(sport=s,market=m,prices=c['prices'],events=len(c['events']),books=len(c['books'])) for (s,m),c in sorted(coverage.items())], 'comparisons':sorted(views,key=lambda x:x['implied_pct'])[:200], 'comparison_count':len(views), 'outcome_rejections_by_book_market':[dict(provider=p,market=m,book=b,count=n) for (p,m,b),n in reject_counts.most_common()], 'outcome_rejection_samples':[sample for mk in sorted(reject_samples) for sample in reject_samples[mk]]}
