"""The terminal logo reproduces the supplied SVG pixel for pixel and appears on start and setup."""
import asyncio
import re
from pathlib import Path

from goco.view.branding import CORAL, LOGO_ROWS, PETROL, Brand, brand_text

SVG = Path(__file__).resolve().parents[1] / 'assets' / 'branding' / 'goconut-logo.svg'


def test_logo_rows_match_the_svg_exactly():
    svg = SVG.read_text(encoding='utf-8')
    rects = re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)" fill="([^"]+)"', svg)
    assert rects and all(w == h == '10' and fill.lower() == CORAL.lower() for _, _, w, h, fill in rects)
    pixels = {(int(x) // 10, int(y) // 10) for x, y, *_ in rects}
    drawn = set()
    for row, line in enumerate(LOGO_ROWS):
        assert set(line) <= {'█', '▀', '▄', ' '}
        for col, char in enumerate(line):
            if char in '█▀':
                drawn.add((col, 2 * row))
            if char in '█▄':
                drawn.add((col, 2 * row + 1))
    assert drawn == pixels
    assert len({len(line) for line in LOGO_ROWS}) == 1 and len(LOGO_ROWS[0]) == 28 and len(LOGO_ROWS) == 13


def test_brand_text_uses_brand_colors_and_names():
    text = brand_text()
    assert 'goconut' in text.plain and 'Invoice Collector' in text.plain
    styles = {str(span.style) for span in text.spans}
    assert f'{CORAL} on {PETROL}' in styles


def test_setup_screen_shows_brand(tmp_path):
    from goco.models.accounts.profiles import prepare_profile
    from goco.view.tui_setup import SetupApp
    template = Path(__file__).resolve().parents[1] / 'config' / 'manager.example.json'
    profile = prepare_profile(template, tmp_path / 'profile')

    async def scenario():
        app = SetupApp(profile)
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause(0.1)
            brand = app.query_one(Brand)
            assert brand.region.height >= len(LOGO_ROWS)
            assert app.query_one('#setup-email').region.height > 0  # the form stays visible beside the logo
            await pilot.resize_terminal(80, 24)
            await pilot.pause(0.2)
            assert not brand.display and app.query_one('#setup-brand-line').display
            assert app.query_one('#setup-email').region.height > 0
    asyncio.run(scenario())


def test_start_screen_shows_brand_until_first_load(config_file):
    from goco.view.tui import GocoApp, Splash
    from test_tui import sample_overview
    seen = []

    def loader(manual, progress):
        seen.append(1)
        return sample_overview()

    async def scenario():
        app = GocoApp(config_file, '2026-10', loader)
        async with app.run_test(size=(80, 24)) as pilot:
            await pilot.pause(0)
            assert any(isinstance(screen, Splash) for screen in app.screen_stack) or seen
            await app.workers.wait_for_complete()
            await pilot.pause(0.1)
            assert not isinstance(app.screen, Splash)  # no artificial delay: gone after loading
            assert app.query_one('#table').row_count > 0
    asyncio.run(scenario())
