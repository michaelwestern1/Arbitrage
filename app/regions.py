"""Conservative feed geography, not a licensing or account-eligibility check."""
import re

# Source: The Odds API's Canadian bookmaker catalogue (2026-12-11).
# Only provider-labelled Ontario feeds are treated as Ontario-specific.
ONTARIO_TITLES = {
    'bet99 (ca - on)', 'betano (ca - on)', 'betmgm (ca - on)',
    'betrivers (ca - on)', 'pointsbet (ca - on)', 'proline (ca - on)',
    'sports interaction (ca - on)',
}
# Brand names are deliberately not classified as Ontario feeds. These are a
# separate research group; matching the brand never proves matching prices.
ONTARIO_BRANDS = {
    '888sport', 'bet365', 'bet99', 'betano', 'betmgm', 'betrivers', 'bwin',
    'caesars', 'draftkings', 'fanduel', 'leovegas', 'pinnacle', 'pointsbet',
    'prolineplus', 'sportsinteraction', 'thescore', 'partysports', 'tonybet',
    'betvictor', 'northstarbets', 'powerplay', 'betway', 'betsson',
}
EU_CODES = {'at','be','bg','ch','cz','de','dk','es','fi','fr','gr','hr','hu','ie','it','lt','lv','nl','no','pl','pt','ro','rs','se','sk'}


def classify_book(book, provider):
    name = book.strip().lower()
    region = 'unknown'
    note = 'Feed jurisdiction not established'
    if name.startswith('demo book '):
        region, note = 'demo', 'Simulated data'
    elif provider == 'oddsapi' and (name in ONTARIO_TITLES or re.search(r'\(ca\s*-\s*on\)', name)):
        region, note = 'ontario', 'Provider-labelled Ontario feed; not an eligibility or price guarantee'
    elif name == 'playalberta' or name == 'play alberta' or name.startswith('mise-o-jeu') or name == 'playnow' or name.startswith('playnow (ca'):
        region, note = 'other_ca', 'Other Canadian provincial feed'
    elif provider == 'oddspapi' and (name.endswith('.ca') or name == 'prolineplus') or provider == 'oddsapi' and '(ca)' in name:
        region, note = 'canada', 'Canada-labelled or Canadian brand feed; Ontario not verified'
    elif provider == 'oddspapi' and name in ONTARIO_BRANDS:
        region, note = 'brand', 'Brand research only; Ontario-specific odds not established'
    elif provider == 'oddspapi' and (name.endswith('-nj') or name.endswith('.us')):
        region, note = 'us', 'US-labelled feed'
    elif name.endswith('.co.uk') or (provider == 'oddsapi' and '(uk)' in name):
        region, note = 'uk', 'UK-labelled feed'
    elif name.endswith('.com.au') or (provider == 'oddsapi' and '(au)' in name):
        region, note = 'au', 'Australia-labelled feed'
    elif provider == 'oddspapi' and name.rsplit('.', 1)[-1] in EU_CODES and '.' in name:
        region, note = 'europe', 'European country suffix; indicative only'
    elif provider == 'oddspapi' and '.' in name and name.rsplit('.',1)[-1] in {'ar','br','mx','co','pe','cl','jp','in','za','ng'}:
        region, note = 'international', 'Other country suffix; indicative only'
    return {'name': book, 'region': region, 'note': note}
