"""Double-click opens receipts; only "Belege abrufen" collects; a whole year is a receipt inventory."""
import asyncio
import json
from datetime import date
from types import SimpleNamespace

from textual.widgets import Button, DataTable, Label, Select, Static, TabbedContent

from goco.controller.payments import PeriodOverview
from goco.controller.tui_workflows import Workflows
from goco.view.tui import GocoApp, PaymentDetail, year_rows
from test_payment_assignments import invoice
from test_tui import sample_overview


def run(config_file, overview, check, period='2026-10', size=(120, 40)):
    async def scenario():
        app = GocoApp(config_file, period, lambda manual, progress: overview)
        opened = []
        app.open_file = opened.append
        async with app.run_test(size=size) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause(0.1)
            await check(app, pilot, opened)
    asyncio.run(scenario())


def receipt(ref, provider, month, sources=('google_drive',)):
    item = invoice(ref)
    item.provider, item.service, item.months, item.sources = provider, provider, [month], list(sources)
    return item


def year_overview():
    receipts = [receipt('atl-a', 'Atlassian', '2026-10'), receipt('atl-b', 'Atlassian', '2026-10', ('gmail',)),
                receipt('atl-c', 'Atlassian', '2026-11'), receipt('git', 'GitHub', '2026-03', ('gmail', 'google_drive'))]
    overview = PeriodOverview('2026', [f'2026-{m:02d}' for m in range(1, 13)], date(2026, 1, 1), date(2026, 12, 31),
                              [], receipts, [], {}, False)
    overview.email = 'va.person@example.test'
    overview.statement_search = 'searched'  # even after a monthly search a year never reports statements
    overview.own_cards = ['1234']
    return overview


async def click_row(pilot, table, row, times):
    await pilot.click(table, offset=(30, row + 1), times=times)  # +1: header line
    await pilot.pause(0.2)


def test_single_click_selects_and_double_click_opens_receipt(config_file):
    async def check(app, pilot, opened):
        app.query_one('#tabs', TabbedContent).active = 'invoices'
        await pilot.pause(0.1)
        table = app.query_one('#invoice-table', DataTable)
        await click_row(pilot, table, 0, 1)
        await click_row(pilot, table, 0, 1)  # a second single click on the selected row still only selects
        assert opened == []
        await click_row(pilot, table, 0, 2)
        assert [p.name for p in opened] == ['doc.pdf']
        table.focus()
        await pilot.press('enter')  # keyboard stays available
        assert len(opened) == 2
    run(config_file, sample_overview(), check)


def test_payment_table_double_click_opens_detail_and_detail_receipts_open_without_assigning(config_file):
    async def check(app, pilot, opened):
        table = app.query_one('#table', DataTable)
        await click_row(pilot, table, 0, 1)
        assert not isinstance(app.screen, PaymentDetail)  # single click: selection only
        await click_row(pilot, table, 0, 2)
        assert isinstance(app.screen, PaymentDetail)
        detail = app.screen
        results = []
        detail.dismiss = results.append
        await click_row(pilot, detail.query_one('#candidates', DataTable), 0, 2)
        assert [p.name for p in opened] == ['doc.pdf'] and results == []  # opened, nothing assigned or closed
        assert app.overview.payments[0].invoice is not None
    run(config_file, sample_overview(), check)


def test_review_receipt_without_person_opens_on_double_click(config_file):
    overview = sample_overview()
    overview.unclear, overview.month_unclear = [receipt('loose', 'Figma', '2026-10')], []
    async def check(app, pilot, opened):
        app.workflows = SimpleNamespace(people=['VA'])  # Admin lists receipts without a person
        app.fill_review()
        app.query_one('#tabs', TabbedContent).active = 'review'
        await pilot.pause(0.1)
        table = app.query_one('#review-table', DataTable)
        row = [str(k.value) for k in table.rows].index('unclear|loose')
        await click_row(pilot, table, row, 1)
        assert opened == []
        await click_row(pilot, table, row, 2)
        assert [p.name for p in opened] == ['loose.pdf']
    run(config_file, overview, check)


def test_year_rows_group_by_service_then_month():
    rows = year_rows(year_overview().invoices)
    assert [(s, m, c, i.document_id) for s, m, c, i in rows] == [
        ('Atlassian', 'Okt 26', '2', 'atl-a'), ('', '', '', 'atl-b'), ('', 'Nov 26', '1', 'atl-c'),
        ('GitHub', 'Mär 26', '1', 'git')]


def test_whole_year_shows_receipt_inventory_without_card_comparison(config_file):
    async def check(app, pilot, opened):
        table = app.query_one('#table', DataTable)
        assert [c.label.plain for c in table.columns.values()] == ['Dienst', 'Monat', 'Anzahl', 'Beleg', 'Quelle']
        assert table.row_count == 4 and table.max_scroll_x == 0
        counts = str(app.query_one('#counts', Label).render())
        assert 'Jahr 2026: 4 Belege · 2 Dienste · 3 Monate · Gmail 2 · Drive 3 · kein Kartenabgleich' in counts
        assert 'Zahlungen' not in counts and 'fehlt' not in counts
        assert app.query_one('#notice', Static).has_class('hidden')
        assert app.query_one('#import-statement', Button).has_class('hidden')
        assert not app.query_one('#status', Select).display and not app.query_one('#reconcile', Button).display
        assert app.query_one('#review-table', DataTable).row_count == 0  # no missing payments or months
        assert any('Kein Kartenabgleich' in line for line in app.coverage_notes())
        await click_row(pilot, table, 2, 2)
        assert [p.name for p in opened] == ['atl-c.pdf']
        assert app.query_one('#export-period', Select).value == '2026'
    for size in ((120, 40), (80, 24)):
        run(config_file, year_overview(), check, period='2026', size=size)


def test_month_after_year_shows_payments_again(config_file):
    async def check(app, pilot, opened):
        app.set_table_mode(True)
        app.period = '2026-10'
        app.refresh_table()
        assert [c.label.plain for c in app.query_one('#table', DataTable).columns.values()][0] == 'Datum'
        assert app.query_one('#status', Select).display
    run(config_file, sample_overview(), check)


class Spy:
    def __init__(self):
        self.calls = []


def spy_workflows(config_file, monkeypatch, spy):
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: spy.calls.append('connect_drive'))
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector',
                        lambda *a, **k: spy.calls.append('PeriodCollector'))
    monkeypatch.setattr('goco.controller.tui_workflows.ReconcilePeriod',
                        lambda *a, **k: spy.calls.append('ReconcilePeriod'))
    flow = Workflows(config_file)
    for name in ('collect', 'reconcile', 'export', 'import_invoice', 'assign'):
        original = getattr(flow, name)
        setattr(flow, name, lambda *a, _n=name, **k: spy.calls.append(_n))
    return flow


def test_start_and_navigation_never_collect_or_reconcile(config_file, monkeypatch):
    spy = Spy()
    flow = spy_workflows(config_file, monkeypatch, spy)

    async def scenario():
        app = GocoApp(config_file, '2026-10', workflows=flow)
        async with app.run_test(size=(120, 40)) as pilot:
            async def idle():
                await app.workers.wait_for_complete()
                await pilot.pause(0.1)
            await idle()
            for month in (11, 9, 0, 10):
                app.query_one('#period-month', Select).value = month
                await idle()
            app.query_one('#period-year', Select).value = 2025
            await idle()
            for view in ('invoices', 'review', 'export', 'settings', 'payments'):
                app.query_one('#tabs', TabbedContent).active = view
                await pilot.pause(0.05)
            assert spy.calls == []  # start, months, year, views: stored results only
            app.query_one('#collect-payments', Button).press()
            await idle()
            assert spy.calls == ['collect']
    asyncio.run(scenario())


def test_year_collection_skips_card_statements_and_keeps_monthly_search(config_file, monkeypatch):
    seen = []

    class Collector:
        def __init__(self, *args, **kwargs):
            seen.append(kwargs.get('receipts_only'))

        def collect(self, period):
            return SimpleNamespace(failed=False, sources={
                'gmail': SimpleNamespace(status='completed'),
                'google_drive': SimpleNamespace(status='completed', statements=[])})
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: ({}, {}))
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector', Collector)
    flow = Workflows(config_file)
    flow.collect('2026-10')
    flow.collect('2026')
    assert seen == [False, True]
    assert flow.overview('2026-10').statement_search == 'searched'  # the year run leaves it alone
    assert flow.overview('2026').statement_search == ''
    data = json.loads(flow.coverage_path.read_text(encoding='utf-8'))
    assert set(data['statements']) == {'2026-10'}


def test_year_collection_downloads_receipts_but_no_statements(config_file):
    from test_collect_period import collector, drive_files, gmail_with
    from test_collect_period_bank import RECEIPT, STATEMENT, files_on_disk
    from test_drive import setup
    cfg, store = setup(config_file)
    drive = drive_files(RECEIPT, STATEMENT)
    summary = collector(cfg, store, gmail_with(), drive, receipts_only=True).collect('2026')
    assert summary.bank is None and summary.sources['google_drive'].statements == []
    assert 'f-stmt' not in drive.downloads and 'miro' in [d.vendor_id for d in store.documents()]
    assert not [p for p in files_on_disk(store.root) if p.startswith('kartenabrechnungen/')]


def test_year_overview_reads_no_pdf_amounts(config_file, monkeypatch):
    read = []
    monkeypatch.setattr('goco.controller.tui_workflows.extract_pdf_text', lambda data: read.append(1) or '')
    seen = []
    import goco.controller.tui_workflows as workflows
    original = workflows.build_overview
    def spy(config, store, period, months, read_text, *args, **kwargs):
        seen.append(read_text(__file__))
        return original(config, store, period, months, read_text, *args, **kwargs)
    monkeypatch.setattr(workflows, 'build_overview', spy)
    Workflows(config_file).overview('2026')
    assert seen == [''] and read == []  # the inventory needs no amounts


def test_switching_month_never_shows_the_previous_months_rows_while_loading(config_file):
    import threading
    release, calls = threading.Event(), []

    def loader(manual, progress):
        calls.append(1)
        if len(calls) > 1:
            release.wait(10)  # the second month is still loading
        return sample_overview()

    async def scenario():
        app = GocoApp(config_file, '2026-10', loader)
        async with app.run_test(size=(120, 40)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause(0.1)
            table = app.query_one('#table', DataTable)
            assert table.row_count == 2 and not app.query_one('#loading').display
            app.query_one('#period-month', Select).value = 11
            for _ in range(50):
                await pilot.pause(0.05)
                if app.busy:
                    break
            # November is loading: October's rows, counts and notices are gone, a loading line shows.
            assert app.busy and table.row_count == 0
            assert app.query_one('#invoice-table', DataTable).row_count == 0
            assert app.query_one('#review-table', DataTable).row_count == 0
            assert app.query_one('#loading').display and 'November 2026' in str(app.query_one('#loading-text', Label).render())
            assert app.query_one('#notice-bar').has_class('hidden')
            release.set()
            await app.workers.wait_for_complete()
            await pilot.pause(0.2)
            assert table.row_count == 2 and not app.query_one('#loading').display
    asyncio.run(scenario())
