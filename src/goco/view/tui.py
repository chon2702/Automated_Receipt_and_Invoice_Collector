"""Textual interface: payments first, invoices second, everything technical out of the way.

Uses the accepted backend through the application adapter.
Start: python -m goco.view.tui --config <profile config.json> --period 2026-10
"""
import argparse
from decimal import Decimal
from pathlib import Path
from urllib.parse import unquote, urlparse

from rich.text import Text

from goco.view.branding import CORAL, small_logo_text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Grid, Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.theme import Theme
from textual.widgets import (Button, DataTable, Footer, Header, Input, Label, ProgressBar, Select, Static,
                             TabbedContent, TabPane, DirectoryTree)

from goco.controller.payments import CREDIT, FOUND, MISSING, OPEN, PAYMENT, REVIEW, SETTLEMENT, UNASSIGNED

STATUS_STYLE = {FOUND: ('●', 'green'), MISSING: ('●', 'red'), REVIEW: ('▲', 'yellow'), UNASSIGNED: ('○', '#aabbd0'),
                OPEN: ('◌', 'yellow')}
MONTHS = ['Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September', 'Oktober',
          'November', 'Dezember']
LOADING = 'Gespeicherte Daten werden geladen …'
COLLECTING = 'Gmail und Google Drive werden durchsucht …'
COLLECT_HINT = 'Gmail und Google Drive nach\nneuen Belegen durchsuchen.'
COLLECT_HINT_COMPACT = 'Gmail und Google Drive\nnach neuen Belegen\ndurchsuchen.'

GOCO_DARK = Theme(name='goco-dunkel', primary='#2dd4bf', secondary='#38bdf8', accent='#2dd4bf',
                  foreground='#e2e8f0', background='#0f172a', surface='#111c33', panel='#1e293b',
                  success='#22c55e', warning='#eab308', error='#ef4444', dark=True)
GOCO_LIGHT = Theme(name='goco-hell', primary='#0f766e', secondary='#0369a1', accent='#0f766e',
                   foreground='#0f172a', background='#f8fafc', surface='#ffffff', panel='#e2e8f0',
                   success='#15803d', warning='#a16207', error='#b91c1c', dark=False)


def euro(value):
    text = f'{abs(value):,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.')
    return ('−' if value < 0 else '+') + text + ' €'


def day(value):
    return f'{value:%d.%m.%Y}'


def period_label(period):
    return f'{MONTHS[int(period[5:]) - 1]} {period[:4]}' if len(period) == 7 else f'Jahr {period}'


def status_cell(payment):
    if payment.kind == CREDIT:
        return Text('Gutschrift', style='#aabbd0')
    if payment.kind == SETTLEMENT:
        return Text('Kartenausgleich', style='#aabbd0')
    mark, color = STATUS_STYLE[payment.status]
    return Text.assemble((mark + ' ', color), (payment.status, color))


def month_receipts(payment):
    """The distinct receipts of the payment's service and month (an assignment to another month's receipt is not one)."""
    receipts, seen = [], set()
    in_month = payment.invoice is not None and payment.invoice.months
    for invoice in payment.candidates or ([payment.invoice] if in_month else []):
        if (invoice.sha256 or invoice.document_id) not in seen:
            seen.add(invoice.sha256 or invoice.document_id)
            receipts.append(invoice)
    return receipts


def source_names(invoices):
    methods = {s for invoice in invoices for s in invoice.sources}
    return [name for name, keys in (('Gmail', {'gmail', 'gmail_link'}), ('Drive', {'google_drive'}),
                                    ('Import', {'manual'})) if methods & keys] or ['Anbieter']


def evidence_cell(payment, complete):
    """How many receipts of the month and where they were found (Gmail, Drive, Import); '–' or 'Abruf offen' if none."""
    if payment.kind != PAYMENT:
        return Text('')
    receipts = month_receipts(payment)
    if not receipts:
        searched = all(complete.get(source) for source in ('gmail', 'google_drive'))
        return Text('–' if searched else 'Abruf offen', style='#aabbd0' if searched else 'yellow')
    return Text(f'{len(receipts)} ' + '/'.join(source_names(receipts)),
                style='green' if payment.status == FOUND else 'yellow')


class ClickTable(DataTable):
    """A single click only selects a row; a double-click or Enter opens it."""

    async def _on_click(self, event):
        meta = event.style.meta
        if (event.chain < 2 and meta.get('row', -1) >= 0 and meta.get('column', -1) >= 0
                and self.show_cursor and self.cursor_type != 'none' and not meta.get('out_of_bounds', False)):
            event.prevent_default()  # skip DataTable's click, which also opens an already selected row
            event.stop()
            self._set_hover_cursor(True)
            from textual.coordinate import Coordinate
            self.cursor_coordinate = Coordinate(meta['row'], meta['column'])
            self._scroll_cursor_into_view(animate=True)


def year_rows(invoices):
    """Annual inventory: receipts grouped by service, then month (first row of a group carries its labels)."""
    groups = {}
    for invoice in invoices:
        groups.setdefault((invoice.provider or invoice.service, (invoice.months or [''])[0]), []).append(invoice)
    rows, last_service = [], None
    for (service, month), items in sorted(groups.items(), key=lambda g: (g[0][0].lower(), g[0][1])):
        for n, invoice in enumerate(sorted(items, key=lambda i: i.filename.lower())):
            rows.append((service if service != last_service else '', month_label(month) if n == 0 else '',
                         str(len(items)) if n == 0 else '', invoice))
            last_service = service
    return rows


def month_label(month):
    return f'{MONTHS[int(month[5:7]) - 1][:3]} {month[2:4]}' if len(month) == 7 else month


def local_pdf_path(raw):
    """A path as users paste it: quoted, file:// URL, %20-encoded, with umlauts."""
    text = (raw or '').strip().strip('"').strip("'")
    if text.lower().startswith('file:'):
        parsed = urlparse(text)
        text = unquote(parsed.path)
        if len(parsed.netloc) == 2 and parsed.netloc[1] == ':':
            text = parsed.netloc + text
        elif parsed.netloc.casefold() == 'localhost':
            if len(text) > 2 and text[0] == '/' and text[2] == ':':
                text = text[1:]
        elif parsed.netloc:  # file://server/share/...
            text = f'//{parsed.netloc}{text}'
        elif len(text) > 2 and text[0] == '/' and text[2] == ':':
            text = text[1:]  # /C:/Users/... -> C:/Users/...
    return Path(text) if text else None


class FilePicker(ModalScreen):
    """Keyboard and mouse file selection; no Tk or terminal drag-and-drop dependency."""
    BINDINGS = [Binding('escape', 'dismiss', 'Abbrechen')]

    def __init__(self, *, directory=False, extensions=('.pdf',), initial=None):
        super().__init__()
        self.directory, self.extensions = directory, extensions
        self.initial = Path(initial) if initial else Path.home()

    def compose(self):
        with Vertical(id='picker'):
            yield Label('Ordner auswählen' if self.directory else 'Datei auswählen', classes='title')
            yield Input(value=str(self.initial), id='browse-path')
            yield Button('Ordner / Pfad anzeigen', id='browse')
            yield DirectoryTree(self.initial if self.initial.is_dir() else self.initial.parent, id='files')
            with Horizontal(classes='buttons'):
                yield Button('Auswählen', id='choose', variant='primary')
                yield Button('Abbrechen', id='cancel-pick')

    @on(DirectoryTree.DirectorySelected)
    def directory_selected(self, event):
        if self.directory:
            self.query_one('#browse-path', Input).value = str(event.path)

    @on(DirectoryTree.FileSelected)
    def file_selected(self, event):
        self.query_one('#browse-path', Input).value = str(event.path)

    @on(Button.Pressed, '#browse')
    def browse(self):
        path = local_pdf_path(self.query_one('#browse-path', Input).value)
        if path and path.is_dir():
            self.query_one('#files', DirectoryTree).path = path

    @on(Button.Pressed, '#choose')
    def choose(self):
        path = local_pdf_path(self.query_one('#browse-path', Input).value)
        if path and ((self.directory and path.is_dir()) or
                     (not self.directory and path.is_file() and path.suffix.casefold() in self.extensions)):
            self.dismiss(path)
        else:
            self.app.notify('Bitte einen gültigen Ordner oder eine passende Datei auswählen.', severity='warning')

    @on(Button.Pressed, '#cancel-pick')
    def cancel(self):
        self.dismiss(None)


class ImportDialog(ModalScreen):
    BINDINGS = [Binding('escape', 'dismiss', 'Abbrechen')]

    def __init__(self, accounts):
        super().__init__()
        self.accounts = accounts

    def compose(self):
        with VerticalScroll(id='dialog'):
            yield Label('Lokale Rechnung hinzufügen', classes='title')
            yield Label('Dienst und Rechnung ausdrücklich auswählen. Das Original bleibt erhalten.')
            yield Select([(a['product'] + ' · ' + a['id'], a['id']) for a in self.accounts],
                         prompt='Dienst / Abrechnungskonto', id='import-account')
            yield Input(placeholder='PDF-Pfad', id='import-path')
            yield Button('Datei auswählen …', id='import-pick')
            with Horizontal(classes='buttons'):
                yield Button('Importieren und zuordnen', variant='primary', id='import-save')
                yield Button('Abbrechen', id='import-cancel')

    @on(Button.Pressed, '#import-pick')
    def pick(self):
        def done(path):
            if path:
                self.query_one('#import-path', Input).value = str(path)
        self.app.push_screen(FilePicker(), done)

    @on(Button.Pressed, '#import-save')
    def save(self):
        path = local_pdf_path(self.query_one('#import-path', Input).value)
        account = self.query_one('#import-account', Select).value
        if path and path.is_file() and path.suffix.lower() == '.pdf' and account is not Select.NULL:
            self.dismiss((path, account))
        else:
            self.app.notify('Bitte PDF und Dienst auswählen.', severity='warning')

    @on(Button.Pressed, '#import-cancel')
    def cancel(self):
        self.dismiss(None)


USER_PROBLEMS = {
    'card_users_missing': 'Nutzer noch nicht eingerichtet. Bitte card_users.json neben config.json anlegen (Vorlage: card_users.example.json).',
    'card_user_unconfigured': 'Nutzer noch nicht eingerichtet. Bitte in card_users.json die E-Mail-Adressen von VA und VL eintragen.',
    'card_user_unknown': 'Das angemeldete Gmail-Konto ist in card_users.json keiner Person zugeordnet.',
    'card_user_ambiguous': 'Das angemeldete Gmail-Konto passt zu mehreren Personen in card_users.json.',
    'card_users_ambiguous': 'card_users.json ist nicht eindeutig: Adresse, Ordner oder Karte kommt doppelt vor.',
    'card_users_invalid': 'card_users.json kann nicht gelesen werden. Bitte die Datei prüfen.',
    'card_user_card_ambiguous': 'Im Kartenordner liegen Abrechnungen mehrerer Karten. Bitte card_last4 in card_users.json eintragen.',
    'card_user_no_statements': 'Für die angemeldete Person wurde noch keine Kreditkartenabrechnung gefunden.',
}


class MissingStatement(ModalScreen):
    """Shown once per missing card period."""

    BINDINGS = [Binding('escape', 'dismiss', 'Später')]

    def __init__(self, gap):
        super().__init__()
        self.gap = gap

    def compose(self) -> ComposeResult:
        gap = self.gap
        when = day(gap.first) if gap.first == gap.last else f'{day(gap.first)} – {day(gap.last)}'
        with VerticalScroll(id='dialog', classes='warning'):
            yield Label('Kreditkartenabrechnung fehlt', classes='title')
            yield Label(gap.card_label.replace('…', 'Karte …'))
            yield Label(f'Fehlender Zeitraum: {when}')
            if gap.next_statement:
                yield Label('Dieser Tag gehört zur nächsten Abrechnung der Karte. Sie kommt meist Anfang des '
                            'Folgemonats.', classes='muted')
            yield Input(placeholder='PDF-Pfad einfügen oder Datei auswählen …', id='path')
            with Horizontal(classes='buttons'):
                yield Button('Datei auswählen …', id='pick-statement')
                yield Button('PDF hinzufügen', variant='primary', id='add')
                yield Button('Drive erneut prüfen', id='drive')
                yield Button('Später', id='later')

    @on(Button.Pressed, '#later')
    def later(self):
        self.dismiss(None)

    @on(Button.Pressed, '#pick-statement')
    def pick(self):
        def selected(path):
            if path:
                self.query_one('#path', Input).value = str(path)
        self.app.push_screen(FilePicker(), selected)

    @on(Button.Pressed, '#drive')
    def drive(self):
        self.dismiss(('drive', None))

    @on(Button.Pressed, '#add')
    def add(self):
        path = local_pdf_path(self.query_one('#path', Input).value)
        if path is None or not path.is_file() or path.suffix.lower() != '.pdf':
            self.app.notify('Bitte eine vorhandene PDF-Datei auswählen.', severity='warning')
            return
        self.dismiss(('statement', path))


class PaymentDetail(ModalScreen):
    BINDINGS = [Binding('escape', 'dismiss', 'Schließen')]

    def __init__(self, payment):
        super().__init__()
        self.payment = payment

    def compose(self) -> ComposeResult:
        p = self.payment
        with VerticalScroll(id='detail'):
            yield Label(p.provider or p.merchant_label or p.merchant, classes='title')
            with Grid(id='facts'):
                for name, value in [('Buchungsdatum', day(p.booking_date)), ('Zahlungsdatum', day(p.transaction_date)),
                                    ('Händler (Abrechnung)', p.merchant), ('Karte', p.card_label),
                                    ('Betrag', euro(p.amount) + (f'  ({p.foreign_amount} {p.currency})'
                                                                 if p.currency else '')),
                                    ('Auslandsentgelt', euro(p.fee) if p.fee else '–')]:
                    yield Label(name, classes='muted')
                    yield Label(Text(str(value)))
                yield Label('Status', classes='muted')
                yield Label(status_cell(p))
                yield Label('Begründung', classes='muted')
                yield Label(p.reason or '–')
                yield Label('Zugeordnete Rechnung', classes='muted')
                yield Label(Text(p.invoice.filename if p.invoice else '–'))
            if p.candidates:
                yield Label(f'Belege des Monats ({len(month_receipts(p))})', classes='section')
                table = ClickTable(id='candidates', cursor_type='row', zebra_stripes=True)
                table.add_columns('Beleg', 'Dienst', 'Monat', 'Quelle', 'Genau zugeordnet')
                for invoice in p.candidates:
                    table.add_row(invoice.filename, invoice.service, ', '.join(invoice.months),
                                  '/'.join(source_names([invoice])),
                                  'ja' if invoice.assigned_to else '–', key=invoice.document_id)
                yield table
            with Horizontal(classes='buttons'):
                yield Button('Beleg öffnen', id='open', disabled=not (p.invoice or p.candidates))
                if p.invoice:
                    yield Button('Auswahl bestätigen', id='assign')
                    yield Button('Zuordnung entfernen', id='remove', variant='error')
                elif p.kind == PAYMENT and p.candidates:
                    yield Button('Genau zuordnen (optional)', id='assign')
                yield Button('Lokale Rechnung hinzufügen', id='local', disabled=p.kind != PAYMENT)
                yield Button('Schließen', id='close')

    def on_mount(self):
        if self.payment.invoice and self.query('#candidates'):
            index = next((n for n, i in enumerate(self.payment.candidates)
                          if i.document_id == self.payment.invoice.document_id), 0)
            self.query_one('#candidates', DataTable).move_cursor(row=index)

    def _selected(self):
        if self.payment.invoice and not self.query('#candidates'):
            return self.payment.invoice
        table = self.query_one('#candidates', DataTable)
        key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        return next(i for i in self.payment.candidates if i.document_id == key)

    @on(Button.Pressed, '#close')
    def close(self):
        self.dismiss(None)

    @on(Button.Pressed, '#open')
    def open_pdf(self):
        invoice = self._selected()
        self.app.open_file(invoice.path)

    @on(DataTable.RowSelected, '#candidates')
    def open_candidate(self, event):
        # Double-click or Enter opens the receipt; nothing is assigned or changed.
        invoice = next(i for i in self.payment.candidates if i.document_id == event.row_key.value)
        self.app.open_file(invoice.path)

    @on(Button.Pressed, '#assign')
    def assign(self):
        self.dismiss(('assign', self._selected().document_id))

    @on(Button.Pressed, '#change')
    def change(self):
        self.dismiss(('remove', None))

    @on(Button.Pressed, '#remove')
    def remove_assignment(self):
        self.dismiss(('remove', None))

    @on(Button.Pressed, '#local')
    def local(self):
        self.dismiss(('local', None))


class Splash(ModalScreen):
    """Brand screen while the first data load runs; closes as soon as it ends."""

    CSS = '#splash { width: auto; height: auto; padding: 1 4; background: $surface; border: round $primary; }'

    def compose(self) -> ComposeResult:
        from goco.view.branding import Brand
        with Vertical(id='splash'):
            yield Brand()
            yield Label('Zahlungen und Rechnungen werden geladen …', classes='muted')


class NavContent(TabbedContent):
    """Navigation tabs, then the period bar, then the selected view."""

    def __init__(self, *args, between=None, **kwargs):
        super().__init__(*args, **kwargs)
        self._between = between

    def compose(self) -> ComposeResult:
        parts = super().compose()
        yield next(parts)  # the navigation tabs
        if self._between is not None:
            yield self._between
        yield from parts


class GocoApp(App):
    TITLE = 'GOCO Belege'
    CSS = """
    Screen { background: $background; overflow: hidden; }
    TabbedContent, ContentSwitcher, TabPane { height: 1fr; min-height: 0; }
    #settings-body { height: 1fr; }
    .title { text-style: bold; color: $primary; margin-bottom: 1; }
    .section { text-style: bold; margin-top: 1; }
    .muted { color: $foreground 80%; }
    #app-header { height: 9; background: $panel; }
    #header-logo { width: 17; height: 9; }
    #header-title { width: 1fr; height: 9; padding: 0 2; content-align: left middle; }
    #header-user { width: auto; height: 9; padding: 0 2; content-align: right middle; text-align: right; }
    #app-header.narrow { height: 1; }
    #app-header.narrow #header-logo { display: none; }
    #app-header.narrow #header-title, #app-header.narrow #header-user { height: 1; }
    ContentTabs { height: 1; }
    Tab { color: $foreground 70%; padding: 0 2; }
    Tab:hover { color: $foreground; }
    Tab.-active, ContentTabs:focus Tab.-active { color: $background; background: $primary; text-style: bold; }
    Underline > .underline--bar { color: $primary; background: $panel; }
    #period-bar { height: 3; margin: 0 1; }
    #period-label { width: 9; height: 3; content-align: left middle; text-style: bold; }
    #period-bar #period-year { width: 12; }
    #period-bar #period-month { width: 18; margin-left: 1; }
    #period-bar Select { min-width: 10; }
    #operation { width: 1fr; height: 3; content-align: left middle; padding: 0 2; color: $secondary; }
    #scope-info { min-width: 13; width: 13; }
    #collect-hint { width: 29; height: 3; content-align: left middle; padding: 0 0 0 1; color: $text-muted; }
    #filters.compact #collect-hint { width: 23; }
    #filters.compact Select { width: 18; }
    .actions { height: 3; margin: 0 1; }
    .actions Button { width: 34; margin-right: 1; }
    #overview-notes { margin: 1 1; }
    #filters { height: 3; margin: 0 1; }
    #filters Button { width: 18; min-width: 18; margin-left: 1; }
    #notice { max-height: 3; }
    #recovery.hidden { display: none; }
    .hidden { display: none; }
    Tab { color: $foreground 80%; }
    DirectoryTree { height: 1fr; min-height: 6; }
    #picker { width: 94%; height: 90%; background: $surface; border: thick $primary; padding: 1; }
    #recovery { height: 3; }
    #facts Label, #dialog Label { height: auto; width: 100%; }
    #facts { grid-columns: 19 1fr; }
    #filters Input { width: 1fr; min-width: 10; }
    #filters Select { width: 26; min-width: 15; margin-left: 1; }
    #notice-bar { height: auto; }
    #notice-bar.hidden { display: none; }
    #notice-bar #notice { width: 1fr; }
    #import-statement { min-width: 26; }
    #import-statement.hidden { display: none; }
    #counts { width: 1fr; height: auto; max-height: 2; margin: 0 2; color: $foreground 80%; }
    #notice { height: auto; margin: 0 1; padding: 0 1; background: $warning 15%; border-left: thick $warning; }
    #notice.hidden { display: none; }
    DataTable { height: 1fr; margin: 0 1; }
    #loading { margin: 1 2; height: auto; }
    .card { border: round $panel; padding: 0 1; margin: 1 0 0 0; height: auto; }
    .card .big { text-style: bold; }
    ModalScreen { align: center middle; background: $background 70%; }
    #dialog { width: 94%; max-width: 90; height: auto; max-height: 90%; padding: 1 2; border: thick $warning; background: $surface; }
    #detail { width: 96%; max-width: 110; height: auto; max-height: 90%; padding: 1 2; border: thick $primary; background: $surface; }
    #facts { grid-size: 2; grid-columns: 24 1fr; grid-rows: auto; height: auto; }
    #candidates { height: auto; max-height: 12; margin: 0; }
    .buttons { height: auto; min-height: 3; layout: grid; grid-size: 2; grid-columns: 34 34; grid-rows: 3; margin-top: 1; }
    .buttons Button { width: 100%; margin-right: 1; }
    #settings Input, #export Select { width: 100%; }
    #settings Label, #export Label { margin-top: 1; }
    """
    BINDINGS = [Binding('ctrl+f', 'search', 'Suchen'), Binding('ctrl+t', 'toggle_theme', 'Hell/Dunkel'),
                Binding('f5', 'reload', 'Neu laden'), Binding('q', 'quit', 'Beenden')]

    def __init__(self, config_path, period, overview_loader=None, workflows=None, show_settings=False):
        super().__init__()
        from goco.controller.tui_workflows import Workflows
        self.workflows = workflows or (Workflows(config_path, require_card_users=True) if overview_loader is None else None)
        self.config_path, self.period, self.loader = config_path, period, overview_loader
        self.busy = False
        self.start_settings = show_settings
        self.overview, self.manual, self.shown_gaps = None, {}, set()

    def compose(self) -> ComposeResult:
        from datetime import date
        with Horizontal(id='app-header'):
            yield Static(small_logo_text(), id='header-logo')
            yield Static(self.header_title(), id='header-title')
            yield Static('', id='header-user')
        year = int(self.period[:4])
        period_bar = Horizontal(
            Static('Zeitraum', id='period-label'),
            Select([(str(y), y) for y in range(min(year, date.today().year - 10), max(year, date.today().year) + 1)],
                   value=year, allow_blank=False, id='period-year'),
            Select([(name, n) for n, name in enumerate(MONTHS, 1)] + [('Ganzes Jahr', 0)],
                   value=int(self.period[5:]) if len(self.period) == 7 else 0, allow_blank=False, id='period-month'),
            Static('Gespeicherte Daten werden geladen …', id='operation'),
            Button('ⓘ Details', id='scope-info'),
            id='period-bar')
        with NavContent(initial='payments', id='tabs', between=period_bar):
            with TabPane('Zahlungen', id='payments'):
                with Vertical(id='loading'):
                    yield Label('Zahlungen und Rechnungen werden geladen …', id='loading-text')
                    yield ProgressBar(id='progress', show_eta=False)
                with Horizontal(id='notice-bar', classes='hidden'):
                    yield Static(id='notice', classes='hidden')
                    yield Button('Abrechnung importieren', id='import-statement', variant='warning', classes='hidden')
                with Horizontal(id='filters'):
                    yield Input(placeholder='Suchen …', id='search')
                    yield Select([(s, s) for s in (FOUND, MISSING, REVIEW, UNASSIGNED, OPEN, 'Gutschrift / Ausgleich')],
                                 prompt='Status', id='status')
                    yield Button('Belege abrufen', id='collect-payments', variant='primary')
                    yield Static(COLLECT_HINT, id='collect-hint')
                yield Label('', id='counts')
                yield ClickTable(id='table', cursor_type='row', zebra_stripes=True)
            with TabPane('Rechnungen', id='invoices'):
                with Horizontal(classes='actions'):
                    yield Button('PDF öffnen', id='open-invoice')
                    yield Button('Belegordner öffnen', id='open-archive')
                yield ClickTable(id='invoice-table', cursor_type='row', zebra_stripes=True)
            with TabPane('Prüffälle', id='review'):
                with Horizontal(classes='actions'):
                    yield Button('Fehlende Abrechnung ergänzen …', id='recovery', classes='hidden', variant='warning')
                    yield Button('Kartenabgleich erneut prüfen', id='reconcile')
                yield ClickTable(id='review-table', cursor_type='row', zebra_stripes=True)
            with TabPane('Export', id='export'):
                with VerticalScroll():
                    yield Label('ZIP-Zeitraum', classes='section')
                    yield Select([(period_label(self.period), self.period)] + ([(f'Jahr {self.period[:4]}', self.period[:4])] if len(self.period) == 7 else []),
                                 value=self.period, allow_blank=False, id='export-period')
                    with Horizontal(classes='buttons'):
                        yield Button('Belege als ZIP exportieren', variant='primary', id='do-export')
                        yield Button('Exportordner öffnen', id='pick-export')
                    yield Label('Gespeichert im Belegordner unter exports:', classes='muted')
                    yield Input(value=str(Path.home() / 'Documents' / 'goco_invoice_collector' / 'Belege' / 'exports'),
                                id='export-dir', disabled=True)
            with TabPane('Einstellungen', id='settings'):
                with VerticalScroll(id='settings-body'):
                    yield Label('Darstellung', classes='section')
                    yield Select([('Dunkel', 'goco-dunkel'), ('Hell', 'goco-hell')], value='goco-dunkel',
                                 allow_blank=False, id='appearance')
                    people = self.workflows.people if self.workflows else []
                    if people:  # Admin only: whose card, Drive folders and receipts are shown
                        current = self.workflows.card_user.name if self.workflows.card_user else people[0].name
                        yield Label('Person', classes='section')
                        yield Select([(f'{u.name} · Karte …{u.card}' if u.card else u.name, u.name) for u in people],
                                     value=current if current in {u.name for u in people} else people[0].name,
                                     allow_blank=False, id='working-context')
                        yield Label('Kreditkarte, Drive-Ordner, Abgleich und ZIP gelten für die gewählte Person. '
                                    'Das Gmail-Konto bleibt das angemeldete.', classes='muted')
                    yield Label('Gmail-Konto', classes='section')
                    yield Label('', id='gmail-account')
                    with Horizontal(classes='buttons'):
                        yield Button('Gmail anmelden', id='login')
                    yield Label('Google-Drive-Ordner', classes='section')
                    yield Input(placeholder='Ordnerlink aus Google Drive', id='drive-link')
                    with Horizontal(classes='buttons'):
                        yield Button('Link speichern', id='save-drive')
                        yield Button('Drive anmelden', id='login-drive')
                    yield Label('Gmail und Drive werden beim Abruf der Belege geprüft.', classes='muted')
        yield Footer()

    def on_mount(self):
        self.register_theme(GOCO_DARK)
        self.register_theme(GOCO_LIGHT)
        self.theme = 'goco-dunkel'
        self.update_title()
        self.table_mode = None
        self.set_table_mode(False)
        self.screen_stack[0].query_one('#invoice-table', DataTable).add_columns('Anbieter', 'Dienst', 'Beleg', 'Monat',
                                                               'Quelle', 'Genau zugeordnet')
        self.screen_stack[0].query_one('#review-table', DataTable).add_columns('Datum', 'Händler / Anbieter', 'Betrag', 'Status',
                                                              'Was ist zu tun?')
        self.fill_settings()
        if self.start_settings:
            self.screen_stack[0].query_one('#tabs', TabbedContent).active = 'settings'
            self.notify('Einrichtung gespeichert. Jetzt Gmail und bei Bedarf Drive anmelden.', timeout=15)
        self.push_screen(Splash())
        self.load()

    def end_splash(self):
        if isinstance(self.screen, Splash):
            self.pop_screen()

    def load(self):
        if self.busy:
            return
        self.set_busy(True, LOADING)
        self._load()

    def update_progress(self, done, total):
        self.screen_stack[0].query_one('#progress', ProgressBar).update(total=total, progress=done)

    @work(thread=True, group='operations', exit_on_error=False)
    def _load(self):
        try:
            def progress(done, total):
                self.call_from_thread(self.update_progress, done, total)
            overview = (self.workflows.overview(self.period, progress) if self.workflows
                        else self.loader(self.manual, progress))
            self.call_from_thread(self.show, overview)
        except Exception as error:
            self.call_from_thread(self.operation_error, error)
        finally:
            self.call_from_thread(self.end_splash)
            self.call_from_thread(self.set_idle)

    def show(self, overview):
        self.overview = overview
        self.update_title()
        self.screen_stack[0].query_one('#loading').display = False
        self.refresh_table()
        self.fill_invoices()
        self.fill_review()
        notice = self.screen_stack[0].query_one('#notice', Static)
        gaps = self.statement_gaps()
        if overview.user_problem and overview.user_problem != 'card_user_no_statements':
            notice.update(Text.assemble(('▲ Kreditkarte: ', 'bold yellow'), USER_PROBLEMS.get(
                overview.user_problem, 'Die Kreditkarten-Zuordnung in card_users.json ist nicht eindeutig.')))
            notice.remove_class('hidden')
        elif gaps:
            months = sorted({f'{d:%Y-%m}' for g in gaps for d in (g.first, g.last)})
            label = ', '.join(period_label(m) for m in months)
            card = gaps[0].card_label.replace('…', 'Karte …')
            reason = {'failed': 'Die Suche in Google Drive ist fehlgeschlagen. Anmeldung prüfen oder die Abrechnung importieren.',
                      'not_configured': 'Kein Drive-Ordner eingerichtet. Bitte die Abrechnung importieren.'}.get(
                overview.statement_search, f'In Google Drive wurde keine Abrechnung für {card} gefunden.')
            notice.update(Text.assemble((f'▲ Kreditkartenabrechnung für {label} fehlt. ', 'bold yellow'), reason))
            notice.remove_class('hidden')
        else:
            notice.add_class('hidden')
        self.screen_stack[0].query_one('#notice-bar').set_class(notice.has_class('hidden'), 'hidden')
        self.screen_stack[0].query_one('#import-statement', Button).set_class(not gaps, 'hidden')
        self.screen_stack[0].query_one('#recovery', Button).set_class(not gaps, 'hidden')

    def statement_gaps(self):
        """Missing card statements, reported only after "Belege abrufen" searched them for the period."""
        o = self.overview
        if o is None or not getattr(o, 'statement_search', '') or len(o.period) == 4:
            return []  # not searched yet, or a whole year (receipts only): the view stays neutral
        if o.open_gaps:
            return o.open_gaps
        if not getattr(o, 'statement_files', None):  # no statement of the person for the period at all
            from goco.controller.payments import CoverageGap
            return [CoverageGap(card, f'…{card}', o.start, o.end, False) for card in getattr(o, 'own_cards', [])]
        return []

    def visible_payments(self):
        search = self.screen_stack[0].query_one('#search', Input).value.strip().lower()
        status_select = self.screen_stack[0].query_one('#status', Select)
        status = None if status_select.is_blank() else status_select.value
        for p in self.overview.payments:
            if search and search not in (p.merchant + ' ' + p.provider + ' ' + p.merchant_label).lower():
                continue
            if status:
                if status == 'Gutschrift / Ausgleich' and p.kind == PAYMENT:
                    continue
                if status != 'Gutschrift / Ausgleich' and (p.kind != PAYMENT or p.status != status):
                    continue
            yield p

    @property
    def is_year(self):
        return len(self.period) == 4

    def set_table_mode(self, year):
        """Month: card payments. Whole year: the receipt inventory (no card comparison)."""
        mode = (year, self.size.width if year else 0)  # the receipt name column uses the window width
        if self.table_mode == mode:
            return
        self.table_mode = mode
        table = self.screen_stack[0].query_one('#table', DataTable)
        table.clear(columns=True)
        columns = ([('Dienst', 'service', 16), ('Monat', 'month', 6), ('Anzahl', 'count', 6),
                    ('Beleg', 'file', max(20, self.size.width - 59)), ('Quelle', 'source', 11)] if year else
                   [('Datum', 'date', 8), ('Händler', 'merchant', 12), ('Betrag', 'amount', 11),
                    ('Belege', 'evidence', 13), ('Status', 'status', 18)])
        for label, key, width in columns:
            table.add_column(label, key=key, width=width)
        self.screen_stack[0].query_one('#status', Select).display = not year
        self.screen_stack[0].query_one('#reconcile', Button).display = not year  # no card comparison for a year

    def refresh_year(self):
        table = self.screen_stack[0].query_one('#table', DataTable)
        table.clear()
        search = self.screen_stack[0].query_one('#search', Input).value.strip().lower()
        invoices = [i for i in self.overview.invoices
                    if not search or search in f'{i.provider} {i.service} {i.filename}'.lower()]
        sources = {'gmail': 'Gmail', 'google_drive': 'Drive'}
        for service, month, count, invoice in year_rows(invoices):
            table.add_row(Text(service, style='bold'), month, count, Text(invoice.filename),
                          '/'.join(sources.get(s, s) for s in invoice.sources), key=invoice.document_id)
        person = f'Person {self.overview.context} · ' if getattr(self.overview, 'context', '') else ''
        by_source = lambda key: sum(key in i.sources for i in invoices)
        self.screen_stack[0].query_one('#counts', Label).update(
            f'{person}Jahr {self.period}: {len(invoices)} Belege · {len({i.provider or i.service for i in invoices})} Dienste · '
            f'{len({(i.months or [""])[0] for i in invoices})} Monate · Gmail {by_source("gmail")} · Drive {by_source("google_drive")} · '
            'kein Kartenabgleich')

    def refresh_table(self):
        self.set_table_mode(self.is_year)
        if self.is_year:
            self.refresh_year()
            return
        table = self.screen_stack[0].query_one('#table', DataTable)
        table.clear()
        shown = list(self.visible_payments())
        for p in shown:
            label = p.provider or p.merchant_label or p.merchant[:28]
            who = Text({'Amazon Web Services': 'AWS', 'ParkRaum-Management': 'ParkRaum-Management'}.get(label, label), style='bold')
            amount = Text(euro(p.amount), style='#aabbd0' if p.kind != PAYMENT else '', justify='right')
            table.add_row(f'{p.booking_date:%d.%m.%y}', who, amount,
                          evidence_cell(p, getattr(self.overview, 'source_complete', {}) or {}), status_cell(p), key=p.key)
        payments = [p for p in shown if p.kind == PAYMENT]
        count = lambda status: sum(p.status == status for p in payments)
        other = len(shown) - len(payments)
        statement = self.statement_status()
        self.screen_stack[0].query_one('#counts', Label).update(
            (statement + ' · ' if statement else '') + f'{len(payments)} Zahlungen: {count(FOUND)} gefunden · {count(MISSING)} fehlt · '
            f'{count(REVIEW)} zu prüfen · {count(UNASSIGNED)} nicht zugeordnet'
            + (f' · {count(OPEN)} Abruf offen' if count(OPEN) else '')
            + (f' · {other} Gutschriften/Ausgleiche' if other else ''))

    def statement_status(self):
        """Compact card statement state for the counts line (Admin: the person shown first)."""
        o = self.overview
        if o is None:
            return ''
        person = f'Person {o.context}' if getattr(o, 'context', '') else ''
        if self.statement_gaps() or (o.user_problem and o.user_problem != 'card_user_no_statements'):
            state = ''  # the notice above the table explains it
        elif o.cards and not o.open_gaps:
            state = 'Abrechnung ' + ', '.join(c.split(' · ')[0] for c in o.cards.values()) + ' ✓'
        else:
            state = 'Abrechnung wird beim Abruf gesucht'
        return ' · '.join(part for part in (person, state) if part)

    def coverage_notes(self):
        """Period and card coverage details, shown on demand (ⓘ Details)."""
        o = self.overview
        if o is None:
            return []
        if len(o.period) == 4:
            return [f'Zeitraum: {period_label(o.period)} ({day(o.start)} – {day(o.end)})',
                    f'Vorhandene Belege: {len(o.invoices)}, nach Dienst und Monat',
                    'Jahresübersicht: Belegsammlung und Bestand. Kein Kartenabgleich, keine Aussage über Vollständigkeit.',
                    'Belegsuche: ' + ', '.join(f'{name} ' + ('abgerufen' if (o.source_complete or {}).get(key) else 'noch nicht abgerufen')
                                               for name, key in (('Gmail', 'gmail'), ('Drive', 'google_drive')))]
        return [f'Zeitraum: {period_label(o.period)} ({day(o.start)} – {day(o.end)})',
                 f'Karten: {", ".join(o.cards.values())}',
                 f'Belege des Zeitraums: {len(o.invoices)}'
                 + (f' · {len(o.unclear)} ohne eindeutige Person (nicht im Abgleich)' if getattr(o, 'unclear', None) else ''),
                 'Belegsuche: ' + ', '.join(f'{name} ' + ('vollständig' if (o.source_complete or {}).get(key) else 'nicht vollständig')
                                            for name, key in (('Gmail', 'gmail'), ('Drive', 'google_drive'))),
                 'Kreditkartenabrechnung: ' + (', '.join(getattr(o, 'statement_files', []) or []) or 'keine lokal vorhanden'),
                 'Kartenabgleich: ' + ('Abrechnung wird beim Abruf gesucht' if (not o.cards or o.open_gaps)
                                       and not getattr(o, 'statement_search', '') else
                                       'keine Abrechnungen vorhanden' if not o.cards else
                                       'vollständig' if o.complete else
                                       'unvollständig – eine Abrechnung fehlt' if o.open_gaps else
                                       'vollständig bis auf die Abrechnungsgrenze am Monatsende'),
                 *[f'{gap.card_label.replace("…", "Karte …")}: {day(gap.first)} gehört zur nächsten Abrechnung '
                   '(noch nicht geprüft)' for gap in o.gaps if gap.boundary],
                 f'{sum(p.kind == CREDIT for p in o.payments)} Gutschriften · '
                 f'{sum(p.kind == SETTLEMENT for p in o.payments)} Kartenausgleiche · '
                 f'{sum(bool(p.fee) for p in o.payments)} Zahlungen mit separatem Auslandsentgelt']

    def fill_invoices(self):
        table = self.screen_stack[0].query_one('#invoice-table', DataTable)
        table.clear()
        sources = {'gmail': 'Gmail', 'google_drive': 'Drive'}
        for invoice in self.overview.invoices:
            table.add_row(invoice.provider, invoice.service, invoice.filename, ', '.join(invoice.months),
                          ', '.join(sources.get(s, s) for s in invoice.sources),
                          Text('ja', style='green') if invoice.assigned_to else Text('–', style='#aabbd0'),
                          key=invoice.document_id)

    def fill_review(self):
        table = self.screen_stack[0].query_one('#review-table', DataTable)
        table.clear()
        todo = {REVIEW: 'Beleg prüfen', MISSING: 'Beleg beschaffen oder hinzufügen',
                UNASSIGNED: 'Händler prüfen', OPEN: 'Belege abrufen'}
        for gap in self.statement_gaps():
            table.add_row(day(gap.first), gap.card_label, '', Text('▲ Abrechnung fehlt', style='yellow'),
                          'Kreditkartenabrechnung hinzufügen', key='gap|' + str(len(table.rows)))
        for p in ([] if self.is_year else self.overview.payments):  # a year lists receipts, not payments
            if p.kind == PAYMENT and p.status != FOUND:
                table.add_row(day(p.booking_date), p.provider or p.merchant[:34], Text(euro(p.amount), justify='right'),
                              status_cell(p), f'{todo[p.status]} · {p.reason}', key=p.key)
        if self.workflows and self.workflows.people:  # Admin: receipts no person can be named for
            for invoice in getattr(self.overview, 'unclear', []):
                table.add_row(', '.join(invoice.months), invoice.provider, '', Text('? Person unklar', style='yellow'),
                              f'Beleg {invoice.filename[:40]} liegt in keinem Personenordner · nicht im Abgleich',
                              key='unclear|' + invoice.document_id)
        for invoice in getattr(self.overview, 'month_unclear', []):
            table.add_row('', invoice.provider, '', Text('? Monat unklar', style='yellow'),
                          f'Beleg {invoice.filename[:40]}: kein Monatsordner und kein Monat im Dateinamen · nicht im Abgleich',
                          key='unclear|' + invoice.document_id)

    def settings_mailbox(self):
        """The profile's Gmail account: the authenticated one, else the first configured one."""
        config = getattr(self, 'settings_config', None)
        if config is None or not config.mailboxes:
            return None
        email = self.workflows.account_email().lower() if self.workflows else ''
        return next((m for m in config.mailboxes if m['address'].lower() == email), config.mailboxes[0])

    def fill_settings(self):
        """Updates the settings composed once in compose(); widgets are never removed and mounted again."""
        from goco.models.accounts.config import load_config
        screen = self.screen_stack[0]
        try:
            config = load_config(self.config_path)
        except (ValueError, OSError):
            screen.query_one('#gmail-account', Label).update('Die Einstellungen konnten nicht gelesen werden.')
            return
        self.settings_config = config
        box = self.settings_mailbox()
        screen.query_one('#gmail-account', Label).update(box['address'] if box else 'Kein Gmail-Konto eingerichtet')
        screen.query_one('#drive-link', Input).value = (box or {}).get('drive_folder_url', '')
        if self.workflows and self.workflows.card_user is not None and screen.query('#working-context'):
            select = screen.query_one('#working-context', Select)
            if select.value != self.workflows.card_user.name:
                select.value = self.workflows.card_user.name
        screen.query_one('#export-dir', Input).value = str(config.storage_root / 'exports')

    def set_busy(self, busy, message):
        self.busy = busy
        if not busy and getattr(self, 'pending_period', False):
            self.pending_period = False
            self.call_later(self.change_period)
        self.screen_stack[0].query_one('#operation', Static).update(message)
        for selector in ('#collect-payments', '#reconcile', '#do-export', '#recovery'):
            self.screen_stack[0].query_one(selector, Button).disabled = busy

    def set_idle(self):
        self.set_busy(False, self.idle_message())

    def idle_message(self):
        """What the screen shows now, from the stored collection state of the shown period and person."""
        o = self.overview
        if o is None or o.period != self.period:
            return ''
        state = getattr(o, 'collection_state', 'stored')
        if getattr(self, 'just_collected', None) == (o.period, getattr(o, 'context', '')):
            # Complete only if Gmail and Drive both finished for every month of the period.
            return 'Belege sind aktualisiert.' if state == 'stored' else 'Abruf unvollständig – Details anzeigen.'
        if state == 'never':
            return 'Für diesen Zeitraum noch nicht abgerufen.'
        if state == 'incomplete':
            return 'Abruf unvollständig – Details anzeigen.'
        return 'Gespeicherte Belege werden angezeigt.'

    def operation_error(self, error):
        messages = {'document_already_assigned': 'Diese Rechnung ist bereits einer anderen Zahlung zugeordnet.',
                    'assignment_file_invalid': 'Die Zuordnungsdatei ist beschädigt. Bitte prüfen lassen.',
                    'writer_busy': 'Ein anderer Vorgang läuft. Bitte später erneut versuchen.',
                    'document_missing': 'Die Rechnung ist im Archiv nicht mehr vorhanden.',
                    'document_not_eligible': 'Dieser Beleg ist keine eindeutige Rechnung oder Quittung.'}
        self.notify(messages.get(str(error), f'Vorgang fehlgeschlagen ({type(error).__name__}). Einstellungen und Anmeldung prüfen.'),
                    severity='error', timeout=10)

    def run_operation(self, operation, label):
        if self.busy:
            self.notify('Bitte den laufenden Vorgang abwarten.', severity='warning')
            return
        self.set_busy(True, label)
        self._perform(operation)

    @work(thread=True, group='operations', exit_on_error=False)
    def _perform(self, operation):
        try:
            result = operation()
            self.call_from_thread(self.operation_finished, result)
            if self.workflows:
                overview = self.workflows.overview(self.period)
                self.call_from_thread(self.show, overview)
        except Exception as error:
            self.call_from_thread(self.operation_error, error)
        finally:
            self.call_from_thread(self.set_idle)

    def operation_finished(self, result):
        if isinstance(result, list):
            user = getattr(self.workflows, 'card_user', None)
            self.just_collected = (self.period, user.name if user is not None and getattr(self.workflows, 'people', None) else '')
            failures = sum(bool(r.failed) for r in result)
            self.notify(f'Abruf beendet: {failures} Teilabrufe mit Fehlern.' if failures else 'Abruf des Suchzeitraums abgeschlossen.',
                        severity='warning' if failures else 'information')
        elif hasattr(result, 'exit_code') and result.exit_code:
            other = any(item.get('status') == 'statement_other_card' for item in (result.data or {}).get('provided', []))
            self.notify('Diese Kreditkartenabrechnung gehört nicht zur Karte des angemeldeten Nutzers und wurde nicht übernommen.'
                        if other else 'Vorgang nicht vollständig: Abrechnung oder Anmeldung prüfen.', severity='warning')
        elif hasattr(result, 'data') and any(item.get('status') in ('added', 'duplicate')
                                             for item in (result.data or {}).get('provided', [])):
            item = next(i for i in result.data['provided'] if i.get('status') in ('added', 'duplicate'))
            self.notify(f'Kreditkartenabrechnung vorhanden: Karte …{item["card"]}, {day(item["start"])} – {day(item["end"])}. '
                        'Der Abgleich ist aktualisiert.', timeout=10)
        elif isinstance(result, dict) and result.get('gmail_connected'):
            self.notify('Gmail verbunden · ' + ('Drive verbunden' if result['drive_connected'] else 'kein Drive-Ordner eingerichtet'), timeout=10)
        elif isinstance(result, dict) and result.get('failed'):
            self.notify('ZIP unvollständig: Ein Original fehlt oder hat eine abweichende Prüfsumme.', severity='error')
        elif isinstance(result, dict) and 'path' in result:
            self.notify(f'ZIP gespeichert: {result["path"]}', timeout=10)
        else:
            self.notify('Vorgang abgeschlossen.')

    @on(Select.Changed, '#period-year')
    @on(Select.Changed, '#period-month')
    def change_period(self):
        """A new month or year shows the local data at once; nothing is downloaded."""
        if self.busy:
            self.pending_period = True
            return
        year = self.screen_stack[0].query_one('#period-year', Select).value
        month = self.screen_stack[0].query_one('#period-month', Select).value
        value = f'{year:04d}-{month:02d}' if month else f'{year:04d}'
        from goco.controller.collect_period import period_months
        try:
            period_months(value, getattr(self, 'settings_config', None).timezone if hasattr(self, 'settings_config') else 'Europe/Berlin')
        except ValueError:
            self.notify('Zeitraum bitte als JJJJ-MM oder JJJJ eingeben.', severity='warning')
            return
        if value == self.period:
            return
        self.just_collected = None
        self.period = value
        self.update_title()
        options = [(period_label(value), value)]
        if len(value) == 7:
            options.append((f'Jahr {value[:4]}', value[:4]))
        export = self.screen_stack[0].query_one('#export-period', Select)
        export.set_options(options)
        export.value = value
        self.clear_period_view()
        self.load()

    def clear_period_view(self):
        """While the new period loads, no row or status of the previous period stays on screen."""
        screen = self.screen_stack[0]
        for selector in ('#table', '#invoice-table', '#review-table'):
            screen.query_one(selector, DataTable).clear()
        screen.query_one('#counts', Label).update('')
        screen.query_one('#notice-bar').add_class('hidden')
        screen.query_one('#loading-text', Label).update(f'{period_label(self.period)} wird geladen …')
        screen.query_one('#progress', ProgressBar).update(total=None, progress=0)
        screen.query_one('#loading').display = True

    def update_title(self):
        email = getattr(self.overview, 'email', '') if self.overview else ''
        if not email and self.workflows:
            email = self.workflows.account_email()
        self.sub_title = period_label(self.period) + (f' · {email}' if email else '')
        header = self.screen_stack[0].query_one('#app-header')
        narrow = header.has_class('narrow')
        user = email
        who = Text(email, style=f'bold {CORAL}' if email else '')
        if narrow:
            text = who
        else:
            text = Text.assemble(who, '\n' if user else '', (period_label(self.period), 'dim'))
        self.screen_stack[0].query_one('#header-user', Static).update(text)
        self.screen_stack[0].query_one('#header-title', Static).update(self.header_title(narrow))

    @staticmethod
    def header_title(narrow=False):
        return Text.assemble(('goconut', f'bold {CORAL}'), ' ' if narrow else '\n', ('Invoice Collector', 'bold'))

    def on_resize(self, event):
        # Below 72 columns the header keeps one line without the logo; the payment table needs the rows.
        header = self.screen_stack[0].query('#app-header')
        if header:
            header.first().set_class(event.size.width < 72, 'narrow')
            self.update_title()
        filters = self.screen_stack[0].query('#filters')
        if filters:  # below 110 columns the button explanation takes three short lines, the search keeps room
            compact = event.size.width < 110
            filters.first().set_class(compact, 'compact')
            self.screen_stack[0].query_one('#collect-hint', Static).update(
                COLLECT_HINT_COMPACT if compact else COLLECT_HINT)
        if self.overview is not None and self.is_year and getattr(self, 'table_mode', None) is not None:
            self.call_after_refresh(self.refresh_table)  # wider window: longer receipt names

    def scope_text(self):
        return (f'Zahlungen, Belege und ZIP: nur {period_label(self.period)}\n'
                'Monat eines Belegs: Monatsordner in Drive, sonst Monat im Dateinamen, sonst Eingang der E-Mail.\n'
                '„Gefunden“: mindestens ein Beleg des Dienstes in diesem Monat – kein Betragsabgleich je Zahlung.')

    @on(Button.Pressed, '#scope-info')
    def scope_info(self):
        self.notify('\n'.join([self.scope_text(), *self.coverage_notes()]), title='Details', timeout=15)


    def collection_progress(self, message):
        self.screen_stack[0].query_one('#operation', Static).update(Text.assemble(COLLECTING, '\n', (message, 'dim')))

    @on(Button.Pressed, '#collect-payments')
    def collect(self):
        if self.workflows:
            self.run_operation(lambda: self.workflows.collect(self.period,
                lambda message: self.call_from_thread(self.collection_progress, message)), COLLECTING)

    @on(Button.Pressed, '#reconcile')
    def reconcile(self):
        if self.workflows:
            self.run_operation(lambda: self.workflows.reconcile(self.period), 'Abgleich ohne erneuten Abruf …')

    @on(Button.Pressed, '#recovery')
    @on(Button.Pressed, '#import-statement')
    def recovery(self):
        gaps = self.statement_gaps()
        if gaps:
            self.recover(gaps[0])

    def recover(self, gap):
        def done(result):
            if result and self.workflows:
                self.run_operation(lambda: self.workflows.reconcile(self.period,
                    result[1] if result[0] == 'statement' else None, result[0] == 'drive'), 'Kartenabrechnung wird geprüft …')
        self.push_screen(MissingStatement(gap), done)

    def local_invoice(self, payment):
        if not self.workflows or self.busy:
            return
        accounts = [a for a in self.workflows.config.accounts if not payment.vendor_id or a['vendor_id'] == payment.vendor_id]
        def chosen(result):
            if result:
                path, account_id = result
                def import_and_assign():
                    ref = self.workflows.import_invoice(path, account_id, f'{payment.booking_date:%Y-%m}')
                    self.workflows.assign(payment, ref)
                self.run_operation(import_and_assign, 'Rechnung wird geprüft und importiert …')
        self.push_screen(ImportDialog(accounts), chosen)

    @on(Select.Changed, '#working-context')
    def context_changed(self, event):
        if not self.workflows or event.value is Select.BLANK:
            return
        if self.workflows.card_user is not None and event.value == self.workflows.card_user.name:
            return
        if not self.busy:
            self.just_collected = None
            self.clear_period_view()
        self.run_operation(lambda: self.workflows.set_context(event.value), LOADING)

    @on(Button.Pressed, '#login')
    @on(Button.Pressed, '#login-drive')
    @on(Button.Pressed, '#save-drive')
    def settings_action(self, event):
        if not self.workflows or self.busy:
            return
        from goco.controller.commands import Login, DriveLogin, SetDriveFolder
        action = event.button.id
        box = self.settings_mailbox()
        if box is None:
            self.notify('Kein Gmail-Konto eingerichtet.', severity='warning')
            return
        selected = box['id']
        link = self.screen_stack[0].query_one('#drive-link', Input).value
        def perform():
            try:
                command = {'login': lambda: Login(selected), 'login-drive': lambda: DriveLogin(selected),
                           'save-drive': lambda: SetDriveFolder(link, selected)}[action]()
                result = command.execute(self.workflows.context)
                if result.exit_code:
                    raise ValueError(result.error or 'operation_failed')
                self.workflows.refresh()
            finally:  # the settings show the saved state also after a failed action
                self.call_from_thread(self.fill_settings)
        self.run_operation(perform, {'login': 'Gmail-Anmeldung …', 'login-drive': 'Drive-Anmeldung …',
                                     'save-drive': 'Drive-Ordner wird gespeichert …'}[action])

    @on(Button.Pressed, '#open-invoice')
    def open_selected_invoice(self):
        table = self.screen_stack[0].query_one('#invoice-table', DataTable)
        if not self.overview or not table.row_count:
            self.notify('Keine Rechnung ausgewählt.', severity='warning')
            return
        key = table.coordinate_to_cell_key(table.cursor_coordinate).row_key.value
        self.open_file(next(i for i in self.overview.invoices if i.document_id == key).path)

    @on(Button.Pressed, '#open-archive')
    @on(Button.Pressed, '#pick-export')
    def open_folder(self, event):
        path = self.settings_config.storage_root
        if event.button.id == 'pick-export':
            path = path / 'exports'
        if path.exists():
            self.open_file(path)
        else:
            self.notify('Der Ordner wird beim ersten Export angelegt.')

    @on(Input.Changed, '#search')
    @on(Select.Changed, '#status')
    def filters_changed(self):
        if self.overview:
            self.refresh_table()

    @on(DataTable.HeaderSelected, '#table')
    def sort(self, event):
        keys = {'date': lambda p: p.booking_date, 'merchant': lambda p: (p.provider or '~', p.merchant),
                'amount': lambda p: p.amount, 'status': lambda p: (p.kind, p.status),
                'evidence': lambda p: (len(month_receipts(p)), source_names(month_receipts(p)))}
        key = keys.get(event.column_key.value)
        if key:
            self.reverse = not getattr(self, 'reverse', True)
            self.overview.payments.sort(key=key, reverse=self.reverse)
            self.refresh_table()

    @on(DataTable.RowSelected, '#table')
    @on(DataTable.RowSelected, '#review-table')
    def open_detail(self, event):
        key = event.row_key.value
        if self.is_year and event.data_table.id == 'table':  # annual inventory: rows are receipts
            self.open_file(next(i for i in self.overview.invoices if i.document_id == key).path)
            return
        if key.startswith('unclear|'):
            invoice = next(i for i in [*self.overview.unclear, *self.overview.month_unclear] if i.document_id == key[8:])
            self.open_file(invoice.path)
            return
        if key.startswith('gap|'):
            self.recover(self.statement_gaps()[int(key[4:])])
            return
        payment = next(p for p in self.overview.payments if p.key == key)

        def done(result):
            if not result:
                return
            if result[0] == 'local':
                self.local_invoice(payment)
            elif self.workflows:
                ref = result[1] if result[0] == 'assign' else None
                self.run_operation(lambda: self.workflows.assign(payment, ref), 'Zuordnung wird gespeichert …')
            else:
                self.manual[payment.key] = {'document_id': result[1] if result[0] == 'assign' else None}
                self.load()

        self.push_screen(PaymentDetail(payment), done)

    @on(DataTable.RowSelected, '#invoice-table')
    def open_invoice(self, event):
        invoice = next(i for i in self.overview.invoices if i.document_id == event.row_key.value)
        self.open_file(invoice.path)

    @on(Button.Pressed, '#do-export')
    def export(self):
        if self.workflows:
            period = self.screen_stack[0].query_one('#export-period', Select).value
            self.run_operation(lambda: self.workflows.export(period), 'ZIP wird erstellt …')

    def open_file(self, path):
        import os
        if os.name == 'nt':
            os.startfile(path)  # opens the original PDF with the user's PDF viewer
        else:
            self.notify(str(path))

    def action_search(self):
        self.screen_stack[0].query_one('#tabs', TabbedContent).active = 'payments'
        self.screen_stack[0].query_one('#search', Input).focus()

    def action_toggle_theme(self):
        self.theme = 'goco-hell' if self.theme == 'goco-dunkel' else 'goco-dunkel'
        self.screen_stack[0].query_one('#appearance', Select).value = self.theme

    @on(Select.Changed, '#appearance')
    def appearance_changed(self, event):
        if event.value in ('goco-hell', 'goco-dunkel') and event.value != self.theme:
            self.theme = event.value

    def action_reload(self):
        self.load()


def make_loader(config_path, period):
    from goco.controller.tui_workflows import Workflows
    workflows = Workflows(config_path, require_card_users=True)
    return lambda manual, progress: workflows.overview(period, progress)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='goco-tui')
    import sys
    package_template = Path(sys.executable).parent.parent / 'Konfiguration' / 'config.json'
    source_template = Path(__file__).resolve().parents[3] / 'config' / 'manager.example.json'
    parser.add_argument('--config', default=str(package_template if package_template.exists() else source_template))
    from datetime import datetime, timedelta
    from zoneinfo import ZoneInfo
    previous = datetime.now(ZoneInfo('Europe/Berlin')).replace(day=1) - timedelta(days=1)
    parser.add_argument('--period', default=f'{previous:%Y-%m}')
    args = parser.parse_args(argv)
    from goco.models.accounts.profiles import prepare_profile, needs_setup
    config_path = prepare_profile(args.config)
    first_start = needs_setup(config_path)
    if first_start:
        from goco.view.tui_setup import SetupApp
        if not SetupApp(config_path).run():
            return
    GocoApp(config_path, args.period, show_settings=first_start).run()


if __name__ == '__main__':
    main()
