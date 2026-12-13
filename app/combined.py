"""Conservative, conditional research comparisons. Never promote a CA feed to ON.
Only exact known leagues, matching two teams and an unambiguous start time are joined.
No live wagering or guarantee of regional prices / settlement equivalence.
"""
from collections import defaultdict, Counter
from functools import lru_cache
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import re
import math
import unicodedata
from arbcanada.engine import Quote, analyze_markets
from .directory import book_id
from .regions import classify_book
from .propline import BOOK as PROP_BOOK, KEY as PROP_KEY, REGION as PROP_REGION, AUDIT_BOOKS, CANADIAN_KEYS

LEAGUES = {
 'ice_hockey_nhl':'icehockey_nhl', 'icehockey_nhl':'icehockey_nhl',
 'basketball_usa_nba':'basketball_nba', 'basketball_nba':'basketball_nba',
 'basketball_usa_nba_competition':'basketball_nba',  # observed live OddsRelay NBA key (V24 report)
 'nba':'basketball_nba', 'basketball_us_nba':'basketball_nba',
 'basketball_united_states_nba':'basketball_nba', 'basketball_national_basketball_association':'basketball_nba',
 'national_basketball_association':'basketball_nba', 'basketball_usa_national_basketball_association':'basketball_nba',
 'nba_regular_season':'basketball_nba', 'nba_playoffs':'basketball_nba', 'usa_nba':'basketball_nba', 'us_nba':'basketball_nba',
 'basketball_usa_nba_regular_season':'basketball_nba', 'basketball_nba_regular_season':'basketball_nba',
 'basketball_usa_nba_playoffs':'basketball_nba', 'basketball_nba_playoffs':'basketball_nba',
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
    return _norm_text(str(s or ''))

@lru_cache(maxsize=8192)
def _norm_text(s):
    return ' '.join(re.findall(r'[a-z0-9]+', ''.join(c for c in unicodedata.normalize('NFKD',s.lower()) if not unicodedata.combining(c))))

def _nhl_aliases():
    candidates=defaultdict(set)
    for city,nickname,codes in NHL_TEAMS:
        canonical=f'{city} {nickname}'
        for alias in (canonical,city,nickname,*(f'{code} {nickname}' for code in codes.split())):
            candidates[norm(alias)].add(canonical)
    # A shared city (New York) is not a team identity.
    return {alias:next(iter(teams)) for alias,teams in candidates.items() if len(teams)==1}

NHL = _nhl_aliases()

# Explicit aliases, scoped by league. No city-only or fuzzy matching.
# NFL nickname-only and NY/LA forms are supported by recorded provider examples.
OTHER_TEAMS = {
    'basketball_nba': """ATL|Atlanta Hawks;BOS|Boston Celtics;BKN BRK|Brooklyn Nets;CHA|Charlotte Hornets;CHI|Chicago Bulls;CLE|Cleveland Cavaliers;DAL|Dallas Mavericks;DEN|Denver Nuggets;DET|Detroit Pistons;GS GSW|Golden State Warriors;HOU|Houston Rockets;IND|Indiana Pacers;LA LAC|Los Angeles Clippers;LA LAL|Los Angeles Lakers;MEM|Memphis Grizzlies;MIA|Miami Heat;MIL|Milwaukee Bucks;MIN|Minnesota Timberwolves;NO NOP|New Orleans Pelicans;NY NYK|New York Knicks;OKC|Oklahoma City Thunder;ORL|Orlando Magic;PHI|Philadelphia 76ers;PHX PHO|Phoenix Suns;POR|Portland Trail Blazers;SAC|Sacramento Kings;SA SAS|San Antonio Spurs;TOR|Toronto Raptors;UTA UTH|Utah Jazz;WAS WSH|Washington Wizards""",
    'americanfootball_nfl': """ARI|Arizona Cardinals;ATL|Atlanta Falcons;BAL|Baltimore Ravens;BUF|Buffalo Bills;CAR|Carolina Panthers;CHI|Chicago Bears;CIN|Cincinnati Bengals;CLE|Cleveland Browns;DAL|Dallas Cowboys;DEN|Denver Broncos;DET|Detroit Lions;GB GNB|Green Bay Packers;HOU|Houston Texans;IND|Indianapolis Colts;JAX JAC|Jacksonville Jaguars;KC KCC|Kansas City Chiefs;LV LVR|Las Vegas Raiders;LA LAC|Los Angeles Chargers;LA LAR|Los Angeles Rams;MIA|Miami Dolphins;MIN|Minnesota Vikings;NE NEP|New England Patriots;NO NOS|New Orleans Saints;NY NYG|New York Giants;NY NYJ|New York Jets;PHI|Philadelphia Eagles;PIT|Pittsburgh Steelers;SF SFO|San Francisco 49ers;SEA|Seattle Seahawks;TB TBB|Tampa Bay Buccaneers;TEN|Tennessee Titans;WAS WSH|Washington Commanders""",
    'baseball_mlb': """ARI AZ|Arizona Diamondbacks;ATL|Atlanta Braves;BAL|Baltimore Orioles;BOS|Boston Red Sox;CHC|Chicago Cubs;CWS CHW|Chicago White Sox;CIN|Cincinnati Reds;CLE|Cleveland Guardians;COL|Colorado Rockies;DET|Detroit Tigers;HOU|Houston Astros;KC KCR|Kansas City Royals;LAA|Los Angeles Angels;LAD|Los Angeles Dodgers;MIA|Miami Marlins;MIL|Milwaukee Brewers;MIN|Minnesota Twins;NYM|New York Mets;NYY|New York Yankees;PHI|Philadelphia Phillies;PIT|Pittsburgh Pirates;SD SDP|San Diego Padres;SF SFG|San Francisco Giants;SEA|Seattle Mariners;STL|St Louis Cardinals;TB TBR|Tampa Bay Rays;TEX|Texas Rangers;TOR|Toronto Blue Jays;WSH WAS|Washington Nationals""",
}

def _other_aliases():
    maps={}
    for league,rows in OTHER_TEAMS.items():
        candidates=defaultdict(set)
        for row in rows.split(';'):
            codes, full=row.split('|'); canonical=norm(full)
            # Codes are explicit, and any suffix must be an exact trailing
            # segment of the full name. No single-city aliases are generated.
            words=canonical.split()
            candidates[canonical].add(canonical)
            if league=='americanfootball_nfl':
                candidates[words[-1]].add(canonical)
            # Recorded NBA nicknames only; ambiguous Kings remains unsupported.
            if league=='basketball_nba' and canonical in ('boston celtics','san antonio spurs'):
                candidates[words[-1]].add(canonical)
            if canonical=='portland trail blazers': candidates['trail blazers'].add(canonical)
            for code in codes.split():
                for i in range(1,len(words)):
                    candidates[norm(code+' '+' '.join(words[i:]))].add(canonical)
        maps[league]={alias:next(iter(teams)) for alias,teams in candidates.items() if len(teams)==1}
    return maps

OTHER_ALIASES=_other_aliases()

def team(s,league):
    n=norm(s)
    return (NHL if league=='icehockey_nhl' else OTHER_ALIASES.get(league,{})).get(n,n)

def expected_unit(league):
    if league.startswith(('icehockey','soccer')): return 'goals'
    if league.startswith(('basketball','americanfootball')): return 'points'
    if league.startswith('baseball'): return 'runs'
    return None

def stamp(s):
    return _stamp_text(str(s))

@lru_cache(maxsize=16384)
def _stamp_text(s):
    try:
        x=datetime.fromisoformat(s.replace('Z','+00:00'))
        return x if x.tzinfo is not None else None
    except (ValueError,TypeError): return None

def teams_from_name(name):
    parts=name.split(' @ ')
    return (parts[1],parts[0]) if len(parts)==2 else ('','')

def league_key(value):
    # Normalize separators and case, never substring-match league names.
    return _league_text(value) if isinstance(value,str) else ''

@lru_cache(maxsize=2048)
def _league_text(value):
    return re.sub(r'[\s_-]+','_',value.strip().lower())


def nba_fixture_index(base, now):
    """Independent fixture evidence; deduplicate quotes by event ID, not prices."""
    events=defaultdict(set)
    for q in base:
        if q.sport!='basketball_nba' or not q.event_id or not q.commence or q.commence.tzinfo is None or q.commence<=now: continue
        h,a=teams_from_name(q.event_name)
        h,a=team(h,q.sport),team(a,q.sport)
        if h!=a and h in OTHER_ALIASES[q.sport].values() and a in OTHER_ALIASES[q.sport].values():
            events[(h,a)].add((str(q.event_id),q.commence))
    return events


def resolve_league(row, source, nba_fixtures=None):
    """Use exact league identifiers, with narrowly corroborated NBA fallback.

    Unknown descriptive competitions are NOT silently replaced with the request
    league. Generic/opaque competition identifiers require a league-specific
    sport identifier, two recognized NBA teams and one independent matching
    fixture. Both analysis engines use this same resolver.
    """
    comp=league_key(row.get('competition')); sport=league_key(row.get('sport'))
    c,s=LEAGUES.get(comp),LEAGUES.get(sport)
    if c and s and c!=s: return None,'Conflicting league identifiers'
    if c=='basketball_nba' and not s and sport not in ('','basketball','basketball_usa','basketball_us','basketball_united_states'):
        return None,'Unrecognized sport with NBA competition'
    if c: return c,'Mapped competition'
    if not comp and s: return s,'Mapped sport'
    if source=='oddsrelay' and s=='basketball_nba':
        # Generic or opaque identifiers only: not WNBA, G League, NCAA, etc.
        opaque=(comp in ('basketball','basketball_usa','basketball_us','basketball_united_states','unknown','unclassified','other')
                or re.fullmatch(r'\d+|[0-9a-f]{8}_[0-9a-f]{4}_[0-9a-f]{4}_[0-9a-f]{4}_[0-9a-f]{12}',comp))
        if opaque:
            h,a=team(row.get('home'),s),team(row.get('away'),s)
            start=stamp(row.get('commence'))
            eh,ea=teams_from_name(str(row.get('event_name') or ''))
            if eh and ea and (team(eh,s),team(ea,s))!=(h,a): return None,'Conflicting NBA orientation'
            matches=[event for event in (nba_fixtures or {}).get((h,a),set()) if start and abs(event[1]-start)<=timedelta(minutes=10)]
            if len(matches)==1: return s,'Corroborated NBA sport fallback'
            return None,'NBA fallback requires unique matching fixture'
    return None,'Unmapped league'


def convert_outcome(r,league,home,away,market,source=None):
    raw=str(r.get('outcome') or '').strip().replace('−','-'); point=r.get('point')
    if isinstance(point, str): point=point.strip().replace('−','-')
    if isinstance(point, bool): return None
    unit=re.search(r'\s+(goals|points|runs)$',raw,re.I)
    if unit and expected_unit(league) and unit.group(1).lower()!=expected_unit(league): return None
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
    # OddsRelay's observed NHL and NFL positional formats; NBA support is
    # tested with synthetic fixtures only. Require explicit ordered participants,
    # the league's unit and an agreeing structured handicap. Never infer a side
    # from the handicap sign or from alphabetical ordering.
    if norm(label) in ('home','away'):
        if source!='oddsrelay' or market!='spreads' or league not in ('icehockey_nhl','americanfootball_nfl','basketball_nba'): return None
        unit_name=expected_unit(league)
        if not re.fullmatch(r'(home|away)\s+[+-]\d+(?:\.\d+)?\s+'+unit_name,raw,re.I): return None
        if point is None or home==away or not home or not away: return None
        known=NHL if league=='icehockey_nhl' else OTHER_ALIASES[league]
        if home not in known.values() or away not in known.values(): return None
        # Reject conflicting event orientation when an explicit away @ home label is present.
        eh,ea=teams_from_name(str(r.get('event_name') or ''))
        if eh and ea and (team(eh,league),team(ea,league))!=(home,away): return None
        return (home if norm(label)=='home' else away),p
    t=team(label,league)
    if t not in (home,away): return None
    return t,p

def combined_research(base,batches,selected=None,sports=None,markets=None,max_age=timedelta(minutes=10),now=None,min_roi=0,nfl_matches=None,canada_first=False,review_output=None):
    now=now or datetime.now(timezone.utc)
    allowed=lambda b: selected is None or book_id(b) in selected
    # Lazy import avoids a cycle: the review uses these normalization helpers.
    from .propline_review import review
    prop_eligible=set()
    if review_output is not None or any(b.get('provider')=='propline' for b in batches):
        reviewed=review(base,batches,selected,sports,markets,max_age,now,eligible=prop_eligible,nfl_matches=nfl_matches,canada_first=canada_first)
        if review_output is not None: review_output.update(reviewed)
    groups={}; rejected=0; reasons=Counter(); exclusions=Counter(); reject_counts=Counter(); reject_samples=defaultdict(list)
    league_diagnostics=Counter(); nba_fixtures=nba_fixture_index(base,now)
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
        if source not in ('oddsrelay','pingodds','propline','oddslink'): continue
        if source=='oddslink' and not canada_first: continue
        for r in batch['rows']:
            b=r.get('book',''); region=r.get('region','')
            if source=='oddslink' and (region!='User-reported Ontario sample match; settlement unverified' or book_id(b) not in {'bet365','caesars','888sport','pinnacle','hardrockbet'}):
                exclusions['OddsLink outside conditional scope']+=1; continue
            if source=='propline':
                key=r.get('book_key')
                board_ok=(key in CANADIAN_KEYS and (b,region)==AUDIT_BOOKS[key]) if canada_first else (b==PROP_BOOK and key==PROP_KEY and region==PROP_REGION)
                leagues_ok=('icehockey_nhl','basketball_nba','americanfootball_nfl') if canada_first else ('icehockey_nhl','americanfootball_nfl')
                if (not board_ok
                    or r.get('sport') not in leagues_ok or r.get('competition')!=r.get('sport')
                    or r.get('subject') or r.get('player_id') or r.get('player_name')
                    or r.get('period') is not None or r.get('team') is not None):
                    exclusions['PropLine board or league outside eligible scope']+=1; continue
                if isinstance(r.get('odds'),bool) or not isinstance(r.get('odds'),(int,float)):
                    exclusions['PropLine invalid price']+=1; continue
            league, mapping=resolve_league(r,source,nba_fixtures)
            if not league or mapping=='Corroborated NBA sport fallback':
                league_diagnostics[(source,str(r.get('sport'))[:120],str(r.get('competition'))[:120],str(league or ''),mapping)]+=1
            if not league:
                exclusions['Unmapped league' if mapping!='Conflicting league identifiers' else mapping]+=1; continue
            if (sports is not None and league not in sports) or not allowed(b):
                exclusions['Outside selected league or sportsbook']+=1; continue
            if book_id(b) in {'playalberta','playnow','miseojeu','stx','stxca','unibet'}:
                exclusions['Other provincial feed']+=1; continue
            if source=='oddsrelay' and r.get('source_region') not in (None,'ca','on'):
                exclusions['Outside Canadian feed scope']+=1; continue
            if source=='pingodds' and region!='Ontario-labelled':
                exclusions['Unverified PingOdds feed']+=1; continue
            mk={'handicap':'spreads','over_under':'totals'}.get(r.get('market'),r.get('market'))
            if mk not in ('h2h','spreads','totals') or (markets is not None and mk not in markets):
                exclusions['Unsupported or unselected market']+=1; continue
            if source=='oddsrelay' and league=='americanfootball_nfl' and mk=='totals' and re.fullmatch(r'(?:over|under)\s+[+-]?\d+(?:\.\d+)?\s+touchdowns',str(r.get('outcome') or '').strip(),re.I):
                exclusions['Touchdown totals (distinct from point totals; unsupported)']+=1; continue
            start,updated=stamp(r.get('commence')),stamp(r.get('updated'))
            if not updated or not start or not (timedelta(0)<=now-updated<=max_age):
                rejected+=1; reasons['Missing, future or stale timestamp']+=1; continue
            h,a=r.get('home'),r.get('away'); eid=r.get('event_id') or (f'{h}|{a}|{start.isoformat()}' if h and a else None)
            if source=='propline':
                ph,pa=team(h,league),team(a,league)
                po=convert_outcome(r,league,ph,pa,mk,source=source)
                eh,ea=teams_from_name(str(r.get('event_name') or ''))
                if not po or (team(eh,league),team(ea,league))!=(ph,pa) or not r.get('event_id') or (mk=='h2h' and r.get('point') is not None):
                    exclusions['PropLine invalid fixture or outcome']+=1; continue
                if league=='americanfootball_nfl' and (str(eid),ph,pa,start) not in (nfl_matches or set()):
                    exclusions['PropLine NFL fixture lacks current independent match']+=1; continue
                side,line=po
                if mk=='spreads' and side==pa and line is not None: line=-line
                elig_key=(league,str(eid),book_id(b),mk,line,side,updated,r['odds']) if canada_first else (league,str(eid),mk,line,side,updated,r['odds'])
                if elig_key not in prop_eligible:
                    exclusions['PropLine incomplete, conflicting or ambiguous Canadian market' if canada_first else 'PropLine no complete matching Ontario-labelled shape']+=1; continue
            g=add_event(source,eid,league,h,a,start,r.get('event_name',''))
            if not g: rejected+=1; reasons['Invalid, conflicting or started event']+=1; continue
            o=convert_outcome(r,league,team(h,league),team(a,league),mk,source=source)
            if not o:
                rejected+=1; reasons['Unrecognized outcome or line']+=1
                reject_counts[(source,str(r.get('market','')),str(b))]+=1
                if len(reject_samples[mk])<50:
                    reject_samples[mk].append({'provider':source,'league':league,'market':str(r.get('market',''))[:100], 'book':str(b)[:100], 'event':str(r.get('event_name',''))[:200], 'home':str(h)[:150], 'away':str(a)[:150], 'outcome':str(r.get('outcome',''))[:200], 'point':str(r.get('point'))[:80], 'side':str(r.get('side'))[:40], 'subject':str(r.get('subject'))[:150], 'reason':'Unrecognized outcome or line'})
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
                if len(near)==1 and near[0] is b and len(same_source)==1 and x['ordered_teams']==b['ordered_teams']:
                    attach.append(x);used.add(x['key']);matched+=1
            if attach: pools.append([b]+attach)
        if canada_first:
            remaining=[x for x in extras if x['key'] not in used]
            # Join supplemental-only fixtures only when every member has exactly
            # one event per source, matching orientation and pairwise kickoff tolerance.
            # Avoid attaching events that have an ambiguous base match.
            while remaining:
                x=remaining.pop(0)
                near=[y for y in remaining if y['ordered_teams']==x['ordered_teams'] and abs(y['start']-x['start'])<=timedelta(minutes=10)]
                group=[x]+near
                source_counts=Counter(y['key'][0] for y in group)
                unique=all(v==1 for v in source_counts.values()) and max(y['start'] for y in group)-min(y['start'] for y in group)<=timedelta(minutes=10)
                # Require mutually unique neighborhoods, including already-used events.
                unique=unique and all(not any(z not in group and abs(z['start']-y['start'])<=timedelta(minutes=10) for z in same) for y in group)
                if unique and len(group)>1:
                    pools.append(group); matched+=len(group)-1
                    remaining=[y for y in remaining if y not in near]
                else: pools.append([x])
        else:
            pools.extend([x] for x in extras if x['key'] not in used and x['key'][0]!='propline')
    results=[]; comparisons=0; views=[]; usable_books=set(); usable_sources=Counter(); book_coverage=defaultdict(lambda: {"prices":0,"events":set()}); coverage=defaultdict(lambda: {'prices':0,'events':set(),'books':set()})
    for pool in pools:
        anchor=pool[0]; league,(home,away)=anchor['signature']; event_id='research:'+str(anchor['key']); start=min(g['start'] for g in pool)
        # Require a complete market at each source/book before combining. Keep sources separate until this step.
        shapes=defaultdict(dict); conflicting=defaultdict(set)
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
                if old is None or q.updated>old.updated:
                    shapes[k][o]=q; conflicting[k].discard(o)
                elif q.updated==old.updated and q.odds!=old.odds:
                    conflicting[k].add(o)
        options=defaultdict(list)
        for (src,name,mk,line,region),outs in shapes.items():
            if conflicting[(src,name,mk,line,region)]:
                exclusions['Conflicting same-time quote (market prices)']+=len(outs); continue
            expected={'Over','Under'} if mk=='totals' else {home,away,'Draw'} if mk=='h2h' and league.startswith('soccer') else {home,away}
            if src=='propline' and len({q.updated for q in outs.values()})!=1:
                exclusions['PropLine inconsistent delivery']+=len(outs); continue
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
            bc=book_coverage[(q.book,src,league,q.market)]; bc['prices']+=1; bc['events'].add(event_id)
        market_rows, arb_rows=analyze_markets(quotes,100,min_roi,max_age,now)
        for v in market_rows:
            legs=[]
            for q in v.picks:
                src,region,name=metadata[(q.book,q.market,q.outcome,q.point)]
                legs.append(dict(outcome=q.outcome,book=name,odds=q.odds,point=q.point,provider=src,region=region,updated=q.updated.isoformat()))
            if all(l['provider']=='oddsapi' for l in legs): continue
            views.append(dict(event_id=event_id,event_name=anchor['name'],sport=league,market=v.picks[0].market,commence=start.isoformat(),implied_pct=round(v.implied*100,4),legs=legs))
        for arb in arb_rows:
            legs=[]
            for l in arb.legs:
                src,region,name=metadata[(l.book,arb.market,l.outcome,l.point)]
                legs.append(dict(outcome=l.outcome if l.outcome in ('Draw','Over','Under') else l.outcome.title(),book=name,odds=l.odds,point=l.point,updated=l.updated.isoformat(),provider=src,region=region))
            if all(l['provider']=='oddsapi' for l in legs): continue
            results.append(dict(event_id=arb.event_id,event_name=arb.event_name,sport=arb.sport,market=arb.market,point=arb.point,commence=start.isoformat(),roi_pct=arb.roi_pct,oldest_quote=arb.oldest_quote.isoformat(),legs=legs,scope='Canadian research — settlement and province not verified'))
    return {'results':sorted(results,key=lambda x:-x['roi_pct']),'matched_events':matched,'candidate_prices':comparisons,'rejected_prices':rejected, 'rejection_reasons':dict(reasons), 'other_exclusions':dict(exclusions), 'usable_books':sorted(usable_books), 'usable_prices_by_source':dict(usable_sources), 'coverage':[dict(sport=s,market=m,prices=c['prices'],events=len(c['events']),books=len(c['books'])) for (s,m),c in sorted(coverage.items())], 'comparisons':sorted(views,key=lambda x:x['implied_pct'])[:200], 'comparison_count':len(views), 'book_market_coverage':[dict(book=b,provider=p,sport=s,market=m,prices=c['prices'],events=len(c['events'])) for (b,p,s,m),c in sorted(book_coverage.items())], 'league_mapping_diagnostics':[dict(provider=p,sport_key=s,competition_key=c,league=l,status=reason,count=n) for (p,s,c,l,reason),n in league_diagnostics.most_common(100)], 'outcome_rejections_by_book_market':[dict(provider=p,market=m,book=b,count=n) for (p,m,b),n in reject_counts.most_common()], 'outcome_rejection_samples':[sample for mk in sorted(reject_samples) for sample in reject_samples[mk]]}
