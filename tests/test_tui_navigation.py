"""Navigation at the top (Zahlungen first, no Übersicht), period bar below it, actions inside their views."""
import asyncio

import pytest
from textual.widgets import Button, DataTable, Select, TabbedContent
from textual.widgets._tabbed_content import ContentTabs

from goco.view.tui import GocoApp
from test_tui import sample_overview

VIEWS = ['payments', 'invoices', 'review', 'export', 'settings']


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
            'Zahlungen', 'Rechnungen', 'Prüffälle', 'Export', 'Einstellungen']
        assert app.query_one('#tabs', TabbedContent).active == 'payments'  # start view
        assert tabs.region.y == 9  # directly below the header: logo with a petrol row above and below
        assert app.query_one('#header-logo').region.height == 9
        header_user = str(app.query_one('#header-user').render())
        assert 'va.person@example.test' in header_user and 'Angemeldet' not in header_user
        assert app.query_one('#header-user').region.right == size[0]  # user in the upper right corner
        bar = app.query_one('#period-bar')
        assert bar.region.y == tabs.region.y + tabs.region.height  # period directly below navigation
        for removed in ('#actions', '#show-period', '#export-now', '#card', '#overview', '#collect', '#summary'):
            assert not app.query(removed)
        assert len(app.query('Button').filter('#collect-payments')) == 1 and len([
            b for b in app.query(Button) if b.label.plain == 'Belege abrufen']) == 1  # exactly one collect action
        assert not app.query('#card-filter')  # Admin chooses the person in Einstellungen, not here
        table = app.query_one('#table', DataTable)
        # header 3, navigation 1, period 3, coverage notice 2, filters 3, counts 1-2, footer 1
        assert table.region.height >= size[1] - 21  # the payment table gets the rest of the screen
        assert app.sub_title == 'Oktober 2026 · va.person@example.test'
        for view in VIEWS:
            app.query_one('#tabs', TabbedContent).active = view
            await pilot.pause(0.05)
            assert app.query_one('#period-bar').region.height == 3  # visible in every view
            assert app.query_one('#period-month', Select).value == 10  # period kept across views
            assert app.sub_title.endswith('va.person@example.test')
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
        where = {'#collect-payments': 'payments', '#search': 'payments', '#import-statement': 'payments',
                 '#status': 'payments', '#open-invoice': 'invoices', '#open-archive': 'invoices',
                 '#recovery': 'review', '#reconcile': 'review', '#do-export': 'export', '#pick-export': 'export',
                 '#save-drive': 'settings', '#appearance': 'settings'}
        for selector, view in where.items():
            node = app.query_one(selector)
            assert next(a.id for a in node.ancestors if a.id in VIEWS) == view, selector
        # The sample has a real gap: recovery is offered in Prüffälle, notice in Zahlungen.
        assert not app.query_one('#recovery', Button).has_class('hidden')
        assert not app.query_one('#notice').has_class('hidden')
        assert app.query_one('#collect-payments', Button).label.plain == 'Belege abrufen'
    run(config_file, (120, 40), check)


def test_collect_button_starts_collection_and_refreshes(config_file):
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
        for _ in range(2):
            app.query_one('#collect-payments', Button).press()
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
        assert any('nur Oktober 2026' in str(n.message) and 'Kartenabgleich:' in str(n.message)
                   for n in app._notifications)  # search window and coverage details on demand
    run(config_file, (120, 40), check)


def test_period_label_collect_hint_and_status_messages(config_file):
    """The status line says what is on screen: stored data, never collected, collecting, updated, incomplete."""
    from textual.widgets import Static

    def text(app):
        return str(app.query_one('#operation', Static).render())

    async def check(app, pilot, calls):
        assert str(app.query_one('#period-label', Static).render()) == 'Zeitraum'
        assert 'Gmail und Google Drive' in str(app.query_one('#collect-hint', Static).render())
        assert 'Bereit' not in text(app)
        state = {'value': 'never', 'complete': True}
        seen = []

        class Flows:
            card_user, people = None, None

            def collect(self, period, progress):
                seen.append(text(app))
                state['value'] = 'stored' if state['complete'] else 'incomplete'
                return []

            def overview(self, period, progress=None):
                overview = sample_overview()
                overview.period = period
                overview.collection_state = state['value']
                return overview
        app.workflows = Flows()

        async def settle():
            await pilot.pause(0.1)
            await app.workers.wait_for_complete()
            await pilot.pause(0.1)
        app.load(); await settle()
        assert text(app) == 'Für diesen Zeitraum noch nicht abgerufen.'
        app.query_one('#collect-payments', Button).press(); await settle()
        assert seen[-1] == 'Gmail und Google Drive werden durchsucht …'
        assert text(app) == 'Belege sind aktualisiert.'
        app.query_one('#period-month', Select).value = 11; await settle()  # no stale message after a change
        assert text(app) == 'Gespeicherte Belege werden angezeigt.'
        state['complete'] = False
        app.query_one('#collect-payments', Button).press(); await settle()
        assert text(app) == 'Abruf unvollständig – Details anzeigen.'  # never "aktualisiert" if a source failed
        app.query_one('#period-month', Select).value = 10; await settle()
        assert text(app) == 'Abruf unvollständig – Details anzeigen.'  # the stored state says so too
    run(config_file, (80, 24), check)
