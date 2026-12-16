"""Missing card statement coverage: warning, local statement, Drive rediscovery (no network)."""
from datetime import date

from goco.controller.collect_period import PeriodCollector
from goco.controller.commands import ReconcilePeriod
from goco.controller import dispatch
from goco.view.cli import main
from goco.view.interactive import _ask_missing_statements
from test_bank_check import ROWS, statement_text
from test_collect_period import collector, drive_files, gmail_with
from test_drive import MIRO, setup
from test_pdf_classification import pdf

RECEIPT = ('f-miro', 'scan.pdf', MIRO, '2026-10-20T09:00:00Z')


def statement(card, period, rows=(), extra=()):
    lines = statement_text(rows=list(rows), period=period, card=card).split('\n')
    return pdf([*lines, *extra])


def drive_statement(file_id, content):
    return (file_id, f'Kreditkartenabrechnung_{file_id}.pdf', content, '2026-11-02T08:00:00Z')


A_SEPT = drive_statement('a-09', statement('1111', '01.09. - 30.09.2026'))
A_OCT = drive_statement('a-10', statement('1111', '01.10. - 31.10.2026', ROWS))
B_SEPT = drive_statement('b-09', statement('2222', '01.09. - 30.09.2026'))
B_OCT = statement('2222', '01.10. - 31.10.2026')
OLD_CARD = drive_statement('c-01', statement('3333', '01.01. - 31.01.2026'))  # not used for months


def collect(config_file, *files, gmail=None):
    cfg, store = setup(config_file)
    drive = drive_files(RECEIPT, *files)
    return cfg, store, drive, collector(cfg, store, gmail or gmail_with(), drive).collect('2026-10')


def test_complete_coverage_needs_no_statement(config_file):
    *_, summary = collect(config_file, A_SEPT, A_OCT)
    assert summary.bank['complete'] is True and summary.bank['gaps'] == []
    assert summary.bank['receipts_without_payment'] == ['anthropic']


def test_missing_card_is_requested_and_receipts_are_not_called_unpaid(config_file):
    *_, summary = collect(config_file, A_SEPT, A_OCT, B_SEPT, OLD_CARD)
    bank = summary.bank
    # The card unused since January is not asked for; the card used in September is.
    assert bank['gaps'] == [('2222', date(2026, 10, 1), date(2026, 10, 31))] and bank['complete'] is False
    assert bank['receipts_without_payment'] == [] and bank['receipts_unchecked'] == ['anthropic']
    assert not summary.failed


def test_partly_covered_month_asks_only_for_the_missing_days(config_file):
    half = drive_statement('b-10a', statement('2222', '01.10. - 15.10.2026'))
    *_, summary = collect(config_file, A_OCT, B_SEPT, half)
    assert summary.bank['gaps'] == [('2222', date(2026, 10, 16), date(2026, 10, 31))]


def test_cli_warns_without_blocking_and_keeps_the_exit_code(config_file, capsys, monkeypatch):
    setup(config_file)
    monkeypatch.setattr('goco.controller.runner.make_client', lambda mailbox, dry_run=False: gmail_with())
    monkeypatch.setattr('goco.controller.drive.make_drive_client',
                        lambda mailbox: drive_files(RECEIPT, A_OCT, B_SEPT))
    monkeypatch.setattr('builtins.input', lambda *a: (_ for _ in ()).throw(AssertionError('no prompt')))
    assert main(['--config', str(config_file), 'collect-period', '2026-10']) == 0
    out = capsys.readouterr().out
    assert 'Kreditkartenabrechnung fehlt\n  Karte: …2222\n  Fehlender Zeitraum: 01.10.2026–31.10.2026' in out
    assert 'goco reconcile-period 2026-10 --statement <PDF>' in out
    assert 'Beleg vorhanden, Zahlung nicht prüfbar (Abrechnung fehlt) (1):\n  anthropic' in out
    assert '5587 88' not in out  # never more than the last four digits


def test_local_statement_is_validated_kept_and_reconciled_without_collection(config_file, tmp_path, capsys,
                                                                            monkeypatch):
    cfg, store, _, _ = collect(config_file, A_OCT, B_SEPT)
    documents = len(store.documents())

    def no_network(*args, **kwargs):
        raise AssertionError('no collection')

    monkeypatch.setattr('goco.controller.runner.make_client', no_network)
    monkeypatch.setattr('goco.controller.drive.make_drive_client', no_network)
    path = tmp_path / 'oktober.pdf'
    path.write_bytes(B_OCT)
    assert main(['--config', str(config_file), 'reconcile-period', '2026-10', '--statement', str(path)]) == 0
    out = capsys.readouterr().out
    assert 'Abrechnung oktober.pdf: übernommen (…2222, 01.10.2026–31.10.2026)' in out
    assert 'Kreditkartenabrechnung fehlt' not in out and 'UNVOLLSTÄNDIG' not in out
    assert len(store.documents()) == documents
    assert len(list((store.root / 'kartenabrechnungen').glob('Karte-2222_2026-10-01_*.pdf'))) == 1


def test_duplicates_are_found_across_sources_and_conflicts_or_invalid_files_refused(config_file, tmp_path):
    cfg, store, _, _ = collect(config_file, A_OCT, B_SEPT)
    files = {'same.pdf': A_OCT[2],  # the Drive statement again, now local
             'rebuilt.pdf': statement('1111', '01.10. - 31.10.2026', ROWS, extra=['Seite 3']),  # other bytes
             'other.pdf': statement('1111', '01.10. - 31.10.2026', ROWS[:3]),  # same days, other rows
             'kaputt.pdf': b'%PDF-1.4 kaputt'}
    for name, content in files.items():
        (tmp_path / name).write_bytes(content)
    result = dispatch(config_file, ReconcilePeriod('2026-10', tuple(str(tmp_path / n) for n in files)))
    assert [p['status'] for p in result.data['provided']] == ['duplicate', 'duplicate', 'overlapping_statements',
                                                              'unreadable']
    assert result.exit_code == 1
    assert len(list((store.root / 'kartenabrechnungen').glob('Karte-1111_2026-10-01_*.pdf'))) == 1


def test_statement_uploaded_to_drive_later_is_found_automatically(config_file, monkeypatch):
    cfg, store, _, first = collect(config_file, A_OCT, B_SEPT)
    assert first.bank['gaps']
    later = drive_files(RECEIPT, A_OCT, B_SEPT, drive_statement('b-10', B_OCT))
    monkeypatch.setattr('goco.controller.drive.make_drive_client', lambda mailbox: later)
    monkeypatch.setattr('goco.controller.guided.ensure_credentials', lambda *a, **k: None, raising=False)
    again = PeriodCollector(cfg, store, {'mail': gmail_with()}, drive_clients={'mail': later}).collect('2026-10')
    assert again.bank['complete'] is True and later.downloads == ['b-10']


def test_menu_offers_local_file_and_skip(config_file, tmp_path):
    cfg, store, _, summary = collect(config_file, A_OCT, B_SEPT)
    path = tmp_path / 'b.pdf'
    path.write_bytes(B_OCT)

    class Console:
        def __init__(self, choices, texts):
            self.choices, self.texts, self.lines = list(choices), list(texts), []

        def choose(self, question, options):
            assert options[2].startswith('Überspringen')
            return self.choices.pop(0)

        def read_text(self, question):
            return self.texts.pop(0)

        def write(self, text=''):
            self.lines.append(text)

    skip = Console([2], [])
    _ask_missing_statements(skip, config_file, '2026-10', summary.bank)
    assert skip.lines == ['Der Zahlungsabgleich bleibt unvollständig. Die Belege sind gesammelt.']
    provide = Console([0], [f'"{path}"'])
    _ask_missing_statements(provide, config_file, '2026-10', summary.bank)
    assert any(line.startswith('Abrechnung b.pdf: übernommen') for line in provide.lines)
    assert not provide.choices  # coverage complete: no further question


def test_drive_rescan_looks_only_at_statements(config_file, monkeypatch):
    cfg, store, _, first = collect(config_file, A_OCT, B_SEPT)
    later = drive_files(RECEIPT, A_OCT, B_SEPT, drive_statement('b-10', B_OCT),
                        ('f-new', 'neu.pdf', MIRO + b' ', '2026-10-25T08:00:00Z'))
    monkeypatch.setattr('goco.controller.drive.make_drive_client', lambda mailbox: later)
    result = dispatch(config_file, ReconcilePeriod('2026-10', rescan_drive=True))
    assert result.exit_code == 0 and result.data['complete'] is True
    assert later.downloads == ['b-10']  # the new receipt is left for the next collection
    assert (result.data['found'], result.data['valid']) == (3, 3)
