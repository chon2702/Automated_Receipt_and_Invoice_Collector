import asyncio
from datetime import date
from pathlib import Path

import pytest
from textual.widgets import DataTable, Input, Select, TabbedContent

from goco.controller.payments import PeriodOverview, CoverageGap, assign_payments
from goco.view.tui import GocoApp, PaymentDetail, MissingStatement, FilePicker, local_pdf_path
from test_payment_assignments import payment, invoice


@pytest.mark.parametrize('raw,expected', [
    ('C:\\Users\\Büro\\a b.pdf', 'C:\\Users\\Büro\\a b.pdf'),
    ('"C:\\Users\\Büro\\a b.pdf"', 'C:\\Users\\Büro\\a b.pdf'),
    ('file:///C:/Users/B%C3%BCro/a%20b.pdf', 'C:/Users/Büro/a b.pdf'),
    ('file://server/share/a%20b.pdf', '//server/share/a b.pdf')])
def test_local_paths(raw, expected):
    assert local_pdf_path(raw) == Path(expected)


def sample_overview():
    first, second = payment(), payment('two', '-20.00')
    docs = [invoice()]
    assign_payments([first, second], docs, {})
    gap = CoverageGap('1234', '…1234 · Buchhaltung', date(2026, 10, 31), date(2026, 10, 31), True)
    overview = PeriodOverview('2026-10', ['2026-10'], date(2026, 10, 1), date(2026, 10, 31),
                              [first, second], docs, [gap], {'1234': '…1234'}, False)
    overview.email = 'va.person@example.test'
    overview.statement_search = 'searched'  # as after "Belege abrufen": the missing statement is reported
    return overview


@pytest.mark.parametrize('size', [(120, 40), (80, 24)])
def test_navigation_filter_details_and_recovery(config_file, size):
    async def scenario():
        overview = sample_overview()
        app = GocoApp(config_file, '2026-10', lambda manual, progress: overview)
        async with app.run_test(size=size) as pilot:
            await pilot.pause(0.05)
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
            assert app.overview is overview
            assert app.query_one('#table', DataTable).row_count == 2
            assert app.query_one('#table', DataTable).max_scroll_x == 0
            assert isinstance(app.screen, type(app.screen_stack[0]))  # no automatic modal
            app.query_one('#search', Input).value = 'absent merchant'
            await pilot.pause(0.05)
            assert app.query_one('#table', DataTable).row_count == 0
            app.query_one('#search', Input).value = ''
            await pilot.pause(0.05)
            app.query_one('#tabs', TabbedContent).active = 'invoices'
            await pilot.pause(0.05)
            assert app.query_one('#invoice-table', DataTable).row_count == 1
            app.query_one('#tabs', TabbedContent).active = 'payments'
            app.push_screen(PaymentDetail(overview.payments[0]))
            await pilot.pause(0.05)
            detail = app.screen.query_one('#detail')
            assert detail.region.width <= size[0] and detail.region.height <= size[1]
            await pilot.press('escape')
            app.recover(overview.gaps[0])
            await pilot.pause(0.05)
            assert isinstance(app.screen, MissingStatement)
            dialog = app.screen.query_one('#dialog')
            assert dialog.region.width <= size[0] and dialog.region.height <= size[1]
            await pilot.press('escape')
            assert not isinstance(app.screen, MissingStatement)
            app.push_screen(FilePicker())
            await pilot.pause(0.05)
            assert app.screen.query_one('#files')
            await pilot.press('escape')
    asyncio.run(scenario())


def test_default_open_uses_assigned_invoice_and_picker_selects_file(config_file, tmp_path):
    async def scenario():
        overview = sample_overview()
        p = overview.payments[0]
        p.candidates.insert(0, invoice('other'))
        app = GocoApp(config_file, '2026-10', lambda manual, progress: overview)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause(0.05)
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
            detail = PaymentDetail(p)
            app.push_screen(detail)
            await pilot.pause(0.05)
            assert detail._selected() is p.invoice
            await pilot.press('escape')
            selected = []
            file = tmp_path / 'Büro Rechnung.pdf'
            file.write_bytes(b'%PDF-1.7')
            app.push_screen(FilePicker(), selected.append)
            await pilot.pause(0.05)
            app.screen.query_one('#browse-path', Input).value = str(file)
            await pilot.click('#choose')
            await pilot.pause(0.05)
            assert selected == [file]
    asyncio.run(scenario())
