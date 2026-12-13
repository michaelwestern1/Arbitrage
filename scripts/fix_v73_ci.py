"""Synchronize diagnostic metadata with the dashboard version, without replacing the active bundle."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    path = ROOT / 'static/index.html'
    original = path.read_text()
    if '<title>ArbCanada V73</title>' not in original:
        raise SystemExit('Expected V73 dashboard; no files changed.')
    replacements = [
        ("function diagnosticReportText(research,kind)",
         "function dashboardVersion(){return document.title.match(/^ArbCanada V(\\d+)$/)?.[1]||'unknown'}\nfunction diagnosticReportText(research,kind)"),
        ("version:'71',kind", "version:dashboardVersion(),kind"),
        ("'arbcanada-v71-diagnostics.json'", "'arbcanada-v'+dashboardVersion()+'-diagnostics.json'"),
    ]
    if all(new in original for _, new in replacements):
        print('V73 diagnostic metadata already fixed.')
        return
    if any(original.count(old) != 1 or new in original for old, new in replacements):
        raise SystemExit('Unexpected diagnostic code; no files changed.')
    updated = original
    for old, new in replacements:
        updated = updated.replace(old, new, 1)
    temp = path.with_suffix('.html.tmp')
    temp.write_text(updated)
    temp.replace(path)
    print('V73 diagnostic version and filenames fixed. Existing frontend bundle unchanged.')


if __name__ == '__main__':
    main()
