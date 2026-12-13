"""Build the self-contained demo using the existing MIT React runtime."""
from pathlib import Path
import argparse
ROOT = Path(__file__).resolve().parents[1]

def build():
    vendor = ROOT / 'static/vendor'
    template = (ROOT / 'portfolio/demo.template.html').read_text(encoding='utf-8')
    assert template.count('<!-- REACT_BUNDLE -->') == 1
    license_text = (vendor / 'LICENSE.txt').read_text(encoding='utf-8')
    notice = (vendor / 'NOTICE.txt').read_text(encoding='utf-8')
    assert '-->' not in license_text + notice
    parts = ['<!-- Bundled React MIT license:\n' + license_text + '\n' + notice + ' -->']
    for name in ('react.production.min.js', 'react-dom.production.min.js'):
        script = (vendor / name).read_text(encoding='utf-8')
        assert '</script' not in script.lower()
        parts.append('<script>\n' + script + '\n</script>')
    return template.replace('<!-- REACT_BUNDLE -->', '\n'.join(parts))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    output = ROOT / 'static/demo.html'
    expected = build()
    if args.check:
        if output.read_text(encoding='utf-8') != expected:
            raise SystemExit('Demo is out of date; run python scripts/build_portfolio_demo.py')
        print('Standalone demo matches its source and bundled dependencies.')
    else:
        output.write_text(expected, encoding='utf-8')
        print(output)
