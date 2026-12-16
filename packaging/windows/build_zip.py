"""Build the portable Windows ZIP for the manager Gmail test.

Runs on Linux or Windows with network access to conda-forge and PyPI:

    python packaging/windows/build_zip.py [--output dist] [--cache build/windows-cache]

The ZIP contains the bundled Windows CPython (conda-forge, pinned in runtime-lock.json),
the Windows wheels of the runtime dependencies, this project, the launcher
"goco invoice.exe", the manager template with placeholders and a short guide.
It never contains a private configuration, an OAuth client file, tokens or documents.
"""

import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PACKAGE = 'Rechnungsabruf'
ZIP_NAME = 'goco_invoice_collector.zip'
LAUNCHER = 'goco invoice.exe'
# Runtime dependencies, pinned by requirements-lock.txt (test-only packages are left out).
RUNTIME = ['certifi', 'cffi', 'charset-normalizer', 'cryptography', 'defusedxml', 'google-auth',
           'google-auth-oauthlib', 'idna', 'jaraco.classes', 'jaraco.context', 'jaraco.functools',
           'keyring', 'pypdf', 'more-itertools', 'oauthlib', 'pyasn1', 'pyasn1_modules', 'pycparser',
           'pywin32-ctypes', 'requests', 'requests-oauthlib', 'tzdata', 'urllib3', 'textual', 'rich', 'markdown-it-py', 'mdit-py-plugins', 'platformdirs', 'typing-extensions', 'linkify-it-py', 'mdurl', 'Pygments']
FORBIDDEN_NAMES = ('oauth-client', 'token', 'credentials', 'client_secret')
WHEEL_TARGET = ['--platform', 'win_amd64', '--python-version', '3.12', '--implementation', 'cp',
                '--abi', 'cp312', '--only-binary=:all:']


def run(*command, **options):
    print('+', ' '.join(map(str, command)), flush=True)
    subprocess.run(list(map(str, command)), check=True, **options)


def fetch(url, target, sha256):
    if not (target.exists() and hashlib.sha256(target.read_bytes()).hexdigest() == sha256):
        print('download', url, flush=True)
        with urllib.request.urlopen(url, timeout=300) as response:
            target.write_bytes(response.read())
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    if digest != sha256:
        raise SystemExit(f'checksum mismatch for {target.name}')
    return target


def extract_conda(archive, prefix):
    import zstandard
    with zipfile.ZipFile(archive) as outer:
        inner = next(name for name in outer.namelist() if name.startswith('pkg-') and name.endswith('.tar.zst'))
        data = zstandard.ZstdDecompressor().stream_reader(io.BytesIO(outer.read(inner))).read()
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        tar.extractall(prefix, filter='data')


def runtime(cache, prefix):
    lock = json.loads((HERE / 'runtime-lock.json').read_text())
    for package in lock['packages']:
        archive = fetch(f"{lock['channel']}/{package['subdir']}/{package['fn']}", cache / package['fn'], package['sha256'])
        extract_conda(archive, prefix)
    for folder in ('conda-meta', 'include', 'libs', 'Tools', 'Lib/test', 'Lib/idlelib', 'Lib/tkinter',
                   'Lib/turtledemo', 'Lib/ensurepip', 'Scripts'):
        shutil.rmtree(prefix / folder, ignore_errors=True)
    if not (prefix / 'python.exe').is_file():
        raise SystemExit('python.exe missing from runtime')


def site_packages(cache, prefix):
    target = prefix / 'Lib' / 'site-packages'
    pins = {}
    for line in (ROOT / 'requirements-lock.txt').read_text().splitlines():
        name, _, version = line.strip().partition('==')
        pins[name.casefold().replace('_', '-').replace('.', '-')] = f'{name}=={version}'
    requirements = [pins[name.casefold().replace('_', '-').replace('.', '-')] for name in RUNTIME]
    wheels = cache / 'wheels'
    wheels.mkdir(parents=True, exist_ok=True)
    run(sys.executable, '-m', 'pip', 'wheel', '--no-deps', '--no-build-isolation', '-w', wheels, ROOT)
    project = max(wheels.glob('goco_autoinvoices-*.whl'), key=lambda path: path.stat().st_mtime)
    offline = ['--no-index', '--find-links', wheels, '--find-links', cache / 'pip-download']
    run(sys.executable, '-m', 'pip', 'install', '--quiet', '--no-compile', '--target', target,
        *WHEEL_TARGET, *offline, '--no-deps', *requirements, project)
    check_dependencies(target)


# pip evaluates environment markers for the build machine, so check them for Windows here.
WINDOWS = {'sys_platform': 'win32', 'platform_system': 'Windows', 'os_name': 'nt', 'python_version': '3.12',
           'python_full_version': '3.12.16', 'implementation_name': 'cpython', 'platform_machine': 'AMD64',
           'platform_python_implementation': 'CPython', 'extra': ''}


def check_dependencies(target):
    from email.parser import Parser
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    installed, required = {}, []
    for metadata in target.glob('*.dist-info/METADATA'):
        message = Parser().parsestr(metadata.read_text(encoding='utf-8'))
        installed[canonicalize_name(message['Name'])] = message['Version']
        required += [(message['Name'], Requirement(line)) for line in message.get_all('Requires-Dist') or []]
    missing = [f'{owner}: {requirement}' for owner, requirement in required
               if (requirement.marker is None or requirement.marker.evaluate(WINDOWS))
               and (canonicalize_name(requirement.name) not in installed
                    or not requirement.specifier.contains(installed[canonicalize_name(requirement.name)], prereleases=True))]
    if missing:
        raise SystemExit('missing Windows dependencies: ' + '; '.join(missing))
    print('dependencies complete for Windows:', len(installed), 'distributions')


def download_wheels(cache):
    pins = [line.strip() for line in (ROOT / 'requirements-lock.txt').read_text().splitlines()
            if line.strip().partition('==')[0].casefold().replace('_', '-').replace('.', '-')
            in {name.casefold().replace('_', '-').replace('.', '-') for name in RUNTIME}]
    run(sys.executable, '-m', 'pip', 'download', '--quiet', '--no-deps', *WHEEL_TARGET,
        '-d', cache / 'pip-download', '--cache-dir', cache / 'pip', *pins)


def launcher(target):
    run(sys.executable, '-m', 'ziglang', 'cc', '-target', 'x86_64-windows-gnu', '-O2', '-municode',
        HERE / 'launcher.c', '-o', target, '-luser32')
    for leftover in target.parent.glob(target.stem + '.pdb'):
        leftover.unlink()


def manager_config(target):
    data = json.loads((ROOT / 'config' / 'manager.example.json').read_text(encoding='utf-8'))
    data['storage_root'] = '../Belege'
    data['state_dir'] = '../Daten'
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    sys.path.insert(0, str(ROOT / 'src'))
    from goco.models.accounts.config import load_config
    config = load_config(target)
    if len(config.accounts) != len(data['accounts']) or config.mailboxes[0]['address'] != 'manager@example.test':
        raise SystemExit('manager template must contain the configured catalog and placeholder mailbox')


def check_contents(folder, forbidden_texts):
    for path in folder.rglob('*'):
        relative = path.relative_to(folder).as_posix()
        if relative.startswith('runtime/'):
            continue
        if path.is_file() and any(word in path.name.casefold() for word in FORBIDDEN_NAMES):
            raise SystemExit(f'refusing to package {relative}')
        if path.is_file() and path.suffix in ('.json', '.txt', '.py', '.md'):
            text = path.read_text(encoding='utf-8', errors='ignore')
            for word in forbidden_texts:
                if word and word.casefold() in text.casefold():
                    raise SystemExit(f'{relative} contains private text {word!r}')
    for name in ('Belege', 'Daten'):
        if (folder / name).exists():
            raise SystemExit(f'{name} must not be packaged')


def platform_inputs(folder, target):
    """Record which pinned inputs built this runtime; build_release.py --refresh-runtimes checks it."""
    sys.path.insert(0, str(ROOT / 'packaging'))
    from release_common import json_bytes, platform_inputs as current
    (folder / 'PLATFORM-INPUTS.json').write_bytes(json_bytes(dict(current(target), target=target)))


def build(output, cache, forbidden_texts):
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / PACKAGE
        (folder / 'Konfiguration').mkdir(parents=True)
        runtime(cache, folder / 'runtime')
        download_wheels(cache)
        site_packages(cache, folder / 'runtime')
        launcher(folder / LAUNCHER)
        manager_config(folder / 'Konfiguration' / 'config.json')
        shutil.copy(HERE / 'ANLEITUNG.txt', folder / 'ANLEITUNG.txt')
        platform_inputs(folder, 'windows')
        check_contents(folder, forbidden_texts)
        output.mkdir(parents=True, exist_ok=True)
        archive = output / ZIP_NAME
        archive.unlink(missing_ok=True)
        with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zip_file:
            for path in sorted(folder.rglob('*')):
                if path.is_file():
                    zip_file.write(path, path.relative_to(folder.parent).as_posix())
    print('built', archive, archive.stat().st_size, 'bytes')
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', type=Path, default=ROOT / 'build' / 'platform-inputs')
    parser.add_argument('--cache', type=Path, default=ROOT / 'build' / 'windows-cache')
    parser.add_argument('--forbid', action='append', default=[],
                        help='text that must not appear in packaged files, for example a private address')
    args = parser.parse_args()
    build(args.output.resolve(), args.cache.resolve(), args.forbid)


if __name__ == '__main__':
    main()
