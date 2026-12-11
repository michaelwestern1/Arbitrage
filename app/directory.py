"""Canadian book catalogue; a brand identity is not a feed jurisdiction."""
import re
from .coverage import ODDS_BOOKS, RELAY_BOOKS, PING_BOOKS


def book_id(name):
    name = re.sub(r'\s*\(CA\s*-\s*ON\)\s*$', '', name, flags=re.I)
    name = re.sub(r'(?:\s+(?:Ontario|CA))+$', '', name, flags=re.I)
    key = re.sub(r'[^a-z0-9]', '', name.lower())
    return {'prolineplus':'proline', 'partysports':'partysports',
            'ballybetuscanada':'ballybet', 'ballybetusandcanada':'ballybet'}.get(key,key)


def directory(configured, observed):
    result = {}
    def add(name, source, actual=False, region=None):
        if book_id(name) in {'playalberta','playnow','miseojeu'}: return
        k = book_id(name)
        if not k: return
        entry = result.setdefault(k, {'id':k,'name':name.replace(' (CA - ON)',''), 'sources':{}})
        if k == 'neobet': entry['name']='NeoBet'
        if k == 'proline': entry['name']='PROLINE+'
        if k == 'ballybet': entry['name']='Bally Bet'
        item = entry['sources'].setdefault(source, {'configured':bool(configured.get(source)), 'returned':False,'names':[], 'region':region or ('Ontario-labelled catalogue' if source=='oddsapi' else 'Canadian catalogue; verify province')})
        if actual:
            item['returned']=True
            if name not in item['names']: item['names'].append(name)
            if region: item['region']=region
    for p,names in [('oddsapi',ODDS_BOOKS),('oddsrelay',RELAY_BOOKS),('pingodds',list(PING_BOOKS.values()))]:
        for name in names: add(name,p)
    for p,rows in observed.items():
        for name,region in rows: add(name,p,True,region)
    return sorted(result.values(),key=lambda x:x['name'].lower())
