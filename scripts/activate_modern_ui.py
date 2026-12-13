"""Opt-in local pilot. Run on a separate branch after a successful Vite build."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
bundle = ROOT / 'frontend/dist/opportunities.js'
html_path = ROOT / 'static/index.html'
legacy = '<script src="/ui-assets/react.production.min.js"></script><script src="/ui-assets/react-dom.production.min.js"></script><script src="/ui-assets/opportunities.js"></script>'
modern = '<script src="/ui-assets/opportunities.js"></script>'

def main():
    if not bundle.is_file():
        raise SystemExit('No build found. Run npm install and npm run build in frontend first.')
    text = html_path.read_text()
    initial = text.count(legacy) == 1
    already = text.count(modern) == 1 and not initial and '/ui-assets/react.production.min.js' not in text and '/ui-assets/react-dom.production.min.js' not in text
    if not (initial or already):
        raise SystemExit('Unexpected live HTML. No files changed.')
    js = bundle.read_text()
    if 'ArbResults' not in js or 'ArbFilterPicker' not in js or 'ArbFrontendVersion' not in js or len(js) < 50000 or '</script' in js.lower():
        raise SystemExit('Unexpected bundle contents; no files changed.')
    (ROOT / 'static/opportunities.js').write_text(js)
    if initial:
        html_path.write_text(text.replace(legacy, modern, 1))
    print('V71 React frontend activated locally. Test before committing or deploying.')

if __name__ == '__main__':
    main()
