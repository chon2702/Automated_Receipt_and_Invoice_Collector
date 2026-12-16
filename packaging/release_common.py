"""Deterministic release inputs, ZIP entries and integrity verification."""
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path, PurePosixPath
import posixpath
import stat
import platform
import re
import unicodedata
import zlib
import tomllib
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FIXED_DATE = (2000, 1, 1, 0, 0, 0)
PACKAGE = 'Rechnungsabruf'
MANIFEST = 'Rechnungsabruf/BUILD-MANIFEST.json'
# Written by the platform builders: which pinned inputs produced a runtime input ZIP.
PLATFORM_INPUTS = 'Rechnungsabruf/PLATFORM-INPUTS.json'
BUILD_INFO = '/goco/_build_info.json'
ALLOWED_MODES = (0o644, 0o755)
# Release ZIP of each target. A release holds exactly these two.
ARTIFACTS = {'windows': 'goco_invoice_collector.zip',
             'macos-arm64': 'goco_invoice_collector_macos_arm64.zip'}
RELEASE_SCHEMA = 1
MANIFEST_SCHEMA = 1
# Written after the ZIPs, in this order: release.json last, so it only exists for a complete release.
RELEASE_FILES = ('SHA256SUMS.txt', 'release.json')
# Source inputs of the build identity.
SOURCE_FILES = ('pyproject.toml', 'requirements-lock.txt', 'config/manager.example.json', 'config/card_users.example.json')
SOURCE_FOLDERS = ('src/goco', 'packaging')
SOURCE_SUFFIXES = ('.py', '.json', '.txt', '.c', '.command')
HEX64 = re.compile('[0-9a-f]{64}')
# Names Windows cannot create, with or without an extension.
WINDOWS_RESERVED = {'CON', 'PRN', 'AUX', 'NUL', 'CONIN$', 'CONOUT$',
                    *(f'{port}{number}' for port in ('COM', 'LPT') for number in (*'0123456789', '¹', '²', '³'))}
# <version>+<12 hex digits>; also used as the folder name in releases/.
BUILD_ID = re.compile(r'[0-9A-Za-z][0-9A-Za-z.!_-]*\+[0-9a-f]{12}')
WINDOWS_INVALID = set('<>:"|?*\\') | {chr(code) for code in range(32)}

def inside(path, root):
    """Refuse to work on a path that is not strictly inside root (path itself is not followed)."""
    path, root = Path(path), Path(root).resolve()
    candidate = path.parent.resolve()/path.name
    if path.name in ('', '.', '..') or candidate == root or not candidate.is_relative_to(root):
        raise ValueError(f'Refusing to touch {path}: not inside {root}')
    return path

def load_json(data, what):
    """Parse JSON that must hold an object; anything else is a ValueError naming the file."""
    try:
        value = json.loads(data)
    except ValueError as error:
        raise ValueError(f'{what} is not valid JSON: {error}') from None
    if not isinstance(value, dict):
        raise ValueError(f'{what} must contain a JSON object')
    return value

def field(mapping, name, kind, what):
    """A required field of a JSON object, of the given type (bool is not an int here)."""
    value = mapping.get(name) if isinstance(mapping, dict) else None
    if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
        raise ValueError(f'{what}: field {name!r} is missing or invalid')
    if kind is str and name.endswith('sha256') and not HEX64.fullmatch(value):
        raise ValueError(f'{what}: field {name!r} is not a SHA-256 hash')
    return value

@dataclass(frozen=True)
class Entry:
    data: bytes
    mode: int = 0o644
    symlink: bool = False

def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + chr(10)).encode('utf-8')

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def canonical_text(data):
    return data.replace(bytes([13,10]), bytes([10]))

def file_sha256(path):
    """Hash of a text input with normalized line endings, as used in the build identity."""
    return sha256(canonical_text(Path(path).read_bytes()))

def platform_inputs(target, root=ROOT):
    """Hashes of the pinned inputs a target's runtime bundle must have been built from."""
    root = Path(root)
    folder = 'windows' if target == 'windows' else 'macos'
    result = dict(runtime_lock_sha256=file_sha256(root/'packaging'/folder/'runtime-lock.json'))
    if target == 'windows':
        result['launcher_source_sha256'] = file_sha256(root/'packaging/windows/launcher.c')
    return result

def is_source_input(relative):
    """Whether a project-relative POSIX path is (or would be) a source input of the build identity."""
    path = PurePosixPath(relative)
    if relative in SOURCE_FILES:
        return True
    return (any(relative.startswith(folder+'/') for folder in SOURCE_FOLDERS)
            and '__pycache__' not in path.parts and path.suffix in SOURCE_SUFFIXES
            and path.name != '_build_info.json')

def source_inputs(root=ROOT):
    root = Path(root)
    paths = {root/name for name in SOURCE_FILES}
    for directory in SOURCE_FOLDERS:
        for path in (root/directory).rglob('*'):
            if path.is_file() and is_source_input(path.relative_to(root).as_posix()):
                paths.add(path)
    result = {}
    for path in sorted(paths):
        if path.name == '_build_info.json':
            continue
        result[path.relative_to(root).as_posix()] = sha256(canonical_text(path.read_bytes()))
    return result

def identity(root=ROOT):
    root = Path(root)
    version = tomllib.loads((root/'pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    inputs = source_inputs(root)
    digest = sha256(json_bytes(inputs))
    tools = dict(python=platform.python_version(), zlib=zlib.ZLIB_RUNTIME_VERSION)
    build_digest = sha256(json_bytes(dict(source_sha256=digest, tools=tools)))
    return dict(version=version, build_id=version+'+'+build_digest[:12],
                source_sha256=digest, inputs=inputs, tools=tools)

def check_name(name):
    """An archive path that unpacks to the same place on Windows, macOS and Linux."""
    parts = name.split('/') if isinstance(name, str) else ['']
    if (not name or name.startswith('/') or any(part in ('', '.', '..') for part in parts)
            or any(character in WINDOWS_INVALID for character in name)):
        raise ValueError(f'Unsafe archive entry: {name!r}')
    for part in parts:
        if part.split('.')[0].rstrip(' ').upper() in WINDOWS_RESERVED:
            raise ValueError(f'Archive entry uses a reserved Windows name: {name}')
        if part.endswith(('.', ' ')):
            raise ValueError(f'Archive entry ends with a dot or space, which Windows drops: {name}')

def folded_name(name):
    """Comparison key of file systems that ignore case and Unicode normalization (Windows, macOS)."""
    return unicodedata.normalize('NFC', unicodedata.normalize('NFD', name).casefold())

def check_entries(entries):
    """Reject names, modes and symlinks that would unpack unsafely or differently per OS."""
    names = set(entries)
    directories = {str(parent) for name in names for parent in PurePosixPath(name).parents
                   if str(parent) != '.'}
    # Folders count as well: R/lib next to R/Lib/a unpacks differently on Windows and macOS.
    folded = {}
    for path in sorted(names | directories):
        other = folded.setdefault(folded_name(path), path)
        if other != path:
            raise ValueError(f'Archive entries differ only by case or Unicode normalization: {other} / {path}')
    for name, entry in entries.items():
        check_name(name)
        if name in directories:
            raise ValueError('Archive entry is both file and folder: '+name)
        if entry.mode not in ALLOWED_MODES:
            raise ValueError(f'Unexpected file mode {oct(entry.mode)}: {name}')
    links = {name: entry for name, entry in entries.items() if entry.symlink}
    final = {name: resolve_link(name, links, names, directories) for name in links}
    folder_links = [name for name in links if final[name] in directories]
    for name in folder_links:
        folder = final[name]
        if name == folder or name.startswith(folder+'/'):
            raise ValueError(f'Symlink loop: {name} points to a folder that contains it')
        nested = [other for other in folder_links if other.startswith(folder+'/')]
        if nested:
            raise ValueError(f'Symlink loop risk: {name} points to {folder}, which contains the folder '
                             f'link {nested[0]}')

def resolve_link(name, links, names, directories):
    """Follow a symlink (and symlinks it points to) to a file or folder in the archive."""
    top, seen, current = name.split('/')[0], [], name
    while current in links:
        if current in seen:
            raise ValueError(f'Symlink loop: {" -> ".join([*seen, current])}')
        seen.append(current)
        try:
            target = links[current].data.decode('utf-8')
        except UnicodeDecodeError:
            raise ValueError('Symlink target is not UTF-8: '+current) from None
        if not target or target.startswith('/') or '\\' in target or ':' in target:
            raise ValueError(f'Symlink must be relative: {current} -> {target}')
        current = posixpath.normpath(posixpath.join(posixpath.dirname(current), target))
        if current.split('/')[0] != top or current.startswith('..'):
            raise ValueError(f'Symlink leaves the package folder: {name} -> {target}')
    if current not in names and current not in directories:
        raise ValueError(f'Symlink target missing: {name} -> {current}')
    return current

def write_zip(path, entries):
    path = Path(path)
    check_entries(entries)
    with zipfile.ZipFile(path, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as output:
        for name, entry in sorted(entries.items()):
            info = zipfile.ZipInfo(name, date_time=FIXED_DATE)
            info.create_system = 3
            info.external_attr = ((stat.S_IFLNK if entry.symlink else stat.S_IFREG) | entry.mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            output.writestr(info, entry.data, compresslevel=9)

def read_entries(path):
    result = {}
    try:
        with zipfile.ZipFile(path) as archive:
            for info in archive.infolist():
                if info.is_dir():
                    continue
                if info.filename in result:
                    raise ValueError('Duplicate ZIP entry: '+info.filename)
                mode = info.external_attr >> 16
                permissions = stat.S_IMODE(mode)
                file_type = stat.S_IFMT(mode)
                # DOS-created ZIPs can omit Unix type/permissions. Explicit Unix
                # metadata must be preserved and validated, including special bits.
                if (file_type not in (0, stat.S_IFREG, stat.S_IFLNK)
                        or permissions & 0o7000
                        or (info.create_system == 3 and permissions not in ALLOWED_MODES)):
                    raise ValueError(f'Unsupported ZIP type or permissions: {info.filename}')
                result[info.filename] = Entry(archive.read(info), permissions or 0o644,
                                             file_type == stat.S_IFLNK)
    except (zipfile.BadZipFile, zipfile.LargeZipFile, EOFError) as error:
        raise ValueError(f'{Path(path).name} is not a readable ZIP: {error}') from None
    return result

def manifest(entries, build, target, runtime_sha256):
    files = {name: dict(sha256=sha256(entry.data), size=len(entry.data),
                        mode=entry.mode, symlink=entry.symlink)
             for name, entry in sorted(entries.items())}
    return dict(schema_version=1, application='goco invoice', version=build['version'],
                build_id=build['build_id'], source_sha256=build['source_sha256'],
                target=target, runtime_sha256=runtime_sha256, builder=build['tools'],
                source_inputs=build['inputs'], files=files)

def manifest_info(data):
    """BUILD-MANIFEST.json with every field and path checked before it is trusted."""
    info = load_json(data, MANIFEST)
    if info.get('schema_version') != MANIFEST_SCHEMA or info.get('application') != 'goco invoice':
        raise ValueError(f'{MANIFEST} has an unknown schema or application')
    for name in ('version', 'build_id', 'source_sha256', 'target', 'runtime_sha256'):
        field(info, name, str, MANIFEST)
    if info['target'] not in ARTIFACTS:
        raise ValueError(f'{MANIFEST}: unknown target {info["target"]!r}')
    files = field(info, 'files', dict, MANIFEST)
    for name, expected in files.items():
        check_name(name)
        if not name.startswith(PACKAGE+'/') or name == MANIFEST:
            raise ValueError(f'{MANIFEST}: path outside the package: {name}')
        what = f'{MANIFEST} entry {name}'
        field(expected, 'sha256', str, what)
        field(expected, 'size', int, what)
        field(expected, 'mode', int, what)
        field(expected, 'symlink', bool, what)
    return info

def verify_archive(path):
    entries = read_entries(path)
    if MANIFEST not in entries:
        raise ValueError('Archive has no '+MANIFEST)
    check_entries(entries)
    info = manifest_info(entries.pop(MANIFEST).data)
    if set(entries) != set(info['files']):
        raise ValueError('Archive file list differs from manifest')
    for name, entry in entries.items():
        expected = info['files'][name]
        if (sha256(entry.data) != expected['sha256'] or len(entry.data) != expected['size']
                or entry.mode != expected['mode'] or entry.symlink != expected['symlink']):
            raise ValueError('Archive integrity mismatch: '+name)
    bundled = [name for name in entries if name.endswith(BUILD_INFO)]
    if len(bundled) != 1:
        raise ValueError('Archive must contain exactly one goco/_build_info.json')
    shown = load_json(entries[bundled[0]].data, bundled[0])
    for name in ('version', 'build_id', 'source_sha256', 'target'):
        if shown.get(name) != info[name]:
            raise ValueError(f'Displayed build information differs from manifest: {name}')
    return info

def read_sums(path):
    sums = {}
    for line in Path(path).read_text(encoding='utf-8').splitlines():
        digest, separator, filename = line.partition('  ')
        if (not separator or filename in sums or not HEX64.fullmatch(digest)
                or filename in ('', '.', '..') or any(character in '/\\:' for character in filename)):
            raise ValueError('Malformed SHA256SUMS.txt line: '+line)
        sums[filename] = digest
    return sums

def verify_release(directory, expected_build_id=None):
    """Check release.json, SHA256SUMS.txt and every ZIP with its manifest against each other.

    A versioned release folder is checked with expected_build_id, its own name.
    """
    directory = Path(directory)
    if not (directory/'release.json').is_file():
        raise ValueError(f'{directory} has no release.json: not a complete release '
                         '(an interrupted build is repaired by running the build again)')
    record = load_json((directory/'release.json').read_bytes(), 'release.json')
    if record.get('schema_version') != RELEASE_SCHEMA:
        raise ValueError(f'release.json has schema_version {record.get("schema_version")!r}, '
                         f'expected {RELEASE_SCHEMA}')
    for name in ('version', 'build_id', 'source_sha256'):
        field(record, name, str, 'release.json')
    if not BUILD_ID.fullmatch(record['build_id']):
        raise ValueError(f'release.json: invalid build_id {record["build_id"]!r}')
    if expected_build_id is not None and record['build_id'] != expected_build_id:
        raise ValueError(f'{directory.name} holds release {record["build_id"]}; a versioned release folder '
                         'must be named after its build ID')
    # Early releases were published without the double build; they stay verifiable, and --verify says so.
    field(record, 'reproducibility_checked', bool, 'release.json')
    artifacts = field(record, 'artifacts', dict, 'release.json')
    expected_targets = {filename: target for target, filename in ARTIFACTS.items()}
    if set(artifacts) != set(expected_targets):
        raise ValueError('release.json must list exactly '+', '.join(sorted(expected_targets)))
    for filename, expected in artifacts.items():
        field(expected, 'sha256', str, 'release.json '+filename)
        field(expected, 'size', int, 'release.json '+filename)
        if field(expected, 'target', str, 'release.json '+filename) != expected_targets[filename]:
            raise ValueError(f'release.json: {filename} is not the {expected["target"]} release')
    if read_sums(directory/'SHA256SUMS.txt') != {name: value['sha256'] for name, value in artifacts.items()}:
        raise ValueError('SHA256SUMS.txt differs from release.json')
    for filename, expected in artifacts.items():
        data = (directory/filename).read_bytes()
        if sha256(data) != expected['sha256'] or len(data) != expected['size']:
            raise ValueError('Release file differs from release.json: '+filename)
        info = verify_archive(directory/filename)
        if (info['build_id'], info['version'], info['source_sha256'], info['target']) != (
                record['build_id'], record['version'], record['source_sha256'], expected['target']):
            raise ValueError('Archive manifest belongs to another build: '+filename)
    return record
