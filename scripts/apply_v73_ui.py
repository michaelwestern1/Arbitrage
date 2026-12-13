"""Add the existing local payout simulator to V72 Low Hold rows."""
from pathlib import Path
import tempfile


def transform(s):
    if '<title>ArbCanada V73</title>' in s:
        return s
    def replace(old, new):
        nonlocal s
        if s.count(old) != 1:
            raise ValueError('Expected exactly one V72 anchor: ' + old[:100])
        s = s.replace(old, new, 1)
    replace('<title>ArbCanada V72</title>', '<title>ArbCanada V73</title>')
    replace('letter-spacing:0">V72</small>', 'letter-spacing:0">V73</small>')
    replace("return[eventCell(x),(marketsMap[x.market]||x.market.replaceAll('_',' '))+(x.subject?' · '+x.subject:'')+(x.roster_reference?' · roster reference matched '+x.roster_reference.observed_on:''),prices,lowHold?(x.implied_pct-100).toFixed(2)+'%':x.implied_pct.toFixed(2)+'%']", "const margin=lowHold?el('div','lowhold-value'):x.implied_pct.toFixed(2)+'%';if(lowHold){const calc=el('button','row-calculator','Calculator');calc.type='button';calc.setAttribute('aria-label','Calculator for '+x.event_name);calc.onclick=()=>openCalc(x,conditional);margin.append(el('strong','num',(x.implied_pct-100).toFixed(2)+'%'),calc)}return[eventCell(x),(marketsMap[x.market]||x.market.replaceAll('_',' '))+(x.subject?' · '+x.subject:'')+(x.roster_reference?' · roster reference matched '+x.roster_reference.observed_on:''),prices,margin]")
    replace("x.append(el('small','',title),el('strong','num',value));sum.append(x)", "x.append(el('small','',title),el('strong','num',value));if(v.profit<0&&(title==='Conditional profit / loss'||title==='Conditional ROI'))x.classList.add('calc-loss');sum.append(x)")
    replace('</style></head>', '\n.lowhold-value{display:flex;align-items:flex-start;flex-direction:column;gap:6px}.lowhold-value .row-calculator{margin:0;white-space:nowrap}.calc-loss strong{color:#fda4af!important}\n</style></head>')
    return s


def main():
    path=Path(__file__).resolve().parents[1]/'static/index.html'
    original=path.read_text(); new=transform(original)
    if new==original:
        print('V73 is already installed.'); return
    backup=Path(tempfile.mkdtemp(prefix='arbcanada-v72-'))/'index.html';backup.write_text(original)
    temp=path.with_suffix('.html.tmp'); temp.write_text(new); temp.replace(path)
    print('V73 installed. Existing React bundle, icons and backend unchanged. Backup: '+str(backup))

if __name__=='__main__': main()
