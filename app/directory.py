"""Canadian book catalogue; a brand identity is not a feed jurisdiction."""
import re
from .coverage import ODDS_BOOKS, RELAY_BOOKS, PING_BOOKS
from .propline import BOOK as PROPLINE_BOOK


def book_id(name):
    name = re.sub(r'\s*\(CA\s*-\s*ON\)\s*$', '', name, flags=re.I)
    name = re.sub(r'(?:\s+(?:Ontario|CA))+$', '', name, flags=re.I)
    key = re.sub(r'[^a-z0-9]', '', name.lower())
    return {'prolineplus':'proline', 'partysports':'partysports',
            'ballybetuscanada':'ballybet', 'ballybetusandcanada':'ballybet'}.get(key,key)


# Dated iGaming Ontario sports-betting directory (Dec 9, 2026), plus OLG PROLINE+.
# A directory entry is NOT an available data feed. STX exchange is listed only.
ONTARIO_SITES = ('Bet99','Caesars','Bally Bet','Monopoly','BetMGM','ComeOn!',
    'BetVictor','Betway','Betinia','Swiper','ToonieBet','DraftKings','DAZN Bet',
    'Bwin','PartySports','Sports Interaction','FanDuel','BetNova','Hard Rock Bet',
    'Bet365','Betano','TonyBet','Play Fallsview','NorthStar Bets','Pinnacle',
    'PointsBet','NeoBet','BetRivers','theScore Bet','Titan Play','STX','LeoVegas',
    'PowerPlay','888 Sport','PROLINE+')


def directory(configured, observed):
    result = {book_id(name):{'id':book_id(name),'name':name,'sources':{},'listed_ontario':True} for name in ONTARIO_SITES}
    def add(name, source, actual=False, region=None):
        if book_id(name) in {'playalberta','playnow','miseojeu'}: return
        k = book_id(name)
        if not k: return
        entry = result.setdefault(k, {'id':k,'name':name.replace(' (CA - ON)',''), 'sources':{},'listed_ontario':False})
        if k == 'neobet': entry['name']='NeoBet'
        if k == 'proline': entry['name']='PROLINE+'
        if k == 'ballybet': entry['name']='Bally Bet'
        item = entry['sources'].setdefault(source, {'configured':bool(configured.get(source)), 'returned':False,'names':[], 'region':region or ('Ontario-labelled catalogue' if source=='oddsapi' else 'Provider-described Ontario board' if source=='propline' else 'Canadian catalogue; verify province')})
        if actual:
            item['returned']=True
            if name not in item['names']: item['names'].append(name)
            if region: item['region']=region
    for p,names in [('oddsapi',ODDS_BOOKS),('oddsrelay',RELAY_BOOKS),('pingodds',list(PING_BOOKS.values())),('propline',[PROPLINE_BOOK])]:
        for name in names: add(name,p)
    for p,rows in observed.items():
        for name,region in rows: add(name,p,True,region)
    return sorted(result.values(),key=lambda x:x['name'].lower())
