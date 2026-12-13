"""V72 presentation-only upgrade. Patches installed V71 HTML in place; no build required."""
from pathlib import Path
import tempfile

CSS = '''
/* V72: compact dashboard, single status strip and restrained visual hierarchy. */
:root{--bg:#0c1019;--panel:#131a26;--border:#293344;--muted:#aab6c8;--text:#f3f6fa;--accent:#67e4bc}
body{background:var(--bg);font-size:14px}main{max-width:1500px;padding:18px 26px 36px}header{padding-bottom:12px;gap:12px}.brandmark{width:36px;height:36px;border-radius:9px;background:#1a2530;border-color:#344454;font-size:21px}h1{font-size:24px}.brand .muted{font-size:12px}header .row{gap:10px}#toolsButton{border:1px solid var(--border);font-size:12px}
.tabbar{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin:15px 0 10px;padding:4px;border:1px solid var(--border);border-radius:10px;background:#111824;overflow:visible;white-space:normal}.tabbar button{border:1px solid transparent;border-radius:7px;padding:9px 13px;color:var(--muted);font-weight:650;min-height:39px}.tabbar button.active{border:1px solid #36574e;background:#1c342e;color:#86f0cf}.tabbar button:hover{background:#202a39}.tabbar #advancedButton{margin-left:auto}.tabbar #advancedButton,.tabbar #promoButton{font-size:12px}
.demo-banner{margin:10px 0 0;padding:7px 11px;font-size:12px;background:#1a2438;border-color:#39465f}.scan-card{margin:0;padding:12px 14px;background:var(--panel);border-radius:10px}.scan-card .toolbar{margin:0 0 9px;gap:7px}.scan-card .toolbar button,.scan-card .toolbar select{min-height:38px;padding:8px 11px;font-size:13px}.scan-card .row.between{font-size:11px}.scan-card .odds-select{gap:5px}.scan-card #scan{font-weight:750;min-width:120px}.scan-card #checkCost{font-size:12px}.scan-card #sourceButton{max-width:240px}.scan-card #notice{font-size:12px}
.stats{display:flex;flex-wrap:wrap;align-items:center;gap:0;margin:9px 0 0;padding:7px 0;border-bottom:1px solid var(--border);background:transparent}.stats .stat{display:flex;flex-wrap:wrap;align-items:center;gap:5px 9px;min-height:0;flex:1 1 200px;padding:6px 12px;background:transparent;border:0;border-radius:0}.stats .stat+.stat{border-left:1px solid var(--border)}.stats .stat small{font-size:11px;line-height:1.4}.stats .stat strong{font-size:16px;line-height:1.4;margin:0;display:inline;font-variant-numeric:tabular-nums}.stats .stat small:last-child{flex-basis:100%}.stats .stat:first-child{flex:1.1 1 230px}
#loadState{margin:8px 0 12px;font-size:11px}#results>.opportunities-title{font-size:24px;margin:12px 0 10px;letter-spacing:-.5px}#results>h2:not(.opportunities-title),#results .compact-ontario h2{font-size:17px;letter-spacing:0}#results>h2.compact{margin-top:22px}#results>p{margin:6px 0 10px;font-size:12px}.compact-ontario{padding:12px;border:1px solid var(--border);border-radius:10px}.compact-ontario p{margin:4px 0 0;font-size:12px}.conditional-note{padding-left:10px;line-height:1.5}.empty{padding:18px 12px;border-style:solid;border-color:var(--border);background:#101722;font-size:13px}.result-info{margin:8px 0;font-size:12px}
.tablewrap{border-radius:10px;background:#131a26}.resulttable th{font-size:11px;background:#1a2331;color:#b4c0d0;padding:10px 12px}.resulttable td{padding:12px;line-height:1.4}.opportunity-table td{padding:12px}.opportunity-table .odds-pair{background:transparent;padding:0;border:0}.odds-side{gap:5px 8px;padding:5px 0}.odds-side+.odds-side{border-color:#2a3444}.book-chip{border-color:transparent;background:#202a38;padding:3px 6px;border-radius:6px}.book-chip .book-icon,.book-chip .book-mark{width:23px;height:23px}.book-icon-only{background:transparent;padding:0}.book-icon-only .book-icon,.book-icon-only .book-mark{width:32px;height:32px}.result-roi{font-size:14px;border-radius:6px;padding:4px 7px}.row-calculator{background:#202a38;border-color:#3c4a60;color:var(--text);margin-top:7px}.event-title{font-size:14px}.event-meta,.market-context,.source-note{font-size:11px}.comparison-leg{gap:6px}.comparison-leg .book-chip{font-size:12px}
#picker{background:#131a26;border-color:#374356;padding:18px;border-radius:14px}.filter-list{gap:5px}.filter-list .choice{background:#18202d;border-color:#2b3748;min-height:48px;padding:7px 10px}.filter-list .choice:has(input:checked){background:#1a2c29;border-color:#35564e}.choice-name{font-size:14px}.feed-status{font-size:11px}.picker-actions button{padding:6px 12px}
#calcDialog{width:min(700px,calc(100% - 24px));background:#131a26;padding:18px;border-radius:14px;border-color:#374356}#calcDialog h2{font-size:22px}#calcEvent{font-size:14px;font-weight:650;margin:10px 0 13px}#calcDialog p{font-size:12px;margin:8px 0;line-height:1.5}#calcDialog .row{gap:9px}#calcDialog .row button{font-size:12px;padding:7px 10px}#calcHelp{margin:6px 0!important}#calcDialog .calcgrid{gap:9px;margin:11px 0;grid-template-columns:repeat(auto-fit,minmax(175px,1fr))}#calcDialog .calcgrid .panel{background:#192231;border-radius:9px;padding:11px}#calcDialog .calcgrid input{margin:4px 0 7px;padding:8px 10px}#calcDialog .calcgrid label{font-size:11px}#calcDialog .calcgrid strong{font-size:15px;margin:2px 0 5px}#calcDialog .calcgrid small{font-size:11px}#calcDialog .calc-summary{gap:7px;grid-template-columns:repeat(2,minmax(0,1fr))}#calcDialog .calc-summary .stat{min-height:0;background:#192231;padding:9px 11px;border-radius:8px}#calcDialog .calc-summary .stat strong{font-size:20px;margin:3px 0}#calcDialog .calc-summary .stat:nth-child(3),#calcDialog .calc-summary .stat:nth-child(4){border-color:#4a6570}#calcWarning{font-size:12px}footer{font-size:11px}
@media(max-width:1000px){.tabbar #advancedButton{margin-left:0}.stats .stat{flex:1 1 180px}.scan-card .toolbar .grow{display:none}.scan-card .toolbar button{flex:0 1 auto}}
@media(max-width:640px){main{padding:12px 10px 25px}header .row{gap:7px}header .row a{font-size:11px!important}.tabbar{gap:4px}.tabbar button{font-size:12px;padding:7px 9px;min-height:34px}.scan-card{padding:10px}.scan-card .toolbar{display:grid;grid-template-columns:1fr 1fr;gap:6px}.scan-card .toolbar button{min-width:0;max-width:100%;font-size:12px}.scan-card .toolbar #sourceButton{grid-column:auto;max-width:none}.scan-card .toolbar .odds-select{grid-column:auto}.scan-card #scan{min-width:0}.stats .stat,.stats .stat:first-child{flex:1 1 100%;padding:4px 6px}.stats .stat+.stat{border-left:0}.stats .stat small:last-child{flex-basis:auto}.stats .stat strong{font-size:14px}.opportunity-table td{padding:4px 0}.opportunity-table .row-calculator{margin:0 0 0 8px}.resulttable th,.resulttable td{font-size:12px}#calcDialog{padding:12px}#calcDialog .calcgrid{grid-template-columns:repeat(auto-fit,minmax(135px,1fr))}#calcDialog .calc-summary .stat strong{font-size:18px}}
'''


def transform(s):
    if '<title>ArbCanada V72</title>' in s:
        return s
    def replace(old,new):
        nonlocal s
        if s.count(old)!=1: raise ValueError('Expected exactly one V71 anchor: '+old[:90])
        s=s.replace(old,new,1)
    replace('<title>ArbCanada V71</title>','<title>ArbCanada V72</title>')
    replace('letter-spacing:0">V71</small>','letter-spacing:0">V72</small>')
    replace('</style></head>',CSS+'</style></head>')
    start=s.index('<section class="stats">'); end=s.index('</section>',start)+len('</section>'); stats=s[start:end];s=s[:start]+s[end:]
    start=s.index('<nav class="tabbar"');end=s.index('</nav>',start)+len('</nav>');nav=s[start:end];s=s[:start]+s[end:]
    replace('<section class="scan-card"',nav+'<section class="scan-card"')
    replace('</progress></section>','</progress></section>'+stats)
    replace('<div class="scan-card-heading"><div><h2>Scan settings</h2><p class="muted">Choose leagues, sportsbooks and data sources.</p></div><small>On-demand refresh</small></div>','')
    replace('<button id="filters">☷ Filters</button>','<button id="sportsQuick" type="button">Leagues</button><button id="marketsQuick" type="button">Markets</button><button id="filters">More filters</button>')
    replace("for(const id of ['filters','bookButton','sourceButton','budget'])", "for(const id of ['filters','bookButton','sourceButton','budget','sportsQuick','marketsQuick'])")
    replace("put('bookButton','Sportsbooks · '+n+'/'+directory.length);", "put('bookButton','Books · '+n+'/'+directory.length);put('sportsQuick','Leagues · '+sports.size);put('marketsQuick','Markets · '+markets.size);")
    replace("$('filters').onclick=()=>openPicker();", "$('filters').onclick=()=>openPicker();$('sportsQuick').onclick=()=>openPicker('sports');$('marketsQuick').onclick=()=>openPicker('markets');")
    replace("put('sourceButton','Scan providers · '+(visibleScanProviders().filter(selectedFor).map(p=>providerNames[p]).join(', ')||'none configured/selected'));", "const activeProviders=visibleScanProviders().filter(selectedFor).map(p=>providerNames[p]);put('sourceButton','Providers · '+activeProviders.length);$('sourceButton').title=activeProviders.join(', ')||'No configured providers selected';")
    replace('Results by source','Results');replace('Ontario-labelled / research only','Ontario-labelled / research only');replace('Sportsbooks selected</small>','Books selected</small>');replace('Last Ontario snapshot</small>','Ontario snapshot</small>')
    replace('Combined implied margin = sum of implied probabilities minus 100%. This is a descriptive price comparison, not an individual sportsbook’s actual hold, a guaranteed return, or an availability check. Shows nonnegative margins within the latest returned comparison sample (up to 200 per source category).','Combined margin = total implied probability minus 100%. Nonnegative margins from stored snapshots (up to 200 per source). Not actual sportsbook hold, verified availability or guaranteed returns.')
    replace('Conditional mathematical comparisons only. Province, actual prices and settlement rules are not verified. Do not treat these as confirmed Ontario opportunities.','Research only: province, current prices and settlement rules are unverified. Not confirmed Ontario opportunities.')
    replace('No qualifying Canadian research results in compatible fresh snapshots. Unsupported or ambiguous matches are skipped.','No qualifying research results. Stale, unsupported and ambiguous matches are excluded.')
    replace('Hypothetical payout calculator</h2>','Payout calculator <small>(simulation)</small></h2>')
    replace('Edit an odds field, the total or any individual hypothetical amount. Manual odds affect this simulation only, never the stored prices or results.','Edit odds, total or individual amounts. Changes affect this simulation only, not stored prices.')
    replace('Reset to snapshot odds</button>','Reset odds</button>')
    replace('Simulation only. Payouts assume the stated outcomes are exhaustive, prices hold, and all markets settle as expected. Pushes, voids, limits, taxes and fees may change results.','Simulation only. Assumes complete outcomes, unchanged prices and compatible settlement. Pushes, voids, limits, taxes and fees can change results.')
    return s


def main():
    path=Path(__file__).resolve().parents[1]/'static/index.html'
    original=path.read_text(); new=transform(original)
    if new==original: print('V72 is already installed.');return
    backup=Path(tempfile.mkdtemp(prefix='arbcanada-v71-'))/'index.html'; backup.write_text(original)
    temp=path.with_suffix('.html.tmp');temp.write_text(new);temp.replace(path)
    print('V72 UI installed. Existing React bundle, icons and backend unchanged. Backup: '+str(backup))

if __name__=='__main__': main()
