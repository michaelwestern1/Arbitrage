"""Same-brand price audit only. No promotion to an Ontario or research pool."""
from collections import defaultdict, Counter, OrderedDict
from hashlib import sha256
from threading import Lock
from pathlib import Path
from .cache_io import atomic_json, read_json
from datetime import datetime, timedelta, timezone
from math import isfinite, isclose
from .combined import team, teams_from_name, convert_outcome, stamp, NHL, OTHER_ALIASES, resolve_league, nba_fixture_index
from .directory import book_id, ONTARIO_SITES
from .regions import classify_book
from .propline import AUDIT_BOOKS, SPORTS, MARKETS


def audit(base,batches,selected=None,sports=None,markets=None,max_age=timedelta(minutes=10),now=None,history=None,source="propline"):
    if source not in ("propline","oddsrelay"): raise ValueError("Unsupported audit source")
    now=now or datetime.now(timezone.utc)
    nba_fixtures=nba_fixture_index(base,now) if source=="oddsrelay" else None
    directory={book_id(n):n for n in ONTARIO_SITES}
    allowed=lambda b: selected is None or book_id(b) in selected
    known={s:set(x.values()) for s,x in OTHER_ALIASES.items()}; known['icehockey_nhl']=set(NHL.values())
    groups=defaultdict(dict); invalid=set(); counts=defaultdict(Counter); fixtures=defaultdict(set)
    def add(src,book,league,eid,name,start,updated,mk,row,price):
        if league not in SPORTS or mk not in MARKETS or not allowed(book) or (sports is not None and league not in sports) or (markets is not None and mk not in markets): return
        if not eid or not start or not updated or start.tzinfo is None or updated.tzinfo is None or start<=now or not timedelta(0)<=now-updated<=max_age or isinstance(price,bool) or not isinstance(price,(int,float)) or not isfinite(price) or price<=1: return
        h,a=teams_from_name(name); h,a=team(h,league),team(a,league)
        if h==a or h not in known.get(league,()) or a not in known.get(league,()): return
        if src==source and (team(row.get('home'),league),team(row.get('away'),league))!=(h,a): return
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
        if src==source: fixtures[(bid,league)].add((eid,start)); counts[(bid,league)]['rows']+=1
    for q in base:
        if classify_book(q.book,'oddsapi')['region']=='ontario':
            add('oddsapi',q.book,q.sport,q.event_id,q.event_name,q.commence,q.updated,q.market,{'outcome':q.outcome,'point':q.point},q.odds)
    for b in batches:
        if b.get('provider')!=source: continue
        for r in b.get('rows',[]):
            if r.get('subject') or r.get('player_id') or r.get('player_name') or r.get('period') is not None or r.get('team') is not None: continue
            if source=='propline':
                if AUDIT_BOOKS.get(r.get('book_key'))!=(r.get('book'),r.get('region')) or r.get('sport')!=r.get('competition'): continue
                league=r['sport']; mk=r.get('market')
            else:
                if not r.get('book') or book_id(r['book']) not in directory or r.get('source_region') not in ('ca','on'): continue
                league,_=resolve_league(r,source,nba_fixtures)
                mk={'handicap':'spreads','over_under':'totals'}.get(r.get('market'),r.get('market'))
            add(source,r['book'],league,r.get('event_id'),r.get('event_name',''),stamp(r.get('commence')),stamp(r.get('updated')),mk,r,r.get('odds'))
    def complete(k):
        return k not in invalid and set(groups[k])==({'Over','Under'} if k[7]=='totals' else {k[3],k[4]}) and len({v[1] for v in groups[k].values()})==1
    ref=defaultdict(list)
    for k in groups:
        if k[0]=='oddsapi' and complete(k): ref[(k[1:5],k[7:])].append(k)
    prop=defaultdict(list)
    for k in groups:
        if k[0]==source: prop[(k[1:5],k[7:])].append(k)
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
    if source=='oddsrelay':
        return [dict(book=directory[bid],region='Canadian / ON provider label; verify',league=league,fixtures=len(fixtures[(bid,league)]),**c) for (bid,league),c in sorted(counts.items())]
    return [dict(book=name,region=region,league=league,fixtures=len(fixtures[(book_id(name),league)]),**counts[(book_id(name),league)]) for name,region in AUDIT_BOOKS.values() if allowed(name) for league in SPORTS if sports is None or league in sports]


class AuditHistory:
    """Bounded, optionally persistent observations; not independent samples or region evidence."""
    def __init__(self,limit=10000,cache_path=None):
        self.limit=limit; self.entries=OrderedDict(); self.lock=Lock()
        self.cache_path=Path(cache_path) if cache_path else None
        self.cache_state='disabled' if self.cache_path is None else 'not loaded'
        self.dirty=False
        if self.cache_path is not None and self.cache_path.exists():
            try:
                data=read_json(self.cache_path, 8*1024*1024)
                if data['version']!=1: raise ValueError('unsupported cache')
                entries=OrderedDict()
                for digest,book,league,equal,seen in data['entries'][-self.limit:]:
                    seen=datetime.fromisoformat(seen)
                    if seen.tzinfo is None or not isinstance(equal,bool) or not all(isinstance(v,str) for v in (digest,book,league)): raise ValueError('invalid observation')
                    entries[digest]=(book,league,equal,seen)
                self.entries=entries; self.cache_state='restored'
            except (OSError,ValueError,TypeError,KeyError,AttributeError): self.cache_state='invalid; refresh required'

    def flush(self):
        with self.lock:
            if self.cache_path is None or not self.dirty: return
            try:
                atomic_json(self.cache_path,{'version':1,'entries':[[d,b,s,e,t.isoformat()] for d,(b,s,e,t) in self.entries.items()]})
                self.cache_state='saved'; self.dirty=False
            except (OSError,ValueError,TypeError): self.cache_state='write failed; memory only' 

    def record(self,digest,book,league,equal,now):
        with self.lock:
            if digest in self.entries: return
            self.entries[digest]=(book,league,equal,now)
            self.dirty=True
            while len(self.entries)>self.limit: self.entries.popitem(last=False)

    def summary(self,selected=None,leagues=None):
        counts=defaultdict(Counter); spans={}
        with self.lock: entries=list(self.entries.values())
        for book,league,equal,seen in entries:
            if selected is not None and book not in selected or leagues is not None and league not in leagues: continue
            key=(book,league); counts[key]['equal' if equal else 'different']+=1
            lo,hi=spans.get(key,(seen,seen)); spans[key]=(min(lo,seen),max(hi,seen))
        names={book_id(name):name for name in ONTARIO_SITES}; names.update({book_id(name):name for name,_ in AUDIT_BOOKS.values()})
        return [dict(book=names.get(b,b),league=s,equal=c['equal'],different=c['different'],first=spans[(b,s)][0].isoformat(),last=spans[(b,s)][1].isoformat()) for (b,s),c in sorted(counts.items())]
