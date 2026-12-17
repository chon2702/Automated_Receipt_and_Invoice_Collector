"""Card statements from the Drive folder are found, kept apart and compared after a collection."""
from datetime import date
import zipfile

from goco.controller.collect_period import PeriodCollector
from goco.view.cli import main
from test_bank_check import ROWS, statement_text
from test_collect_period import NOW, collector, drive_files, gmail_with
from test_drive import FOLDER_ID, MIRO, TERMS, FakeDrive, setup
from test_pdf_classification import pdf

OCTOBER_STATEMENT = pdf(statement_text().split('\n'))
# Uploaded in November: the statement's own period decides, not the Drive date.
STATEMENT = ('f-stmt', 'Kreditkartenabrechnung_Oktober 2026_XXXX4321.pdf', OCTOBER_STATEMENT, '2026-11-03T08:00:00Z')
RECEIPT = ('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z')
NOT_A_STATEMENT = ('f-fake', 'Kreditkartenabrechnung Hinweise.pdf', TERMS, '2026-10-20T09:00:00Z')


def files_on_disk(root):
    return sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file())


def test_october_collection_finds_statement_and_compares_providers(config_file):
    cfg, store = setup(config_file)
    drive = drive_files(RECEIPT, STATEMENT, NOT_A_STATEMENT)
    summary = collector(cfg, store, gmail_with(), drive).collect('2026-10')
    bank = summary.bank
    assert bank['status'] == 'completed' and (bank['found'], bank['valid']) == (2, 1)
    assert bank['unsupported'] == [('Kreditkartenabrechnung Hinweise.pdf', 'unsupported_format')]
    assert bank['paid_with_receipts'] == ['miro'] and bank['paid_without_receipts'] == ['github', 'microsoft']
    assert bank['receipts_without_payment'] == ['anthropic'] and bank['gaps'] == []
    # Statements are no receipts: not archived, not counted, not in month folders or ZIPs.
    assert sorted(d.vendor_id for d in store.documents()) == ['anthropic', 'miro']
    assert summary.sources['google_drive'].counts['not_receipt'] == 0
    assert summary.sources['google_drive'].stats['statements'] == 2
    kept = [p for p in files_on_disk(store.root) if p.startswith('kartenabrechnungen/')]
    assert len(kept) == 1 and kept[0].startswith('kartenabrechnungen/Karte-4321_2026-10-01_2026-10-31_')
    assert not any('Kreditkarten' in p or 'Karte-' in p for p in files_on_disk(store.root / '2026-10'))
    with zipfile.ZipFile(store.export_period_zip('2026-10', ['2026-10'])['path']) as archive:
        assert OCTOBER_STATEMENT not in [archive.read(n) for n in archive.namelist()]


def test_repeating_the_collection_downloads_nothing_and_stores_no_duplicates(config_file):
    cfg, store = setup(config_file)
    collector(cfg, store, gmail_with(), drive_files(RECEIPT, STATEMENT, NOT_A_STATEMENT)).collect('2026-10')
    before = files_on_disk(store.root / 'documents')
    drive = drive_files(RECEIPT, STATEMENT, NOT_A_STATEMENT)
    again = collector(cfg, store, gmail_with(), drive).collect('2026-10')
    assert drive.downloads == [] and files_on_disk(store.root / 'documents') == before
    assert again.bank['status'] == 'completed' and again.bank['paid_with_receipts'] == ['miro']
    assert again.sources['google_drive'].stats['statements_downloaded'] == 0
    assert len([p for p in files_on_disk(store.root) if p.startswith('kartenabrechnungen/')]) == 1


def test_months_without_statement_and_the_year_show_coverage(config_file):
    cfg, store = setup(config_file)
    september = collector(cfg, store, gmail_with(), drive_files(RECEIPT, STATEMENT)).collect('2026-09')
    assert september.bank['status'] == 'no_coverage' and not september.failed
    year = collector(cfg, store, gmail_with(), drive_files(RECEIPT, STATEMENT)).collect('2026')
    assert year.bank['status'] == 'completed'
    # Not asked for before the card's first statement: the card may not have existed then.
    assert year.bank['gaps'] == [('4321', date(2026, 11, 1), date(2026, 12, 31))]


def test_reconciliation_problems_never_block_receipt_collection(config_file):
    cfg, store = setup(config_file)

    class Offline(FakeDrive):
        def pdf_files(self, folder_id):
            raise RuntimeError('offline')

    summary = collector(cfg, store, gmail_with(), Offline({FOLDER_ID: []}, {})).collect('2026-10')
    assert summary.bank['status'] == 'unavailable' and summary.sources['gmail'].status == 'completed'
    other = pdf(statement_text(rows=ROWS[:3], period='15.10. - 14.11.2026').split('\n'))
    overlapping = ('f-stmt2', 'Kreditkartenabrechnung_November 2026.pdf', other, '2026-11-20T08:00:00Z')
    summary = collector(cfg, store, gmail_with(ident='m2'), drive_files(RECEIPT, STATEMENT, overlapping)).collect('2026-10')
    assert summary.bank['status'] == 'failed' and summary.bank['reason'] == 'overlapping_statements'
    assert summary.new_documents == 1 and not summary.failed


def test_cli_shows_collection_and_card_comparison(config_file, capsys, monkeypatch):
    setup(config_file)
    monkeypatch.setattr('goco.controller.runner.make_client', lambda mailbox, dry_run=False: gmail_with())
    monkeypatch.setattr('goco.controller.drive.make_drive_client',
                        lambda mailbox: drive_files(RECEIPT, STATEMENT, NOT_A_STATEMENT))
    assert main(['--config', str(config_file), 'collect-period', '2026-10']) == 0
    out = capsys.readouterr().out
    assert 'davon 2 Kreditkartenabrechnung(en), getrennt von den Belegen: 2 heruntergeladen' in out
    assert 'Kreditkartenabrechnungen im Drive-Ordner: 2 gefunden, 1 gültig' in out
    assert 'nicht auswertbar: Kreditkartenabrechnung Hinweise.pdf' in out
    assert 'Bezahlt, Beleg vorhanden (1):\n  miro' in out and 'kein Nachweis fehlender Rechnungen' in out


def test_newer_parser_rereads_kept_copy_without_download(config_file, monkeypatch):
    cfg, store = setup(config_file)
    collector(cfg, store, gmail_with(), drive_files(STATEMENT)).collect('2026-10')
    monkeypatch.setattr('goco.models.bank.PARSER_VERSION', 99)
    drive = drive_files(STATEMENT)
    again = collector(cfg, store, gmail_with(), drive).collect('2026-10')
    assert drive.downloads == [] and again.bank['status'] == 'completed'
    assert len([p for p in files_on_disk(store.root) if p.startswith('kartenabrechnungen/')]) == 1


def test_missing_coverage_is_marked_incomplete(config_file):
    from goco.view.diagnostics import bank_check_lines
    cfg, store = setup(config_file)
    year = collector(cfg, store, gmail_with(), drive_files(RECEIPT, STATEMENT)).collect('2026')
    assert year.bank['complete'] is False
    lines = bank_check_lines(year.bank)
    assert lines[0].endswith('– UNVOLLSTÄNDIG') and any(l.startswith('  Achtung: Es fehlen Abrechnungen') for l in lines)
    october = collector(cfg, store, gmail_with(), drive_files(RECEIPT, STATEMENT)).collect('2026-10')
    assert october.bank['complete'] is True and 'UNVOLLSTÄNDIG' not in bank_check_lines(october.bank)[0]
