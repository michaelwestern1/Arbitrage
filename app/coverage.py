"""Optional data-provider evaluation. No cross-provider market matching.
All calls are manual, bounded and use server-side credentials.
"""
import os
import math
import threading
from datetime import datetime, timezone
import requests

PING_BOOKS = {'fanduel_on':'FanDuel Ontario','ballybet_on':'Bally Bet Ontario','betrivers_on':'BetRivers Ontario','bet99':'BET99','betway':'Betway Ontario','leovegas':'LeoVegas Ontario','proline':'PROLINE+','unibet':'Unibet Ontario'}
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
                        r.update(event_id=e.get('id') or e.get('event_id'), home=home, away=away, competition=e.get('competition_key'), book_key=b.get('key'), source_region=b.get('region'), side=o.get('side'), subject=o.get('description') or o.get('player_name') or o.get('player'))
                        out.append(r)
    return out

class Coverage:
    def __init__(self):
        self.keys={'pingodds':os.getenv('PINGODDS_API_KEY',''),'oddsrelay':os.getenv('ODDSRELAY_KEY','')}
        self.lock=threading.Lock(); self.snapshots={}; self.quotas={}; self.batches={}
    def status(self):
        return {'providers':[{'name':p,'configured':bool(k),'quota':self.quotas.get(p),'snapshot':self.snapshots.get(p,{}).get('summary')} for p,k in self.keys.items()], 'directory':{'oddsapi':ODDS_BOOKS,'pingodds':list(PING_BOOKS.values()),'oddsrelay':RELAY_BOOKS}, 'sports':{'pingodds':PING_LEAGUES,'oddsrelay':RELAY_SPORTS}}
    def get(self,p,path,params):
        base={'pingodds':'https://api.pingodds.com','oddsrelay':'https://api.oddsrelay.io'}[p]
        r=requests.get(base+path,params=params,headers={'Authorization':'Bearer '+self.keys[p],'Accept-Encoding':'gzip'},timeout=25,allow_redirects=False)
        if r.status_code!=200: raise CoverageError('Provider returned HTTP '+str(r.status_code))
        prefix='X-RateLimit-' if p=='pingodds' else 'X-Tokens-'
        self.quotas[p]={'remaining':r.headers.get(prefix+'Remaining'),'limit':r.headers.get(prefix+'Limit'),'reset':r.headers.get(prefix+'Reset'),'cost':r.headers.get('X-Tokens-Cost')}
        return r.json()
    def relay_params(self,sport,market):
        if sport not in RELAY_SPORTS: raise CoverageError('Unsupported trial sport')
        params = {'region':'ca','sports':sport,'limit':100,'oddsFormat':'decimal','includeReadTimes':'true'}
        if market != 'all': params['markets']={'h2h':'h2h','spreads':'handicap','totals':'over_under'}[market]
        return params
    def quote(self,sport,market):
        if not self.keys['oddsrelay']: raise CoverageError('Configure ODDSRELAY_KEY first')
        return self.get('oddsrelay','/v2/odds/raw',{**self.relay_params(sport,market),'quote':'true'})
    def fetch(self,p,sport,market,max_tokens):
        if p not in self.keys or not self.keys[p]: raise CoverageError('Provider key is not configured')
        if market not in ('h2h','spreads','totals') and not (p=='oddsrelay' and market=='all'): raise CoverageError('Unsupported market')
        if not self.lock.acquire(False): raise CoverageError('Trial request already running')
        try:
            if p=='pingodds':
                if sport not in PING_LEAGUES: raise CoverageError('Unsupported PingOdds league')
                data=self.get(p,'/v2/odds',{'league':sport,'markets':market,'books':','.join(PING_BOOKS)})
                rows=parse_ping(data); partial=False
            else:
                params=self.relay_params(sport,market)
                q=self.quote(sport,market)
                cost=numeric(q.get('cost')); remaining=numeric(q.get('remaining'))
                if cost is None or cost>max_tokens or remaining is None or cost>remaining: raise CoverageError('Token quote exceeds cap or confirmed balance; no paid data call made')
                data=self.get(p,'/v2/odds/raw',params); rows=parse_relay(data); partial=bool(data.get('meta',{}).get('next_cursor'))
            summary={'fetched_at':datetime.now(timezone.utc).isoformat(),'books':sorted({r['book'] for r in rows}),'prices':len(rows),'events':len({(r['event_name'],r['commence']) for r in rows}),'partial':partial,'sport':sport,'market':market,'quota':self.quotas.get(p)}
            result={'summary':summary,'rows':rows}; self.snapshots[p]=result
            # Broad snapshots replace narrower ones for the same provider/league, to avoid double-counting.
            if market=='all':
                for k in list(self.batches):
                    if k[:2]==(p,sport): self.batches.pop(k,None)
            else:
                old=self.batches.get((p,sport,'all'))
                if old:
                    raw_key={'h2h':'h2h','spreads':'handicap','totals':'over_under'}[market]
                    self.batches[(p,sport,'all')]={**old,'rows':[r for r in old['rows'] if r['market']!=raw_key]}
            self.batches[(p,sport,market)]=result; return result
        finally: self.lock.release()
