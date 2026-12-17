"""Build the portable macOS ZIP (Apple silicon, arm64) for the manager Gmail test.

Runs on Linux, macOS or Windows with network access to conda-forge and PyPI:

    python packaging/macos/build_zip.py [--config <manager config.json>]
        [--output build/platform-inputs] [--cache build/macos-cache] [--forbid TEXT ...]

Without --config the first-start template config/manager.example.json is used, as in the
Windows build. The shared release builder replaces the configuration anyway.

The ZIP contains the bundled osx-arm64 CPython (conda-forge, pinned in runtime-lock.json,
unpacked unchanged so the code signatures of its binaries stay valid), the macOS arm64
wheels of the runtime dependencies, this project, the starter "Rechnungsabruf starten.command",
the filled manager configuration and a short German guide. It never contains an OAuth
client file, tokens, documents or index data.
"""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import stat
import struct
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PACKAGE = 'Rechnungsabruf'
ZIP_NAME = 'goco_invoice_collector_macos_arm64.zip'
STARTER = 'Rechnungsabruf starten.command'
PYTHON = 'bin/python3.12'
SITE = 'lib/python3.12/site-packages'


def _windows_build():
    """Shared download, unpack and pin helpers of the Windows build."""
    spec = importlib.util.spec_from_file_location('goco_windows_build', ROOT / 'packaging' / 'windows' / 'build_zip.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


WINDOWS = _windows_build()
run, fetch, extract_conda = WINDOWS.run, WINDOWS.fetch, WINDOWS.extract_conda
# keyring needs pywin32-ctypes only on Windows; on macOS it talks to the Security framework via ctypes.
RUNTIME = [name for name in WINDOWS.RUNTIME if name != 'pywin32-ctypes']
WHEEL_TARGET = ['--platform', 'macosx_11_0_arm64', '--python-version', '3.12', '--implementation', 'cp',
                '--abi', 'cp312', '--only-binary=:all:']
MAC = {'sys_platform': 'darwin', 'platform_system': 'Darwin', 'os_name': 'posix', 'python_version': '3.12',
       'python_full_version': '3.12.16', 'implementation_name': 'cpython', 'platform_machine': 'arm64',
       'platform_python_implementation': 'CPython', 'extra': ''}

# Parts of the conda runtime the collection never uses.
DROP = ('conda-meta', 'include', 'man', 'share', 'ssl/misc', 'Library', 'lib/pkgconfig', 'lib/python3.12/test',
        'lib/python3.12/idlelib', 'lib/python3.12/tkinter', 'lib/python3.12/turtledemo',
        'lib/python3.12/ensurepip', 'lib/python3.12/lib2to3', 'lib/python3.12/config-3.12-darwin',
        # Stable-ABI shim nothing links; it names libpython by an absolute build path.
        'lib/libpython3.dylib')
# Extension modules for Tk, curses and readline (left out) and CPython's own test modules.
DROP_MODULES = ('_tkinter', '_curses', '_curses_panel', 'readline', '_test', '_ctypes_test', '_xx', 'xx')
KEEP_BIN = ('python3.12', 'python3')


def runtime(cache, prefix):
    lock = json.loads((HERE / 'runtime-lock.json').read_text())
    for package in lock['packages']:
        archive = fetch(f"{lock['channel']}/{package['subdir']}/{package['fn']}", cache / package['fn'], package['sha256'])
        extract_conda(archive, prefix)
    for folder in DROP:
        target = prefix / folder
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        elif target.exists() or target.is_symlink():
            target.unlink()
    for path in (prefix / 'bin').iterdir():
        if path.name not in KEEP_BIN:
            path.unlink()
    for path in prefix.glob('lib/*.a'):
        path.unlink()
    for path in prefix.glob('lib/python3.12/lib-dynload/*.so'):
        if path.name.split('.')[0].startswith(DROP_MODULES):
            path.unlink()
    if not (prefix / PYTHON).is_file():
        raise SystemExit(f'{PYTHON} missing from runtime')


def download_wheels(cache):
    names = {_key(name) for name in RUNTIME}
    pins = [line.strip() for line in (ROOT / 'requirements-lock.txt').read_text().splitlines()
            if _key(line.strip().partition('==')[0]) in names]
    run(sys.executable, '-m', 'pip', 'download', '--quiet', '--no-deps', *WHEEL_TARGET,
        '-d', cache / 'pip-download', '--cache-dir', cache / 'pip', *pins)
    return pins


def _key(name):
    return name.casefold().replace('_', '-').replace('.', '-')


def site_packages(cache, prefix, pins):
    target = prefix / SITE
    wheels = cache / 'wheels'
    wheels.mkdir(parents=True, exist_ok=True)
    run(sys.executable, '-m', 'pip', 'wheel', '--no-deps', '--no-build-isolation', '-w', wheels, ROOT)
    project = max(wheels.glob('goco_autoinvoices-*.whl'), key=lambda path: path.stat().st_mtime)
    offline = ['--no-index', '--find-links', wheels, '--find-links', cache / 'pip-download']
    run(sys.executable, '-m', 'pip', 'install', '--quiet', '--no-compile', '--target', target,
        *WHEEL_TARGET, *offline, '--no-deps', *pins, project)
    shutil.rmtree(target / 'bin', ignore_errors=True)
    check_dependencies(target)


def check_dependencies(target):
    """pip evaluates environment markers for the build machine, so check them for macOS here."""
    from email.parser import Parser
    from packaging.requirements import Requirement
    from packaging.utils import canonicalize_name
    installed, required = {}, []
    for metadata in target.glob('*.dist-info/METADATA'):
        message = Parser().parsestr(metadata.read_text(encoding='utf-8'))
        installed[canonicalize_name(message['Name'])] = message['Version']
        required += [(message['Name'], Requirement(line)) for line in message.get_all('Requires-Dist') or []]
    missing = [f'{owner}: {requirement}' for owner, requirement in required
               if (requirement.marker is None or requirement.marker.evaluate(MAC))
               and (canonicalize_name(requirement.name) not in installed
                    or not requirement.specifier.contains(installed[canonicalize_name(requirement.name)], prereleases=True))]
    if missing:
        raise SystemExit('missing macOS dependencies: ' + '; '.join(missing))
    print('dependencies complete for macOS arm64:', len(installed), 'distributions')


# Mach-O checks: every binary must run natively on Apple silicon, carry a code signature
# (arm64 refuses unsigned code) and load libraries only relative to itself or from macOS.

MH_MAGIC_64, FAT_MAGIC, FAT_MAGIC_64 = 0xfeedfacf, 0xcafebabe, 0xcafebabf
CPU_ARM64 = 0x0100000c
LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB, LC_REEXPORT_DYLIB, LC_RPATH, LC_CODE_SIGNATURE = (
    0xc, 0x80000018, 0x8000001f, 0x8000001c, 0x1d)
SYSTEM_PREFIXES = ('/usr/lib/', '/System/Library/')


def _slices(data):
    magic = struct.unpack('>I', data[:4])[0]
    if magic in (FAT_MAGIC, FAT_MAGIC_64):
        count = struct.unpack('>I', data[4:8])[0]
        size = 20 if magic == FAT_MAGIC else 32
        for index in range(count):
            entry = data[8 + index * size:8 + (index + 1) * size]
            if magic == FAT_MAGIC:
                cpu, _, offset, length, _ = struct.unpack('>iiIII', entry)
            else:
                cpu, _, offset, length, _, _ = struct.unpack('>iiQQII', entry)
            yield cpu & 0xffffffff, data[offset:offset + length]
    elif struct.unpack('<I', data[:4])[0] == MH_MAGIC_64:
        yield struct.unpack('<i', data[4:8])[0] & 0xffffffff, data


def _string(command, offset_at):
    offset = struct.unpack('<I', command[offset_at:offset_at + 4])[0]
    return command[offset:].split(b'\0', 1)[0].decode()


def macho_report(data):
    """(arm64 present, signed, loaded libraries, rpaths) of the arm64 slice, or None if not Mach-O."""
    if len(data) < 32:
        return None
    slices = dict(_slices(data))
    if not slices:
        return None
    body = slices.get(CPU_ARM64)
    if body is None:
        return False, False, [], []
    count = struct.unpack('<I', body[16:20])[0]
    offset, signed, libraries, rpaths = 32, False, [], []
    for _ in range(count):
        kind, size = struct.unpack('<II', body[offset:offset + 8])
        command = body[offset:offset + size]
        if kind == LC_CODE_SIGNATURE:
            signed = True
        elif kind in (LC_LOAD_DYLIB, LC_LOAD_WEAK_DYLIB, LC_REEXPORT_DYLIB):
            libraries.append(_string(command, 8))
        elif kind == LC_RPATH:
            rpaths.append(_string(command, 8))
        offset += size
    return True, signed, libraries, rpaths


def check_binaries(prefix):
    problems, checked = [], 0
    for path in sorted(prefix.rglob('*')):
        if path.is_symlink() or not path.is_file():
            continue
        with path.open('rb') as file:
            head = file.read(4)
        if head not in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf'):
            continue
        report = macho_report(path.read_bytes())
        if report is None:
            continue
        checked += 1
        relative = path.relative_to(prefix).as_posix()
        arm64, signed, libraries, rpaths = report
        if not arm64:
            problems.append(f'{relative}: no arm64 code')
            continue
        if not signed:
            problems.append(f'{relative}: no code signature')
        for library in libraries:
            if not library.startswith(('@rpath/', '@loader_path/', '@executable_path/', *SYSTEM_PREFIXES)):
                problems.append(f'{relative}: absolute library {library}')
            elif library.startswith('@rpath/') and not any(
                    (path.parent / rpath.replace('@loader_path', '.') / library[len('@rpath/'):]).exists()
                    for rpath in rpaths if rpath.startswith('@loader_path')):
                problems.append(f'{relative}: {library} not found in the package')
            elif library.startswith('@loader_path/') and not (path.parent / library[len('@loader_path/'):]).exists():
                problems.append(f'{relative}: {library} not found in the package')
        for rpath in rpaths:
            if not rpath.startswith(('@loader_path', '@executable_path')):
                problems.append(f'{relative}: absolute rpath {rpath}')
    if problems:
        raise SystemExit('macOS binaries not portable:\n  ' + '\n  '.join(problems))
    if not checked:
        raise SystemExit('no Mach-O binaries found in runtime')
    print('Mach-O check: arm64, signed, relative libraries:', checked, 'files')


def manager_config(source, target):
    """Copy the filled manager configuration unchanged after checking it against the template."""
    sys.path.insert(0, str(ROOT / 'src'))
    from goco.models.accounts.config import load_config
    data = json.loads(source.read_text(encoding='utf-8'))
    template = json.loads((ROOT / 'config' / 'manager.example.json').read_text(encoding='utf-8'))
    config = load_config(source)
    errors = []
    if data.get('storage_root') != '../Belege' or data.get('state_dir') != '../Daten':
        errors.append('storage_root/state_dir must be ../Belege and ../Daten')
    for mailbox in data['mailboxes']:
        if mailbox['oauth_client_file'] != 'oauth-client.json':
            errors.append('oauth_client_file must be oauth-client.json')
        if mailbox['address'].casefold().endswith('example.test') and not data.get('persistent_profile'):
            errors.append('mailbox address is still the placeholder')
    if not data.get('persistent_profile') and any(owner['display_name'] == 'MANAGER_NAME' for owner in data['owners']):
        errors.append('owner display_name is still the placeholder')
    if [account['id'] for account in data['accounts']] != [account['id'] for account in template['accounts']]:
        errors.append('vendor list differs from config/manager.example.json')
    if not config.mailboxes or not config.accounts:
        errors.append('no mailbox or vendor configured')
    if errors:
        raise SystemExit(f'{source}: ' + '; '.join(errors))
    shutil.copyfile(source, target)
    print('manager configuration:', data['mailboxes'][0]['address'], len(config.accounts), 'vendors')


FORBIDDEN_FILES = ('oauth-client', 'client_secret', 'token', 'credentials')
SECRET_TEXTS = ('googleusercontent.com', 'GOCSPX-', 'refresh_token', 'client_secret')


def check_contents(folder, forbidden_texts):
    """No OAuth client, token, document, index or private text may be packaged."""
    goco = folder / 'runtime' / SITE / 'goco'
    for path in folder.rglob('*'):
        relative = path.relative_to(folder).as_posix()
        own = not relative.startswith('runtime/') or path.is_relative_to(goco)
        name = path.name.casefold()
        if path.is_file() and own and any(word in name for word in FORBIDDEN_FILES):
            raise SystemExit(f'refusing to package {relative}')
        if path.is_file() and (name.endswith(('.pdf', '.sqlite3', '.sqlite', '.lock')) or name == 'writer.lock'):
            raise SystemExit(f'refusing to package {relative}')
        if path.is_file() and own and path.suffix in ('.json', '.txt', '.py', '.md', '.command'):
            text = path.read_text(encoding='utf-8', errors='ignore')
            # OAuth client and token fields can only leak through JSON files.
            secrets = SECRET_TEXTS if path.suffix == '.json' and not path.is_relative_to(goco) else ()
            for word in (*forbidden_texts, *secrets):
                if word and word.casefold() in text.casefold():
                    raise SystemExit(f'{relative} contains private text {word!r}')
    for name in ('Belege', 'Daten'):
        if (folder / name).exists():
            raise SystemExit(f'{name} must not be packaged')


def write_zip(folder, archive):
    """ZIP with Unix modes and symlinks, as Finder's Archive Utility restores them."""
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as zip_file:
        for path in sorted(folder.rglob('*')):
            name = path.relative_to(folder.parent).as_posix()
            if path.is_symlink():
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (stat.S_IFLNK | 0o755) << 16
                zip_file.writestr(info, os.readlink(path))
            elif path.is_dir():
                info = zipfile.ZipInfo(name + '/', date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (stat.S_IFDIR | 0o755) << 16 | 0x10
                zip_file.writestr(info, b'')
            else:
                info = zipfile.ZipInfo.from_file(path, name)
                info.create_system = 3
                # Windows does not retain Unix execute bits from extracted conda files.
                # The validated Mach-O binaries and starter must still be executable in the ZIP.
                with path.open('rb') as source:
                    magic = source.read(4)
                executable = magic in (b'\xcf\xfa\xed\xfe', b'\xca\xfe\xba\xbe', b'\xca\xfe\xba\xbf')
                mode = 0o755 if path.stat().st_mode & 0o111 or executable or path.suffix == '.command' else 0o644
                info.external_attr = (stat.S_IFREG | mode) << 16
                info.compress_type = zipfile.ZIP_DEFLATED
                with path.open('rb') as source, zip_file.open(info, 'w') as target:
                    shutil.copyfileobj(source, target, 1024 * 1024)


def build(config, output, cache, forbidden_texts):
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary) / PACKAGE
        (folder / 'Konfiguration').mkdir(parents=True)
        runtime(cache, folder / 'runtime')
        pins = download_wheels(cache)
        site_packages(cache, folder / 'runtime', pins)
        check_binaries(folder / 'runtime')
        starter = folder / STARTER
        starter.write_bytes((HERE / 'starter.command').read_bytes().replace(b'\r\n', b'\n'))
        starter.chmod(0o755)
        if config is None:
            config = Path(temporary) / 'manager-template.json'
            template = json.loads((ROOT / 'config' / 'manager.example.json').read_text(encoding='utf-8'))
            template.update(storage_root='../Belege', state_dir='../Daten')
            config.write_text(json.dumps(template, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
        manager_config(config, folder / 'Konfiguration' / 'config.json')
        # A byte order mark lets TextEdit recognise UTF-8 for sure.
        guide = (HERE / 'ANLEITUNG.txt').read_text(encoding='utf-8').replace('\r\n', '\n')
        (folder / 'ANLEITUNG.txt').write_text(guide, encoding='utf-8-sig')
        WINDOWS.platform_inputs(folder, 'macos-arm64')
        check_contents(folder, forbidden_texts)
        output.mkdir(parents=True, exist_ok=True)
        archive = output / ZIP_NAME
        archive.unlink(missing_ok=True)
        write_zip(folder, archive)
    print('built', archive, archive.stat().st_size, 'bytes')
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--config', type=Path, help='manager configuration (default: first-start template)')
    parser.add_argument('--output', type=Path, default=ROOT / 'build' / 'platform-inputs')
    parser.add_argument('--cache', type=Path, default=ROOT / 'build' / 'macos-cache')
    parser.add_argument('--forbid', action='append', default=[],
                        help='text that must not appear in packaged files, for example a private address')
    args = parser.parse_args()
    build(args.config and args.config.resolve(), args.output.resolve(), args.cache.resolve(), args.forbid)


if __name__ == '__main__':
    main()
