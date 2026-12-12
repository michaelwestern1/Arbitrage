"""Same-brand price audit only. No promotion to an Ontario or research pool."""
from collections import defaultdict, Counter, OrderedDict
from hashlib import sha256
from threading import Lock
from datetime import datetime, timedelta, timezone
from math import isfinite, isclose
from .combined import team, teams_from_name, convert_outcome, stamp, NHL, OTHER_ALIASES
from .directory import book_id
from .regions import classify_book
from .propline import AUDIT_BOOKS, SPORTS, MARKETS


def audit(base,batches,selected=None,sports=None,markets=None,max_age=timedelta(minutes=10),now=None,history=None):
    now=now or datetime.now(timezone.utc)
    allowed=lambda b: selected is None or book_id(b) in selected
    known={s:set(x.values()) for s,x in OTHER_ALIASES.items()}; known['icehockey_nhl']=set(NHL.values())
    groups=defaultdict(dict); invalid=set(); counts=defaultdict(Counter); fixtures=defaultdict(set)
    def add(src,book,league,eid,name,start,updated,mk,row,price):
        if league not in SPORTS or mk not in MARKETS or not allowed(book) or (sports is not None and league not in sports) or (markets is not None and mk not in markets): return
        if not eid or not start or not updated or start.tzinfo is None or updated.tzinfo is None or start<=now or not timedelta(0)<=now-updated<=max_age or isinstance(price,bool) or not isinstance(price,(int,float)) or not isfinite(price) or price<=1: return
        h,a=teams_from_name(name); h,a=team(h,league),team(a,league)
        if h==a or h not in known.get(league,()) or a not in known.get(league,()): return
        if src=='propline' and (team(row.get('home'),league),team(row.get('away'),league))!=(h,a): return
        o=convert_outcome(row,league,h,a,mk,source=src)
        if not o: return
        side,line=o
        if mk=='h2h':
            if side not in (h,a) or row.get('point') is not None: return
        elif line is None or (mk=='totals' and line<=0): return
        if mk=='spreads' and side==a: line=-line
        bid=book_id(book); key=(src,bid,league,h,a,str(eid),start,mk,line)
        if side in groups[key] and groups[key][side]!=(price,updated): invalid.add(key)
        groups[key][side]=(price,updated)
        if src=='propline': fixtures[(bid,league)].add((eid,start)); counts[(bid,league)]['rows']+=1
    for q in base:
        if classify_book(q.book,'oddsapi')['region']=='ontario':
            add('oddsapi',q.book,q.sport,q.event_id,q.event_name,q.commence,q.updated,q.market,{'outcome':q.outcome,'point':q.point},q.odds)
    for b in batches:
        if b.get('provider')!='propline': continue
        for r in b.get('rows',[]):
            if AUDIT_BOOKS.get(r.get('book_key'))!=(r.get('book'),r.get('region')): continue
            if r.get('sport')!=r.get('competition') or r.get('subject') or r.get('player_id') or r.get('player_name') or r.get('period') is not None or r.get('team') is not None: continue
            add('propline',r['book'],r['sport'],r.get('event_id'),r.get('event_name',''),stamp(r.get('commence')),stamp(r.get('updated')),r.get('market'),r,r.get('odds'))
    def complete(k):
        return k not in invalid and set(groups[k])==({'Over','Under'} if k[7]=='totals' else {k[3],k[4]}) and len({v[1] for v in groups[k].values()})==1
    ref=defaultdict(list)
    for k in groups:
        if k[0]=='oddsapi' and complete(k): ref[(k[1:5],k[7:])].append(k)
    prop=defaultdict(list)
    for k in groups:
        if k[0]=='propline': prop[(k[1:5],k[7:])].append(k)
    for key,ks in prop.items():
        for k in ks:
            c=counts[k[1:3]]
            if not complete(k): c['incomplete']+=1; continue
            c['complete']+=1
            near=[x for x in ref.get(key,[]) if abs(x[6]-k[6])<=timedelta(minutes=10)]
            if not near: c['no_reference']+=1; continue
            if len(near)!=1 or sum(abs(x[6]-near[0][6])<=timedelta(minutes=10) for x in ks)!=1: c['ambiguous']+=1; continue
            r=near[0]
            if any(abs(groups[k][s][1]-groups[r][s][1])>timedelta(minutes=2) for s in groups[k]): c['time_gap']+=1; continue
            # Compare displayed decimal odds to hundredths, not feed identity.
            equal=all(isclose(round(groups[k][s][0],2),round(groups[r][s][0],2),abs_tol=1e-8,rel_tol=0) for s in groups[k])
            c['equal' if equal else 'different']+=1
            if history is not None:
                # Deduplicate exact observations even when UI polls; retain only hashes and aggregate labels.
                payload=(k,r,tuple(sorted(groups[k].items())),tuple(sorted(groups[r].items())))
                history.record(sha256(repr(payload).encode()).hexdigest(),k[1],k[2],equal,now)
    return [dict(book=name,region=region,league=league,fixtures=len(fixtures[(book_id(name),league)]),**counts[(book_id(name),league)]) for name,region in AUDIT_BOOKS.values() if allowed(name) for league in SPORTS if sports is None or league in sports]


class AuditHistory:
    """Bounded process-local observation counts; not independent samples or region evidence."""
    def __init__(self,limit=10000):
        self.limit=limit; self.entries=OrderedDict(); self.lock=Lock()

    def record(self,digest,book,league,equal,now):
        with self.lock:
            if digest in self.entries: return
            self.entries[digest]=(book,league,equal,now)
            while len(self.entries)>self.limit: self.entries.popitem(last=False)

    def summary(self,selected=None,leagues=None):
        counts=defaultdict(Counter); spans={}
        with self.lock: entries=list(self.entries.values())
        for book,league,equal,seen in entries:
            if selected is not None and book not in selected or leagues is not None and league not in leagues: continue
            key=(book,league); counts[key]['equal' if equal else 'different']+=1
            lo,hi=spans.get(key,(seen,seen)); spans[key]=(min(lo,seen),max(hi,seen))
        names={book_id(name):name for name,_ in AUDIT_BOOKS.values()}
        return [dict(book=names.get(b,b),league=s,equal=c['equal'],different=c['different'],first=spans[(b,s)][0].isoformat(),last=spans[(b,s)][1].isoformat()) for (b,s),c in sorted(counts.items())]
