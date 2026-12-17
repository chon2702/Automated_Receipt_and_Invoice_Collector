import json
from types import SimpleNamespace

from goco.controller import payments
from goco.controller.payments import build_overview, FOUND, OPEN, REVIEW
from goco.controller.tui_workflows import Workflows
from goco.models.accounts.config import load_config
from goco.models.persistence.index import Index
from goco.models.persistence.storage import DocumentStore
from test_bank_check import statement_text
from test_storage import candidate
from test_pdf_classification import pdf


def test_stable_distinct_row_keys_and_unique_originals(config_file, monkeypatch):
    config = load_config(config_file)
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    result = store.ingest(candidate())
    store.export_month('2026-10', [result.document_id])
    from goco.models import bank
    rows = ['01.10.2026 02.10.2026 SAMPLE -10,00'] * 2
    statement = bank.parse_text(statement_text(rows=rows))
    monkeypatch.setattr(bank, 'kept_statements', lambda folder: [SimpleNamespace(
        path=SimpleNamespace(read_bytes=lambda: b'fake'), start=statement.start, end=statement.end, card=statement.card)])
    monkeypatch.setattr(bank, 'parse_statement', lambda content: statement)
    one = build_overview(config, store, '2026-10', ['2026-10'], lambda path: 'Total EUR 10.00')
    two = build_overview(config, store, '2026-10', ['2026-10'], lambda path: 'Total EUR 10.00')
    assert len(one.payments) == 2
    assert len({p.key for p in one.payments}) == 2
    assert [p.key for p in one.payments] == [p.key for p in two.payments]
    assert len(one.invoices) == 1 and one.invoices[0].months == ['2026-10']
    # Removing a presentation copy cannot invalidate a manual reference to the original.
    for folder in ('2026-10',):
        for path in (store.root / folder).rglob('*.pdf'):
            path.unlink()
    manual = {one.payments[0].key: {'document_id': result.document_id}}
    restored = build_overview(config, store, '2026-10', ['2026-10'], lambda path: '', manual)
    # The reference still resolves; without a month copy it is no evidence for October.
    assert restored.payments[0].invoice.document_id == result.document_id
    assert restored.payments[0].status != FOUND


def test_scope_and_collection_reuses_period_collector(config_file, monkeypatch):
    workflow = Workflows(config_file)
    called, progress = [], []
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: ({}, {}))
    class Collector:
        def __init__(self, *args, **kwargs):
            assert callable(kwargs['progress']) and callable(kwargs['drive_progress'])
        def collect(self, period):
            called.append(period)
            return SimpleNamespace(failed=False, sources={'gmail': SimpleNamespace(status='completed')})
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector', Collector)
    workflow.collect('2026-10', progress.append)
    assert called == ['2026-10']  # only the selected month: no neighbouring-month collection
    assert all(workflow.coverage().get(m) for m in workflow.scope('2026-10'))
    assert len(progress) == 1
    # A CLI run or changed settings invalidate these local claims conservatively.
    (workflow.store.root / 'runs').mkdir(parents=True, exist_ok=True)
    (workflow.store.root / 'runs' / 'different.json').write_text('{}')
    assert workflow.coverage() == {}


def test_failed_retry_invalidates_success(config_file, monkeypatch):
    workflow = Workflows(config_file)
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: ({}, {}))
    class Collector:
        fails = False
        def __init__(self, *args, **kwargs): pass
        def collect(self, period):
            return SimpleNamespace(failed=self.fails, sources={'gmail': SimpleNamespace(status='completed')})
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector', Collector)
    workflow.collect('2026-10')
    assert workflow.coverage()['2026-10']
    Collector.fails = True
    workflow.collect('2026-10')
    assert workflow.coverage()['2026-10'] is False
    assert '2026-09' not in workflow.coverage() and '2026-11' not in workflow.coverage()


def test_real_local_import_assignment_export_restart(config_file, tmp_path):
    workflow = Workflows(config_file)
    local = tmp_path / 'Rechnung Büro.pdf'
    content = pdf(['Invoice', 'Total EUR 10.00'])
    local.write_bytes(content)
    reference = workflow.import_invoice(local, 'sample', '2026-10')
    assert reference
    original = workflow.store.documents()[0]
    assert (workflow.store.root / original.original_path).read_bytes() == content
    workflow.assignments.set('payment', reference, original.sha256)
    restarted = Workflows(config_file)
    assert restarted.assignments.load()['payment']['document_id'] == reference
    exported = restarted.export('2026-10')
    assert exported['documents'] == 1 and exported['failed'] == 0
    assert local.read_bytes() == content
    assert restarted.reconcile('2026-10').exit_code == 0


def test_annual_scope(config_file):
    workflow = Workflows(config_file)
    scope = workflow.scope('2025')
    assert scope[0] == '2025-01' and scope[-1] == '2025-12' and len(scope) == 12


def test_real_sources_collection_and_repeat_via_adapter(config_file, monkeypatch):
    from test_drive import setup, MIRO
    from test_collect_period import drive_files, gmail_with
    setup(config_file)
    drive = drive_files(('miro-pdf', 'scan_2026-10.pdf', MIRO, '2026-10-20T09:00:00Z'))
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: ({'mail': drive}, {}))
    monkeypatch.setattr('goco.controller.runner.make_client', lambda *a, **k: gmail_with())
    workflow = Workflows(config_file)
    results = workflow.collect('2026-10')
    assert not any(result.failed for result in results)
    assert len(workflow.store.documents()) == 2
    assert workflow.export('2026-10')['documents'] == 2
    assert workflow.coverage()['2026-10']
    workflow.collect('2026-10')
    assert len(workflow.store.documents()) == 2


def test_real_statement_local_assignment_across_restarts(config_file, tmp_path):
    workflow = Workflows(config_file)
    statement = tmp_path / 'Karte.pdf'
    statement.write_bytes(pdf(statement_text(rows=[
        '01.10.2026 02.10.2026 Annual subscription -10,00']).splitlines()))
    assert workflow.reconcile('2026-10', statement).exit_code == 0
    before = workflow.overview('2026-10')
    assert len(before.payments) == 1 and before.payments[0].status == OPEN  # nothing collected yet
    local = tmp_path / 'Invoice.pdf'
    local.write_bytes(pdf(['Invoice', 'Total EUR 10.00']))
    ref = workflow.import_invoice(local, 'sample', '2026-10')
    workflow.assign(before.payments[0], ref)
    restart = Workflows(config_file)
    matched = restart.overview('2026-10').payments[0]
    assert matched.key == before.payments[0].key and matched.status == FOUND
    assert matched.reason == 'Manuell bestätigt'
    restart.assign(matched, None)
    removed = Workflows(config_file).overview('2026-10').payments[0]
    assert removed.status == FOUND and removed.invoice is None  # the month's receipt still exists
