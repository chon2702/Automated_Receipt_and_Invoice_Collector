import asyncio
import json
from pathlib import Path

import pytest
from textual.widgets import Button, Input, Select, Static, TabbedContent

from goco.controller.tui_workflows import Workflows
from goco.models.accounts.config import load_config
from goco.models.accounts.profiles import prepare_profile, needs_setup
from goco.view.tui import GocoApp, FilePicker, StorageChange
from goco.view.tui_setup import SetupApp, configure_profile
from test_tui import sample_overview
from test_storage import candidate


@pytest.fixture
def first_profile(tmp_path):
    template = Path(__file__).parents[1] / 'config/manager.example.json'
    profile = prepare_profile(template, tmp_path / 'profile')
    # Keep every data path isolated, including the default first-start storage location.
    data = json.loads(profile.read_text())
    data['storage_root'] = str(tmp_path / 'old archive')
    profile.write_text(json.dumps(data))
    oauth = tmp_path / 'desktop.json'
    oauth.write_text(json.dumps({'installed': {'client_id': 'synthetic', 'client_secret': 'test-only'}}))
    return profile, oauth


def test_setup_uses_existing_profile_and_is_retryable(first_profile, tmp_path):
    profile, oauth = first_profile
    before = profile.read_bytes()
    with pytest.raises(ValueError):
        configure_profile(profile, 'account@example.test', oauth, load_config(profile).state_dir)
    assert profile.read_bytes() == before and needs_setup(profile)
    configure_profile(profile, 'account@example.test', oauth, tmp_path / 'new archive')
    config = load_config(profile)
    assert not needs_setup(profile)
    assert config.mailboxes[0]['address'] == 'account@example.test'
    assert Path(config.mailboxes[0]['oauth_client_file']).read_bytes() == oauth.read_bytes()
    assert config.storage_root == tmp_path / 'new archive'


def test_first_start_interface_saves_without_cli(first_profile):
    profile, oauth = first_profile
    async def scenario():
        app = SetupApp(profile)
        async with app.run_test(size=(100, 40)) as pilot:
            app.query_one('#setup-email', Input).value = 'account@example.test'
            app.query_one('#setup-oauth', Input).value = str(oauth)
            await pilot.pause(0.05)
            app.query_one('#setup-save', Button).press()
            # the save worker ends the app itself; exiting may cancel the finished worker,
            # so wait for the app's result instead of the worker
            for _ in range(100):
                await pilot.pause(0.05)
                if app.return_value is not None:
                    break
        assert app.return_value is True
    asyncio.run(scenario())
    assert not needs_setup(profile)


@pytest.mark.parametrize('size', [(80, 24), (120, 40)])
def test_month_year_and_whole_year_controls(config_file, size):
    async def scenario():
        app = GocoApp(config_file, '2026-10', lambda manual, progress: sample_overview())
        async with app.run_test(size=size) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
            assert not app.query('#period')
            app.query_one('#period-month', Select).value = 9  # selecting the month refreshes by itself
            await pilot.pause(0.1)
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
            assert app.period == '2026-09'
            assert 'nur September 2026' in app.scope_text()  # only the selected month, explained via ⓘ Details
            app.query_one('#period-month', Select).value = 0
            await pilot.pause(0.1)
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
            assert app.period == '2026'
            assert app.query_one('#export-period', Select).value == '2026'
            app.query_one('#tabs', TabbedContent).active = 'settings'
            await pilot.pause(0.1)
            app.query_one('#pick-storage', Button).scroll_visible(animate=False)
            await pilot.pause(0.1)
            assert app.screen.scroll_y == 0  # settings scroll locally; navigation and period stay visible
            assert app.query_one('#period-month', Select).region.y >= 0
            assert app.query_one('#period-month', Select).region.height > 0
    asyncio.run(scenario())


def test_storage_switch_preserves_both_archives(config_file, tmp_path):
    work = Workflows(config_file)
    work.store.ingest(candidate())
    old_root = work.store.root
    before = {p.relative_to(old_root): p.read_bytes() for p in old_root.rglob('*') if p.is_file()}
    new_root = tmp_path / 'Other archive'
    new_root.mkdir()
    (new_root / 'KEEP.txt').write_text('existing destination file')
    work.set_storage(new_root)
    assert load_config(config_file).storage_root == new_root
    assert all((old_root / p).read_bytes() == content for p, content in before.items())
    assert (new_root / 'KEEP.txt').read_text() == 'existing destination file'
    assert not (new_root / 'documents').exists()


def test_directory_picker_and_explicit_storage_confirmation(config_file, tmp_path):
    async def scenario():
        app = GocoApp(config_file, '2026-10', lambda manual, progress: sample_overview())
        selected = []
        async with app.run_test(size=(80, 24)) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause(0.05)
            app.push_screen(FilePicker(directory=True, initial=tmp_path), selected.append)
            await pilot.pause(0.05)
            await pilot.click('#choose')
            await pilot.pause(0.05)
            assert selected == [tmp_path]
            answers = []
            app.push_screen(StorageChange(tmp_path / 'old', tmp_path), answers.append)
            await pilot.pause(0.05)
            await pilot.press('escape')
            assert answers == [None]
    asyncio.run(scenario())


def test_runtime_dependency_list_includes_pygments():
    import runpy
    module = runpy.run_path(str(Path(__file__).parents[1] / 'packaging/windows/build_zip.py'), run_name='test_build')
    assert {'textual', 'rich', 'Pygments', 'markdown-it-py', 'linkify-it-py'} <= set(module['RUNTIME'])
