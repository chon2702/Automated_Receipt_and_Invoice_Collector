"""ZIP export of the receipts collected for a month or year (no network)."""
import hashlib
import zipfile

from goco.view.cli import main
from test_collect_period import NOW, OCTOBER, collector, drive_files, gmail_with
from test_drive import CLAUDE, MIRO, TERMS, setup
from test_gmail_pdf_search import FakeGmail, pdf_part, raw_message


def archive_hashes(store):
    return {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in (store.root / 'documents').rglob('*') if p.is_file()}


def entries(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_month_zip_has_service_folders_exact_originals_and_no_duplicates(config_file):
    cfg, store = setup(config_file)
    drive = drive_files(('f-claude', 'Beleg.pdf', CLAUDE, '2026-10-20T09:00:00Z'),  # same receipt as Gmail
                        ('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z'),
                        ('f-terms', 'agb.pdf', TERMS, '2026-10-20T09:00:00Z'),
                        ('f-undated', 'ohne.pdf', MIRO + b' ', None))
    collector(cfg, store, gmail_with(), drive).collect('2026-10')
    before = archive_hashes(store)
    result = store.export_period_zip('2026-10', ['2026-10'])
    files = entries(result['path'])
    assert result['path'].endswith('Belege-2026-10.zip')
    pdfs = {name: data for name, data in files.items() if name != 'LIESMICH.txt'}
    # vendor/service/file; the receipt found by Gmail and Drive is in the ZIP once.
    assert sorted(name.split('/')[:2] for name in pdfs) == [['anthropic', 'anthropic-claude'], ['miro', 'miro']]
    assert sorted(pdfs.values()) == sorted([CLAUDE, MIRO])
    assert TERMS not in pdfs.values() and MIRO + b' ' not in pdfs.values()  # unrelated, undated
    assert 'nicht' in files['LIESMICH.txt'].decode('utf-8') and 'Rechnungsdatum' in files['LIESMICH.txt'].decode('utf-8')
    assert result['documents'] == 2 and result['services'] == {'anthropic': 1, 'miro': 1}
    assert archive_hashes(store) == before


def test_year_zip_contains_each_original_once_and_months_stay_isolated(config_file):
    cfg, store = setup(config_file)
    # The same Claude receipt: Gmail in October, Drive uploaded in November.
    drive = drive_files(('f-claude', 'Beleg.pdf', CLAUDE, '2026-11-03T09:00:00Z'),
                        ('f-miro', 'scan.pdf', MIRO, '2026-02-03T09:00:00Z'))
    collector(cfg, store, gmail_with(), drive).collect('2026')
    year = store.export_period_zip('2026', [f'2026-{m:02d}' for m in range(1, 13)])
    assert year['documents'] == 2 and year['duplicates'] == 1
    assert sorted(v for k, v in entries(year['path']).items() if k != 'LIESMICH.txt') == sorted([CLAUDE, MIRO])
    february = entries(store.export_period_zip('2026-02', ['2026-02'])['path'])
    assert [v for k, v in february.items() if k != 'LIESMICH.txt'] == [MIRO]
    december = store.export_period_zip('2026-12', ['2026-12'])
    assert december['documents'] == 0


def test_identical_bytes_under_two_accounts_are_exported_once(config_file):
    cfg, store = setup(config_file)
    collector(cfg, store, gmail_with(), drive_files()).collect('2026-10')
    doc, = store.documents()
    # A second archive record with the same bytes (e.g. an earlier mailbox) in the same month folder.
    from goco.models import DocumentCandidate, InvoiceMetadata, SourceRef
    other = store.ingest(DocumentCandidate('miro', 'miro', 'receipt', 'r.pdf', CLAUDE,
                                           SourceRef('manual', 'x', mailbox_id='mail'), InvoiceMetadata(),
                                           owner_id='person1'))
    store.export_month('2026-10', {other.document_id})
    result = store.export_period_zip('2026-10', ['2026-10'])
    assert result['documents'] == 1 and result['duplicates'] == 1


def test_export_period_needs_no_download_and_speaks_german(config_file, capsys, monkeypatch):
    from goco.controller import runner
    cfg, store = setup(config_file)
    collector(cfg, store, gmail_with(), drive_files(('f-miro', 'scan_2026-10.pdf', MIRO, '2026-10-20T09:00:00Z'))).collect('2026-10')

    def no_network(*args, **kwargs):
        raise AssertionError('no download for an export')

    monkeypatch.setattr(runner, 'make_client', no_network)
    monkeypatch.setattr('goco.controller.drive.make_drive_client', no_network)
    assert main(['--config', str(config_file), 'export-period', '2026-10']) == 0
    out = capsys.readouterr().out
    assert 'ZIP-Datei erstellt:' in out and '2 Originale' in out and 'Monat nach Drive-Monatsordner' in out
    assert main(['--config', str(config_file), 'export-period', 'Oktober']) == 2


def test_collect_period_with_zip_collects_then_exports(config_file, capsys, monkeypatch):
    from goco.controller import runner
    setup(config_file)
    monkeypatch.setattr(runner, 'make_client', lambda mailbox, dry_run=False: gmail_with())
    monkeypatch.setattr('goco.controller.drive.make_drive_client',
                        lambda mailbox: drive_files(('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z')))
    assert main(['--config', str(config_file), 'collect-period', '2026-10', '--zip']) == 0
    out = capsys.readouterr().out
    assert 'Gesamt: 2 neue Originale' in out and 'Belege-2026-10.zip' in out
