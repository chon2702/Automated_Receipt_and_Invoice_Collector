"""A card statement ending one day before month end is a billing boundary, not a missing statement."""
import asyncio
from datetime import date

import pytest
from textual.widgets import Button, DataTable, Static, TabbedContent

from goco.controller.payments import CoverageGap, PeriodOverview, assign_payments, billing_boundary
from goco.view.tui import GocoApp
from test_payment_assignments import invoice, payment


@pytest.mark.parametrize('first,last,latest,expected', [
    (date(2026, 10, 31), date(2026, 10, 31), date(2026, 10, 30), True),   # Oct 1–30, Oct 31 next cycle
    (date(2026, 2, 28), date(2026, 2, 28), date(2026, 2, 27), True),
    (date(2026, 10, 30), date(2026, 10, 31), date(2026, 10, 29), False),  # two days open
    (date(2026, 10, 1), date(2026, 10, 31), date(2026, 9, 30), False),    # whole statement missing
    (date(2026, 10, 15), date(2026, 10, 15), date(2026, 10, 14), False),  # not at month end
    (date(2026, 10, 31), date(2026, 10, 31), date(2026, 10, 20), False),  # statement ends earlier
    (date(2026, 10, 31), date(2026, 10, 31), None, False),                # card has no statement
])
def test_billing_boundary_rule(first, last, latest, expected):
    assert billing_boundary(first, last, latest) is expected


def overview(gaps):
    payments = [payment()]
    docs = [invoice()]
    assign_payments(payments, docs, {})
    data = PeriodOverview('2026-10', ['2026-10'], date(2026, 10, 1), date(2026, 10, 31),
                          payments, docs, gaps, {'8292': '…8292'}, False)
    data.statement_search = 'searched'
    return data


BOUNDARY = CoverageGap('8292', '…8292 · Kreditkarte VA', date(2026, 10, 31), date(2026, 10, 31), True, True)
MISSING = CoverageGap('5384', '…5384 · Kreditkarte VL', date(2026, 10, 1), date(2026, 10, 31), True, False)


def run(config_file, data, check):
    async def scenario():
        app = GocoApp(config_file, '2026-10', lambda manual, progress: data)
        async with app.run_test(size=(120, 40)) as pilot:
            await pilot.pause(0.05)
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
            app.query_one('#tabs', TabbedContent).active = 'review'
            await pilot.pause(0.05)
            check(app)
    asyncio.run(scenario())


def test_month_end_boundary_is_quiet_but_kept(config_file):
    data = overview([BOUNDARY])
    assert data.gaps == [BOUNDARY] and data.open_gaps == [] and data.complete is False

    def check(app):
        assert app.query_one('#notice', Static).has_class('hidden')
        assert app.query_one('#recovery', Button).has_class('hidden')
        review = app.query_one('#review-table', DataTable)
        assert not any(str(key.value).startswith('gap|') for key in review.rows)
        notes = '\n'.join(app.coverage_notes())  # shown on demand via ⓘ Details
        assert '31.10.2026 gehört zur nächsten Abrechnung' in notes
        assert 'vollständig bis auf die Abrechnungsgrenze' in notes
    run(config_file, data, check)


def test_missing_statement_still_warns(config_file):
    data = overview([BOUNDARY, MISSING])
    assert data.open_gaps == [MISSING]

    def check(app):
        notice = app.query_one('#notice', Static)
        assert not notice.has_class('hidden')
        assert '5384' in str(notice.render()) and '8292' not in str(notice.render())
        assert not app.query_one('#recovery', Button).has_class('hidden')
        review = app.query_one('#review-table', DataTable)
        assert sum(str(key.value).startswith('gap|') for key in review.rows) == 1
        assert 'unvollständig' in '\n'.join(app.coverage_notes())
    run(config_file, data, check)
