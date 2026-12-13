"""Conservative OddsRelay-only advanced comparisons. Unknown market/subject shapes
are counted and excluded; no equivalence with another provider is inferred."""
from collections import defaultdict, Counter
from datetime import datetime, timedelta, timezone
import math
import re
from arbcanada.engine import Quote, find_arbs, market_views
from .combined import resolve_league, nba_fixture_index, team, norm, stamp, convert_outcome
from .directory import book_id

from .relay_markets import kind, raw_keys, compatible_player_stat
from .roster import Roster

# Explicit statistic suffixes. Do not reinterpret an unfamiliar unit as the
# requested statistic; the market key remains part of every comparison group.
STAT_UNITS = {
    'player_points': {'points'}, 'player_rebounds': {'rebounds'},
    'player_assists': {'assists'}, 'player_threes': {'threes','three pointers','3 pointers'},
    'player_steals': {'steals'}, 'player_blocks': {'blocks'},
    'player_passing_yards': {'yards','passing yards'},
    'player_rushing_yards': {'yards','rushing yards'},
    'player_receiving_yards': {'yards','receiving yards'},
    'player_receptions': {'receptions'},
    'player_passing_completions': {'completions','passing completions'},
    'player_pass_completions': {'completions','passing completions'},
    'player_shots_on_goal': {'shots on goal'}, 'player_goals': {'goals'},
    'player_saves': {'saves'}, 'player_strikeouts': {'strikeouts'},
    'player_hits': {'hits'}, 'player_total_bases': {'bases','total bases'},
}

def parse_detail(r, league, home, away, k, canonical=None):
    raw=str(r.get('outcome') or '').strip().replace('−','-'); point=r.get('point'); subj=r.get('subject'); subject=''
    if isinstance(point,str): point=point.strip().replace('−','-')
    if isinstance(point,bool): return None,'Invalid numeric line'
    if k=='winner':
        t=team(raw,league)
        if t in (home,away): return (t,None,''),None
        if norm(raw) in ('draw','tie'): return ('Draw',None,''),None
        return None,'Unrecognized winner'
    if k in ('spread','total'):
        # Preserve the existing named-team-only restriction for advanced spreads.
        o=convert_outcome(r,league,home,away,'spreads' if k=='spread' else 'totals')
        if not o: return None,'Unrecognized market outcome or line'
        if subj: return None,'Unexpected subject on game or period market'
        side,p=o
    else:
        m=re.fullmatch(r'(?:(.+?)\s+[-–:]?\s*)?(over|under)(?:\s+([+-]?\d+(?:\.\d+)?)(?:\s+([a-zA-Z0-9 -]+))?)?',raw,re.I)
        if not m: return None,'Unrecognized over/under format'
        embedded,side,line,unit=m.groups(); side=side.title()
        if subj is not None and not isinstance(subj,str): return None,'Invalid structured subject'
        name_key=canonical if k=='subject' and canonical is not None else norm
        if subj and embedded and name_key(subj)!=name_key(embedded): return None,'Conflicting subject names'
        subject=name_key(subj or embedded)
        if not subject or subject in ('home','away','over','under'): return None,'Missing named subject'
        if k=='team':
            subject=team(subject,league)
            expected={'team_total_home':home,'team_total_away':away}.get(r.get('market'))
            if subject not in (home,away) or (expected and subject!=expected): return None,'Team total subject conflicts with fixture or market'
            from .combined import expected_unit
            allowed={expected_unit(league)}
        else:
            if len(subject.split())<2: return None,'Incomplete player name'
            player_name=r.get('player_name')
            if player_name is not None and (not isinstance(player_name,str) or name_key(player_name)!=subject): return None,'Conflicting player name metadata'
            player_team=r.get('player_team')
            if player_team is not None and (not isinstance(player_team,str) or team(player_team,league) not in (home,away)): return None,'Player team not in fixture'
            allowed=STAT_UNITS.get(r.get('market'),set())
        if unit and norm(unit) not in allowed: return None,'Statistic unit conflicts with market key'
        try:
            p=float(point if point is not None else line)
            if line is not None and float(line)!=p: return None,'Conflicting numeric lines'
        except (ValueError,TypeError): return None,'Invalid numeric line'
    if not math.isfinite(p) or not math.isclose(abs(p)%1,.5,abs_tol=1e-9): return None,'Unsupported or push-capable advanced line'
    return (side,p,subject),None

def parse(r, league, home, away, k):
    return parse_detail(r,league,home,away,k)[0]

def analyze_relay(batches,selected=None,sports=None,max_age=timedelta(minutes=10),now=None,min_roi=0,market_keys=None,base=(),roster=None):
    now=now or datetime.now(timezone.utc); groups=defaultdict(list); rejects=Counter(); events={}; conflicts=set(); nba_fixtures=nba_fixture_index(base,now)
    counts=Counter(); samples=defaultdict(list); identity_counts=Counter()
    roster=roster if roster is not None else Roster()
    roster_counts=Counter(); roster_samples=[]; held=defaultdict(lambda:{'events':set(),'books':set(),'prices':0})
    roster_evidence={}
    if roster.error: roster_counts[roster.error]=0
    subject_ids=defaultdict(set); id_subjects=defaultdict(set); subject_teams=defaultdict(set)
    def reject(r, reason):
        rejects[reason]+=1
        key=str(r.get('market',''))[:100]; book=str(r.get('book',''))[:100]
        counts[(key,book,reason)]+=1
        if len(samples[key])<50 and sum(map(len,samples.values()))<200:
            samples[key].append(dict(provider='oddsrelay',sport=str(r.get('sport',''))[:100],competition=str(r.get('competition',''))[:100],market=key,book=book,event=str(r.get('event_name',''))[:200],home=str(r.get('home'))[:150],away=str(r.get('away'))[:150],outcome=str(r.get('outcome',''))[:200],point=str(r.get('point'))[:80],side=str(r.get('side'))[:40],subject=str(r.get('subject'))[:200],player_name=str(r.get('player_name'))[:150],reason=reason))
    for batch in batches:
        if batch.get('provider')!='oddsrelay': continue
        selection=batch.get('summary',{}).get('market')
        if selection!='all' and not (isinstance(selection,str) and selection.startswith('raw:')): continue
        requested=raw_keys(selection) if selection!='all' else None
        for r in batch['rows']:
            key=r.get('market',''); k=kind(key)
            if key in ('h2h','handicap','over_under') or (market_keys is not None and key not in market_keys) or (requested is not None and key not in requested): continue
            if not k: reject(r,'Unsupported advanced market key'); continue
            league,_=resolve_league(r,'oddsrelay',nba_fixtures); b=r.get('book',''); bid=book_id(b)
            if not league or (sports is not None and league not in sports) or (selected is not None and bid not in selected): continue
            if k=='subject' and not compatible_player_stat(league,key): reject(r,'Player statistic not classified for league'); continue
            if not bid or bid in {'playalberta','playnow','miseojeu','stx','stxca','unibet'} or r.get('source_region') not in (None,'ca','on'): continue
            start,updated=stamp(r.get('commence')),stamp(r.get('updated'))
            eid=r.get('event_id'); home,away=team(r.get('home'),league),team(r.get('away'),league)
            if not eid or not start or start<=now or not home or not away or home==away or not updated or not timedelta(0)<=now-updated<=max_age:
                reject(r,'Missing identity, started event or stale advanced quote'); continue
            ident=(league,str(eid)); sig=(home,away,start)
            if ident in events and events[ident]!=sig: conflicts.add(ident)
            events[ident]=sig
            o,reason=parse_detail(r,league,home,away,k,canonical=lambda name: roster.canonical(league,name,now,start))
            if not o: reject(r,reason); continue
            side,p,subject=o
            if k=='subject':
                pid=r.get('player_id')
                if pid is not None and (isinstance(pid,bool) or not isinstance(pid,(str,int)) or not str(pid).strip()):
                    reject(r,'Invalid player ID metadata'); continue
                if pid is not None:
                    pid=str(pid).strip(); subject_ids[(ident,subject)].add(pid); id_subjects[(ident,pid)].add(subject)
                    identity_counts['Parsed player prices with provider player ID']+=1
                else: identity_counts['Parsed player prices without provider player ID']+=1
                if r.get('player_team') is not None:
                    subject_teams[(ident,subject)].add(team(r['player_team'],league))
                    identity_counts['Parsed player prices with fixture-consistent team metadata']+=1
                else: identity_counts['Parsed player prices without team metadata']+=1
            # A two-way period winner may push on a draw. Require a draw outcome.
            if k=='winner': shape={home,away,'Draw'}; line=None; mk='h2h'
            elif k=='spread': shape={home,away}; line=p if side==home else -p; mk='spreads'
            else: shape={'Over','Under'}; line=p; mk='totals'
            try: price=float(r['odds'])
            except (ValueError,TypeError,KeyError): continue
            if not math.isfinite(price) or price<=1: continue
            g=(ident,key,subject,line); q=Quote(str(eid),r['event_name'],league,mk,side,bid,price,updated,p,start)
            groups[g].append((q,b,shape,r))
    ambiguous={key for key,ids in subject_ids.items() if len(ids)>1}
    ambiguous.update((ident,name) for (ident,pid),names in id_subjects.items() if len(names)>1 for name in names)
    ambiguous.update(key for key,teams in subject_teams.items() if len(teams)>1)
    results=[]; comparisons=[]; usable=set(); prices=0; cov=defaultdict(lambda:{'events':set(),'books':set(),'prices':0})
    for (ident,key,subject,line), rows in groups.items():
        if ident in conflicts or (ident,subject) in ambiguous:
            for _,_,_,r in rows: reject(r,'Conflicting advanced fixture identity' if ident in conflicts else 'Conflicting player identity metadata')
            continue
        if kind(key)=='subject':
            home,away,start=events[ident]
            entry,reason=roster.lookup(ident[0],subject,now,start)
            if entry and entry[1] not in (home,away): reason='Roster reference team not in fixture'
            if entry and any(r.get('player_team') is not None and team(r['player_team'],ident[0])!=entry[1] for _,_,_,r in rows): reason='Provider team conflicts with roster reference'
            if reason:
                roster_counts[reason]+=len(rows)
                for q,b,_,r in rows:
                    if len(roster_samples)<50:
                        roster_samples.append(dict(league=ident[0],market=key,event=str(r.get('event_name',''))[:200],subject=subject,reason=reason,reference_team=entry[1] if entry else ''))
                    if reason=='No current independent roster reference':
                        c=held[(ident[0],key)]; c['events'].add(ident); c['books'].add(q.book); c['prices']+=1
                    else: reject(r,reason)
                continue
            roster_counts['Player prices matching dated roster reference']+=len(rows)
            roster_evidence[(ident,subject)]=dict(name=entry[0],team=entry[1],observed_on=entry[2].isoformat(),source=entry[3])
        bybook=defaultdict(dict); names={}; duplicate=set(); shape=rows[0][2]
        for q,b,_,_ in rows:
            old=bybook[q.book].get(q.outcome)
            if old and old.updated==q.updated and old.odds!=q.odds: duplicate.add(q.book)
            if old is None or old.updated<q.updated: bybook[q.book][q.outcome]=q; names[q.book]=b
        quotes=[q for b,outs in bybook.items() if b not in duplicate and set(outs)==shape for q in outs.values()]
        if not quotes: continue
        prices+=len(quotes); usable.update(q.book for q in quotes)
        c=cov[(ident[0],key)]; c['events'].add(ident); c['books'].update(q.book for q in quotes); c['prices']+=len(quotes)
        def leg(q): return dict(outcome=q.outcome,book=names[q.book],odds=q.odds,point=q.point,updated=q.updated.isoformat(),provider='oddsrelay',region='Canadian feed; province unverified')
        def common(q): return dict(event_id='relay-advanced:'+q.event_id,event_name=q.event_name,sport=q.sport,commence=q.commence.isoformat(),market=key,subject=subject,point=line,scope='Canadian research — settlement and province not verified',roster_reference=roster_evidence.get((ident,subject)))
        for v in market_views(quotes,max_age,now):
            comparisons.append({**common(v.picks[0]),'implied_pct':round(v.implied*100,4),'legs':[leg(q) for q in v.picks]})
        for a in find_arbs(quotes,100,min_roi,max_age,now):
            results.append({**common(quotes[0]),'roi_pct':a.roi_pct,'oldest_quote':a.oldest_quote.isoformat(),'legs':[leg(q) for q in a.legs]})
    return dict(results=results,comparisons=comparisons,usable_books=sorted(usable),candidate_prices=prices,rejection_reasons=dict(rejects),advanced_rejections_by_market=[dict(market=m,book=b,reason=r,count=n) for (m,b,r),n in counts.most_common(200)],advanced_rejection_samples=[x for rows in samples.values() for x in rows],advanced_identity_diagnostics=dict(identity_counts),roster_diagnostics=dict(roster_counts),roster_samples=roster_samples,unverified_player_coverage=[dict(sport=s,market=m,events=len(c['events']),books=len(c['books']),prices=c['prices']) for (s,m),c in sorted(held.items())],coverage=[dict(sport=s,market=m,events=len(c['events']),books=len(c['books']),prices=c['prices']) for (s,m),c in sorted(cov.items())])
