"""Optional build-time website icons. No credentials, odds requests or runtime hotlinks."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import argparse, json, struct, base64, urllib.parse, urllib.request

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / 'frontend/src/book-icons.json'
# Website domains from iGaming Ontario's sports-betting directory, plus OLG.
DOMAINS = {
    '888sport':'888sport.ca', 'ballybet':'play.ballybet.ca',
    'bet365':'www.on.bet365.ca', 'bet99':'on.bet99.ca', 'betano':'www.betano.ca',
    'betinia':'on.betinia.com', 'betmgm':'sports.on.betmgm.ca', 'betnova':'betnova.ca',
    'betrivers':'betrivers.ca', 'betvictor':'www.betvictor.com', 'betway':'betway.ca',
    'bwin':'www.on.bwin.ca', 'caesars':'caesarspalaceonline.com', 'comeon':'www.comeon.com',
    'daznbet':'on.daznbet.ca', 'draftkings':'sportsbook.draftkings.com',
    'fanduel':'on.sportsbook.fanduel.ca', 'hardrockbet':'www.hardrockbet.ca',
    'leovegas':'www.leovegas.com', 'monopoly':'play.monopolycasino.ca',
    'neobet':'on.neobet.ca', 'northstarbets':'northstarbets.ca',
    'partysports':'www.on.partysports.ca', 'pinnacle':'www.pinnacle.ca',
    'playfallsview':'play.playfallsview.com', 'pointsbet':'on.pointsbet.ca',
    'powerplay':'on.powerplay.com', 'sportsinteraction':'on.sportsinteraction.com',
    'stx':'www.stxapp.io', 'swiper':'on.swiper.com', 'thescorebet':'thescore.bet',
    'titanplay':'titanplay.ca', 'tonybet':'tonybet.ca', 'tooniebet':'tooniebet.ca',
    'proline':'www.olg.ca',
}
# Optional brand-level fallback hosts (not evidence of feed jurisdiction).
ALTERNATES = {'bet365':'bet365.com','draftkings':'draftkings.com','fanduel':'fanduel.com',
              'betmgm':'betmgm.com','pinnacle':'pinnacle.com','caesars':'caesars.com',
              'hardrockbet':'hardrock.bet','888sport':'888sport.com',
              'ballybet':'ballybet.ca','betway':'www.betway.ca',
              'monopoly':'monopolycasino.ca','playfallsview':'playfallsview.com',
              'swiper':'swiper.com','thescorebet':'www.thescore.bet','tooniebet':'www.tooniebet.ca'}
MAX_BYTES = 96 * 1024

def png_ok(raw):
    if len(raw) < 45 or len(raw) > MAX_BYTES or raw[:8] != b'\x89PNG\r\n\x1a\n' or raw[12:16] != b'IHDR':
        return False
    w, h = struct.unpack('>II', raw[16:24])
    return 24 <= w <= 512 and 24 <= h <= 512 and raw[-12:-8] == b'\x00\x00\x00\x00' and raw[-8:-4] == b'IEND'

def data_uri(raw):
    return 'data:image/png;base64,' + base64.b64encode(raw).decode('ascii')

def fetch_url(url):
    req = urllib.request.Request(url, headers={'User-Agent':'ArbCanada local icon builder/1.1'})
    try:
        with urllib.request.urlopen(req, timeout=5) as response:
            raw = response.read(MAX_BYTES + 1)
        return raw if png_ok(raw) else None
    except (OSError, ValueError):
        return None


def fetch(domain):
    return fetch_url('https://www.google.com/s2/favicons?' + urllib.parse.urlencode({'domain':domain,'sz':64}))


def cached_ok(value):
    if not isinstance(value,str) or not value.startswith('data:image/png;base64,'):
        return False
    try:
        return png_ok(base64.b64decode(value.split(',',1)[1],validate=True))
    except (ValueError,TypeError):
        return False

def collect(entry, default=None):
    key, domain = entry
    # User-supplied licensed PNGs take precedence (no request needed).
    local = ROOT / 'frontend/book-icons' / (key + '.png')
    if local.is_file():
        raw = local.read_bytes()
        if png_ok(raw):
            return key, data_uri(raw)
    for host in dict.fromkeys((domain, ALTERNATES.get(key, domain))):
        raw = fetch(host)
        if raw and raw != default:
            return key, data_uri(raw)
    # Try common PNG icon paths on the original directory host only. No
    # browsing of account or betting pages; no credentials; no odds requests.
    for path in ('/apple-touch-icon.png','/favicon.png'):
        raw = fetch_url('https://' + domain + path)
        if raw and raw != default:
            return key, data_uri(raw)
    return key, None


def main():
    parser=argparse.ArgumentParser(description='Cache public website icons for the local frontend.')
    parser.add_argument('--refresh-all',action='store_true',help='Retry cached icons too (normally only missing icons are requested).')
    args=parser.parse_args()
    existing=json.loads(TARGET.read_text()) if TARGET.exists() else {}
    icons={k:v for k,v in existing.items() if k in DOMAINS and cached_ok(v)}
    pending=[(k,v) for k,v in DOMAINS.items() if args.refresh_all or k not in icons or (ROOT/'frontend/book-icons'/f'{k}.png').is_file()]
    print(f'{len(icons)} cached icons; checking {len(pending)} identities.')
    if pending:
        default=fetch('no-such-website.invalid')
        with ThreadPoolExecutor(max_workers=8) as executor:
            items=list(executor.map(lambda x:collect(x,default),pending))
        icons.update({k:v for k,v in items if v})
    tmp=TARGET.with_suffix('.tmp')
    tmp.write_text(json.dumps(icons,sort_keys=True,separators=(',',':'))+'\n')
    tmp.replace(TARGET)
    missing = sorted(set(DOMAINS) - icons.keys())
    print(f'Website icons available: {len(icons)}/{len(DOMAINS)} (includes cached/manual icons).')
    if missing: print('Using text badges for: ' + ', '.join(missing))
    print('Review icon appearance/usage rights before publication. No odds APIs were called.')

if __name__ == '__main__': main()
