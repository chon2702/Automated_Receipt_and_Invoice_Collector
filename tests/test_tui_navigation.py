"""Step 3: navigation at the top, period bar below it, actions inside their views."""
import asyncio

import pytest
from textual.widgets import Button, DataTable, Select, TabbedContent
from textual.widgets._tabbed_content import ContentTabs

from goco.view.tui import GocoApp
from test_tui import sample_overview

VIEWS = ['overview', 'payments', 'invoices', 'review', 'export', 'settings']


def run(config_file, size, check, loader=None):
    calls = []

    def default_loader(manual, progress):
        calls.append(1)
        overview = sample_overview()
        overview.user = 'VA'
        return overview

    async def scenario():
        app = GocoApp(config_file, '2026-10', loader or default_loader)
        async with app.run_test(size=size) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause(0.1)
            await check(app, pilot, calls)
    asyncio.run(scenario())


@pytest.mark.parametrize('size', [(80, 24), (120, 40)])
def test_navigation_order_position_and_no_toolbar(config_file, size):
    async def check(app, pilot, calls):
        tabs = app.query_one(ContentTabs)
        assert [str(tab.label) for tab in tabs.query('Tab')] == [
            'Übersicht', 'Zahlungen', 'Rechnungen', 'Prüffälle', 'Export', 'Einstellungen']
        assert tabs.region.y == 1  # directly below the one-line header
        bar = app.query_one('#period-bar')
        assert bar.region.y == tabs.region.y + tabs.region.height  # period directly below navigation
        for removed in ('#actions', '#show-period', '#export-now', '#card'):
            assert not app.query(removed)
        table = app.query_one('#table', DataTable)
        # header 1, navigation 2, period 3, coverage notice 2, filters 3, counts 1, footer 1
        assert table.region.height >= size[1] - 14  # header, navigation, period, notice, filters, counts (1-2 lines), footer; the payment table gets the rest of the screen
        assert app.sub_title == 'Oktober 2026 · Angemeldet als VA'
        for view in VIEWS:
            app.query_one('#tabs', TabbedContent).active = view
            await pilot.pause(0.05)
            assert app.query_one('#period-bar').region.height == 3  # visible in every view
            assert app.query_one('#period-month', Select).value == 10  # period kept across views
            assert app.sub_title.endswith('Angemeldet als VA')
    run(config_file, size, check)


def test_period_change_refreshes_without_collection(config_file):
    async def check(app, pilot, calls):
        collected = []
        app.workflows = None  # loader-only app: a collection would need workflows
        app.collect = lambda: collected.append(1)
        before = len(calls)
        app.query_one('#period-month', Select).value = 9
        await pilot.pause(0.1)
        await app.workers.wait_for_complete()
        await pilot.pause(0.05)
        assert app.period == '2026-09' and len(calls) == before + 1  # local data reloaded once
        assert app.sub_title.startswith('September 2026')
        app.query_one('#period-year', Select).value = 2025
        await pilot.pause(0.1)
        await app.workers.wait_for_complete()
        assert app.period == '2025-09' and len(calls) == before + 2
        app.query_one('#period-month', Select).value = 0
        await pilot.pause(0.1)
        await app.workers.wait_for_complete()
        assert app.period == '2025' and app.query_one('#export-period', Select).value == '2025'
        assert collected == []
    run(config_file, (120, 40), check)


def test_context_actions_live_in_their_views(config_file):
    async def check(app, pilot, calls):
        where = {'#collect': 'overview', '#collect-payments': 'payments', '#search': 'payments',
                 '#status': 'payments', '#open-invoice': 'invoices', '#open-archive': 'invoices',
                 '#recovery': 'review', '#reconcile': 'review', '#do-export': 'export', '#pick-export': 'export',
                 '#pick-storage': 'settings'}
        for selector, view in where.items():
            node = app.query_one(selector)
            assert next(a.id for a in node.ancestors if a.id in VIEWS) == view, selector
        # The sample has a real gap: recovery is offered in Prüffälle, notice in Zahlungen.
        assert not app.query_one('#recovery', Button).has_class('hidden')
        assert not app.query_one('#notice').has_class('hidden')
        assert app.query_one('#collect', Button).label.plain == 'Belege abrufen'
        assert app.query_one('#collect-payments', Button).label.plain == 'Belege abrufen'
    run(config_file, (120, 40), check)


def test_collect_buttons_start_collection_and_refresh(config_file):
    async def check(app, pilot, calls):
        started = []

        class Flows:
            def collect(self, period, progress):
                started.append(period)
                return []

            def overview(self, period, progress=None):
                calls.append(1)
                return sample_overview()
        app.workflows = Flows()
        before = len(calls)
        for button in ('#collect-payments', '#collect'):
            app.query_one('#tabs', TabbedContent).active = 'payments' if button == '#collect-payments' else 'overview'
            await pilot.pause(0.05)
            app.query_one(button, Button).press()
            await pilot.pause(0.1)
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
        assert started == ['2026-10', '2026-10']
        assert len(calls) == before + 2  # payments and reconciliation refresh after each collection
    run(config_file, (120, 40), check)


def test_scope_details_on_demand(config_file):
    async def check(app, pilot, calls):
        app.query_one('#scope-info', Button).press()
        await pilot.pause(0.1)
        assert any('Belegsuche: 2026-09 bis 2026-11' in str(n.message) for n in app._notifications)
    run(config_file, (120, 40), check)
