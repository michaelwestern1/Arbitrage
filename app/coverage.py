"""Optional data-provider evaluation. No cross-provider market matching.
All calls are manual, bounded and use server-side credentials.
"""
import os
import math
import threading
from time import perf_counter
from pathlib import Path
from .cache_io import SnapshotWriter, read_json
from datetime import datetime, timezone
import requests
from .relay_markets import raw_keys, catalog_keys, kind
from . import propline
from .stx_review import inspect_stx

PING_BOOKS = {'fanduel_on':'FanDuel Ontario','ballybet_on':'Bally Bet Ontario','betrivers_on':'BetRivers Ontario','bet99':'BET99','betway':'Betway Ontario','leovegas':'LeoVegas Ontario','proline':'PROLINE+'}
RELAY_BOOKS = ['Bally Bet US & Canada','BET99','Betano','BetMGM Ontario','BetNova','BetRivers','BetVictor','Betway','bwin Ontario','DAZN Bet','DraftKings Ontario','FanDuel','Neo.bet','NorthStar Bets','Partysports','Play Fallsview','PlayAlberta','PointsBet Ontario','PowerPlay','PROLINE+','Sports Interaction','TonyBet Ontario']
ODDS_BOOKS = ['BetMGM','BetRivers','Betano','PROLINE+','Sports Interaction','PointsBet','BET99']
PING_LEAGUES = {'icehockey_nhl':'NHL','basketball_nba':'NBA','americanfootball_nfl':'NFL','baseball_mlb':'MLB','basketball_ncaab':'College basketball','americanfootball_ncaaf':'College football','soccer_epl':'Premier League','soccer_usa_mls':'MLS','soccer_uefa_champs_league':'Champions League','soccer_spain_la_liga':'La Liga','soccer_germany_bundesliga':'Bundesliga','soccer_italy_serie_a':'Serie A','soccer_france_ligue_one':'Ligue 1','tennis_atp':'ATP','tennis_wta':'WTA'}
RELAY_SPORTS = {'ice_hockey':'Ice hockey','basketball':'Basketball','american_football':'American football','soccer':'Soccer','baseball':'Baseball','tennis':'Tennis','cricket':'Cricket','rugby_union':'Rugby union','rugby_league':'Rugby league','aussie_rules':'Aussie rules','e_football':'E football'}

RELAY_SPORTS.update({'ice_hockey_nhl':'NHL','basketball_nba':'NBA','american_football_nfl':'NFL','american_football_ncaa':'NCAAF','basketball_ncaab':'NCAAB','soccer_premier_league':'Premier League'})

class CoverageError(RuntimeError): pass

def numeric(v):
    try:
        n=float(v)
        return n if math.isfinite(n) else None
    except (TypeError,ValueError): return None

def token_count(value):
    """Reject missing, negative or fractional provider counts."""
    if isinstance(value, bool): return None
    n=numeric(value)
    return int(n) if n is not None and n>=0 and n.is_integer() else None

def quote_check(q, cap):
    cost=token_count(q.get('cost'))
    remaining=token_count(q.get('remaining'))
    unlimited=q.get('remaining')=='unlimited'
    if cost is None:
        return 'invalid_cost', 'Provider did not return a valid token cost'
    if remaining is None and not unlimited:
        return 'invalid_balance', 'Provider did not return a valid token balance'
    if not unlimited and cost>remaining:
        return 'balance', f'Insufficient account balance: quoted {cost:,} tokens; balance {remaining:,}'
    if cost>cap:
        return 'budget', f'Per-scan budget too low: quoted {cost:,} tokens; available budget {cap:,}'
    return 'ok', 'Quote within budget and balance'

def row(book, event, sport, market, outcome, price, updated, commence, region, point=None):
    p=numeric(price)
    if p is None or p<=1 or not outcome or not book: return None
    return dict(book=book,event_name=event,sport=sport,market=market,outcome=outcome,odds=p,updated=updated,commence=commence,region=region,point=point)

def parse_ping(data):
    out=[]
    for entry in data['events']:
        e=entry['event']; home=e['home']['name']; away=e['away']['name']
        for m in entry.get('markets',[]):
            for b in m.get('books',[]):
                key=b['key']
                if key not in PING_BOOKS: continue
                for o in b.get('outcomes',[]):
                    if o.get('suspended'): continue
                    side=o.get('name'); outcome={'home':home,'away':away,'draw':'Draw','over':'Over','under':'Under'}.get(side)
                    r=row(PING_BOOKS[key],away+' @ '+home,e['league'],m['key'],outcome,o.get('price_dec'),b.get('last_checked'),e.get('commence_time'),'Ontario-labelled' if key.endswith('_on') else 'Provider lists Ontario; verify',o.get('line'))
                    if r:
                        r.update(event_id=e.get('id') or e.get('event_id'), home=home, away=away, competition=e.get('league'), book_key=key)
                        out.append(r)
    return out

def parse_relay(data):
    out=[]
    for e in data['data']:
        home=e.get('home_team') or ''; away=e.get('away_team') or ''
        for b in e.get('bookmakers',[]):
            if b.get('key') in ('stx_ca','playalberta_ca') or 'playalberta' in b.get('title',b.get('name','')).lower().replace(' ',''): continue
            book=b.get('title') or b.get('name') or b.get('key')
            for m in b.get('markets',[]):
                for o in m.get('outcomes',[]):
                    if o.get('suspended') or e.get('in_play') or b.get('region') not in (None,'ca','on'): continue
                    r=row(book,e.get('event_name') or away+' @ '+home,e.get('sport_key',''),m['key'],o.get('name'),o.get('price'),b.get('last_read'),e.get('commence_time'),'Ontario-labelled' if 'ontario' in book.lower() else 'Canadian feed; province unverified',o.get('point'))
                    if r:
                        r.update(event_id=e.get('id') or e.get('event_id'), home=home, away=away, competition=e.get('competition_key'), book_key=b.get('key'), source_region=b.get('region'), side=o.get('side'), subject=o.get('description') or o.get('player_name') or o.get('player'), player_id=o.get('player_id'), player_name=o.get('player_name'), player_team=o.get('player_team'))
                        out.append(r)
    return out


def stx_coverage(data):
    """Count exact exchange board keys only, never emit exchange price rows."""
    boards = markets = outcomes = 0
    fixtures = set()
    for event in data.get('data', []):
        for book in event.get('bookmakers', []):
            if book.get('key') != 'stx_ca':
                continue
            boards += 1
            fid = event.get('id') or event.get('event_id')
            if isinstance(fid, (str, int)) and not isinstance(fid, bool):
                fixtures.add(str(fid))
            for market in book.get('markets', []):
                markets += 1
                outcomes += len(market.get('outcomes', []))
    return {'boards': boards, 'fixtures_with_id': len(fixtures), 'markets': markets,
            'raw_outcomes': outcomes, 'status': 'exchange audit only'}

class Coverage:
    def __init__(self, cache_path=None):
        self.keys={'pingodds':os.getenv('PINGODDS_API_KEY',''),'oddsrelay':os.getenv('ODDSRELAY_KEY',''),'propline':os.getenv('PROPLINE_API_KEY','')}
        self.lock=threading.Lock(); self.snapshots={}; self.quotas={}; self.batches={}; self.propline_diagnostics={}; self.propline_catalog={}
        self.cache_path=Path(cache_path) if cache_path else None
        self.cache_state='disabled' if self.cache_path is None else 'not loaded'
        self.snapshot_writer=SnapshotWriter()
        self._load_cache()

    def _load_cache(self):
        if self.cache_path is None or not self.cache_path.exists(): return
        try:
            data=read_json(self.cache_path)
            if data['version']!=1: raise ValueError('unsupported cache')
            batches={}
            for item in data['batches']:
                p,s,m=item['key']; snap=item['snapshot']
                if p not in self.keys or not self.keys[p]: continue
                if not isinstance(s,str) or not isinstance(m,str) or not isinstance(snap['rows'],list): raise ValueError('invalid batch')
                summary=snap['summary']
                if summary['sport']!=s or summary['market']!=m: raise ValueError('invalid batch metadata')
                fetched=datetime.fromisoformat(summary['fetched_at'])
                if fetched.tzinfo is None or fetched>datetime.now(timezone.utc): raise ValueError('invalid timestamp')
                if any(not isinstance(r,dict) or not {'book','region','updated','commence','market'}<=r.keys() for r in snap['rows']): raise ValueError('invalid row')
                batches[p,s,m]=snap
            self.batches=batches
            for (p,_,_),snap in batches.items():
                if p not in self.snapshots or snap['summary']['fetched_at']>self.snapshots[p]['summary']['fetched_at']:
                    self.snapshots[p]=snap
            self.cache_state='restored'
        except (OSError,ValueError,TypeError,KeyError,AttributeError):
            self.batches={}; self.snapshots={}; self.cache_state='invalid; refresh required'

    def _save_cache(self):
        if self.cache_path is None: return
        try:
            self.snapshot_writer.save(self.cache_path,self.batches)
            self.cache_state='saved'
        except (OSError,ValueError,TypeError):
            self.cache_state='write failed; memory only'

    def status(self):
        return {'cache_state':self.cache_state,'propline_diagnostics':list(self.propline_diagnostics.values()),'propline_catalog':list(self.propline_catalog.values()),'providers':[{'name':p,'configured':bool(k),'quota':self.quotas.get(p),'snapshot':self.snapshots.get(p,{}).get('summary')} for p,k in self.keys.items()], 'batches':[{'provider':p,**snap['summary']} for (p,_,_),snap in list(self.batches.items())], 'directory':{'oddsapi':ODDS_BOOKS,'pingodds':list(PING_BOOKS.values()),'oddsrelay':RELAY_BOOKS,'propline':[v[0] for v in propline.AUDIT_BOOKS.values()]}, 'sports':{'pingodds':PING_LEAGUES,'oddsrelay':RELAY_SPORTS,'propline':propline.SPORTS}}
    def get(self,p,path,params):
        base={'pingodds':'https://api.pingodds.com','oddsrelay':'https://api.oddsrelay.io','propline':'https://api.prop-line.com'}[p]
        r=requests.get(base+path,params=params,headers={**({'X-API-Key':self.keys[p]} if p=='propline' else {'Authorization':'Bearer '+self.keys[p]}),'Accept-Encoding':'gzip'},timeout=25,allow_redirects=False)
        if r.status_code!=200: raise CoverageError('Provider returned HTTP '+str(r.status_code))
        prefix='X-Daily-' if p=='propline' else 'X-RateLimit-' if p=='pingodds' else 'X-Tokens-'
        self.quotas[p]={'remaining':r.headers.get(prefix+'Remaining'),'limit':r.headers.get(prefix+'Limit'),'reset':r.headers.get(prefix+'Reset'),'cost':r.headers.get('X-Tokens-Cost')}
        return r.json()
    def prop_catalog(self,sport):
        if not self.keys['propline']: raise CoverageError('Configure PROPLINE_API_KEY first')
        if sport not in propline.SPORTS: raise CoverageError('Unsupported PropLine league')
        if not self.lock.acquire(False): raise CoverageError('Provider request already running')
        try:
            data=self.get('propline','/v1/coverage/markets',{'sport':propline.SPORTS[sport],'days':3})
            result={'sport':sport,'checked_at':datetime.now(timezone.utc).isoformat(),'rows':propline.market_coverage(data,sport)}
            self.propline_catalog[sport]=result
            return result
        finally: self.lock.release()

    def market_catalog(self):
        # The public coverage endpoint advertises the currently accepted raw filter keys.
        # It is unauthenticated and does not consume odds tokens.
        r=requests.get('https://api.oddsrelay.io/v2/coverage',params={'region':'ca'},timeout=12,allow_redirects=False)
        if r.status_code!=200: raise CoverageError('Market catalogue returned HTTP '+str(r.status_code))
        try: return catalog_keys(r.json())
        except ValueError as e: raise CoverageError(str(e)) from None
    def relay_params(self,sport,market):
        if sport not in RELAY_SPORTS: raise CoverageError('Unsupported trial sport')
        try: narrow=raw_keys(market)
        except ValueError as e: raise CoverageError(str(e)) from None
        if market not in ('h2h','spreads','totals','all') and narrow is None: raise CoverageError('Unsupported market')
        params = {'region':'ca','sports':sport,'limit':100,'oddsFormat':'decimal','includeReadTimes':'true'}
        if narrow: params['markets']=','.join(narrow)
        elif market != 'all': params['markets']={'h2h':'h2h','spreads':'handicap','totals':'over_under'}[market]
        return params
    def quote(self,sport,market):
        if not self.keys['oddsrelay']: raise CoverageError('Configure ODDSRELAY_KEY first')
        q=self.get('oddsrelay','/v2/odds/raw',{**self.relay_params(sport,market),'quote':'true'})
        if not isinstance(q,dict): raise CoverageError('Invalid provider quote response')
        return q
    def quote_preview(self,sport,market):
        if not self.lock.acquire(False): raise CoverageError('Provider request already running')
        try: return self.quote(sport,market)
        finally: self.lock.release()
    def fetch(self,p,sport,market,max_tokens,audit_books=False,report_skips=False):
        if p not in self.keys or not self.keys[p]: raise CoverageError('Provider key is not configured')
        bulk = p=='propline' and audit_books and bool(market) and set(market.split(','))<=propline.MARKETS and len(market.split(','))==len(set(market.split(',')))
        if market not in ('h2h','spreads','totals') and not bulk and not (p=='oddsrelay' and (market=='all' or market.startswith('raw:'))): raise CoverageError('Unsupported market')
        if not self.lock.acquire(False): raise CoverageError('Trial request already running')
        try:
            started=perf_counter(); quote_ms=0; network_ms=0; billing=None; page_status='unknown'; page_events=None
            if p=='pingodds':
                if sport not in PING_LEAGUES: raise CoverageError('Unsupported PingOdds league')
                network_start=perf_counter(); data=self.get(p,'/v2/odds',{'league':sport,'markets':market,'books':','.join(PING_BOOKS)})
                network_ms=(perf_counter()-network_start)*1000; rows=parse_ping(data); partial=False
            elif p=='propline':
                if sport not in propline.SPORTS: raise CoverageError('Unsupported PropLine league')
                network_start=perf_counter(); data=self.get(p,'/v1/sports/'+propline.SPORTS[sport]+'/odds',{'bookmakers':','.join(propline.AUDIT_BOOKS) if audit_books else propline.KEY,'markets':market,'max_age':600})
                network_ms=(perf_counter()-network_start)*1000; rows=[r for mk in market.split(',') for r in propline.parse(data,sport,mk,audit=True)] if bulk else propline.parse(data,sport,market); partial=False
                page_events=len(data); page_status='bulk response; live coverage not independently verified'
                diagnostic=propline.response_counts(data,rows,list(propline.AUDIT_BOOKS) if audit_books else [propline.KEY],market.split(','))
                for mk in market.split(','):
                    self.propline_diagnostics[(sport,mk)]={'sport':sport,'market':mk,'checked_at':datetime.now(timezone.utc).isoformat(),'rows':[r for r in diagnostic if r['market']==mk]}
            else:
                params=self.relay_params(sport,market)
                quote_start=perf_counter(); q=self.quote(sport,market); quote_ms=(perf_counter()-quote_start)*1000
                code,message=quote_check(q,max_tokens)
                if code!='ok':
                    if report_skips:
                        return {'summary': {'skipped': True, 'reason': message, 'timing': {'quote_ms':round(quote_ms,1), 'total_ms':round((perf_counter()-started)*1000,1)}, 'billing': {'quoted_tokens': token_count(q.get('cost')), 'quoted_balance': q.get('remaining')}}}
                    raise CoverageError(message+'; no data call made')
                # Clear the quote header receipt before requesting the actual data.
                self.quotas.pop(p,None)
                network_start=perf_counter(); data=self.get(p,'/v2/odds/raw',params); network_ms=(perf_counter()-network_start)*1000
                receipt=self.quotas.get(p,{})
                billing={'quoted_tokens':token_count(q.get('cost')), 'actual_tokens':token_count(receipt.get('cost')), 'remaining':receipt.get('remaining'), 'rate_card':q.get('rate_card')}
                if report_skips: billing['quoted_balance']=q.get('remaining')
                rows=parse_relay(data)
                narrow=raw_keys(market)
                if narrow: rows=[r for r in rows if r['market'] in narrow]
                meta=data.get('meta') or {}
                partial=bool(meta.get('next_cursor'))
                page_events=len(data.get('data',[]))
                page_status='more pages reported' if partial else ('page limit reached; completeness unknown' if page_events>=params['limit'] else 'no next cursor reported')
            summary={'fetched_at':datetime.now(timezone.utc).isoformat(),'books':sorted({r['book'] for r in rows}),'prices':len(rows),'events':len({(r['event_name'],r['commence']) for r in rows}),'partial':partial,'page_status':page_status,'page_events':page_events,'sport':sport,'market':market,'quota':self.quotas.get(p)}
            if billing is not None: summary['billing']=billing
            if p=='oddsrelay':
                summary['stx_audit']=stx_coverage(data)
                summary['stx_metadata']=inspect_stx(data, datetime.now(timezone.utc))
            result={'summary':summary,'rows':rows}; self.snapshots[p]=result
            # Broad snapshots replace narrower ones for the same provider/league, to avoid double-counting.
            if market=='all':
                for k in list(self.batches):
                    if k[:2]==(p,sport): self.batches.pop(k,None)
            else:
                refreshed=set(raw_keys(market) or [{'h2h':'h2h','spreads':'handicap','totals':'over_under'}[market]]) if p=='oddsrelay' else set()
                for k,old in list(self.batches.items()):
                    if k[:2]!=(p,sport) or k[2]==market or not refreshed: continue
                    if k[2]=='all' or k[2].startswith('raw:'):
                        kept=[r for r in old['rows'] if r['market'] not in refreshed]
                        if kept: self.batches[k]={**old,'rows':kept}
                        else: self.batches.pop(k,None)
            if bulk:
                for mk in market.split(','):
                    subset=[r for r in rows if r['market']==mk]
                    self.batches[(p,sport,mk)]={'summary':{**summary,'market':mk,'prices':len(subset),'books':sorted({r['book'] for r in subset}),'events':len({(r['event_name'],r['commence']) for r in subset})},'rows':subset}
            else: self.batches[(p,sport,market)]=result
            cache_start=perf_counter()
            self._save_cache()
            ended=perf_counter()
            summary['timing']={'quote_ms':round(quote_ms,1),'network_decode_ms':round(network_ms,1),'cache_ms':round((ended-cache_start)*1000,1),'local_ms':round(max(0,(cache_start-started)*1000-quote_ms-network_ms),1),'total_ms':round((ended-started)*1000,1)}
            return result
        finally: self.lock.release()
