from pdf_fixtures import valid_pdf
"""Monthly reporting uses accounting issue dates, never discovery timestamps."""
import json
from copy import deepcopy
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

import pytest

from goco.models import DocumentCandidate, InvoiceMetadata, SourceRef
from goco.models.accounts.config import load_config
from goco.models.persistence.index import Index
from goco.models.persistence.storage import DocumentStore
from goco.models.reporting.reports import build_report, select_month_documents
from goco.view.cli import main


@pytest.fixture
def archive(config_file):
    config = load_config(config_file)
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    counter = 0

    def save(issue_date=None, *, verified=True, kind='invoice', invoice_id=None,
             period_start='2026-10-01', period_end='2026-10-31', source=None):
        nonlocal counter
        counter += 1
        outcome = store.ingest(DocumentCandidate(
            'sample', 'sample', kind, f'document-{counter}.pdf',
            valid_pdf(f'%PDF-1.7 synthetic-{counter}'.encode()),
            source or SourceRef('manual', f'source-{counter}'),
            InvoiceMetadata(issue_date=issue_date, period_start=period_start,
                            period_end=period_end, invoice_id=invoice_id,
                            verified=verified, provenance='manual'),
        ))
        return next(d for d in store.documents() if d.document_id == outcome.document_id)

    return config, store, save


def test_status_text_does_not_present_other_year_invoice(config_file, archive, capsys):
    _, _, save = archive
    current = save('2026-12-15')
    other_year = save('2025-01-15')
    assert main(['--config', str(config_file), 'status', '--month', '2026-12']) == 0
    output = capsys.readouterr().out
    assert current.document_id in output
    assert other_year.document_id not in output


def status(config_file, month, capsys):
    assert main(['--config', str(config_file), 'status', '--month', month, '--format', 'json']) == 0
    return json.loads(capsys.readouterr().out)


def ids(documents):
    return {d['document_id'] for d in documents}


@pytest.mark.parametrize('month,included,excluded', [
    ('2026-12', ['2026-12-01', '2026-12-31'], ['2026-11-30', '2027-01-01', '2025-12-15']),
    ('2027-01', ['2027-01-01', '2027-01-31'], ['2026-12-31', '2027-02-01']),
    ('2024-02', ['2024-02-01', '2024-02-29'], ['2024-01-31', '2024-03-01']),
    ('2025-02', ['2025-02-01', '2025-02-28'], ['2025-01-31', '2025-03-01']),
])
def test_month_issue_date_boundaries(config_file, archive, capsys, month, included, excluded):
    _, _, save = archive
    inside = [save(value) for value in included]
    outside = [save(value) for value in excluded]
    report = status(config_file, month, capsys)
    assert ids(report['period_documents']) == {d.document_id for d in inside}
    assert ids(report['documents']) == {d.document_id for d in inside + outside}
    assert not report['review_documents']
    counts = report['document_selection']['counts']
    assert counts == dict(in_period=len(inside), review_required=0,
                          out_of_period=len(outside), archive_total=len(inside + outside))


def test_missing_unverified_and_service_only_dates_remain_visible(config_file, archive, capsys):
    _, _, save = archive
    missing = save(None, verified=False)
    service_only = save(None, verified=True)
    unverified = save('2026-12-15', verified=False)
    other_year_unverified = save('2025-01-15', verified=False)
    report = status(config_file, '2026-12', capsys)
    assert not report['period_documents']
    assert {d['document_id']: d['review_reason'] for d in report['review_documents']} == {
        missing.document_id: 'missing_issue_date', service_only.document_id: 'missing_issue_date',
        unverified.document_id: 'unverified_issue_date', other_year_unverified.document_id: 'unverified_issue_date',
    }
    assert report['document_selection']['review_documents_scope'] == 'archive_unknown_period_relevance'
    assert report['document_selection']['verification_basis'] == 'legacy_document_flag_with_issue_date'


@pytest.mark.parametrize('value', ['2026-02-30', '2026-13-01', '01/02/2026', '20261201', '', 42])
def test_invalid_or_ambiguous_dates_are_reviewable_in_loaded_model(archive, value):
    _, _, save = archive
    document = save('2026-12-01')
    # Dataclasses can represent this; persisted sidecars still fail their existing
    # strict integrity validation. The pure selector must never invent a date.
    invalid = replace(document, metadata={**document.metadata, 'issue_date': value})
    inside, review, outside = select_month_documents('2026-12', [invalid])
    assert inside == outside == []
    assert review == [(invalid, 'invalid_issue_date')]


def test_verify_service_period_without_issue_date_stays_in_review(config_file, archive, capsys):
    _, store, save = archive
    document = save(None, verified=False)
    assert main(['--config', str(config_file), 'document', 'verify', '--id', document.document_id,
                 '--type', 'invoice', '--period-start', '2026-10-01', '--period-end', '2026-10-31',
                 '--reviewed-by', 'Synthetic reviewer']) == 0
    capsys.readouterr()
    report = status(config_file, '2026-10', capsys)
    assert not report['period_documents']
    assert report['review_documents'][0]['review_reason'] == 'missing_issue_date'
    assert store.documents()[0].metadata['verified'] is True
    assert store.documents()[0].metadata['issue_date'] is None


def test_period_only_verification_preserves_existing_date_and_discloses_legacy_proxy(config_file, capsys):
    config = load_config(config_file)
    store = DocumentStore(config.storage_root, Index(config.state_dir / 'index.sqlite3'))
    original = config_file.parent / 'unverified-issue-date.pdf'
    original.write_bytes(valid_pdf(b'%PDF-1.7 synthetic legacy verification characterization'))
    base = ['--config', str(config_file)]

    # Import a declared date without a service period: the existing workflow
    # stores the issue date but has not marked the document metadata verified.
    assert main(base + ['import', str(original), '--account', 'sample', '--type', 'invoice',
                        '--issue-date', '2026-12-03']) == 0
    ident = json.loads(capsys.readouterr().out)['document_id']
    imported = store.documents()[0]
    assert imported.metadata['issue_date'] == '2026-12-03'
    assert imported.metadata['verified'] is False
    before = status(config_file, '2026-12', capsys)
    assert not before['period_documents']
    assert [(d['document_id'], d['review_reason']) for d in before['review_documents']] == [
        (ident, 'unverified_issue_date')]

    # Deliberately omit --issue-date: reviewing only the service period promotes
    # the existing document-level flag, not a separately reviewed date field.
    assert main(base + ['document', 'verify', '--id', ident, '--type', 'invoice',
                        '--period-start', '2026-10-01', '--period-end', '2026-10-31',
                        '--reviewed-by', 'Synthetic period-only reviewer']) == 0
    capsys.readouterr()
    reviewed = store.documents()[0]
    assert reviewed.document_id == imported.document_id
    assert reviewed.sha256 == imported.sha256
    assert reviewed.metadata['issue_date'] == imported.metadata['issue_date'] == '2026-12-03'
    assert reviewed.metadata['verified'] is True
    assert reviewed.history[-1]['before']['metadata']['issue_date'] == '2026-12-03'
    assert reviewed.history[-1]['after']['metadata']['issue_date'] == '2026-12-03'
    assert reviewed.history[-1]['before']['metadata']['verified'] is False
    assert reviewed.history[-1]['after']['metadata']['verified'] is True
    assert (config.storage_root / reviewed.original_path).read_bytes() == original.read_bytes()

    report = status(config_file, '2026-12', capsys)
    assert ids(report['period_documents']) == {ident}
    assert not report['review_documents']
    assert report['document_selection']['date_basis'] == 'issue_date'
    assert report['document_selection']['verification_basis'] == 'legacy_document_flag_with_issue_date'
    assert not status(config_file, '2026-10', capsys)['period_documents']
    exported = config_file.parent / 'legacy-verification-report.json'
    assert main(base + ['report', '--month', '2026-12', '--output', str(exported)]) == 0
    capsys.readouterr()
    assert json.loads(exported.read_text()) == report
    assert main(base + ['status', '--month', '2026-12']) == 0
    text = capsys.readouterr().out
    assert 'Belege nach Ausstellungsdatum: 2026-12' in text
    assert 'vorhandener Dokument-Prüfstatus und Ausstellungsdatum; keine gesonderte Feldprüfung' in text
    assert ident in text


@pytest.mark.parametrize('kind', ['invoice', 'receipt', 'credit_note', 'statement'])
def test_explicit_verified_document_issue_date_preserves_type(config_file, archive, capsys, kind):
    _, _, save = archive
    document = save('2026-12-15', kind=kind)
    report = status(config_file, '2026-12', capsys)
    assert report['period_documents'][0]['document_id'] == document.document_id
    assert report['period_documents'][0]['document_type'] == kind
    assert report['document_selection']['date_basis'] == 'issue_date'
    # A receipt's own recorded issue date is not a bank payment-date inference.
    assert 'payment_date' not in report['period_documents'][0]['metadata']


def test_unknown_type_and_conflict_do_not_become_confirmed_members(config_file, archive, capsys):
    _, _, save = archive
    unknown = save('2026-12-15', kind='unknown')
    original = save('2026-12-01', invoice_id='SYNTHETIC-CONFLICT')
    conflict = save('2026-12-01', invoice_id='SYNTHETIC-CONFLICT')
    report = status(config_file, '2026-12', capsys)
    assert ids(report['period_documents']) == {original.document_id}
    assert {d['document_id']: d['review_reason'] for d in report['review_documents']} == {
        unknown.document_id: 'unknown_document_type', conflict.document_id: 'document_conflict',
    }


def test_late_forward_uses_issue_date_not_source_or_collection_month(config_file, archive, capsys):
    _, store, save = archive
    document = save('2025-12-30', source=SourceRef(
        'gmail', 'mail:forwarded-in-march-2026:pdf', retrieved_at='2026-03-03T12:00:00+00:00',
        mailbox_id='mail', message_id='forwarded-in-march-2026', attachment_id='pdf'))
    # Monthly output is explicitly a discovery/collection-month copy, not an issue date.
    assert store.export_month('2026-03', [document.document_id]) == []
    assert ids(status(config_file, '2025-12', capsys)['period_documents']) == {document.document_id}
    march = status(config_file, '2026-03', capsys)
    assert not march['period_documents']
    assert march['document_selection']['counts']['out_of_period'] == 1


def add_october_expectation(config_file):
    data = json.loads(config_file.read_text())
    data['expectations'] = [dict(id='october', account_id='sample', required_type='invoice',
        period_start='2026-10-01', period_end='2026-10-31', due_date='2026-11-05',
        grace_days=2, minimum_count=1, discovery_start='2026-11-01', discovery_end='2026-12-01')]
    config_file.write_text(json.dumps(data))


def test_obligation_uses_full_archive_not_issue_month_partition(config_file, archive, capsys):
    _, _, save = archive
    add_october_expectation(config_file)
    november_invoice = save('2026-11-03')
    report = status(config_file, '2026-10', capsys)
    assert report['obligations'][0]['status'] == 'satisfied'
    assert report['obligations'][0]['document_ids'] == [november_invoice.document_id]
    assert not report['period_documents']
    assert report['document_selection']['counts']['out_of_period'] == 1


def test_unresolved_full_archive_evidence_still_blocks_missing(config_file, archive, capsys):
    config, _, save = archive
    add_october_expectation(config_file)
    save('2025-01-15', verified=False)
    ident = str(uuid4())
    coverage = dict(account_id='sample', start='2026-11-01', end='2026-12-01',
                    success=True, completed_at='2026-12-02T00:00:00+00:00')
    path = config.storage_root / 'runs' / f'{ident}.json'
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps(dict(schema_version=1, run_id=ident, started_at='2026-12-02T00:00:00+00:00',
        completed_at='2026-12-02T00:00:00+00:00', outcomes=[], coverage=[coverage])))
    report = status(config_file, '2026-10', capsys)
    assert report['obligations'][0]['status'] == 'unknown'
    assert report['obligations'][0]['coverage_incomplete']
    assert not report['period_documents'] and len(report['review_documents']) == 1


def test_empty_report_and_read_only_status_create_no_state(config_file, capsys):
    parent = config_file.parent
    before = {p.relative_to(parent) for p in parent.rglob('*')}
    report = status(config_file, '2026-12', capsys)
    assert report['documents'] == report['period_documents'] == report['review_documents'] == []
    assert report['document_selection']['counts'] == dict(in_period=0, review_required=0, out_of_period=0, archive_total=0)
    assert before == {p.relative_to(parent) for p in parent.rglob('*')}


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() if p.is_file() else None for p in root.rglob('*')}


def test_cli_json_export_parity_and_no_receipt_state_or_network_mutation(config_file, archive, capsys, monkeypatch):
    _, _, save = archive
    save('2026-12-15')
    save('2025-01-15')
    save(None)
    def forbidden(*args, **kwargs):
        pytest.fail('Reporting accessed credentials or network')
    monkeypatch.setattr('requests.sessions.Session.request', forbidden)
    monkeypatch.setattr('goco.models.integrations.mail.auth.CredentialStore', forbidden)
    before = snapshot(config_file.parent)
    report = status(config_file, '2026-12', capsys)
    assert snapshot(config_file.parent) == before
    assert status(config_file, '2026-12', capsys) == report
    output = config_file.parent / 'monthly-report.json'
    assert main(['--config', str(config_file), 'report', '--month', '2026-12', '--output', str(output)]) == 0
    assert json.loads(capsys.readouterr().out) == {'schema_version': 1, 'report_written': True}
    assert json.loads(output.read_text()) == report
    after = snapshot(config_file.parent)
    assert set(after) - set(before) == {'monthly-report.json'}
    assert all(after[name] == value for name, value in before.items())
    assert main(['--config', str(config_file), 'status', '--month', '2026-12']) == 0
    text = capsys.readouterr().out
    assert 'Belege nach Ausstellungsdatum: 2026-12' in text
    assert 'gesamtes Archiv; keine bestätigte Monatszuordnung' in text
    for record in report['period_documents'] + report['review_documents']:
        assert record['document_id'] in text and record['original_path'] in text
    outside = ids(report['documents']) - ids(report['period_documents']) - ids(report['review_documents'])
    assert all(ident not in text for ident in outside)


def test_schema_one_inventory_and_old_reports_remain_compatible(archive, capsys):
    from goco.view.cli import _render_status
    _, _, save = archive
    documents = [save('2025-01-15'), save(None, verified=False)]
    report = build_report('2026-12', [], [], documents)
    # The documented schema-1 archive inventory remains byte-shape compatible;
    # corrected membership is additive, not a reinterpretation of this old field.
    legacy = dict(schema_version=1, month='2026-12', obligations=[], counts={},
        documents=[dict(document_id=d.document_id, account_id=d.account_id,
                        document_type=d.document_type, original_path=d.original_path,
                        sha256=d.sha256, metadata=d.metadata) for d in documents], runs=[])
    assert {key: report[key] for key in legacy} == legacy
    assert report['document_selection']['documents_scope'] == 'archive_inventory'
    legacy.update(accounts=[], document_counts={'total': 2, 'review_required': 1})
    _render_status(json.loads(json.dumps(legacy)), SimpleNamespace(format='text'))
    text = capsys.readouterr().out
    assert 'alter Bericht; keine Monatszuordnung' in text
    assert all(d.document_id in text for d in documents)


def test_selection_is_pure_and_preserves_distinct_accounts(archive):
    _, _, save = archive
    first = save('2026-12-31')
    second = save('2026-12-01')
    other_account = replace(first, account_id='another', document_id=str(uuid4()))
    documents = [first, second, other_account]
    before = deepcopy(documents)
    inside, review, outside = select_month_documents('2026-12', documents)
    assert documents == before and not review and not outside
    assert {d.document_id for d in inside} == {d.document_id for d in documents}
    assert inside[0].document_id == second.document_id


@pytest.mark.parametrize('month', ['2026-13', '2026-2', '2026', '../outside'])
def test_invalid_report_month_keeps_error_behavior(config_file, capsys, month):
    assert main(['--config', str(config_file), 'status', '--month', month, '--format', 'json']) == 2
    output = capsys.readouterr()
    assert not output.out and output.err


def test_corrupt_persisted_date_remains_integrity_error(config_file, archive, capsys):
    config, _, save = archive
    document = save('2026-12-15')
    sidecar = (config.storage_root / document.original_path).parent / 'metadata.json'
    data = json.loads(sidecar.read_text())
    data['metadata']['issue_date'] = '2026-02-30'
    sidecar.write_text(json.dumps(data))
    before = sidecar.read_bytes()
    assert main(['--config', str(config_file), 'status', '--month', '2026-12']) == 2
    output = capsys.readouterr()
    assert not output.out and 'document_integrity_failed' in output.err
    assert sidecar.read_bytes() == before


def test_protected_or_existing_export_target_is_not_overwritten(config_file, archive, capsys):
    config, _, save = archive
    document = save('2026-12-15')
    for target in [config.storage_root / document.original_path,
                   config.state_dir / 'new-report.json', config_file.parent / 'already.json']:
        if target.name == 'already.json':
            target.write_bytes(b'preserve existing report')
        before = snapshot(config_file.parent)
        assert main(['--config', str(config_file), 'report', '--month', '2026-12', '--output', str(target)]) == 2
        assert 'report_output_must_be_new_and_outside_records' in capsys.readouterr().err
        assert snapshot(config_file.parent) == before
