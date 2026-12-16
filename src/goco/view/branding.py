"""goconut logo as static terminal art.

Converted once from assets/branding/goconut-logo.svg: a 28 x 26 grid of 10-pixel squares.
Each text row holds two pixel rows: '█' both filled, '▀' upper only, '▄' lower only.
tests/test_branding.py checks that these rows reproduce the SVG exactly.
"""
from rich.text import Text
from textual.widgets import Static

CORAL = '#F1886E'
PETROL = '#0F3E43'

LOGO_ROWS = (
    '       ▄▄▄███▄▄▄▄           ',
    '      █████████████▄▄       ',
    '      ████████████████▄▄    ',
    ' ▄    ██████████████████▄   ',
    '██     ▀██████████████████  ',
    '███▄     ▀████████████████  ',
    '▀████▄     ▀▀█████████████  ',
    ' ██████▄        ▀▀▀▀▀▀▀▀    ',
    ' ▀████████▄▄                ',
    '  ▀███████████▄▄▄▄     ▄▄▄▀ ',
    '    ████████████████████▀   ',
    '     ▀▀██████████████▀▀     ',
    '         ▀▀▀████▀▀▀         ',
)


def brand_text():
    """Logo, name and product line in the brand colors."""
    width = len(LOGO_ROWS[0]) + 2
    rows = [' ' * width] + [f' {row} ' for row in LOGO_ROWS] + [' ' * width]
    text = Text(justify='center')
    for row in rows:
        text.append(row, style=f'{CORAL} on {PETROL}')
        text.append('\n')
    text.append('\n' + 'goconut'.center(width) + '\n', style=f'bold {CORAL}')
    text.append('Invoice Collector'.center(width), style='bold')
    return text


def brand_line():
    """One-line brand for screens too small for the logo."""
    return Text.assemble(('goconut', f'bold {CORAL}'), ('  Invoice Collector', 'bold'))


class Brand(Static):
    """Reusable brand block for the start and setup screens."""

    DEFAULT_CSS = 'Brand { width: 100%; height: auto; content-align: center middle; margin-bottom: 1; }'

    def __init__(self, **kwargs):
        super().__init__(brand_text(), **kwargs)
