"""Read-only feed QA and conditional research eligibility. No settlement inference.
Compare stored fixture identities, not provider IDs across providers.
"""
from collections import defaultdict, Counter
from datetime import datetime, timedelta, timezone
import math
from .combined import (NHL, OTHER_ALIASES, team, stamp, teams_from_name,
                       convert_outcome, resolve_league, nba_fixture_index)
from .directory import book_id
from .regions import classify_book
from .propline import SPORTS, MARKETS, BOOK, KEY, REGION, AUDIT_BOOKS, CANADIAN_KEYS


def review(base, batches, selected=None, sports=None, markets=None,
           max_age=timedelta(minutes=10), now=None, eligible=None, nfl_matches=None, canada_first=False):
    now = now or datetime.now(timezone.utc)
    allowed = lambda b: selected is None or book_id(b) in selected
    known = {s: set(a.values()) for s, a in OTHER_ALIASES.items()}
    known['icehockey_nhl'] = set(NHL.values())
    groups, bad = {}, set()
    rejected = Counter()
    nba = nba_fixture_index(base, now)

    def add(src, eid, league, home, away, name, start, updated, mk, book, row, price):
        if league not in SPORTS or (sports is not None and league not in sports): return
        if mk not in MARKETS or (markets is not None and mk not in markets) or not allowed(book): return
        h, a = team(home, league), team(away, league)
        if not eid or h == a or h not in known[league] or a not in known[league] or not start or start <= now:
            if src == 'propline': rejected['Unknown, invalid or started fixture'] += 1
            return
        k = (src, league, str(eid))
        eh, ea = teams_from_name(str(name or ''))
        if (team(eh, league), team(ea, league)) != (h, a):
            bad.add(k)
            if src == 'propline': rejected['Conflicting fixture orientation'] += 1
            return
        signature = (league, h, a)
        if k not in groups:
            groups[k] = {'sig': signature, 'start': start, 'name': str(name), 'shapes': defaultdict(dict), 'conflicts': set()}
        g = groups[k]
        if g['sig'] != signature or g['start'] != start:
            bad.add(k); return
        if not updated or not timedelta(0) <= now-updated <= max_age:
            if src == 'propline': rejected['Stale, missing or future timestamp'] += 1
            return
        if isinstance(price,bool) or not isinstance(price,(int,float)) or not math.isfinite(price) or price<=1:
            if src == 'propline': rejected['Invalid price'] += 1
            return
        o = convert_outcome(row, league, h, a, mk, source=src)
        if not o or (mk=='h2h' and (o[0] not in (h,a) or row.get('point') is not None)):
            if src == 'propline': rejected['Unrecognized outcome'] += 1
            return
        side, line = o
        if mk!='h2h':
            if line is None or abs(line)%1!=0.5 or (mk=='totals' and line<=0):
                if src == 'propline': rejected['Invalid or push-capable line'] += 1
                return
            if mk=='spreads' and side==a: line=-line
        else: line=None
        key=(book_id(book),mk,line)
        old=g['shapes'][key].get(side)
        # Conflicting prices or mismatched delivery times cannot establish a pair.
        if old and old != (updated,price): g['conflicts'].add(key)
        g['shapes'][key][side]=(updated,price)

    for q in base:
        if classify_book(q.book,'oddsapi')['region']!='ontario': continue
        if q.commence is None or q.commence.tzinfo is None or q.updated.tzinfo is None: continue
        h,a=teams_from_name(q.event_name)
        add('oddsapi',q.event_id,q.sport,h,a,q.event_name,q.commence,q.updated,q.market,q.book,{'outcome':q.outcome,'point':q.point},q.odds)
    for batch in batches:
        src=batch.get('provider')
        if src not in ('propline','oddsrelay','pingodds'): continue
        for r in batch.get('rows',[]):
            if src=='propline':
                if canada_first:
                    key=r.get('book_key')
                    if key not in CANADIAN_KEYS or (r.get('book'),r.get('region'))!=AUDIT_BOOKS[key]: continue
                    if r.get('competition')!=r.get('sport') or r.get('period') is not None or r.get('team') is not None: continue
                elif r.get('book')!=BOOK or r.get('book_key')!=KEY or r.get('region')!=REGION: continue
            elif src=='oddsrelay':
                if r.get('source_region') not in (None,'ca','on') or book_id(r.get('book','')) in ('playalberta','playnow','miseojeu','stx','stxca','unibet'): continue
            elif r.get('region')!='Ontario-labelled': continue
            if r.get('subject') or r.get('player_id') or r.get('player_name'): continue
            league,_=resolve_league(r,src,nba)
            mk={'handicap':'spreads','over_under':'totals'}.get(r.get('market'),r.get('market'))
            add(src,r.get('event_id'),league,r.get('home'),r.get('away'),r.get('event_name'),stamp(r.get('commence')),stamp(r.get('updated')),mk,r.get('book',''),r,r.get('odds'))
    def complete(g):
        _,h,a=g['sig']; out=set()
        for k, sides in g['shapes'].items():
            _,mk,line=k
            expected={'Over','Under'} if mk=='totals' else {h,a}
            if k in g['conflicts'] or set(sides)!=expected: continue
            if len({v[0] for v in sides.values()})!=1: continue
            out.add((mk,line))
        return out
    good={k:g for k,g in groups.items() if k not in bad}
    counts=defaultdict(Counter)
    for k,g in groups.items():
        if k[0]=='propline' and k in bad: rejected['Conflicting event ID']+=1
    sources=('oddsapi','oddsrelay','pingodds')
    by_source_signature=defaultdict(list)
    complete_shapes={}
    for k,g in good.items():
        by_source_signature[(k[0],g['sig'])].append((k,g))
        complete_shapes[k]=complete(g)
    for k,g in good.items():
        if k[0]!='propline': continue
        c=counts[k[1]]; c['fixtures']+=1
        shapes=complete_shapes[k]
        for mk,_ in shapes: c['complete_'+mk]+=1
        for src in sources:
            near=[(rk,rg) for rk,rg in by_source_signature[(src,g['sig'])] if abs(rg['start']-g['start'])<=timedelta(minutes=10)]
            if len(near)!=1:
                if len(near)>1: c[src+'_ambiguous']+=1
                continue
            rk,rg=near[0]
            reverse=[pk for pk,pg in by_source_signature[('propline',rg['sig'])] if abs(pg['start']-rg['start'])<=timedelta(minutes=10)]
            if len(reverse)!=1: c[src+'_ambiguous']+=1; continue
            if not shapes or not complete_shapes[rk]: continue
            c[src+'_matches']+=1
            for mk,line in shapes & complete_shapes[rk]:
                c[src+'_'+mk]+=1
                # NHL or independently matched NFL, with a complete Ontario-labelled
                # reference market. This is format compatibility, not settlement proof.
                nfl_verified = k[1]=='americanfootball_nfl' and (k[2], *g['sig'][1:], g['start']) in (nfl_matches or set())
                if not canada_first and eligible is not None and src=='oddsapi' and (k[1]=='icehockey_nhl' or nfl_verified):
                    sides=g['shapes'][(book_id(BOOK),mk,line)]
                    for side,(updated,price) in sides.items():
                        eligible.add((k[1],k[2],mk,line,side,updated,price))
    if canada_first and eligible is not None:
        # A complete book/market/line is required, but a duplicate Ontario quote is not.
        # Reject duplicate event IDs for the same ordered fixture and near kickoff.
        props=[(k,g) for k,g in good.items() if k[0]=='propline']
        for k,g in props:
            league,h,a=g['sig']
            if league not in ('icehockey_nhl','basketball_nba','americanfootball_nfl'): continue
            if league=='americanfootball_nfl' and (k[2],h,a,g['start']) not in (nfl_matches or set()): continue
            if any(pk!=k and pg['sig']==g['sig'] and abs(pg['start']-g['start'])<=timedelta(minutes=10) for pk,pg in by_source_signature[('propline',g['sig'])]):
                rejected['Ambiguous PropLine fixture identity']+=1; continue
            for (bid,mk,line),sides in g['shapes'].items():
                expected={'Over','Under'} if mk=='totals' else {h,a}
                if (bid,mk,line) in g['conflicts'] or set(sides)!=expected or len({v[0] for v in sides.values()})!=1: continue
                for side,(updated,price) in sides.items():
                    eligible.add((league,k[2],bid,mk,line,side,updated,price))
    return {'leagues':[dict(league=s,**dict(c)) for s,c in sorted(counts.items())], 'rejections':dict(rejected), 'settlement':('Canadian-described NHL/NBA and independently matched NFL complete markets; province and settlement unverified' if canada_first else 'Not verified across feeds; eligible NHL and independently matched NFL shapes may enter conditional research only')}
