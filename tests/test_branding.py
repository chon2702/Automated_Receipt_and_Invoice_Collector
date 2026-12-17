"""The terminal logo reproduces the supplied SVG pixel for pixel and appears on start and setup."""
import asyncio
import pytest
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


def test_header_logo_is_reduced_directly_from_the_svg():
    from goco.view.branding import LOGO_SMALL
    rects = re.findall(r'<rect x="(\d+)" y="(\d+)" width="(\d+)" height="(\d+)" fill="([^"]+)"',
                       SVG.read_text(encoding='utf-8'))
    filled = {(int(x) // 10, int(y) // 10) for x, y, *_ in rects}  # the SVG grid, not LOGO_ROWS
    width, height = 15, 14  # 28 x 26 in the same proportions; half-block pixels are about square
    small = set()
    for y in range(height):
        for x in range(width):
            x0, x1, y0, y1 = x * 28 / width, (x + 1) * 28 / width, y * 26 / height, (y + 1) * 26 / height
            total = covered = 0
            for cx in range(int(x0), int(-(-x1 // 1))):
                for cy in range(int(y0), int(-(-y1 // 1))):
                    area = (min(x1, cx + 1) - max(x0, cx)) * (min(y1, cy + 1) - max(y0, cy))
                    total += area
                    covered += area * ((cx, cy) in filled)
            if covered / total >= 0.5:
                small.add((x, y))
    expected = tuple(''.join('█' if (c, r) in small and (c, r + 1) in small else '▀' if (c, r) in small
                             else '▄' if (c, r + 1) in small else ' ' for c in range(width)) for r in range(0, height, 2))
    assert LOGO_SMALL == expected


@pytest.mark.parametrize('size,narrow', [((80, 24), False), ((120, 40), False), ((70, 24), True)])
def test_header_logo_and_user_at_each_size(config_file, size, narrow):
    from test_tui import sample_overview
    from goco.view.tui import GocoApp

    def loader(manual, progress):
        overview = sample_overview()
        overview.user = 'VA'
        return overview

    async def scenario():
        app = GocoApp(config_file, '2026-10', loader)
        async with app.run_test(size=size) as pilot:
            await app.workers.wait_for_complete()
            await pilot.pause(0.1)
            header = app.query_one('#app-header')
            assert header.has_class('narrow') == narrow
            assert header.region.height == (1 if narrow else 9)
            assert app.query_one('#header-logo').display is not narrow or not app.query_one('#header-logo').region.width
            user = app.query_one('#header-user')
            assert 'va.person@example.test' in str(user.render()) and user.region.right == size[0]
            assert 'Angemeldet' not in str(user.render())
            assert 'goconut' in str(app.query_one('#header-title').render())
            assert app.query_one('#table').region.height >= size[1] - (21 if not narrow else 15)  # header, navigation, period, notice, filters, counts, footer
    asyncio.run(scenario())
