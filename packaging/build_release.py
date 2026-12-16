"""Build versioned Windows and Apple-silicon releases from pinned runtime bundles."""
import argparse
import base64
from contextlib import contextmanager
import csv
import datetime
from email.parser import Parser
import hashlib
import io
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

from generate_catalog import check as check_generated_catalog

from release_common import (ROOT, ARTIFACTS, BUILD_ID, MANIFEST, PLATFORM_INPUTS, RELEASE_FILES, RELEASE_SCHEMA, Entry,
                            canonical_text, field, identity, inside, is_source_input, json_bytes,
                            load_json, manifest, platform_inputs, read_entries, sha256, verify_archive,
                            verify_release, write_zip)

TARGETS = {
    'windows': (ARTIFACTS['windows'], 'runtime/Lib/site-packages/'),
    'macos-arm64': (ARTIFACTS['macos-arm64'], 'runtime/lib/python3.12/site-packages/'),
}
LOCK = ROOT/'packaging/runtime-bundles.lock.json'
LOCK_SCHEMA = 2
LAUNCHER = 'launcher/goco invoice.exe'
# Command-line entry next to the starter: the same bundled Python, always on the user's own profile.
WINDOWS_CLI = ('@echo off\r\n'
               'rem goco-Befehle, z. B.: goco.cmd drive set-folder "<Ordnerlink>" oder goco.cmd export-period 2026-10\r\n'
               'if /i "%~1"=="--version" goto run\r\n'
               'if /i "%~1"=="--help" goto run\r\n'
               'if not exist "%LOCALAPPDATA%\\goco_invoice_collector\\config.json" (\r\n'
               '  echo Noch nicht eingerichtet: Bitte zuerst "goco invoice.exe" starten und das Gmail-Postfach eingeben.\r\n'
               '  exit /b 2\r\n'
               ')\r\n'
               ':run\r\n'
               '"%~dp0runtime\\python.exe" -I -X utf8 -m goco --config "%LOCALAPPDATA%\\goco_invoice_collector\\config.json" %*\r\n'
               'exit /b %ERRORLEVEL%\r\n').encode('ascii')
# Where the sources came from. Varies with Git state, so it stays outside the ZIPs, release.json,
# SHA256SUMS.txt and the build ID.
PROVENANCE = 'provenance.json'
# Staging names of this builder; cleanup removes nothing else.
STAGE_PREFIX = '.goco-release-stage-'
PENDING_PREFIX = '.goco-release-pending-'
LOCK_FILE = '.release-build.lock'
# Environment markers of the target platforms; pip on the build machine cannot evaluate them.
ENVIRONMENTS = {
    'windows': {'sys_platform': 'win32', 'platform_system': 'Windows', 'os_name': 'nt',
                'platform_machine': 'AMD64'},
    'macos-arm64': {'sys_platform': 'darwin', 'platform_system': 'Darwin', 'os_name': 'posix',
                    'platform_machine': 'arm64'},
}
COMMON_ENVIRONMENT = {'python_version': '3.12', 'python_full_version': '3.12.16',
                      'implementation_name': 'cpython', 'platform_python_implementation': 'CPython',
                      'extra': ''}

def key(name):
    from packaging.utils import canonicalize_name
    return canonicalize_name(name)

def requirement_pins():
    pins = {}
    for line in (ROOT/'requirements-lock.txt').read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if '==' in line and not line.startswith('#'):
            name, version = line.split('==', 1)
            pins[key(name)] = version
    return pins

MH_MAGIC_64, FAT_MAGIC, FAT_MAGIC_64, CPU_ARM64 = 0xfeedfacf, 0xcafebabe, 0xcafebabf, 0x0100000c
MACH_HEADER_64 = 32        # bytes of a complete 64-bit Mach-O header
CPU_SUBTYPE_MASK, CPU_SUBTYPE_ARM64E = 0x00ffffff, 2  # arm64e code does not run as a normal app

def thin_arm64(data):
    """A complete 64-bit Mach-O header for plain arm64 (not arm64e)."""
    return (len(data) >= MACH_HEADER_64 and int.from_bytes(data[:4], 'little') == MH_MAGIC_64
            and int.from_bytes(data[4:8], 'little') == CPU_ARM64
            and int.from_bytes(data[8:12], 'little') & CPU_SUBTYPE_MASK != CPU_SUBTYPE_ARM64E)

def macho_has_arm64(data):
    """True for a plain arm64 Mach-O file or a universal file with a valid plain arm64 slice."""
    if int.from_bytes(data[:4], 'little') == MH_MAGIC_64:
        return thin_arm64(data)
    magic = int.from_bytes(data[:4], 'big') if len(data) >= 8 else None
    if magic not in (FAT_MAGIC, FAT_MAGIC_64):
        return False
    count = int.from_bytes(data[4:8], 'big')
    size = 20 if magic == FAT_MAGIC else 32
    if count > 64 or 8 + count*size > len(data):
        return False
    for index in range(count):
        offset = 8 + index*size
        if int.from_bytes(data[offset:offset+4], 'big') != CPU_ARM64:
            continue
        width = 4 if size == 20 else 8
        start = int.from_bytes(data[offset+8:offset+8+width], 'big')
        length = int.from_bytes(data[offset+8+width:offset+8+2*width], 'big')
        if start + length <= len(data) and thin_arm64(data[start:start+length]):
            return True
    return False

def check_runtime(entries, target):
    """The runtime must hold exactly the pinned versions and satisfy every dependency."""
    from packaging.requirements import Requirement
    site = TARGETS[target][1]
    installed, requires = {}, []
    for name, entry in entries.items():
        if name.startswith(site) and name.endswith('.dist-info/METADATA'):
            message = Parser().parsestr(entry.data.decode('utf-8'))
            if not message['Name'] or not message['Version']:
                raise ValueError(f'{target}: {name} has no Name or Version')
            name_key = key(message['Name'])
            if name_key in installed:
                raise ValueError(f'{target}: Duplicate distribution metadata for {message["Name"]}')
            installed[name_key] = message['Version']
            requires += [(message['Name'], line) for line in message.get_all('Requires-Dist') or []]
    pins = requirement_pins()
    for name, version in sorted(installed.items()):
        if pins.get(name) != version:
            raise ValueError(f'{target}: runtime contains {name} {version}, requirements-lock.txt pins '
                             f'{pins.get(name) or "nothing"}')
    project = tomllib.loads((ROOT/'pyproject.toml').read_text(encoding='utf-8'))['project']
    environment = dict(COMMON_ENVIRONMENT, **ENVIRONMENTS[target])
    for owner, line in [('pyproject.toml', line) for line in project['dependencies']] + requires:
        requirement = Requirement(line)
        if requirement.marker is not None and not requirement.marker.evaluate(environment):
            continue
        version = installed.get(key(requirement.name))
        if version is None or not requirement.specifier.contains(version, prereleases=True):
            raise ValueError(f'{target}: {owner} requires {requirement}, runtime has {version or "nothing"}')
    python = 'runtime/python.exe' if target == 'windows' else 'runtime/bin/python3.12'
    if python not in entries or entries[python].symlink:
        raise ValueError(f'{target}: runtime has no {python} file')
    if target == 'windows' and not entries[python].data.startswith(b'MZ'):
        raise ValueError('Windows runtime is not a PE executable')
    if target == 'macos-arm64':
        if not macho_has_arm64(entries[python].data):
            raise ValueError('Mac runtime python3.12 is not an arm64 Mach-O executable')
        if entries[python].mode != 0o755:
            raise ValueError('Mac runtime python3.12 is not executable')

def launcher_literals(source):
    """Wide string literals of launcher.c, decoded like a C compiler does."""
    text = canonical_text(source).decode('utf-8')
    literals = []
    for raw in re.findall(r'L"((?:[^"\\]|\\.)*)"', text):
        out, index = [], 0
        while index < len(raw):
            if raw[index] != '\\':
                out.append(raw[index])
                index += 1
            elif raw[index+1] == 'x':
                end = index + 2
                while end < len(raw) and raw[end] in '0123456789abcdefABCDEF':
                    end += 1
                out.append(chr(int(raw[index+2:end], 16)))
                index = end
            else:
                out.append({'n': chr(10), 't': chr(9), '0': chr(0)}.get(raw[index+1], raw[index+1]))
                index += 2
        literals.append(''.join(out))
    return literals

def check_launcher(binary, source):
    """Cheap consistency check: every text and command literal of launcher.c is in the binary."""
    if not binary.startswith(b'MZ'):
        raise ValueError('Windows launcher is not a PE executable')
    missing = [literal for literal in launcher_literals(source) if literal.encode('utf-16-le') not in binary]
    if missing:
        raise ValueError('Windows launcher binary does not match launcher.c: '+repr(missing[0]))

def runtime_entries(source, target):
    site = TARGETS[target][1]
    result = {}
    for name, entry in read_entries(source).items():
        if not name.startswith('Rechnungsabruf/'):
            continue
        relative = name.removeprefix('Rechnungsabruf/')
        if relative == 'goco invoice.exe' and target == 'windows':
            result[LAUNCHER] = Entry(entry.data, 0o755)
            continue
        if not relative.startswith('runtime/') or '__pycache__' in Path(relative).parts or relative.endswith('.pyc'):
            continue
        if relative.startswith(site+'goco/') or relative.startswith(site+'goco_autoinvoices-'):
            continue
        if relative.startswith((site+'bin/', site+'Scripts/')):
            continue
        if relative.endswith(('.pdf', '.sqlite3', '/oauth-client.json', '/direct_url.json')):
            continue
        mode = 0o755 if entry.mode & 0o111 or relative.endswith('.exe') else 0o644
        result[relative] = Entry(entry.data, mode, entry.symlink)
    check_runtime(result, target)
    if target == 'windows':
        if LAUNCHER not in result:
            raise ValueError('Windows input has no goco invoice.exe')
        check_launcher(result[LAUNCHER].data, (ROOT/'packaging/windows/launcher.c').read_bytes())
    return result

def check_provenance(source, target):
    """A refreshed runtime must come from a platform build of the current pinned inputs."""
    entries = read_entries(source)
    if PLATFORM_INPUTS not in entries:
        raise ValueError(f'{source.name} has no {PLATFORM_INPUTS}. Refresh only from ZIPs built by '
                         'packaging/<platform>/build_zip.py.')
    recorded = load_json(entries[PLATFORM_INPUTS].data, f'{source.name}: {PLATFORM_INPUTS}')
    expected = dict(platform_inputs(target), target=target)
    for field, value in expected.items():
        if recorded.get(field) != value:
            raise ValueError(f'{source.name}: {field} differs from the current sources. '
                             'Rebuild the platform input before refreshing.')

def load_lock():
    """The runtime lock, with every field checked; bundle names must be <target>-runtime-<hash>.zip."""
    lock = load_json(LOCK.read_bytes(), LOCK.name)
    if lock.get('schema_version') != LOCK_SCHEMA:
        raise ValueError('Runtime lock has an old schema. Refresh the runtimes from platform inputs.')
    targets = field(lock, 'targets', dict, LOCK.name)
    if set(targets) != set(TARGETS):
        raise ValueError(f'{LOCK.name} must pin exactly '+', '.join(sorted(TARGETS)))
    for target, record in targets.items():
        what = f'{LOCK.name} {target}'
        digest = field(record, 'sha256', str, what)
        field(record, 'size', int, what)
        names = ['runtime_lock_sha256'] + (['launcher_sha256', 'launcher_source_sha256'] if target == 'windows' else [])
        for name in names:
            field(record, name, str, what)
        if field(record, 'filename', str, what) != f'{target}-runtime-{digest[:16]}.zip':
            raise ValueError(f'{what}: filename must be {target}-runtime-{digest[:16]}.zip')
    return lock

def bootstrap(cache, inputs, refresh=False):
    """Restore the cache from existing ZIPs, or with refresh pin new runtime bundles.

    Nothing is replaced until every target passed its checks; earlier bundles stay in the cache
    because bundle file names contain their hash.
    """
    cache.mkdir(parents=True, exist_ok=True)
    # A refresh replaces the lock, so an unreadable earlier lock does not block it.
    existing = load_lock() if LOCK.exists() and not refresh else None
    if existing is None and not refresh:
        raise ValueError('No runtime lock yet. Build platform inputs and use --refresh-runtimes.')
    staged, records = [], {}
    try:
        for target, (filename, _) in TARGETS.items():
            source = inputs/filename
            if refresh:
                check_provenance(source, target)
            entries = runtime_entries(source, target)
            pending = cache/f'.{target}-runtime.pending.zip'
            staged.append(pending)
            write_zip(pending, entries)
            digest = sha256(pending.read_bytes())
            if refresh:
                record = dict(filename=f'{target}-runtime-{digest[:16]}.zip', sha256=digest,
                              size=pending.stat().st_size, **platform_inputs(target))
                if target == 'windows':
                    record['launcher_sha256'] = sha256(entries[LAUNCHER].data)
            else:
                record = existing['targets'][target]
                if record['sha256'] != digest:
                    raise ValueError(f'{target}: runtime in {source.name} differs from the pinned bundle. '
                                     'Check dependencies and use --refresh-runtimes deliberately.')
            records[target] = (pending, record)
        for target, (pending, record) in records.items():
            os.replace(pending, cache/record['filename'])
            print('Pinned runtime:' if refresh else 'Restored runtime:', target, record['sha256'])
        if refresh:
            temporary = LOCK.with_name('.'+LOCK.name+'.pending')
            temporary.write_bytes(json_bytes(dict(schema_version=LOCK_SCHEMA, targets={
                target: record for target, (_, record) in records.items()})))
            os.replace(temporary, LOCK)
    finally:
        for pending in staged:
            pending.unlink(missing_ok=True)
    return {target: record for target, (_, record) in records.items()}

def load_runtime(cache, target):
    lock = load_lock()['targets'][target]
    for field, value in platform_inputs(target).items():
        if lock.get(field) != value:
            name = 'launcher.c' if field.startswith('launcher') else 'runtime-lock.json'
            raise ValueError(f'{target}: {name} changed since the runtime bundle was pinned. Rebuild the '
                             'platform input and use --refresh-runtimes deliberately.')
    bundle = cache/lock['filename']
    if not bundle.is_file() or sha256(bundle.read_bytes()) != lock['sha256']:
        raise ValueError('Runtime cache missing or invalid. Run --bootstrap-runtimes using the existing release ZIPs.')
    entries = read_entries(bundle)
    check_runtime(entries, target)
    if target == 'windows':
        if LAUNCHER not in entries:
            raise ValueError('Windows runtime bundle has no launcher.')
        if sha256(entries[LAUNCHER].data) != lock['launcher_sha256']:
            raise ValueError('Windows launcher differs from the pinned launcher.')
        check_launcher(entries[LAUNCHER].data, (ROOT/'packaging/windows/launcher.c').read_bytes())
    return entries, lock['sha256']

def backup_runtimes(cache, destination):
    """Copy the pinned runtime bundles and the lock to a backup folder, checking every hash.

    Existing backup files are never replaced; the folder can be used later as --cache.
    """
    lock = load_lock()
    destination.mkdir(parents=True, exist_ok=True)
    files = {'runtime-bundles.lock-'+sha256(LOCK.read_bytes())[:16]+'.json': LOCK.read_bytes()}
    for target, record in sorted(lock['targets'].items()):
        bundle = cache/record['filename']
        data = bundle.read_bytes() if bundle.is_file() else b''
        if sha256(data) != record['sha256'] or len(data) != record['size']:
            raise ValueError(f'{target}: {bundle} is missing or differs from the lock. Run --bootstrap-runtimes first.')
        files[record['filename']] = data
    for filename, data in files.items():
        copy = destination/filename
        if copy.exists():
            if not copy.is_file() or sha256(copy.read_bytes()) != sha256(data):
                raise ValueError(f'{copy} exists with different content; it is not replaced.')
            print('Backup present:', copy)
            continue
        pending = destination/('.'+filename+'.pending')
        with open(pending, 'wb') as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())  # on disk before it gets its final name
        if sha256(pending.read_bytes()) != sha256(data):
            pending.unlink()
            raise ValueError(f'Backup copy of {filename} could not be verified.')
        os.replace(pending, copy)
        print('Backed up:', copy, sha256(data))
    return sorted(files)

def git(*arguments):
    try:
        return subprocess.run(['git', '-C', str(ROOT), *arguments], capture_output=True, check=True,
                              timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return None

def provenance(build):
    """Git commit and work-tree state of a build. Informational only; never part of the build ID."""
    record = dict(schema_version=1, build_id=build['build_id'], source_sha256=build['source_sha256'],
                  built_at=datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat(),
                  git_commit=None, git_dirty=None, changed_release_inputs=None)
    commit = git('rev-parse', '--verify', '--quiet', 'HEAD^{commit}')
    status = git('-c', 'core.quotepath=off', 'status', '--porcelain=v1', '-z', '--untracked-files=all',
                 '--ignored=matching')
    if not commit or status is None:
        return record
    dirty, changed = False, set()
    items = status.decode('utf-8', 'replace').split(chr(0))
    index = 0
    while index < len(items):
        item = items[index]
        index += 1
        if len(item) < 4:
            continue
        code, path = item[:2], item[3:]
        if code[0] in 'RC' and index < len(items):
            original = items[index]  # the original path of a rename or copy follows
            index += 1
            if code[0] == 'R' and is_source_input(original):
                changed.add(original)
        if code != '!!':
            dirty = True
        # Ignored or untracked inputs are packaged, but are not in the commit. Git names an
        # ignored folder only by itself (with a trailing slash), not by the files inside it.
        if path.endswith('/'):
            changed.update(name for name in build['inputs'] if name.startswith(path))
        elif path in build['inputs'] or (code != '!!' and is_source_input(path)):
            changed.add(path)
    record.update(git_commit=commit.decode().strip(), git_dirty=dirty,
                  changed_release_inputs=sorted(changed))
    return record

def warn_provenance(record):
    if record['git_commit'] is None:
        print('Warning: no Git commit found; provenance.json records none.', file=sys.stderr)
    elif record['changed_release_inputs']:
        changed = record['changed_release_inputs']
        print(f'Warning: building from a dirty work tree. {len(changed)} release input(s) differ from Git commit '
              f'{record["git_commit"][:12]}, for example {changed[0]}. The release cannot be rebuilt from that '
              'commit alone; provenance.json lists them.', file=sys.stderr)
    elif record['git_dirty']:
        print('Note: the work tree has changes outside the release inputs.', file=sys.stderr)

def manager_config():
    data = load_json((ROOT/'config/manager.example.json').read_bytes(), 'config/manager.example.json')
    mailboxes = data.get('mailboxes')
    if (not data.get('persistent_profile') or not isinstance(mailboxes, list) or not mailboxes
            or any(not isinstance(box, dict) or box.get('address') != 'manager@example.test' for box in mailboxes)):
        raise ValueError('Release must use the first-start placeholder profile')
    data['storage_root'] = '../Belege'
    data['state_dir'] = '../Daten'
    return json_bytes(data)

def app_entries(site, build, target):
    entries = {}
    for path in sorted((ROOT/'src/goco').rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts or path.name == '_build_info.json':
            continue
        if path.suffix != '.py':
            raise ValueError(f'{path.relative_to(ROOT).as_posix()} would be missing from the package')
        entries[site+'goco/'+path.relative_to(ROOT/'src/goco').as_posix()] = Entry(canonical_text(path.read_bytes()))
    info = {name: build[name] for name in ('version', 'build_id', 'source_sha256')}
    info['target'] = target
    entries[site+'goco/_build_info.json'] = Entry(json_bytes(info))
    project = tomllib.loads((ROOT/'pyproject.toml').read_text(encoding='utf-8'))['project']
    distribution = site+'goco_autoinvoices-'+build['version']+'.dist-info/'
    lines = ['Metadata-Version: 2.4', 'Name: '+project['name'], 'Version: '+build['version'],
             'Summary: '+project['description'], 'Requires-Python: '+project['requires-python']]
    lines += ['Requires-Dist: '+requirement for requirement in project['dependencies']]
    for extra, requirements in project.get('optional-dependencies', {}).items():
        lines.append('Provides-Extra: '+extra)
        for requirement in requirements:
            lines.append('Requires-Dist: '+requirement+'; extra == "'+extra+'"')
    entries[distribution+'METADATA'] = Entry((chr(10).join(lines)+chr(10)).encode())
    entries[distribution+'WHEEL'] = Entry(
        (chr(10).join(['Wheel-Version: 1.0', 'Generator: goco-release-builder',
                       'Root-Is-Purelib: true', 'Tag: py3-none-any'])+chr(10)).encode())
    entries[distribution+'entry_points.txt'] = Entry(
        ('[console_scripts]'+chr(10)+'goco = goco.view.cli:entrypoint'+chr(10)).encode())
    entries[distribution+'INSTALLER'] = Entry(b'goco-release-builder'+bytes([10]))
    entries[distribution+'top_level.txt'] = Entry(b'goco'+bytes([10]))
    rows = []
    for name, entry in sorted(entries.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(entry.data).digest()).rstrip(b'=').decode()
        rows.append([name.removeprefix(site), 'sha256='+digest, str(len(entry.data))])
    rows.append([distribution.removeprefix(site)+'RECORD', '', ''])
    stream = io.StringIO(newline='')
    csv.writer(stream, lineterminator=chr(10)).writerows(rows)
    entries[distribution+'RECORD'] = Entry(stream.getvalue().encode())
    return entries

def release_entries(cache, build, target):
    runtime, digest = load_runtime(cache, target)
    _, site = TARGETS[target]
    entries = {'Rechnungsabruf/'+name: entry for name, entry in runtime.items()
               if not name.startswith('launcher/')}
    entries.update({'Rechnungsabruf/'+name: entry for name, entry in app_entries(site, build, target).items()})
    entries['Rechnungsabruf/Konfiguration/config.json'] = Entry(manager_config())
    entries['Rechnungsabruf/Konfiguration/card_users.example.json'] = Entry(
        canonical_text((ROOT/'config/card_users.example.json').read_bytes()))
    if build.get('card_users'):  # internal build: the real VA/VL/Admin mapping, installed on first start
        entries['Rechnungsabruf/Konfiguration/card_users.json'] = Entry(build['card_users'])
    platform = 'windows' if target == 'windows' else 'macos'
    entries['Rechnungsabruf/ANLEITUNG.txt'] = Entry(canonical_text((ROOT/'packaging'/platform/'ANLEITUNG.txt').read_bytes()))
    if target == 'windows':
        entries['Rechnungsabruf/goco invoice.exe'] = runtime[LAUNCHER]
        entries['Rechnungsabruf/goco.cmd'] = Entry(WINDOWS_CLI)
        entries['Rechnungsabruf/GOCO Belege.cmd'] = Entry(WINDOWS_CLI.replace(b'-m goco --config', b'-m goco.view.tui --config'))
    else:
        entries['Rechnungsabruf/Rechnungsabruf starten.command'] = Entry(
            canonical_text((ROOT/'packaging/macos/starter.command').read_bytes()), 0o755)
    entries[MANIFEST] = Entry(json_bytes(manifest(entries, build, target, digest)))
    return entries

@contextmanager
def exclusive(output):
    """One release build per output folder; the OS drops the lock if a build is killed."""
    handle = open(output/LOCK_FILE, 'a+b')
    try:
        try:
            if os.name == 'nt':
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError('Another release build is running for '+str(output)) from None
        yield
    finally:
        handle.close()

def latest_files():
    """File names this builder writes directly into the output folder."""
    return [*sorted(ARTIFACTS.values()), *RELEASE_FILES, PROVENANCE]

def remove_leftovers(output):
    """Remove staging files of an interrupted build: only names this builder creates.

    Published releases and any other file in the output folder are never touched.
    """
    leftovers = [*output.glob(STAGE_PREFIX+'*'), *(output/'releases').glob(PENDING_PREFIX+'*'),
                 *(output/('.'+name+'.pending') for name in latest_files())]
    for path in leftovers:
        if not (path.exists() or path.is_symlink()):
            continue
        inside(path, output)
        # A symlink or a Windows junction is removed itself; its target is never followed.
        if path.is_symlink() or path.is_junction():
            path.rmdir() if path.is_junction() else path.unlink()
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()

INTERNAL_CONFIG = ROOT/'private'/'internal-config.txt'  # git-ignored: folder that holds card_users.json


def internal_card_users(folder=None):
    """The validated card_users.json of an internal build; a missing or incomplete file stops the build."""
    if folder is None:
        if not INTERNAL_CONFIG.is_file():
            raise ValueError('Interner Build: kein Ordner für card_users.json angegeben. --internal-config '
                             'ORDNER verwenden oder den Ordner in private/internal-config.txt eintragen.')
        folder = INTERNAL_CONFIG.read_text(encoding='utf-8-sig').strip()
    folder = Path(folder)
    path = folder/'card_users.json'
    if not path.is_file():
        doubled = folder/'card_users.json.json'
        hint = f' Dort liegt {doubled.name}: bitte in card_users.json umbenennen.' if doubled.is_file() else ''
        raise ValueError(f'Interner Build: {path} fehlt.{hint}')
    import sys as _sys
    if str(ROOT/'src') not in _sys.path:
        _sys.path.insert(0, str(ROOT/'src'))
    from goco.models import card_users
    try:
        users = card_users.load(path)
    except card_users.CardUserError as error:
        raise ValueError(f'Interner Build: {path.name} ist ungültig ({error}).') from None
    for user in users:
        if card_users.is_placeholder(user.email) or not user.cards:
            raise ValueError(f'Interner Build: {path.name} braucht für {user.name} eine echte E-Mail-Adresse '
                             'und die Kartenendung (card_last4).')
    return canonical_text(path.read_bytes())


def build_release(output, cache, card_users=None):
    if not check_generated_catalog(ROOT):
        raise ValueError('Catalog outputs are stale. Run packaging/generate_catalog.py.')

    if not LOCK.is_file():
        raise ValueError('Run --refresh-runtimes once before building a release.')
    output.mkdir(parents=True, exist_ok=True)
    with exclusive(output):
        remove_leftovers(output)
        return _build_release(output, cache, card_users)

def _build_release(output, cache, card_users=None):
    base = identity()
    build = dict(base)
    if card_users is not None:
        # Internal edition: its own build ID, so it never collides with the generic build of the same source.
        build.update(edition='internal', card_users=card_users, card_users_sha256=sha256(card_users))
        build['build_id'] = base['version']+'+'+sha256(json_bytes(dict(
            build_id=base['build_id'], card_users_sha256=build['card_users_sha256'])))[:12]
    if not BUILD_ID.fullmatch(build['build_id']):
        raise ValueError(f'Version {build["version"]!r} in pyproject.toml gives an unusable build ID')
    origin = provenance(build)
    warn_provenance(origin)
    with tempfile.TemporaryDirectory(dir=output, prefix=STAGE_PREFIX) as name:
        stage = inside(Path(name), output)
        artifacts = {}
        for target, (filename, _) in TARGETS.items():
            entries = release_entries(cache, build, target)
            archive = stage/filename
            write_zip(archive, entries)
            verify_archive(archive)
            digest = sha256(archive.read_bytes())
            repeat = stage/('repeat-'+filename)
            write_zip(repeat, release_entries(cache, build, target))
            if sha256(repeat.read_bytes()) != digest:
                raise ValueError('Reproducibility failed: '+target)
            repeat.unlink()
            artifacts[filename] = dict(sha256=digest, size=archive.stat().st_size, target=target)
            print(target, build['build_id'], digest)
        if identity() != base:
            raise ValueError('Source inputs changed during the release build; retry.')
        record = dict(schema_version=RELEASE_SCHEMA, version=build['version'], build_id=build['build_id'],
                      source_sha256=build['source_sha256'], artifacts=artifacts,
                      reproducibility_checked=True)
        if card_users is not None:
            record.update(edition='internal', card_users_sha256=build['card_users_sha256'])
        (stage/'release.json').write_bytes(json_bytes(record))
        sums = ''.join(value['sha256']+'  '+filename+chr(10) for filename,value in sorted(artifacts.items()))
        (stage/'SHA256SUMS.txt').write_text(sums, encoding='utf-8', newline=chr(10))
        verify_release(stage)
        published = [*sorted(artifacts), *RELEASE_FILES]
        releases = output/'releases'
        releases.mkdir(exist_ok=True)
        destination = releases/build['build_id']
        if destination.exists() or destination.is_symlink():
            # A build ID is published once; a rerun must reproduce exactly the same files.
            if destination.is_symlink() or not destination.is_dir():
                raise ValueError(f'{destination} is not a release folder. Inspect it; never overwrite '
                                 'a published build ID.')
            extra = sorted({path.name for path in destination.iterdir()} - {*published, PROVENANCE})
            if extra:
                raise ValueError(f'{destination} contains unexpected {extra[0]}. Inspect it; never '
                                 'overwrite a published build ID.')
            for filename in published:
                path = destination/filename
                if not path.is_file() or path.read_bytes() != (stage/filename).read_bytes():
                    raise ValueError(f'{destination} exists with different or missing {filename}. '
                                     'Inspect it; never overwrite a published build ID.')
            verify_release(destination, build['build_id'])
        else:
            candidate = inside(Path(tempfile.mkdtemp(dir=releases, prefix=PENDING_PREFIX)), releases)
            try:
                for filename in published:
                    shutil.copyfile(stage/filename, candidate/filename)
                (candidate/PROVENANCE).write_bytes(json_bytes(origin))
                verify_release(candidate)
                os.replace(candidate, destination)
            finally:
                if candidate.exists():
                    shutil.rmtree(inside(candidate, releases))
        # The familiar latest filenames change only after the versioned release is complete.
        # release.json goes first and comes back last, so an interrupted copy leaves dist/ without
        # release.json, which --verify rejects; rerunning the build repairs it.
        (output/'release.json').unlink(missing_ok=True)
        # The provenance of the first publication of this build ID; a rerun does not change it.
        if (destination/PROVENANCE).is_file():
            pending = output/('.'+PROVENANCE+'.pending')
            shutil.copyfile(destination/PROVENANCE, pending)
            os.replace(pending, output/PROVENANCE)
        else:
            (output/PROVENANCE).unlink(missing_ok=True)
        for filename in published:
            pending = output/('.'+filename+'.pending')
            shutil.copyfile(destination/filename, pending)
            os.replace(pending, output/filename)
        verify_release(output)
    print('Release:', destination)
    return record

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'dist')
    parser.add_argument('--cache', type=Path, default=ROOT/'build/runtime-bundles')
    parser.add_argument('--inputs', type=Path,
                        help='folder with the two runtime input ZIPs (default: dist for --bootstrap-runtimes, '
                             'build/platform-inputs for --refresh-runtimes)')
    parser.add_argument('--verify', type=Path,
                        help='verify a release ZIP against its manifest, or a release folder completely')
    parser.add_argument('--bootstrap-runtimes', action='store_true',
                        help='restore the runtime cache from existing ZIPs; never changes the lock')
    parser.add_argument('--refresh-runtimes', action='store_true',
                        help='pin new runtime bundles from reviewed platform builds')
    parser.add_argument('--backup-runtimes', type=Path, metavar='FOLDER',
                        help='copy the pinned runtime bundles and the lock to FOLDER, verifying their hashes')
    parser.add_argument('--internal', action='store_true',
                        help='internal build: include the real card_users.json (folder from --internal-config '
                             'or private/internal-config.txt); stops if it is missing or incomplete')
    parser.add_argument('--internal-config', type=Path, metavar='FOLDER',
                        help='folder that holds card_users.json for --internal')
    args = parser.parse_args()
    try:
        if args.verify:
            if args.verify.is_dir():
                folder = args.verify.resolve()
                # A folder in releases/ must carry the build ID of the release it holds.
                record = verify_release(folder, folder.name if folder.parent.name == 'releases' else None)
                print(record['build_id'], 'release verified:', ', '.join(sorted(record['artifacts'])))
                if not record['reproducibility_checked']:
                    print('Note: this release was published without the reproducibility check.')
            else:
                result = verify_archive(args.verify)
                print(result['target'], result['build_id'], 'manifest verified')
            return
        if args.backup_runtimes:
            backup_runtimes(args.cache.resolve(), args.backup_runtimes.resolve())
            return
        if args.bootstrap_runtimes or args.refresh_runtimes:
            default = ROOT/('build/platform-inputs' if args.refresh_runtimes else 'dist')
            bootstrap(args.cache.resolve(), (args.inputs or default).resolve(), args.refresh_runtimes)
            return
        card_users = internal_card_users(args.internal_config) if (args.internal or args.internal_config) else None
        build_release(args.output.resolve(), args.cache.resolve(), card_users)
    except (ValueError, OSError) as error:
        sys.exit('Release build stopped: '+str(error))

if __name__ == '__main__':
    main()
