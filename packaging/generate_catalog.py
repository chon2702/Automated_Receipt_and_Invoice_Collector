"""Generate or check the manager template and README coverage table from the vendor catalog."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from goco.models.vendors.generated import manager_template, render_coverage

START = '<!-- vendor-catalog:start -->'
END = '<!-- vendor-catalog:end -->'

def expected_files(root):
    readme = root / 'README.md'
    text = readme.read_text(encoding='utf-8')
    if text.count(START) != 1 or text.count(END) != 1:
        raise ValueError('README must contain one vendor-catalog marker pair')
    before, tail = text.split(START, 1)
    _, after = tail.split(END, 1)
    result = before + START + chr(10) + chr(10) + render_coverage().rstrip() + chr(10) + chr(10) + END + after
    template = json.dumps(manager_template(), ensure_ascii=False, indent=2) + chr(10)
    return {root / 'config/manager.example.json': template, readme: result}

def check(root=ROOT, write=False):
    stale = []
    for path, content in expected_files(Path(root)).items():
        actual = path.read_text(encoding='utf-8') if path.exists() else ''
        if actual != content:
            if write:
                path.write_text(content, encoding='utf-8')
                print('Generated:', path.name)
            else:
                stale.append(path)
                print('Stale generated file:', path)
    return not stale

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--root', type=Path, default=ROOT)
    args = parser.parse_args()
    raise SystemExit(0 if check(args.root, write=not args.check) else 1)

if __name__ == '__main__':
    main()
