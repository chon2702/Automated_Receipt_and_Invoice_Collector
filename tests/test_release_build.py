import json
from pathlib import Path
import shutil
import subprocess
import sys
import pytest

PACKAGING = Path(__file__).resolve().parents[1] / 'packaging'
sys.path.insert(0, str(PACKAGING))
from release_common import (Entry, MANIFEST, PLATFORM_INPUTS, check_entries, identity, json_bytes, manifest,
                            platform_inputs, read_entries, sha256, verify_archive, verify_release, write_zip)
import build_release
import release_common

BUILD = dict(version='0.2.0', build_id='0.2.0+'+'e'*12, source_sha256='a'*64, inputs={}, tools={})
RUNTIME_SHA = 'b'*64
INFO = 'Rechnungsabruf/runtime/Lib/site-packages/goco/_build_info.json'


def packaged(files, target='windows', build=BUILD):
    """Release entries with the displayed build information and a manifest."""
    entries = dict(files)
    shown = {name: build[name] for name in ('version', 'build_id', 'source_sha256')}
    entries[INFO] = Entry(json_bytes(dict(shown, target=target)))
    entries[MANIFEST] = Entry(json_bytes(manifest(entries, build, target, RUNTIME_SHA)))
    return entries


def test_zip_bytes_are_stable_across_order_and_file_times(tmp_path):
    entries = {'Rechnungsabruf/a.txt': Entry(b'example'),
               'Rechnungsabruf/start.command': Entry(b'echo hello', 0o755),
               'Rechnungsabruf/link': Entry(b'a.txt', 0o755, True)}
    first, second = tmp_path/'first.zip', tmp_path/'second.zip'
    write_zip(first, entries)
    write_zip(second, dict(reversed(list(entries.items()))))
    assert first.read_bytes() == second.read_bytes()
    restored = read_entries(first)
    assert restored == entries


def test_manifest_detects_modified_files_and_unexpected_files(tmp_path):
    entries = packaged({'Rechnungsabruf/a.txt': Entry(b'original')})
    path = tmp_path/'release.zip'
    write_zip(path, entries)
    assert verify_archive(path)['build_id'] == BUILD['build_id']
    entries['Rechnungsabruf/a.txt'] = Entry(b'changed')
    write_zip(path, entries)
    with pytest.raises(ValueError,match='integrity'):
        verify_archive(path)
    entries['Rechnungsabruf/a.txt'] = Entry(b'original')
    entries['Rechnungsabruf/extra'] = Entry(b'extra')
    write_zip(path, entries)
    with pytest.raises(ValueError,match='file list'):
        verify_archive(path)


def test_manifest_detects_changed_mode_missing_manifest_and_wrong_displayed_build(tmp_path):
    path = tmp_path/'release.zip'
    entries = packaged({'Rechnungsabruf/start.command': Entry(b'echo', 0o755)}, 'macos-arm64')
    entries['Rechnungsabruf/start.command'] = Entry(b'echo', 0o644)
    write_zip(path, entries)
    with pytest.raises(ValueError, match='integrity'):
        verify_archive(path)
    write_zip(path, {'Rechnungsabruf/a.txt': Entry(b'a')})
    with pytest.raises(ValueError, match='no Rechnungsabruf/BUILD-MANIFEST'):
        verify_archive(path)
    other = dict(BUILD, build_id='0.2.0+'+'f'*12)
    entries = packaged({}, build=other)
    entries[MANIFEST] = Entry(json_bytes(manifest({INFO: entries[INFO]}, BUILD, 'windows', RUNTIME_SHA)))
    write_zip(path, entries)
    with pytest.raises(ValueError, match='Displayed build information'):
        verify_archive(path)


@pytest.mark.parametrize('entries, message', [
    ({'R/link': Entry(b'/usr/lib/libz.dylib', 0o755, True)}, 'relative'),
    ({'R/link': Entry(b'../../outside', 0o755, True)}, 'leaves'),
    ({'R/link': Entry(b'missing.dylib', 0o755, True)}, 'missing'),
    ({'R/a.txt': Entry(b'a'), 'R/A.TXT': Entry(b'b')}, 'case'),
    ({'R/tool': Entry(b'x', 0o4755)}, 'mode'),
    ({'R/tool': Entry(b'x', 0o777)}, 'mode'),
    ({'R\\evil.txt': Entry(b'x')}, 'Unsafe'),
    ({'R/../evil.txt': Entry(b'x')}, 'Unsafe'),
    ({'R/lib': Entry(b'x'), 'R/lib/a.py': Entry(b'y')}, 'file and folder'),
])
def test_unsafe_names_modes_and_symlinks_are_rejected(tmp_path, entries, message):
    with pytest.raises(ValueError, match=message):
        write_zip(tmp_path/'bad.zip', entries)


def test_relative_symlinks_to_files_and_folders_are_kept(tmp_path):
    entries = {'R/lib/python3.12/os.py': Entry(b'x'), 'R/lib/python3.1': Entry(b'python3.12', 0o755, True),
               'R/lib/libz.1.dylib': Entry(b'libz.1.3.dylib', 0o755, True), 'R/lib/libz.1.3.dylib': Entry(b'z', 0o755)}
    check_entries(entries)
    write_zip(tmp_path/'ok.zip', entries)
    assert read_entries(tmp_path/'ok.zip') == entries


def test_source_identity_ignores_private_files_and_normalizes_line_endings(tmp_path):
    (tmp_path/'src/goco').mkdir(parents=True)
    (tmp_path/'packaging').mkdir()
    (tmp_path/'config').mkdir()
    (tmp_path/'private').mkdir()
    (tmp_path/'pyproject.toml').write_text('[project]'+chr(10)+'version = "0.2.0"'+chr(10))
    (tmp_path/'requirements-lock.txt').write_text('')
    (tmp_path/'config/manager.example.json').write_text('{}')
    (tmp_path/'config/card_users.example.json').write_text('{}')
    source = tmp_path/'src/goco/example.py'
    source.write_bytes(b'print(1)'+bytes([13,10]))
    first = identity(tmp_path)
    source.write_bytes(b'print(1)'+bytes([10]))
    (tmp_path/'private/token.json').write_text('private')
    assert identity(tmp_path) == first
    source.write_bytes(b'print(2)'+bytes([10]))
    assert identity(tmp_path)['build_id'] != first['build_id']
    (tmp_path/'packaging/runtime-bundles.lock.json').write_text('{}')
    assert identity(tmp_path)['build_id'] != first['build_id']


def test_version_command_needs_no_config(capsys):
    from goco.view.cli import main
    assert main(['--version']) == 0
    assert 'goco invoice 0.2.0' in capsys.readouterr().out


def test_bundled_version_wins_over_development_metadata(monkeypatch, tmp_path):
    from goco import build_info
    (tmp_path/'_build_info.json').write_text(json.dumps(dict(version='0.2.0',build_id='0.2.0+abc')))
    monkeypatch.setattr(build_info.resources,'files',lambda name: tmp_path)
    assert 'Build 0.2.0+abc' in build_info.version_label()


def fake_release(monkeypatch, tmp_path, contents=lambda target, calls: target):
    marker = tmp_path/'lock.json'
    marker.write_text('{}')
    monkeypatch.setattr(build_release, 'LOCK', marker)
    monkeypatch.setattr(build_release, 'identity', lambda: BUILD)
    monkeypatch.setattr(build_release, 'git', lambda *arguments: None)
    calls = []
    def entries(cache, info, target):
        calls.append(target)
        return packaged({'Rechnungsabruf/app.py': Entry(contents(target, calls).encode())}, target, info)
    monkeypatch.setattr(build_release, 'release_entries', entries)
    return tmp_path/'dist'


def test_shared_release_publishes_both_targets_only_after_verification(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    record=build_release.build_release(output,tmp_path/'cache')
    assert record['reproducibility_checked']
    assert len(record['artifacts']) == 2
    for filename,info in record['artifacts'].items():
        assert sha256((output/filename).read_bytes()) == info['sha256']
    assert build_release.build_release(output,tmp_path/'cache') == record
    assert verify_release(output/'releases'/BUILD['build_id']) == record
    assert verify_release(output) == record


def test_nonreproducible_build_keeps_previous_outputs(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path, lambda target, calls: str(len(calls)))
    output.mkdir()
    old=output/'goco_invoice_collector.zip'
    old.write_bytes(b'previous release')
    with pytest.raises(ValueError,match='Reproducibility'):
        build_release.build_release(output,tmp_path/'cache')
    assert old.read_bytes() == b'previous release'
    assert not (output/'release.json').exists()
    assert not list(output.glob(build_release.STAGE_PREFIX+'*/*'))


def test_interrupted_build_leftovers_are_removed_and_rerun_succeeds(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    (output/(build_release.STAGE_PREFIX+'abc')/'partial').mkdir(parents=True)
    (output/'releases'/(build_release.PENDING_PREFIX+'xyz')).mkdir(parents=True)
    (output/'releases'/(build_release.PENDING_PREFIX+'xyz')/'goco_invoice_collector.zip').write_bytes(b'half')
    (output/'.goco_invoice_collector.zip.pending').write_bytes(b'half')
    previous = output/'releases/0.1.0+older'
    previous.mkdir()
    (previous/'release.json').write_text('{}')
    record = build_release.build_release(output, tmp_path/'cache')
    assert not (output/(build_release.STAGE_PREFIX+'abc')).exists()
    assert not list((output/'releases').glob(build_release.PENDING_PREFIX+'*'))
    assert not (output/'.goco_invoice_collector.zip.pending').exists()
    assert (previous/'release.json').read_text() == '{}'
    assert verify_release(output) == record


def test_existing_build_id_with_changed_files_is_never_overwritten(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    published = output/'releases'/BUILD['build_id']/'release.json'
    published.write_text('tampered')
    latest = (output/'release.json').read_bytes()
    with pytest.raises(ValueError, match='never overwrite'):
        build_release.build_release(output, tmp_path/'cache')
    assert published.read_text() == 'tampered'
    assert (output/'release.json').read_bytes() == latest


def test_release_verification_detects_swapped_or_tampered_files(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    windows, mac = output/'goco_invoice_collector.zip', output/'goco_invoice_collector_macos_arm64.zip'
    sums = (output/'SHA256SUMS.txt').read_text()
    (output/'SHA256SUMS.txt').write_text(sums.replace(sums[:8], '00000000', 1))
    with pytest.raises(ValueError, match='SHA256SUMS'):
        verify_release(output)
    (output/'SHA256SUMS.txt').write_text(sums)
    windows_bytes = windows.read_bytes()
    windows.write_bytes(mac.read_bytes())
    with pytest.raises(ValueError, match='differs from release.json'):
        verify_release(output)
    windows.write_bytes(windows_bytes)
    assert verify_release(output)


def test_second_build_waits_for_lock(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    output.mkdir()
    with build_release.exclusive(output):
        with pytest.raises(ValueError, match='Another release build'):
            build_release.build_release(output, tmp_path/'cache')
    build_release.build_release(output, tmp_path/'cache')


def runtime_root(tmp_path, monkeypatch, pins, dependencies):
    (tmp_path/'pyproject.toml').write_text(
        '[project]'+chr(10)+'dependencies = '+json.dumps(dependencies)+chr(10))
    (tmp_path/'requirements-lock.txt').write_text(chr(10).join(pins)+chr(10))
    monkeypatch.setattr(build_release, 'ROOT', tmp_path)


def metadata(name, version, *requires):
    lines = ['Metadata-Version: 2.1', 'Name: '+name, 'Version: '+version, *('Requires-Dist: '+r for r in requires)]
    site = 'runtime/Lib/site-packages/'
    return {site+f'{name}-{version}.dist-info/METADATA': Entry((chr(10).join(lines)+chr(10)).encode())}


def windows_runtime(*distributions):
    entries = {'runtime/python.exe': Entry(b'MZ..', 0o755)}
    for distribution in distributions:
        entries.update(distribution)
    return entries


def test_runtime_dependencies_must_match_lock_and_requirements(tmp_path, monkeypatch):
    runtime_root(tmp_path, monkeypatch, ['requests==2.34.2', 'urllib3==2.8.0', 'pywin32-ctypes==0.2.3'],
                 ['requests>=2.32,<3'])
    good = windows_runtime(metadata('requests', '2.34.2', 'urllib3<3,>=1.21',
                                    "pywin32-ctypes>=0.2; sys_platform == 'win32'"),
                           metadata('urllib3', '2.8.0'), metadata('pywin32_ctypes', '0.2.3'))
    build_release.check_runtime(good, 'windows')
    (tmp_path/'requirements-lock.txt').write_text('requests==2.35.0\nurllib3==2.8.0\npywin32-ctypes==0.2.3\n')
    with pytest.raises(ValueError, match='requests 2.34.2'):
        build_release.check_runtime(good, 'windows')
    (tmp_path/'requirements-lock.txt').write_text('requests==2.34.2\nurllib3==2.8.0\n')
    with pytest.raises(ValueError, match='pins nothing'):
        build_release.check_runtime(good, 'windows')
    runtime_root(tmp_path, monkeypatch, ['requests==2.34.2', 'urllib3==2.8.0', 'pywin32-ctypes==0.2.3'],
                 ['requests>=2.35,<3'])
    with pytest.raises(ValueError, match='pyproject.toml requires'):
        build_release.check_runtime(good, 'windows')
    runtime_root(tmp_path, monkeypatch, ['requests==2.34.2', 'urllib3==2.8.0', 'pywin32-ctypes==0.2.3'],
                 ['requests>=2.32,<3'])
    del good['runtime/Lib/site-packages/pywin32_ctypes-0.2.3.dist-info/METADATA']
    with pytest.raises(ValueError, match='requests requires pywin32-ctypes'):
        build_release.check_runtime(good, 'windows')


def test_launcher_binary_must_contain_every_source_literal():
    source = 'int main(void) { run(L"\\"%ls\\" -I -m goco start", L"Bitte vollst\\x00E4ndig entpacken"); }'
    binary = b'MZ' + '"%ls" -I -m goco start'.encode('utf-16-le') + 'Bitte vollständig entpacken'.encode('utf-16-le')
    build_release.check_launcher(binary, source.encode())
    changed = source.replace('-I -m goco start', '-I -X utf8 -m goco start')
    with pytest.raises(ValueError, match='does not match launcher.c'):
        build_release.check_launcher(binary, changed.encode())


def test_pinned_runtime_lock_matches_current_launcher_and_runtime_inputs():
    """Fails as soon as launcher.c or a runtime-lock.json changes without a deliberate refresh."""
    lock = build_release.load_lock()
    for target in build_release.TARGETS:
        for field, value in platform_inputs(target).items():
            assert lock['targets'][target][field] == value, (target, field)
    assert lock['targets']['windows']['launcher_sha256']


def test_changed_launcher_or_runtime_lock_stops_the_release(tmp_path, monkeypatch):
    lock = tmp_path/'lock.json'
    old, same, new = '1'*64, '2'*64, '3'*64
    lock.write_text(json.dumps(dict(schema_version=2, targets={
        'windows': dict(filename='windows-runtime-'+'4'*16+'.zip', sha256='4'*64, size=1, launcher_sha256='5'*64,
                        runtime_lock_sha256=old, launcher_source_sha256=same),
        'macos-arm64': dict(filename='macos-arm64-runtime-'+'6'*16+'.zip', sha256='6'*64, size=1,
                            runtime_lock_sha256=old)})))
    monkeypatch.setattr(build_release, 'LOCK', lock)
    monkeypatch.setattr(build_release, 'platform_inputs',
                        lambda target: dict(runtime_lock_sha256=old, launcher_source_sha256=new))
    with pytest.raises(ValueError, match='launcher.c changed'):
        build_release.load_runtime(tmp_path, 'windows')
    monkeypatch.setattr(build_release, 'platform_inputs',
                        lambda target: dict(runtime_lock_sha256=new, launcher_source_sha256=same))
    with pytest.raises(ValueError, match='runtime-lock.json changed'):
        build_release.load_runtime(tmp_path, 'windows')
    lock.write_text(json.dumps(dict(schema_version=1, targets={})))
    with pytest.raises(ValueError, match='old schema'):
        build_release.load_runtime(tmp_path, 'windows')


def test_failed_refresh_keeps_lock_and_previous_bundles(tmp_path, monkeypatch):
    lock, cache, inputs = tmp_path/'lock.json', tmp_path/'cache', tmp_path/'inputs'
    cache.mkdir()
    inputs.mkdir()
    (cache/'windows-old.zip').write_bytes(b'old bundle')
    before = json_bytes(dict(schema_version=2, targets={}))
    lock.write_bytes(before)
    monkeypatch.setattr(build_release, 'LOCK', lock)
    monkeypatch.setattr(build_release, 'platform_inputs', lambda target: dict(runtime_lock_sha256='current'))
    monkeypatch.setattr(build_release, 'runtime_entries',
                        lambda source, target: {'runtime/python': Entry(target.encode(), 0o755),
                                                build_release.LAUNCHER: Entry(b'MZ', 0o755)})
    write_zip(inputs/'goco_invoice_collector.zip', {PLATFORM_INPUTS: Entry(json_bytes(
        dict(runtime_lock_sha256='current', target='windows')))})
    write_zip(inputs/'goco_invoice_collector_macos_arm64.zip', {'Rechnungsabruf/a': Entry(b'')})
    with pytest.raises(ValueError, match='has no Rechnungsabruf/PLATFORM-INPUTS'):
        build_release.bootstrap(cache, inputs, refresh=True)
    assert lock.read_bytes() == before
    assert sorted(path.name for path in cache.iterdir()) == ['windows-old.zip']
    write_zip(inputs/'goco_invoice_collector_macos_arm64.zip', {PLATFORM_INPUTS: Entry(json_bytes(
        dict(runtime_lock_sha256='stale', target='macos-arm64')))})
    with pytest.raises(ValueError, match='runtime_lock_sha256 differs'):
        build_release.bootstrap(cache, inputs, refresh=True)
    assert lock.read_bytes() == before
    write_zip(inputs/'goco_invoice_collector_macos_arm64.zip', {PLATFORM_INPUTS: Entry(json_bytes(
        dict(runtime_lock_sha256='current', target='macos-arm64')))})
    records = build_release.bootstrap(cache, inputs, refresh=True)
    assert json.loads(lock.read_text())['targets'] == records
    assert (cache/'windows-old.zip').read_bytes() == b'old bundle'
    for record in records.values():
        assert sha256((cache/record['filename']).read_bytes()) == record['sha256']


def test_restore_never_changes_lock_and_rejects_different_runtime(tmp_path, monkeypatch):
    lock, cache, inputs = tmp_path/'lock.json', tmp_path/'cache', tmp_path/'inputs'
    inputs.mkdir()
    for filename in ('goco_invoice_collector.zip', 'goco_invoice_collector_macos_arm64.zip'):
        write_zip(inputs/filename, {'Rechnungsabruf/a': Entry(b'')})
    monkeypatch.setattr(build_release, 'LOCK', lock)
    with pytest.raises(ValueError, match='No runtime lock'):
        build_release.bootstrap(cache, inputs)
    before = json_bytes(dict(schema_version=2, targets={
        target: dict(filename=f'{target}-runtime-{"7"*16}.zip', sha256='7'*64, size=1, runtime_lock_sha256='8'*64,
                     launcher_sha256='9'*64, launcher_source_sha256='0'*64) for target in build_release.TARGETS}))
    lock.write_bytes(before)
    monkeypatch.setattr(build_release, 'runtime_entries', lambda source, target: {'runtime/x': Entry(b'new')})
    with pytest.raises(ValueError, match='differs from the pinned bundle'):
        build_release.bootstrap(cache, inputs)
    assert lock.read_bytes() == before
    assert not list(cache.iterdir())


def test_package_refuses_application_files_it_would_not_ship(tmp_path, monkeypatch):
    (tmp_path/'src/goco').mkdir(parents=True)
    (tmp_path/'src/goco/__init__.py').write_text('')
    (tmp_path/'src/goco/patterns.json').write_text('{}')
    monkeypatch.setattr(build_release, 'ROOT', tmp_path)
    with pytest.raises(ValueError, match='patterns.json would be missing'):
        build_release.app_entries('site/', BUILD, 'windows')


# --- Release integrity -------------------------------------------------------------------------

X86_64 = 0x01000007


def thin(cpu):
    return (0xfeedfacf).to_bytes(4, 'little') + cpu.to_bytes(4, 'little') + bytes(24)


def fat(*cpus, magic=0xcafebabe):
    size = 20 if magic == 0xcafebabe else 32
    header = magic.to_bytes(4, 'big') + len(cpus).to_bytes(4, 'big')
    offset, bodies = 8 + size*len(cpus), b''
    for cpu in cpus:
        body = thin(cpu)
        if size == 20:
            header += cpu.to_bytes(4, 'big') + bytes(4) + (offset+len(bodies)).to_bytes(4, 'big') \
                + len(body).to_bytes(4, 'big') + bytes(4)
        else:
            header += cpu.to_bytes(4, 'big') + bytes(4) + (offset+len(bodies)).to_bytes(8, 'big') \
                + len(body).to_bytes(8, 'big') + bytes(8)
        bodies += body
    return header + bodies


@pytest.mark.parametrize('data, expected', [
    (thin(build_release.CPU_ARM64), True),
    (thin(X86_64), False),
    (fat(X86_64, build_release.CPU_ARM64), True),
    (fat(build_release.CPU_ARM64, magic=0xcafebabf), True),
    (fat(X86_64), False),
    (fat(X86_64, build_release.CPU_ARM64)[:40], False),
    (bytes.fromhex('cafebabe0000003400000041'), False),  # Java class file, same magic
    (b'MZ' + bytes(30), False),
    (b'', False),
])
def test_mach_o_must_contain_arm64_code(data, expected):
    assert build_release.macho_has_arm64(data) is expected


def mac_runtime(python):
    return {'runtime/bin/python3.12': Entry(python, 0o755)}


def test_mac_runtime_python_must_be_arm64(tmp_path, monkeypatch):
    runtime_root(tmp_path, monkeypatch, [], [])
    build_release.check_runtime(mac_runtime(thin(build_release.CPU_ARM64)), 'macos-arm64')
    build_release.check_runtime(mac_runtime(fat(X86_64, build_release.CPU_ARM64)), 'macos-arm64')
    with pytest.raises(ValueError, match='not an arm64 Mach-O'):
        build_release.check_runtime(mac_runtime(thin(X86_64)), 'macos-arm64')
    with pytest.raises(ValueError, match='not an arm64 Mach-O'):
        build_release.check_runtime(mac_runtime(fat(X86_64)), 'macos-arm64')
    with pytest.raises(ValueError, match='not executable'):
        build_release.check_runtime({'runtime/bin/python3.12': Entry(thin(build_release.CPU_ARM64))},
                                    'macos-arm64')
    with pytest.raises(ValueError, match='has no runtime/bin/python3.12'):
        build_release.check_runtime({}, 'macos-arm64')


def rewrite_release(folder, change):
    record = json.loads((folder/'release.json').read_text())
    change(record)
    (folder/'release.json').write_bytes(json_bytes(record))
    (folder/'SHA256SUMS.txt').write_text(''.join(
        value['sha256']+'  '+name+'\n' for name, value in sorted(record['artifacts'].items())))


def test_release_must_list_both_targets_with_known_schema(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    mac = 'goco_invoice_collector_macos_arm64.zip'
    rewrite_release(output, lambda record: record['artifacts'].pop(mac))
    with pytest.raises(ValueError, match='exactly'):
        verify_release(output)
    rewrite_release(output, lambda record: record.update(schema_version=2))
    with pytest.raises(ValueError, match='schema_version'):
        verify_release(output)


def test_release_targets_must_match_their_file_names(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    def swap(record):
        windows, mac = record['artifacts'].values()
        windows['target'], mac['target'] = mac['target'], windows['target']
    rewrite_release(output, swap)
    with pytest.raises(ValueError, match='is not the'):
        verify_release(output)


def test_release_json_is_published_last_and_an_interrupted_copy_is_no_release(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    first = build_release.build_release(output, tmp_path/'cache')
    replaced, real_replace = [], build_release.os.replace
    def replace(source, target):
        if Path(target).parent == output and Path(target).name == 'release.json':
            raise OSError('interrupted')
        replaced.append(Path(target).name)
        real_replace(source, target)
    monkeypatch.setattr(build_release.os, 'replace', replace)
    with pytest.raises(OSError, match='interrupted'):
        build_release.build_release(output, tmp_path/'cache')
    assert replaced[-1] == 'SHA256SUMS.txt'
    assert not (output/'release.json').exists()
    with pytest.raises(ValueError, match='no release.json'):
        verify_release(output)
    assert verify_release(output/'releases'/BUILD['build_id']) == first
    monkeypatch.setattr(build_release.os, 'replace', real_replace)
    assert build_release.build_release(output, tmp_path/'cache') == first
    assert verify_release(output) == first


def test_existing_build_id_with_an_extra_file_is_never_overwritten(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    (output/'releases'/BUILD['build_id']/'notes.txt').write_text('added later')
    with pytest.raises(ValueError, match='unexpected notes.txt'):
        build_release.build_release(output, tmp_path/'cache')
    assert (output/'releases'/BUILD['build_id']/'notes.txt').read_text() == 'added later'


# --- Build provenance --------------------------------------------------------------------------

needs_git = pytest.mark.skipif(shutil.which('git') is None, reason='git is not installed')


def git_repository(root):
    def run(*arguments):
        subprocess.run(['git', '-C', str(root), '-c', 'user.name=Test', '-c', 'user.email=test@example.test',
                        '-c', 'core.autocrlf=false', *arguments], check=True, capture_output=True)
    (root/'src/goco').mkdir(parents=True)
    (root/'packaging').mkdir()
    (root/'config').mkdir()
    (root/'pyproject.toml').write_text('[project]'+chr(10)+'version = "0.2.0"'+chr(10))
    (root/'requirements-lock.txt').write_text('')
    (root/'config/manager.example.json').write_text('{}')
    (root/'config/card_users.example.json').write_text('{}')
    (root/'src/goco/app.py').write_text('print(1)'+chr(10))
    (root/'src/goco/old.py').write_text('print(0)'+chr(10))
    (root/'.gitignore').write_text('secret_*.py'+chr(10)+'notes/'+chr(10))
    run('init', '--quiet')
    run('add', '.')
    run('commit', '--quiet', '-m', 'initial')
    return run


@needs_git
def test_provenance_records_commit_and_changed_release_inputs(tmp_path, monkeypatch):
    git_repository(tmp_path)
    monkeypatch.setattr(build_release, 'ROOT', tmp_path)
    clean = build_release.provenance(identity(tmp_path))
    assert len(clean['git_commit']) == 40 and clean['git_dirty'] is False
    assert clean['changed_release_inputs'] == []
    (tmp_path/'src/goco/app.py').write_text('print(2)'+chr(10))
    (tmp_path/'src/goco/old.py').unlink()
    (tmp_path/'src/goco/secret_local.py').write_text('ignored, but packaged')
    (tmp_path/'notes').mkdir()
    (tmp_path/'notes/todo.txt').write_text('ignored, not packaged')
    (tmp_path/'README.md').write_text('untracked, not packaged')
    build = identity(tmp_path)
    dirty = build_release.provenance(build)
    assert dirty['git_commit'] == clean['git_commit'] and dirty['git_dirty'] is True
    assert dirty['changed_release_inputs'] == ['src/goco/app.py', 'src/goco/old.py', 'src/goco/secret_local.py']
    assert dirty['build_id'] == build['build_id']


def test_provenance_outside_git_and_warnings(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(build_release, 'git', lambda *arguments: None)
    record = build_release.provenance(BUILD)
    assert record['git_commit'] is None and record['changed_release_inputs'] is None
    build_release.warn_provenance(record)
    assert 'no Git commit' in capsys.readouterr().err
    build_release.warn_provenance(dict(record, git_commit='a'*40, git_dirty=True, changed_release_inputs=['x.py']))
    assert 'dirty work tree. 1 release input' in capsys.readouterr().err
    build_release.warn_provenance(dict(record, git_commit='a'*40, git_dirty=True, changed_release_inputs=[]))
    assert 'outside the release inputs' in capsys.readouterr().err
    build_release.warn_provenance(dict(record, git_commit='a'*40, git_dirty=False, changed_release_inputs=[]))
    assert capsys.readouterr().err == ''


def test_provenance_stays_outside_the_reproducible_release(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    states = iter([b'a'*40, b' M src/goco/app.py'+bytes(1), b'b'*40, b''])
    monkeypatch.setattr(build_release, 'git', lambda *arguments: next(states))
    record = build_release.build_release(output, tmp_path/'cache')
    folder = output/'releases'/BUILD['build_id']
    first = json.loads((folder/'provenance.json').read_text())
    assert first['git_commit'] == 'a'*40 and first['changed_release_inputs'] == ['src/goco/app.py']
    assert (output/'provenance.json').read_bytes() == (folder/'provenance.json').read_bytes()
    assert 'provenance.json' not in (folder/'SHA256SUMS.txt').read_text()
    assert 'provenance' not in json.dumps(record)
    zips = {name: (folder/name).read_bytes() for name in record['artifacts']}
    # A clean rerun of the same build ID reproduces the release and keeps the first provenance.
    assert build_release.build_release(output, tmp_path/'cache') == record
    assert json.loads((folder/'provenance.json').read_text()) == first
    assert {name: (folder/name).read_bytes() for name in record['artifacts']} == zips


def bundle_lock(tmp_path, monkeypatch):
    cache, lock = tmp_path/'cache', tmp_path/'lock.json'
    cache.mkdir()
    targets = {}
    for target in build_release.TARGETS:
        data = ('bundle '+target).encode()
        name = f'{target}-runtime-{sha256(data)[:16]}.zip'
        (cache/name).write_bytes(data)
        targets[target] = dict(filename=name, sha256=sha256(data), size=len(data))
    lock.write_bytes(json_bytes(dict(schema_version=2, targets=targets)))
    monkeypatch.setattr(build_release, 'LOCK', lock)
    monkeypatch.setattr(build_release, 'load_lock', lambda: json.loads(lock.read_text()))
    return cache, targets


def test_backup_copies_and_verifies_pinned_bundles(tmp_path, monkeypatch):
    cache, targets = bundle_lock(tmp_path, monkeypatch)
    backup = tmp_path/'backup'
    names = build_release.backup_runtimes(cache, backup)
    assert len(names) == 3
    for record in targets.values():
        assert sha256((backup/record['filename']).read_bytes()) == record['sha256']
    assert build_release.backup_runtimes(cache, backup) == names
    first = backup/targets['windows']['filename']
    first.write_bytes(b'damaged')
    with pytest.raises(ValueError, match='not replaced'):
        build_release.backup_runtimes(cache, backup)
    assert first.read_bytes() == b'damaged'
    (cache/targets['macos-arm64']['filename']).write_bytes(b'corrupt')
    with pytest.raises(ValueError, match='differs from the lock'):
        build_release.backup_runtimes(cache, tmp_path/'other')
    assert not list((tmp_path/'other').glob('*.zip'))


# --- Filesystem safety and controlled errors ----------------------------------------------------

@pytest.mark.parametrize('name', ['R/CON', 'R/aux.py', 'R/lib/lpt1.txt', 'R/Nul.tar.gz', 'R/COM¹', 'R/com0',
                                  'R/name.', 'R/name ', 'R/a<b', 'R/a|b', 'R/a?', 'R/tab'+chr(9)+'x', 'C:/x'])
def test_names_windows_cannot_create_are_rejected(tmp_path, name):
    with pytest.raises(ValueError, match='reserved Windows name|dot or space|Unsafe'):
        write_zip(tmp_path/'bad.zip', {name: Entry(b'x')})


def test_similar_but_valid_names_are_kept(tmp_path):
    entries = {name: Entry(b'x') for name in ('R/console.py', 'R/auxiliary.txt', 'R/com10', 'R/.hidden', 'R/nul_x')}
    write_zip(tmp_path/'ok.zip', entries)
    assert read_entries(tmp_path/'ok.zip') == entries


def test_names_that_differ_only_by_unicode_normalization_are_rejected(tmp_path):
    composed, decomposed = 'R/Bel'+chr(0xe4)+'ge.txt', 'R/Bela'+chr(0x308)+'ge.txt'
    with pytest.raises(ValueError, match='Unicode normalization'):
        write_zip(tmp_path/'bad.zip', {composed: Entry(b'a'), decomposed: Entry(b'b')})
    with pytest.raises(ValueError, match='case'):
        write_zip(tmp_path/'bad.zip', {'R/STRASSE.txt': Entry(b'a'), 'R/stra'+chr(0xdf)+'e.txt': Entry(b'b')})


@pytest.mark.parametrize('entries, message', [
    ({'R/a/up': Entry(b'..', 0o755, True), 'R/a/f': Entry(b'')}, 'contains it'),
    ({'R/a/self': Entry(b'.', 0o755, True), 'R/a/f': Entry(b'')}, 'contains it'),
    ({'R/x': Entry(b'y', 0o755, True), 'R/y': Entry(b'x', 0o755, True)}, 'Symlink loop: R/x -> R/y -> R/x'),
    ({'R/lib/to_d': Entry(b'../d', 0o755, True), 'R/d/to_lib': Entry(b'../lib', 0o755, True),
      'R/lib/f': Entry(b''), 'R/d/f': Entry(b'')}, 'loop risk'),
    ({'R/x': Entry(b'y', 0o755, True), 'R/y': Entry(b'../../etc', 0o755, True)}, 'leaves'),
    ({'R/x': Entry(b'y', 0o755, True), 'R/y': Entry(b'gone', 0o755, True)}, 'missing'),
    ({'R/x': Entry(b'C:/Windows', 0o755, True)}, 'relative'),
    ({'R/x': Entry(bytes([255]), 0o755, True)}, 'UTF-8'),
])
def test_symlink_loops_and_chains_are_checked(tmp_path, entries, message):
    with pytest.raises(ValueError, match=message):
        write_zip(tmp_path/'bad.zip', entries)


def test_symlink_chains_to_files_and_one_folder_link_are_kept():
    check_entries({'R/lib/libz.dylib': Entry(b'libz.1.dylib', 0o755, True),
                   'R/lib/libz.1.dylib': Entry(b'libz.1.3.dylib', 0o755, True),
                   'R/lib/libz.1.3.dylib': Entry(b'z', 0o755),
                   'R/lib/python3.1': Entry(b'python3.12', 0o755, True),
                   'R/lib/python3.12/os.py': Entry(b'x'),
                   'R/bin/python3': Entry(b'python3.12', 0o755, True), 'R/bin/python3.12': Entry(b'p', 0o755)})


def archive_with_manifest(path, change):
    entries = packaged({'Rechnungsabruf/a.txt': Entry(b'a')})
    info = json.loads(entries[MANIFEST].data)
    data = change(info)
    entries[MANIFEST] = Entry(data if isinstance(data, bytes) else json_bytes(info))
    write_zip(path, entries)
    return path


@pytest.mark.parametrize('change, message', [
    (lambda info: b'{not json', 'not valid JSON'),
    (lambda info: b'[]', 'JSON object'),
    (lambda info: info.update(schema_version=2), 'unknown schema'),
    (lambda info: info.update(target='linux'), 'unknown target'),
    (lambda info: info.pop('build_id'), "'build_id' is missing"),
    (lambda info: info.update(files=[]), "'files' is missing"),
    (lambda info: info['files']['Rechnungsabruf/a.txt'].update(size='1'), "'size' is missing"),
    (lambda info: info['files']['Rechnungsabruf/a.txt'].update(symlink=0), "'symlink' is missing"),
    (lambda info: info['files']['Rechnungsabruf/a.txt'].update(sha256='abc'), 'not a SHA-256'),
    (lambda info: info['files'].update({'Rechnungsabruf/../x': {}}), 'Unsafe'),
    (lambda info: info['files'].update({'Other/x': dict(sha256='a'*64, size=0, mode=420, symlink=False)}),
     'outside the package'),
])
def test_invalid_manifests_are_reported_not_crashing(tmp_path, change, message):
    with pytest.raises(ValueError, match=message):
        verify_archive(archive_with_manifest(tmp_path/'release.zip', change))


def test_invalid_displayed_build_information_is_reported(tmp_path):
    entries = packaged({})
    entries[INFO] = Entry(b'["not", "an", "object"]')
    entries[MANIFEST] = Entry(json_bytes(manifest({INFO: entries[INFO]}, BUILD, 'windows', RUNTIME_SHA)))
    write_zip(tmp_path/'release.zip', entries)
    with pytest.raises(ValueError, match='JSON object'):
        verify_archive(tmp_path/'release.zip')


def test_damaged_zip_is_reported(tmp_path):
    (tmp_path/'broken.zip').write_bytes(b'PK not really')
    with pytest.raises(ValueError, match='not a readable ZIP'):
        verify_archive(tmp_path/'broken.zip')


@pytest.mark.parametrize('change, message', [
    (lambda text: '{broken', 'not valid JSON'),
    (lambda text: text.replace('"artifacts": {', '"artifacts": {"../outside.zip": {}, ', 1), 'exactly'),
    (lambda text: text.replace('"size": ', '"size": "', 1).replace(',\n      "target"', '",\n      "target"', 1),
     "'size' is missing"),
])
def test_invalid_release_json_is_reported(tmp_path, monkeypatch, change, message):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    (output/'release.json').write_text(change((output/'release.json').read_text()))
    with pytest.raises(ValueError, match=message):
        verify_release(output)


@pytest.mark.parametrize('line', ['abc  goco_invoice_collector.zip', 'a'*64+'  ../goco_invoice_collector.zip',
                                  'a'*64+'  sub/goco_invoice_collector.zip', 'a'*64+' goco_invoice_collector.zip'])
def test_malformed_checksum_lines_are_rejected(tmp_path, line):
    (tmp_path/'SHA256SUMS.txt').write_text(line+chr(10))
    with pytest.raises(ValueError, match='Malformed'):
        release_common.read_sums(tmp_path/'SHA256SUMS.txt')


def valid_lock():
    return dict(schema_version=2, targets={
        'windows': dict(filename='windows-runtime-'+'1'*16+'.zip', sha256='1'*64, size=1, launcher_sha256='2'*64,
                        launcher_source_sha256='3'*64, runtime_lock_sha256='4'*64),
        'macos-arm64': dict(filename='macos-arm64-runtime-'+'5'*16+'.zip', sha256='5'*64, size=1,
                            runtime_lock_sha256='6'*64)})


@pytest.mark.parametrize('change, message', [
    (lambda lock: b'{', 'not valid JSON'),
    (lambda lock: lock['targets'].pop('macos-arm64'), 'must pin exactly'),
    (lambda lock: lock['targets']['windows'].update(filename='../../outside.zip'), 'filename must be'),
    (lambda lock: lock['targets']['windows'].update(size=True), "'size' is missing"),
    (lambda lock: lock['targets']['windows'].pop('launcher_sha256'), "'launcher_sha256' is missing"),
    (lambda lock: lock['targets']['macos-arm64'].update(sha256='x'), 'not a SHA-256'),
])
def test_invalid_runtime_lock_is_reported(tmp_path, monkeypatch, change, message):
    lock = valid_lock()
    data = change(lock)
    path = tmp_path/'lock.json'
    path.write_bytes(data if isinstance(data, bytes) else json_bytes(lock))
    monkeypatch.setattr(build_release, 'LOCK', path)
    with pytest.raises(ValueError, match=message):
        build_release.load_lock()


def test_valid_runtime_lock_is_accepted(tmp_path, monkeypatch):
    path = tmp_path/'lock.json'
    path.write_bytes(json_bytes(valid_lock()))
    monkeypatch.setattr(build_release, 'LOCK', path)
    assert build_release.load_lock() == valid_lock()


def test_runtime_metadata_without_name_is_reported(tmp_path, monkeypatch):
    runtime_root(tmp_path, monkeypatch, [], [])
    runtime = windows_runtime({'runtime/Lib/site-packages/x-1.dist-info/METADATA': Entry(b'Version: 1\n')})
    with pytest.raises(ValueError, match='no Name or Version'):
        build_release.check_runtime(runtime, 'windows')


def test_platform_input_with_other_target_or_bad_json_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr(build_release, 'platform_inputs', lambda target: dict(runtime_lock_sha256='1'*64))
    source = tmp_path/'input.zip'
    write_zip(source, {PLATFORM_INPUTS: Entry(json_bytes(dict(runtime_lock_sha256='1'*64, target='windows')))})
    build_release.check_provenance(source, 'windows')
    with pytest.raises(ValueError, match='target differs'):
        build_release.check_provenance(source, 'macos-arm64')
    write_zip(source, {PLATFORM_INPUTS: Entry(b'nonsense')})
    with pytest.raises(ValueError, match='not valid JSON'):
        build_release.check_provenance(source, 'windows')


def test_paths_outside_the_output_are_never_touched(tmp_path):
    output = tmp_path/'dist'
    output.mkdir()
    assert release_common.inside(output/'.release-x', output) == output/'.release-x'
    for path in (output, tmp_path/'elsewhere', output/'..'/'elsewhere', output/'..'):
        with pytest.raises(ValueError, match='Refusing'):
            release_common.inside(path, output)


def test_leftover_symlink_is_removed_without_following_it(tmp_path):
    output, outside = tmp_path/'dist', tmp_path/'precious'
    output.mkdir()
    outside.mkdir()
    (outside/'keep.txt').write_text('keep')
    try:
        (output/(build_release.STAGE_PREFIX+'link')).symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip('creating symlinks needs extra rights on this system')
    build_release.remove_leftovers(output)
    link = output/(build_release.STAGE_PREFIX+'link')
    assert not link.exists() and not link.is_symlink()
    assert (outside/'keep.txt').read_text() == 'keep'


def test_command_line_reports_errors_without_traceback(tmp_path, monkeypatch):
    (tmp_path/'broken.zip').write_bytes(b'nonsense')
    monkeypatch.setattr(sys, 'argv', ['build_release.py', '--verify', str(tmp_path/'broken.zip')])
    with pytest.raises(SystemExit, match='Release build stopped: broken.zip is not a readable ZIP'):
        build_release.main()
    monkeypatch.setattr(sys, 'argv', ['build_release.py', '--verify', str(tmp_path)])
    with pytest.raises(SystemExit, match='has no release.json'):
        build_release.main()


@pytest.mark.parametrize('content', ['[1, 2]', '"text"', '{"version": 2, "build_id": "x"}', '{broken',
                                     bytes([255, 254]).decode('latin-1')])
def test_invalid_bundled_build_information_falls_back(monkeypatch, tmp_path, content):
    from goco import build_info
    (tmp_path/'_build_info.json').write_text(content, encoding='latin-1')
    monkeypatch.setattr(build_info.resources, 'files', lambda name: tmp_path)
    assert build_info.build_info()['build_id'] == 'development'
    assert 'Build development' in build_info.version_label()


# --- Review fixes ------------------------------------------------------------------------------

@pytest.mark.parametrize('data', [
    thin(build_release.CPU_ARM64)[:8],                                   # truncated header
    (0xfeedfacf).to_bytes(4, 'little') + build_release.CPU_ARM64.to_bytes(4, 'little')
    + (2).to_bytes(4, 'little') + bytes(20),                            # arm64e only
])
def test_truncated_or_arm64e_mach_o_is_refused(data):
    assert build_release.macho_has_arm64(data) is False


def test_universal_file_with_arm64e_before_arm64_is_accepted():
    arm64e = (0xfeedfacf).to_bytes(4, 'little') + build_release.CPU_ARM64.to_bytes(4, 'little') \
        + (2).to_bytes(4, 'little') + bytes(20)
    data = fat(build_release.CPU_ARM64, build_release.CPU_ARM64)
    first = 8 + 2*20
    data = data[:first] + arm64e + data[first+32:]
    assert build_release.macho_has_arm64(data) is True
    assert build_release.macho_has_arm64(data[:first+32]) is False  # second slice cut off


@pytest.mark.parametrize('entries', [
    {'R/lib': Entry(b'x'), 'R/Lib/a': Entry(b'y')},
    {'R/Lib/a': Entry(b'x'), 'R/lib/b': Entry(b'y')},
    {'R/Bel'+chr(0xe4)+'ge/a': Entry(b'x'), 'R/Bela'+chr(0x308)+'ge/b': Entry(b'y')},
])
def test_folders_that_differ_only_by_case_or_normalization_are_rejected(tmp_path, entries):
    with pytest.raises(ValueError, match='differ only by case'):
        write_zip(tmp_path/'bad.zip', entries)


@pytest.mark.parametrize('name', ['R/CONIN$', 'R/conout$.txt'])
def test_console_device_names_are_rejected(tmp_path, name):
    with pytest.raises(ValueError, match='reserved Windows name'):
        write_zip(tmp_path/'bad.zip', {name: Entry(b'')})


@needs_git
def test_provenance_lists_inputs_in_ignored_folders_and_renamed_inputs(tmp_path, monkeypatch):
    run = git_repository(tmp_path)
    monkeypatch.setattr(build_release, 'ROOT', tmp_path)
    (tmp_path/'.gitignore').write_text('src/goco/local/'+chr(10))
    run('add', '.gitignore')
    run('commit', '--quiet', '-m', 'ignore local')
    (tmp_path/'src/goco/local').mkdir()
    (tmp_path/'src/goco/local/secret.py').write_text('shipped, but ignored by Git')
    record = build_release.provenance(identity(tmp_path))
    assert record['changed_release_inputs'] == ['src/goco/local/secret.py']
    (tmp_path/'src/goco/local/secret.py').unlink()
    run('mv', 'src/goco/app.py', 'src/goco/renamed.py')
    record = build_release.provenance(identity(tmp_path))
    assert record['changed_release_inputs'] == ['src/goco/app.py', 'src/goco/renamed.py']


def test_cleanup_keeps_files_it_did_not_create(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    output.mkdir()
    for name in ('.release-notes.md', '.settings.pending', '.release-abc'):
        (output/name).write_text('mine')
    (output/'.goco_invoice_collector.zip.pending').write_bytes(b'half')
    build_release.build_release(output, tmp_path/'cache')
    for name in ('.release-notes.md', '.settings.pending', '.release-abc'):
        assert (output/name).read_text() == 'mine'
    assert not (output/'.goco_invoice_collector.zip.pending').exists()


@pytest.mark.skipif(sys.platform != 'win32', reason='junctions exist only on Windows')
def test_leftover_junction_is_removed_without_following_it(tmp_path):
    output, outside = tmp_path/'dist', tmp_path/'precious'
    output.mkdir()
    outside.mkdir()
    (outside/'keep.txt').write_text('keep')
    junction = output/(build_release.STAGE_PREFIX+'junction')
    subprocess.run(['cmd', '/c', 'mklink', '/J', str(junction), str(outside)], check=True, capture_output=True)
    build_release.remove_leftovers(output)
    assert not junction.exists() and not junction.is_junction()
    assert (outside/'keep.txt').read_text() == 'keep'


def test_release_folder_must_carry_its_build_id(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    copy = output/'releases'/('0.2.0+'+'0'*12)
    shutil.copytree(output/'releases'/BUILD['build_id'], copy)
    monkeypatch.setattr(sys, 'argv', ['build_release.py', '--verify', str(copy)])
    with pytest.raises(SystemExit, match='must be named after its build ID'):
        build_release.main()
    monkeypatch.setattr(sys, 'argv', ['build_release.py', '--verify', str(output/'releases'/BUILD['build_id'])])
    build_release.main()


@pytest.mark.parametrize('change, message', [
    (lambda record: record.update(build_id='../../outside'), 'invalid build_id'),
    (lambda record: record.update(reproducibility_checked='yes'), 'reproducibility_checked'),
    (lambda record: record.pop('reproducibility_checked'), 'reproducibility_checked'),
])
def test_release_json_build_id_and_reproducibility_flag_are_checked(tmp_path, monkeypatch, change, message):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    rewrite_release(output, change)
    with pytest.raises(ValueError, match=message):
        verify_release(output)


def test_release_without_reproducibility_check_verifies_with_a_note(tmp_path, monkeypatch, capsys):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    rewrite_release(output, lambda record: record.update(reproducibility_checked=False))
    monkeypatch.setattr(sys, 'argv', ['build_release.py', '--verify', str(output)])
    build_release.main()
    assert 'without the reproducibility check' in capsys.readouterr().out


def test_unusable_version_stops_before_anything_is_written(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    monkeypatch.setattr(build_release, 'identity', lambda: dict(BUILD, version='../x', build_id='../x+'+'e'*12))
    with pytest.raises(ValueError, match='unusable build ID'):
        build_release.build_release(output, tmp_path/'cache')
    assert not (output/'releases').exists() and not (tmp_path/('x+'+'e'*12)).exists()


def test_older_release_without_provenance_removes_stale_latest_provenance(tmp_path, monkeypatch):
    output = fake_release(monkeypatch, tmp_path)
    build_release.build_release(output, tmp_path/'cache')
    (output/'releases'/BUILD['build_id']/'provenance.json').unlink()
    (output/'provenance.json').write_text('{"build_id": "someone else"}')
    build_release.build_release(output, tmp_path/'cache')
    assert not (output/'provenance.json').exists()


def test_backup_command_line_and_backup_used_as_cache(tmp_path, monkeypatch):
    cache, targets = bundle_lock(tmp_path, monkeypatch)
    backup = tmp_path/'backup'
    monkeypatch.setattr(sys, 'argv', ['build_release.py', '--cache', str(cache), '--backup-runtimes', str(backup)])
    build_release.main()
    monkeypatch.setattr(build_release, 'platform_inputs', lambda target: {})
    monkeypatch.setattr(build_release, 'read_entries', lambda path: {})
    monkeypatch.setattr(build_release, 'check_runtime', lambda entries, target: None)
    entries, digest = build_release.load_runtime(backup, 'macos-arm64')
    assert digest == targets['macos-arm64']['sha256']
    (backup/targets['windows']['filename']).write_bytes(b'')
    monkeypatch.setattr(sys, 'argv', ['build_release.py', '--cache', str(cache), '--backup-runtimes', str(backup)])
    with pytest.raises(SystemExit, match='not replaced'):
        build_release.main()


def test_duplicate_distribution_metadata_is_rejected(tmp_path, monkeypatch):
    runtime_root(tmp_path, monkeypatch, ['requests==2.34.2'], ['requests>=2'])
    entries = windows_runtime(metadata('requests', '2.34.2'))
    entries['runtime/Lib/site-packages/duplicate.dist-info/METADATA'] = next(iter(metadata('Requests', '2.34.2').values()))
    with pytest.raises(ValueError, match='Duplicate distribution'):
        build_release.check_runtime(entries, 'windows')


@pytest.mark.parametrize('mode', [0o104755, 0o020644, 0o100000])
def test_read_zip_rejects_special_rights_types_and_zero_permissions(tmp_path, mode):
    import zipfile
    path = tmp_path / 'unsupported.zip'
    entry = zipfile.ZipInfo('Rechnungsabruf/file')
    entry.create_system = 3
    entry.external_attr = mode << 16
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr(entry, b'content')
    with pytest.raises(ValueError, match='Unsupported ZIP'):
        read_entries(path)


def internal_folder(tmp_path, data=None, name='card_users.json'):
    folder = tmp_path/'INV'
    folder.mkdir(parents=True, exist_ok=True)
    data = data or {'VA': {'email': 'va.person@example.test', 'statement_folder': 'Kreditkarte LBBW VA', 'card_last4': '8292'},
                    'VL': {'email': 'vl.person@example.test', 'statement_folder': 'Kreditkarte LBBW VL -5384', 'card_last4': '5384'},
                    'Admin': {'email': 'admin.person@example.test', 'statement_folder': ['Kreditkarte LBBW VL -5384', 'Kreditkarte LBBW VA'],
                              'card_last4': ['5384', '8292']}}
    (folder/name).write_text(json.dumps(data), encoding='utf-8')
    return folder


def test_internal_build_needs_a_complete_card_users_file(tmp_path, monkeypatch):
    monkeypatch.setattr(build_release, 'INTERNAL_CONFIG', tmp_path/'missing.txt')
    with pytest.raises(ValueError, match='kein Ordner'):
        build_release.internal_card_users()
    with pytest.raises(ValueError, match='umbenennen'):  # a doubled .json extension is named in the error
        build_release.internal_card_users(internal_folder(tmp_path, name='card_users.json.json'))
    placeholder = internal_folder(tmp_path / 'p', {'VA': {'email': 'VA_EMAIL_PLACEHOLDER', 'statement_folder': 'A',
                                                          'card_last4': '8292'}})
    with pytest.raises(ValueError, match='echte E-Mail'):
        build_release.internal_card_users(placeholder)
    pointer = tmp_path/'internal-config.txt'
    pointer.write_text(str(internal_folder(tmp_path)), encoding='utf-8')
    monkeypatch.setattr(build_release, 'INTERNAL_CONFIG', pointer)
    data = build_release.internal_card_users()
    assert json.loads(data)['Admin']['card_last4'] == ['5384', '8292']


def test_internal_build_ships_the_file_under_its_own_build_id(tmp_path, monkeypatch):
    marker = tmp_path/'lock.json'
    marker.write_text('{}')
    monkeypatch.setattr(build_release, 'LOCK', marker)
    monkeypatch.setattr(build_release, 'identity', lambda: BUILD)
    monkeypatch.setattr(build_release, 'git', lambda *arguments: None)

    def entries(cache, info, target):
        files = {'Rechnungsabruf/app.py': Entry(b'app')}
        if info.get('card_users'):
            files['Rechnungsabruf/Konfiguration/card_users.json'] = Entry(info['card_users'])
        return packaged(files, target, info)
    monkeypatch.setattr(build_release, 'release_entries', entries)
    data = build_release.internal_card_users(internal_folder(tmp_path))
    generic = build_release.build_release(tmp_path/'dist', tmp_path/'cache')
    internal = build_release.build_release(tmp_path/'dist', tmp_path/'cache', data)
    assert generic['build_id'] == BUILD['build_id'] and 'edition' not in generic
    assert internal['build_id'] != generic['build_id'] and internal['edition'] == 'internal'
    assert verify_release(tmp_path/'dist'/'releases'/internal['build_id']) == internal
    import zipfile
    with zipfile.ZipFile(tmp_path/'dist'/'releases'/internal['build_id']/'goco_invoice_collector.zip') as archive:
        assert archive.read('Rechnungsabruf/Konfiguration/card_users.json') == data
    with zipfile.ZipFile(tmp_path/'dist'/'releases'/generic['build_id']/'goco_invoice_collector.zip') as archive:
        assert 'Rechnungsabruf/Konfiguration/card_users.json' not in archive.namelist()


def test_real_entries_add_card_users_only_for_internal_builds():
    import inspect
    source = inspect.getsource(build_release.release_entries)
    assert "Konfiguration/card_users.json'] = Entry(build['card_users'])" in source
    assert "if build.get('card_users')" in source
