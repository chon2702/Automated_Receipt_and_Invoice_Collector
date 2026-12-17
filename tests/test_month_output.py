import logging
from types import SimpleNamespace
from pathlib import Path

from goco.models.documents import pdf_text
from test_storage import candidate

def test_pdf_child_logger_diagnostics_do_not_reach_console(monkeypatch, caplog):
    called=[]
    def reader(content, strict, **limits):
        called.append(True)
        logging.getLogger('pypdf._reader').warning('Xref table not zero-indexed.')
        logging.getLogger('pypdf.generic._base').warning('Superfluous whitespace found in object header')
        return SimpleNamespace(is_encrypted=False, pages=[])
    logger = logging.getLogger('pypdf')
    before = (list(logger.handlers), logger.propagate, logger.disabled)
    monkeypatch.setattr(pdf_text, 'PdfReader', reader)
    assert pdf_text._extract_pdf_text(b'%PDF-test') == ''
    assert called==[True]
    assert not [record for record in caplog.records if record.name.startswith('pypdf')]
    assert (logger.handlers, logger.propagate, logger.disabled) == before

def test_pdf_reader_accepts_recoverable_format_quirks(monkeypatch):
    called=[]
    def reader(content, strict, **limits):
        called.append(True)
        assert strict is False
        return SimpleNamespace(is_encrypted=False, pages=[])
    monkeypatch.setattr(pdf_text, 'PdfReader', reader)
    assert pdf_text._extract_pdf_text(b'%PDF-test') == ''
    assert called==[True]

def test_month_output_contains_original_bytes_and_deduplicates(tmp_path):
    from goco.models.persistence.storage import DocumentStore
    from goco.models.persistence.index import Index
    store = DocumentStore(tmp_path/'Belege', Index(tmp_path/'state/index.sqlite3'))
    first = store.ingest(candidate())
    assert store.export_month('2026-10', [first.document_id]) == []
    files = list((store.root/'2026-10').rglob('*.pdf'))
    assert len(files) == 1
    assert files[0].read_bytes() == candidate().content
    again = store.ingest(candidate())
    assert store.export_month('2026-10', [again.document_id]) == []
    assert len(list((store.root/'2026-10').rglob('*.pdf'))) == 1
    assert len(store.documents()) == 1
    assert not (store.root/'2026-11').exists()
    # A damaged output copy can be rebuilt from the stored original.
    files[0].write_bytes(b'damaged')
    assert store.export_month('2026-10', [again.document_id]) == []
    assert files[0].read_bytes() == candidate().content

def test_month_output_rejects_invalid_month(tmp_path):
    import pytest
    from goco.models.persistence.storage import DocumentStore
    from goco.models.persistence.index import Index
    store = DocumentStore(tmp_path/'Belege', Index(tmp_path/'state/index.sqlite3'))
    with pytest.raises(ValueError):
        store.export_month('../outside', [])


def test_real_pdf_with_incorrect_offsets_is_read_without_diagnostics(caplog):
    from test_pdf_classification import pdf
    content = pdf(['Google Ireland Limited', 'Invoice', 'Workspace'])
    malformed = content.replace(b'1 0 obj', b'1  0 obj', 1)
    assert 'Google Ireland Limited' in pdf_text.extract_pdf_text(malformed)
    assert not [record for record in caplog.records if record.name.startswith('pypdf')]

def test_failed_month_copy_can_be_retried_without_duplicate_documents(tmp_path, monkeypatch):
    from goco.models.persistence import storage
    from goco.models.persistence.index import Index
    store = storage.DocumentStore(tmp_path/'Belege', Index(tmp_path/'state/index.sqlite3'))
    first = store.ingest(candidate())
    def fail(*args):
        raise OSError('simulated full disk')
    with monkeypatch.context() as patch:
        patch.setattr(storage.shutil, 'copyfileobj', fail)
        assert store.export_month('2026-10', [first.document_id]) == [('a', first.document_id)]
    assert not list((store.root/'2026-10').rglob('*.tmp'))
    assert store.export_month('2026-10', [first.document_id]) == []
    assert len(store.documents()) == 1
    assert len(list((store.root/'2026-10').rglob('*.pdf'))) == 1

def test_pdf_logger_configuration_is_restored_after_parse_failure(monkeypatch):
    logger = logging.getLogger('pypdf')
    handlers, propagate = logger.handlers, logger.propagate
    def fail(*args, **kwargs):
        raise ValueError('malformed PDF')
    monkeypatch.setattr(pdf_text, 'PdfReader', fail)
    assert pdf_text._extract_pdf_text(b'%PDF-broken') == ''
    assert logger.handlers is handlers
    assert logger.propagate == propagate
