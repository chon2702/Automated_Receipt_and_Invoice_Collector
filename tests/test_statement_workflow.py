"""Card statements are searched by "Belege abrufen"; settings are composed once and stay usable."""
import asyncio
from datetime import date
from types import SimpleNamespace

import pytest
from textual.widgets import Button, DataTable, Input, Label, Select, Static, TabbedContent

from goco.controller.tui_workflows import Workflows
from goco.view.tui import GocoApp, MissingStatement
from test_tui import sample_overview


def collector(drive_status, statements=()):
    class Collector:
        def __init__(self, *args, **kwargs):
            pass

        def collect(self, period):
            return SimpleNamespace(failed=False, sources={
                'gmail': SimpleNamespace(status='completed'),
                'google_drive': SimpleNamespace(status=drive_status, statements=list(statements))})
    return Collector


@pytest.mark.parametrize('drive, statements, expected', [
    ('completed', [], 'searched'),
    ('completed', [{'status': 'valid'}], 'searched'),
    ('completed', [{'status': 'download_failed'}], 'failed'),
    ('failed', [], 'failed'),
    ('not_configured', [], 'not_configured'),
])
def test_statement_search_is_recorded_by_collection_only(config_file, monkeypatch, drive, statements, expected):
    monkeypatch.setattr('goco.controller.guided.connect_drive', lambda *a, **k: ({}, {}))
    monkeypatch.setattr('goco.controller.tui_workflows.PeriodCollector', collector(drive, statements))
    flow = Workflows(config_file)
    assert flow.overview('2026-10').statement_search == ''  # start and month selection: nothing searched yet
    flow.collect('2026-10')
    assert flow.overview('2026-10').statement_search == expected
    assert flow.overview('2026-11').statement_search == ''  # another month stays neutral
    assert Workflows(config_file).overview('2026-10').statement_search == expected  # kept for the next start


def run(config_file, overview, check, size=(120, 40)):
    async def scenario():
        app = GocoApp(config_file, '2026-10', lambda manual, progress: overview)
        async with app.run_test(size=size) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause(0.1)
            await check(app, pilot)
    asyncio.run(scenario())


def overview_with(search, gaps=True, files=(), own_cards=('1234',)):
    data = sample_overview()
    data.statement_search = search
    if not gaps:
        data.gaps = []
    data.statement_files = list(files)
    data.own_cards = list(own_cards)
    return data


def test_no_missing_statement_warning_before_collection(config_file):
    async def check(app, pilot):
        assert app.query_one('#notice', Static).has_class('hidden')
        assert app.query_one('#import-statement', Button).has_class('hidden')
        assert app.query_one('#recovery', Button).has_class('hidden')
        assert not any(str(k.value).startswith('gap|') for k in app.query_one('#review-table', DataTable).rows)
        assert 'Abrechnung wird beim Abruf gesucht' in str(app.query_one('#counts', Label).render())
    run(config_file, overview_with(''), check)


def test_failed_drive_search_differs_from_search_without_statement(config_file):
    async def failed(app, pilot):
        text = str(app.query_one('#notice', Static).render())
        assert 'Kreditkartenabrechnung für Oktober 2026 fehlt' in text and 'fehlgeschlagen' in text
        assert not app.query_one('#import-statement', Button).has_class('hidden')
    run(config_file, overview_with('failed'), failed)

    async def not_found(app, pilot):
        text = str(app.query_one('#notice', Static).render())
        assert 'fehlt' in text and 'keine Abrechnung für Karte …1234 gefunden' in text
        app.query_one('#import-statement', Button).press()  # the existing statement recovery dialog
        await pilot.pause(0.1)
        assert isinstance(app.screen, MissingStatement)
    # no statement of the person at all: still reported after the search
    run(config_file, overview_with('searched', gaps=False), not_found)


def test_found_statement_is_named_in_the_details(config_file):
    async def check(app, pilot):
        assert app.query_one('#notice', Static).has_class('hidden')
        assert 'Abrechnung …1234 ✓' in str(app.query_one('#counts', Label).render())
        assert 'Kreditkartenabrechnung: Karte-1234_2026-10-01_2026-10-31_abcd1234.pdf' in app.coverage_notes()
        result = SimpleNamespace(exit_code=0, data={'provided': [
            {'file': 'x.pdf', 'status': 'added', 'card': '1234', 'start': date(2026, 10, 1), 'end': date(2026, 10, 31)}]})
        app.operation_finished(result)
        await pilot.pause(0.05)
        messages = [n.message for n in app._notifications]
        assert any('Kreditkartenabrechnung vorhanden: Karte …1234, 01.10.2026 – 31.10.2026' in m for m in messages)
    run(config_file, overview_with('searched', gaps=False, files=['Karte-1234_2026-10-01_2026-10-31_abcd1234.pdf']), check)


def test_simplified_settings(config_file):
    async def check(app, pilot):
        app.query_one('#tabs', TabbedContent).active = 'settings'
        await pilot.pause(0.1)
        for gone in ('#check-drive', '#check-connections', '#pick-storage', '#open-storage', '#add-mailbox',
                     '#new-mailbox', '#mailbox', '#working-context'):
            assert not app.query(gone), gone
        for kept in ('#appearance', '#gmail-account', '#login', '#drive-link', '#save-drive', '#login-drive'):
            assert len(app.query(kept)) == 1, kept
        app.query_one('#appearance', Select).value = 'goco-hell'
        await pilot.pause(0.05)
        assert app.theme == 'goco-hell'
        await pilot.press('ctrl+t')
        await pilot.pause(0.05)
        assert app.theme == 'goco-dunkel' and app.query_one('#appearance', Select).value == 'goco-dunkel'
    run(config_file, sample_overview(), check)


@pytest.mark.parametrize('exit_code', [0, 1])
def test_settings_stay_usable_after_actions_and_navigation(config_file, monkeypatch, exit_code):
    """Root cause of DuplicateIds: settings were rebuilt with remove_children() + mount() after each
    action; the removal is asynchronous, so the new widgets met the old IDs. They are now composed once."""
    import json
    import goco.controller.commands as commands
    from test_gmail_pdf_search import MAILBOX
    data = json.loads(config_file.read_text(encoding='utf-8'))
    data['mailboxes'] = [MAILBOX]
    config_file.write_text(json.dumps(data), encoding='utf-8')
    monkeypatch.setattr(commands, 'SetDriveFolder', lambda link, mailbox: SimpleNamespace(
        execute=lambda context: SimpleNamespace(exit_code=exit_code, error='drive_folder_invalid')))

    async def scenario():
        app = GocoApp(config_file, '2026-10', workflows=Workflows(config_file))
        async with app.run_test(size=(120, 40)) as pilot:
            for _ in range(200):
                await pilot.pause(0.05)
                if app.overview is not None and not app.busy:
                    break
            for _ in range(3):
                for view in ('settings', 'payments', 'settings'):
                    app.query_one('#tabs', TabbedContent).active = view
                    await pilot.pause(0.05)
                app.query_one('#drive-link', Input).value = 'https://drive.google.com/drive/folders/abc'
                app.query_one('#save-drive', Button).press()
                for _ in range(200):
                    await pilot.pause(0.05)
                    if not app.busy:
                        break
                app.fill_settings()
                app.fill_settings()  # repeated refreshes never mount anything again
                await pilot.pause(0.1)
            messages = [n.message for n in app._notifications]
            assert not any('DuplicateIds' in m for m in messages)
            assert any('fehlgeschlagen' in m for m in messages) == bool(exit_code)
            for kept in ('#appearance', '#gmail-account', '#drive-link', '#save-drive', '#login', '#login-drive'):
                assert len(app.query(kept)) == 1, kept
            assert MAILBOX['address'] in str(app.query_one('#gmail-account', Label).render())  # the view is not empty
            assert not app.query_one('#save-drive', Button).disabled
    asyncio.run(scenario())
