"""First-start configuration using the existing persistent profile and OAuth mechanisms."""
import json
import tempfile
from pathlib import Path

from rich.text import Text
from textual import on, work
from textual.app import App
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Button, Input, Label, Static

from goco.models.accounts.config import load_config
from goco.models.accounts.profiles import add_mailbox, _raw, _save
from goco.models.persistence.locking import WriterLock
from goco.models.persistence.storage import atomic_bytes
from goco.view.tui import FilePicker, GocoApp, GOCO_DARK, GOCO_LIGHT, local_pdf_path


def configure_profile(config_path, address, oauth_path, storage, drive_link=''):
    oauth_path = Path(oauth_path)
    content = oauth_path.read_bytes()
    if len(content) > 1024 * 1024:
        raise ValueError('oauth_client_invalid')
    client = json.loads(content)
    if not isinstance(client.get('installed'), dict):
        raise ValueError('oauth_client_invalid')
    if drive_link:
        from goco.models.integrations.drive import folder_id_from_link
        folder_id_from_link(drive_link)
    storage = Path(storage).expanduser().resolve()
    if storage.exists() and not storage.is_dir():
        raise ValueError('storage_not_directory')
    # Reuse mailbox creation and full config validation on a sibling candidate first.
    # Failed setup must remain retryable and must not partially configure the profile.
    config_path = Path(config_path)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=config_path.parent,
                                     suffix='.json', delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(_raw(config_path), stream)
    try:
        add_mailbox(temporary, address)
        config = load_config(temporary)
        data = _raw(temporary)
        data['storage_root'] = str(storage)
        box = next(b for b in data['mailboxes'] if b['address'].casefold() == address.strip().casefold())
        if drive_link:
            box['drive_folder_url'] = drive_link.strip()
        target = Path(box['oauth_client_file'])
        if target.exists() and target.read_bytes() != content:
            raise ValueError('oauth_client_exists')
        _save(temporary, data)
        with WriterLock(config.state_dir):
            atomic_bytes(target, content)
            _save(config_path, data)
    finally:
        temporary.unlink(missing_ok=True)



class SetupApp(App):
    TITLE = 'GOCO Belege · Einrichtung'
    CSS = GocoApp.CSS + '''
    Screen { align: center middle; } #setup-status { height: auto; }
    #setup-layout { width: 96%; max-width: 130; height: auto; max-height: 94%; }
    #setup-layout #dialog { width: 1fr; max-width: 90; }
    #setup-brand { width: 34; height: auto; margin-right: 2; }
    #setup-brand-line { height: 1; margin-bottom: 1; }
    '''

    def __init__(self, config_path):
        super().__init__()
        self.config_path = Path(config_path)
        self.config = load_config(config_path)

    def compose(self):
        from goco.view.branding import Brand, brand_line
        with Horizontal(id='setup-layout'):
            yield Brand(id='setup-brand')
            with VerticalScroll(id='dialog'):
                yield from self.form(brand_line)

    def on_resize(self, event):
        # The logo stands beside the form; on narrow terminals only the brand line remains.
        wide = event.size.width >= 100
        self.query_one('#setup-brand').display = wide
        self.query_one('#setup-brand-line').display = not wide

    def form(self, brand_line):
        yield Static(brand_line(), id='setup-brand-line')
        yield Label('Willkommen bei GOCO Belege', classes='title')
        yield Label('Gmail-Konto und Google-OAuth-Datei auswählen. Belege bleiben als Originale erhalten. '
                    'Die Anmeldung erfolgt anschließend in den Einstellungen über Ihren Browser.')
        yield Label('Gmail- oder Google-Workspace-Adresse')
        yield Input(placeholder='buchhaltung@firma.de', id='setup-email')
        yield Label('Google-OAuth-Datei (Desktop-App, JSON)')
        yield Input(placeholder='Datei auswählen …', id='setup-oauth')
        yield Button('OAuth-Datei auswählen …', id='pick-oauth')
        yield Label('Belegordner (bestehende Archive werden nicht verändert)')
        yield Input(value=str(self.config.storage_root), id='setup-storage')
        yield Button('Belegordner auswählen …', id='pick-initial-storage')
        yield Label('Google-Drive-Ordnerlink (optional)')
        yield Input(placeholder='https://drive.google.com/drive/folders/…', id='setup-drive')
        yield Label('', id='setup-status')
        with Horizontal(classes='buttons'):
            yield Button('Einrichtung speichern', id='setup-save', variant='primary')
            yield Button('Beenden', id='setup-quit')

    def on_mount(self):
        self.register_theme(GOCO_DARK)
        self.register_theme(GOCO_LIGHT)
        self.theme = 'goco-dunkel'

    @on(Button.Pressed, '#pick-oauth')
    def pick_oauth(self):
        def chosen(path):
            if path:
                self.query_one('#setup-oauth', Input).value = str(path)
        self.push_screen(FilePicker(extensions=('.json',)), chosen)

    @on(Button.Pressed, '#pick-initial-storage')
    def pick_storage(self):
        def chosen(path):
            if path:
                self.query_one('#setup-storage', Input).value = str(path)
        self.push_screen(FilePicker(directory=True), chosen)

    @on(Button.Pressed, '#setup-save')
    def save(self):
        self.query_one('#setup-save', Button).disabled = True
        self.query_one('#setup-status', Label).update('Einrichtung wird gespeichert …')
        self.save_profile(self.query_one('#setup-email', Input).value,
                          local_pdf_path(self.query_one('#setup-oauth', Input).value),
                          self.query_one('#setup-storage', Input).value,
                          self.query_one('#setup-drive', Input).value)

    @work(thread=True, exit_on_error=False)
    def save_profile(self, address, oauth, storage, drive):
        try:
            if oauth is None:
                raise ValueError('oauth_client_missing')
            configure_profile(self.config_path, address, oauth, storage, drive)
            self.call_from_thread(self.exit, True)
        except Exception as error:
            message = {'oauth_client_exists': 'Die vorhandene OAuth-Datei bleibt erhalten. Bitte diese Datei auswählen.',
                       'oauth_client_invalid': 'Bitte die Google-OAuth-Datei für eine Desktop-App auswählen.'}.get(str(error),
                       'Einrichtung nicht abgeschlossen. Gmail-Adresse, OAuth-Datei und Ordner prüfen.')
            self.call_from_thread(self.show_error, message)

    def show_error(self, message):
        self.query_one('#setup-status', Label).update(Text(message))
        self.query_one('#setup-save', Button).disabled = False

    @on(Button.Pressed, '#setup-quit')
    def quit_setup(self):
        self.exit(False)
