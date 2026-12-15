"""One collection action for a month or a year: Gmail and Google Drive concurrently (no network)."""
from datetime import datetime
import threading
from zoneinfo import ZoneInfo

import pytest

from goco.controller.collect_period import PeriodCollector, period_months
from goco.models import DocumentCandidate, InvoiceMetadata, SourceRef
from goco.models.integrations.drive import DriveError
from goco.models.integrations.mail.gmail import TransportError
from goco.view.cli import main
from test_drive import ACCOUNTS, CLAUDE, FOLDER_ID, MIRO, FakeDrive, entry, setup
from test_gmail_pdf_search import FakeGmail, pdf_part, raw_message

BERLIN = ZoneInfo('Europe/Berlin')
NOW = datetime(2026, 12, 15, 12, tzinfo=BERLIN)
OCTOBER = 1792000000000  # 14 October 2026, Gmail internalDate in ms


def stamped(file_id, name, content, created):
    return {**entry(file_id, name, content), 'createdTime': created, 'modifiedTime': created}


def gmail_with(content=CLAUDE, ident='m1'):
    return FakeGmail([raw_message(ident, 'colleague@example.test', 'Belege', [pdf_part('r.pdf', content)],
                                  received=OCTOBER)])


def drive_files(*specs):
    items = []
    for file_id, name, content, created in specs:
        item = stamped(file_id, name, content, created) if created else entry(file_id, name, content)
        items.append(item)
    return FakeDrive({FOLDER_ID: items}, {spec[0]: spec[2] for spec in specs})


def collector(cfg, store, gmail, drive, **changes):
    return PeriodCollector(cfg, store, {'mail': gmail}, drive_clients={'mail': drive}, now=NOW, **changes)


def test_period_months_for_month_and_year():
    assert period_months('2026-10', 'Europe/Berlin') == ['2026-10']
    assert period_months('2026', 'Europe/Berlin', NOW) == [f'2026-{m:02d}' for m in range(1, 13)]
    assert period_months('2026', 'Europe/Berlin', datetime(2026, 3, 2, tzinfo=BERLIN)) == ['2026-01', '2026-02', '2026-03']
    with pytest.raises(ValueError):
        period_months('2027', 'Europe/Berlin', NOW)
    with pytest.raises(ValueError):
        period_months('26-10', 'Europe/Berlin')


def test_month_collects_both_sources_into_service_folders(config_file):
    cfg, store = setup(config_file)
    drive = drive_files(('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z'),
                        ('f-old', 'alt.pdf', MIRO + b' ', '2025-03-01T09:00:00Z'),
                        ('f-undated', 'ohne-datum.pdf', CLAUDE + b' ', None))
    summary = collector(cfg, store, gmail_with(), drive).collect('2026-10')
    docs = {d.account_id: d for d in store.documents()}
    assert {'anthropic-claude', 'miro'} <= set(docs)
    for doc in docs.values():
        assert doc.original_path.split('/')[2] == doc.account_id
    gmail, drive_result = summary.sources['gmail'], summary.sources['google_drive']
    assert gmail.status == drive_result.status == 'completed'
    assert gmail.counts['new'] == 1 and drive_result.counts['new'] == 2
    # Outside the period: not downloaded. Without a Drive time: still checked and reported.
    assert drive_result.stats['outside_period'] == 1 and drive_result.stats['period_unknown'] == 1
    assert 'f-old' not in drive.downloads and 'f-undated' in drive.downloads
    assert summary.new_documents == 3 and not summary.failed
    # Drive files are copied into the collection month by their Drive time, like Gmail by receipt time.
    month_files = {p.name.split('-')[0] for p in (store.root / '2026-10').rglob('*.pdf')}
    assert 'scan' in month_files and 'r' in month_files
    # No Drive or email time becomes an invoice date.
    assert all(not d.metadata.get('issue_date') for d in store.documents())


def test_year_collects_every_started_month_once(config_file):
    cfg, store = setup(config_file)
    gmail = gmail_with()
    drive = drive_files(('f-miro', 'scan.pdf', MIRO, '2026-02-03T09:00:00Z'))
    summary = collector(cfg, store, gmail, drive).collect('2026')
    assert summary.months == [f'2026-{m:02d}' for m in range(1, 13)]
    assert len(summary.sources['gmail'].run_ids) == 12 and len(summary.sources['google_drive'].run_ids) == 1
    assert summary.new_documents == 2
    assert sorted(d.account_id for d in store.documents()) == ['anthropic-claude', 'miro']
    assert (store.root / '2026-02').is_dir() and (store.root / '2026-10').is_dir()


def test_sources_run_concurrently(config_file):
    cfg, store = setup(config_file)
    meeting = threading.Barrier(2, timeout=5)

    class WaitingGmail(FakeGmail):
        def list_messages(self, query, page_token=None):
            if not self.queries and page_token is None:
                meeting.wait()  # only passes when Drive is running at the same time
            return super().list_messages(query, page_token)

    class WaitingDrive(FakeDrive):
        def pdf_files(self, folder_id):
            meeting.wait()
            return super().pdf_files(folder_id)

    gmail = WaitingGmail([raw_message('m1', 'x@example.test', 'Belege', [pdf_part('r.pdf', CLAUDE)], received=OCTOBER)])
    drive = WaitingDrive({FOLDER_ID: [stamped('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z')]}, {'f-miro': MIRO})
    summary = collector(cfg, store, gmail, drive).collect('2026-10')
    assert summary.sources['gmail'].status == summary.sources['google_drive'].status == 'completed'
    assert summary.new_documents == 2


def test_same_receipt_found_by_both_sources_at_once_is_stored_once(config_file):
    cfg, store = setup(config_file)
    together = threading.Barrier(2, timeout=5)
    ingest = store.ingest

    def racing_ingest(candidate):
        together.wait()  # Gmail and Drive reach the store at the same moment
        return ingest(candidate)

    store.ingest = racing_ingest
    drive = drive_files(('f-claude', 'Beleg.pdf', CLAUDE, '2026-10-20T09:00:00Z'))
    summary = collector(cfg, store, gmail_with(), drive).collect('2026-10')
    doc, = store.documents()
    assert {s['method'] for s in doc.sources} == {'gmail', 'google_drive'}
    assert summary.new_documents == 1 and summary.counts['archived'] == 1
    assert len(list((store.root / 'documents').rglob('original.pdf'))) == 1


def test_parallel_ingest_of_identical_bytes_creates_one_original(config_file):
    cfg, store = setup(config_file)
    start = threading.Barrier(6, timeout=5)
    results = []

    def worker(n):
        source = SourceRef('google_drive', f'folder:file-{n}:v1', mailbox_id='mail', attachment_id=f'file-{n}')
        candidate = DocumentCandidate('anthropic-claude', 'anthropic', 'receipt', 'r.pdf', CLAUDE, source,
                                      InvoiceMetadata(provenance='google_drive'), owner_id='person1')
        start.wait()
        results.append(store.ingest(candidate).outcome)

    threads = [threading.Thread(target=worker, args=(n,)) for n in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    doc, = store.documents()
    assert results.count('duplicate') == 5 and len(doc.sources) == 6


def test_repeat_collection_creates_no_new_originals(config_file):
    cfg, store = setup(config_file)
    files = (('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z'),)
    collector(cfg, store, gmail_with(), drive_files(*files)).collect('2026-10')
    before = sorted(d.document_id for d in store.documents())
    drive = drive_files(*files)
    again = collector(cfg, store, gmail_with(), drive).collect('2026-10')
    assert sorted(d.document_id for d in store.documents()) == before
    assert again.new_documents == 0 and again.counts['archived'] == 2
    assert drive.downloads == []  # unchanged Drive file is not downloaded again


def test_drive_failure_does_not_stop_gmail(config_file):
    cfg, store = setup(config_file)

    class BrokenDrive(FakeDrive):
        def folder(self, folder_id):
            raise DriveError('drive_folder_not_accessible')

    summary = collector(cfg, store, gmail_with(), BrokenDrive({}, {})).collect('2026-10')
    assert summary.sources['gmail'].status == 'completed' and summary.sources['gmail'].counts['new'] == 1
    assert summary.sources['google_drive'].status == 'failed'
    assert summary.sources['google_drive'].reason == 'drive_folder_not_accessible'
    assert summary.failed and [d.account_id for d in store.documents()] == ['anthropic-claude']


def test_gmail_failure_does_not_stop_drive(config_file):
    cfg, store = setup(config_file)
    gmail = FakeGmail([], fail=TransportError('gmail_network_failed'))
    drive = drive_files(('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z'))
    summary = collector(cfg, store, gmail, drive).collect('2026-10')
    assert summary.sources['gmail'].status == 'failed'
    assert summary.sources['google_drive'].status == 'completed'
    assert [d.account_id for d in store.documents()] == ['miro'] and summary.failed


def test_missing_drive_sign_in_is_reported_and_gmail_continues(config_file):
    cfg, store = setup(config_file)
    summary = PeriodCollector(cfg, store, {'mail': gmail_with()}, drive_errors={'mail': 'drive_login_required'},
                              now=NOW).collect('2026-10')
    assert summary.sources['google_drive'].status == 'failed'
    assert summary.sources['google_drive'].reason == 'drive_login_required'
    assert summary.sources['gmail'].counts['new'] == 1


def test_without_drive_link_only_gmail_runs(config_file):
    from goco.models.accounts.config import load_config
    from goco.models.persistence.index import Index
    from goco.models.persistence.storage import DocumentStore
    from test_gmail_pdf_search import write_config
    write_config(config_file, ACCOUNTS)
    cfg = load_config(config_file)
    store = DocumentStore(cfg.storage_root, Index(cfg.state_dir / 'index.sqlite3'))
    summary = PeriodCollector(cfg, store, {'mail': gmail_with()}, now=NOW).collect('2026-10')
    assert summary.sources['google_drive'].status == 'not_configured'
    assert summary.sources['gmail'].status == 'completed'


def test_cli_collect_period_prints_one_german_summary(config_file, capsys, monkeypatch):
    from goco.controller import runner
    setup(config_file)
    monkeypatch.setattr(runner, 'make_client', lambda mailbox, dry_run=False: gmail_with())
    drive = drive_files(('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z'))
    monkeypatch.setattr('goco.controller.drive.make_drive_client', lambda mailbox: drive)
    assert main(['--config', str(config_file), 'collect-period', '2026-10']) == 0
    out = capsys.readouterr().out
    assert 'Zeitraum: Oktober 2026' in out
    assert 'Gmail: abgeschlossen' in out and 'Google Drive: abgeschlossen' in out
    assert 'Gesamt: 2 neue Originale' in out
    assert 'nicht nach dem Rechnungsdatum' in out


def test_cli_rejects_unclear_period_in_german(config_file, capsys):
    setup(config_file)
    assert main(['--config', str(config_file), 'collect-period', 'Oktober']) == 2
    assert 'Zeitraum bitte als Monat' in capsys.readouterr().err


# Summary corrections from the live acceptance.

from test_drive import TERMS, UNKNOWN
from test_pdf_classification import pdf

TIMETABLE = pdf(['Stundenplan Wintersemester', 'Montag 08:00 Mathematik', 'Dienstag 10:00 Physik'])


def test_one_mailbox_failure_counts_once_and_keeps_every_service_visible(config_file):
    cfg, store = setup(config_file)

    class Offline(FakeGmail):
        def list_messages(self, query, page_token=None):
            raise ConnectionResetError(10054, 'https://gmail.googleapis.com/?q=secret-search-term')

    summary = collector(cfg, store, Offline([]), drive_files()).collect('2026-10')
    gmail = summary.sources['gmail']
    assert gmail.status == 'failed' and gmail.counts['failed'] == 1
    assert gmail.affected_services == sorted(a['id'] for a in cfg.accounts if a['collection'] == 'gmail')
    assert gmail.error_types == ['ConnectionResetError']
    details = next(o['details'] for o in gmail.outcomes if o['outcome'] == 'failed')
    assert details['errno'] == 10054 and details['scope'] == 'mailbox' and details['mailbox_id'] == 'mail'
    assert 'secret-search-term' not in repr(gmail.outcomes)


def test_checked_non_receipt_pdfs_are_counted_for_gmail_and_drive(config_file):
    cfg, store = setup(config_file)
    gmail = FakeGmail([raw_message('m1', 'school@example.test', 'Plan', [pdf_part('plan.pdf', TIMETABLE)],
                                   received=OCTOBER)])
    drive = drive_files(('f-plan', 'plan.pdf', TIMETABLE, '2026-10-02T08:00:00Z'))
    summary = collector(cfg, store, gmail, drive).collect('2026-10')
    assert summary.sources['gmail'].counts['not_receipt'] == 1
    assert summary.sources['google_drive'].counts['not_receipt'] == 1
    assert not store.documents()


def test_unchanged_drive_files_keep_their_earlier_result_without_download(config_file):
    cfg, store = setup(config_file)
    files = (('f-terms', 'agb.pdf', TERMS, '2026-10-02T08:00:00Z'),
             ('f-unknown', 'BR-1015.pdf', UNKNOWN, '2026-10-02T08:00:00Z'),
             ('f-miro', 'scan.pdf', MIRO, '2026-10-02T08:00:00Z'))
    first = collector(cfg, store, FakeGmail([]), drive_files(*files)).collect('2026-10')
    reviews = len(list((store.root / 'review').glob('*.json')))
    drive = drive_files(*files)
    again = collector(cfg, store, FakeGmail([]), drive).collect('2026-10')
    counts = again.sources['google_drive'].counts
    assert first.sources['google_drive'].counts == {**counts, 'new': 1, 'archived': 0}
    assert (counts['archived'], counts['review'], counts['not_receipt'], counts['new']) == (1, 1, 1, 0)
    assert drive.downloads == [] and again.sources['google_drive'].stats['unchanged'] == 3
    assert len(list((store.root / 'review').glob('*.json'))) == reviews  # no second review file


def test_unexpected_drive_error_is_reported_by_class_without_its_message(config_file):
    cfg, store = setup(config_file)

    class Exploding(FakeDrive):
        def pdf_files(self, folder_id):
            raise RuntimeError('C:/Users/private/path token=abc')

    summary = collector(cfg, store, gmail_with(), Exploding({FOLDER_ID: []}, {})).collect('2026-10')
    drive = summary.sources['google_drive']
    assert drive.status == 'failed' and drive.reason == 'collection_failed'
    assert drive.error_types == ['RuntimeError'] and 'private' not in repr(drive.outcomes)
    assert summary.sources['gmail'].counts['new'] == 1
