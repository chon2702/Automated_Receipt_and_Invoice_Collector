"""Orchestrate the interactive manager run: month choice, Gmail sign-in and collection.

The view asks the questions; this module only prepares choices and runs the existing
collection for every account of the loaded configuration.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from goco.models import CollectRequest
from goco.models.accounts.config import load_config
from goco.models.integrations.mail.auth import AuthRequired, CredentialStore, login, make_client
from goco.models.persistence.locking import WriterLock
from goco.models.time import parse_month, recent_closed_months, today_in
from .commands import CommandResult

# Reasons that a fresh Google consent can fix: no or expired token, or the token
# belongs to another Google account than the configured address.
LOGIN_REASONS = frozenset({'login_required', 'credential_refresh_failed', 'mailbox_identity_mismatch'})


@dataclass(frozen=True)
class StartInfo:
    addresses: tuple[str, ...]
    months: tuple[str, ...]
    documents_dir: Path
    account_ids: tuple[str, ...]
    products: dict = field(default_factory=dict)
    # OAuth client files of the Gmail mailboxes that do not exist yet (shown before the run).
    missing_oauth_clients: tuple[Path, ...] = ()


def start_info(config_path, today=None) -> StartInfo:
    """What the start screen shows. Raises ValueError for an unusable configuration."""
    config = load_config(config_path)
    if not config.accounts:
        raise ValueError('accounts: configuration lists no vendors')
    gmail = {account['mailbox_id'] for account in config.accounts if account['collection'] == 'gmail'}
    addresses = tuple(mailbox['address'] for mailbox in config.mailboxes if mailbox['id'] in gmail)
    months = recent_closed_months(today or today_in(config.timezone))
    missing = tuple(Path(mailbox['oauth_client_file']) for mailbox in config.mailboxes
                    if mailbox['id'] in gmail and not Path(mailbox['oauth_client_file']).is_file())
    products = {}
    for account in config.accounts:
        label = account['product']
        if len(addresses) > 1 and account.get('mailbox_id'):
            label += ' (' + config.mailbox(account['mailbox_id'])['address'] + ')'
        products[account['id']] = label
    return StartInfo(addresses, tuple(months), config.storage_root / 'documents',
                     tuple(account['id'] for account in config.accounts), products, missing)


def oauth_client_candidates(expected):
    """Files next to the expected OAuth client file that look like a misnamed download.

    Google names the download client_secret_<id>.apps.googleusercontent.com.json, and
    Finder or Explorer may hide a doubled extension such as oauth-client.json.json.
    """
    folder = Path(expected).parent
    if not folder.is_dir():
        return ()
    names = []
    for path in sorted(folder.iterdir()):
        name = path.name.casefold()
        if path.is_file() and path != Path(expected) and (
                name.startswith('client_secret') or name.startswith('oauth-client')
                or name.endswith('.apps.googleusercontent.com.json')):
            names.append(path.name)
    return tuple(names)


def _connect(mailbox):
    """A Gmail client, or None when Gmail is unreachable; the runner then reports that per account."""
    try:
        return make_client(mailbox)
    except AuthRequired:
        raise
    except Exception:
        return None


def require_oauth_client(mailbox):
    if not Path(mailbox['oauth_client_file']).is_file():
        raise AuthRequired('oauth_client_missing')


def authorize(mailbox):
    """Open the existing Google consent in the browser and store the token."""
    require_oauth_client(mailbox)
    login(mailbox, CredentialStore())


DRIVE_LOGIN_REASONS = frozenset({'drive_login_required', 'credential_refresh_failed', 'mailbox_identity_mismatch'})


def connect_drive(config, interactive=True, on_login=lambda mailbox: None, on_error=lambda mailbox, reason: None):
    """Drive clients for every mailbox with a folder link; failures are returned per mailbox."""
    from goco.controller.drive import make_drive_client
    from goco.models.integrations.mail.auth import DRIVE_READONLY
    clients, errors = {}, {}
    for mailbox in config.mailboxes:
        if not mailbox.get('drive_folder_url'):
            continue
        try:
            try:
                clients[mailbox['id']] = make_drive_client(mailbox)
            except AuthRequired as error:
                if not interactive or str(error) not in DRIVE_LOGIN_REASONS:
                    raise
                require_oauth_client(mailbox)
                on_login(mailbox)
                login(mailbox, CredentialStore(), scope=DRIVE_READONLY)
                clients[mailbox['id']] = make_drive_client(mailbox)
        except AuthRequired as error:
            errors[mailbox['id']] = str(error)
        except Exception:
            errors[mailbox['id']] = 'drive_connection_failed'
        if mailbox['id'] in errors:
            on_error(mailbox, errors[mailbox['id']])
    return clients, errors


@dataclass(frozen=True)
class GuidedCollect:
    """Collect one month (YYYY-MM) or year (YYYY) for all accounts from Gmail and Google Drive.

    Signs in first where needed; both sources then run concurrently.
    """
    month: str
    on_login: Callable = lambda mailbox: None
    progress: Callable | None = None
    on_mailbox_error: Callable = lambda mailbox, reason: None
    on_drive_login: Callable = lambda mailbox: None
    on_drive_error: Callable = lambda mailbox, reason: None
    drive_progress: Callable | None = None

    def execute(self, context):
        from goco.controller.collect_period import PeriodCollector, period_months

        config = context.config
        period_months(self.month, config.timezone)
        mailbox_ids = list(dict.fromkeys(account['mailbox_id'] for account in config.accounts
                                         if account['collection'] == 'gmail'))
        with WriterLock(config.state_dir):
            clients = {}
            mailbox_errors = {}
            for mailbox_id in mailbox_ids:
                mailbox = config.mailbox(mailbox_id)
                try:
                    try:
                        clients[mailbox_id] = _connect(mailbox)
                    except AuthRequired as error:
                        if str(error) not in LOGIN_REASONS:
                            raise
                        require_oauth_client(mailbox)
                        self.on_login(mailbox)
                        authorize(mailbox)
                        clients[mailbox_id] = _connect(mailbox)
                except AuthRequired as error:
                    reason = str(error)
                    mailbox_errors[mailbox_id] = reason
                    self.on_mailbox_error(mailbox, reason)
            drive_clients, drive_errors = connect_drive(config, True, self.on_drive_login, self.on_drive_error)
            collector = PeriodCollector(config, context.store, clients, mailbox_errors, drive_clients, drive_errors,
                                        progress=self.progress, drive_progress=self.drive_progress)
            summary = collector.collect(self.month)
        return CommandResult(summary, int(summary.failed))


def prepare_manager_profile(config_path):
    from goco.models.accounts.profiles import prepare_profile
    return prepare_profile(config_path)

def mailbox_profiles(config_path):
    from goco.models.accounts.profiles import needs_setup
    config = load_config(config_path)
    return tuple((box['id'], box['address']) for box in config.mailboxes), needs_setup(config_path)

@dataclass(frozen=True)
class AddMailbox:
    address: str

    def execute(self, context):
        from goco.models.accounts.profiles import add_mailbox
        add_mailbox(context.config.path, self.address)
        return CommandResult()

@dataclass(frozen=True)
class RemoveMailbox:
    mailbox_id: str

    def execute(self, context):
        from goco.models.accounts.profiles import remove_mailbox
        remove_mailbox(context.config.path, self.mailbox_id)
        return CommandResult()
