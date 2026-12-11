from datetime import datetime, timedelta
import json
import pytest
from google.oauth2.credentials import Credentials


class Secrets:
    def __init__(self, value=None): self.value=value;self.writes=0
    def get(self, ref): return self.value
    def put(self, ref, value): self.value=value;self.writes+=1


def test_expired_dry_run_never_refreshes_or_writes():
    from goco.models.integrations.mail.auth import ensure_credentials, AuthRequired, READONLY
    credentials=Credentials('secret',refresh_token='refresh',token_uri='https://oauth2.googleapis.com/token',client_id='client',client_secret='secret',scopes=[READONLY],expiry=datetime(2000,1,1))
    secrets=Secrets(json.loads(credentials.to_json()))
    with pytest.raises(AuthRequired): ensure_credentials({'secret_ref':'mail'},secrets,allow_refresh=False)
    assert secrets.writes==0


def test_refresh_rotation_stays_in_secret_store(monkeypatch):
    from goco.models.integrations.mail.auth import ensure_credentials, READONLY
    credentials=Credentials('old',refresh_token='refresh',token_uri='https://oauth2.googleapis.com/token',client_id='client',client_secret='secret',scopes=[READONLY],expiry=datetime(2000,1,1))
    secrets=Secrets(json.loads(credentials.to_json()))
    def refresh(self, request):
        self.token='new';self.expiry=datetime(2099,1,1);self._refresh_token='rotated'
    monkeypatch.setattr(Credentials,'refresh',refresh)
    ensure_credentials({'secret_ref':'mail'},secrets,allow_refresh=True)
    assert secrets.writes==1 and secrets.value['refresh_token']=='rotated'


def test_unavailable_keyring_has_safe_failure():
    from goco.models.integrations.mail.auth import CredentialStore, AuthRequired
    class Broken:
        def get_password(self,*args): raise RuntimeError('sensitive TOKEN')
    with pytest.raises(AuthRequired) as error: CredentialStore(Broken()).get('mail')
    assert 'TOKEN' not in str(error.value)


def test_vault_is_chosen_explicitly_per_operating_system(monkeypatch):
    from goco.models.integrations.mail import auth
    from keyring.backends import macOS
    from keyring.backends.Windows import WinVaultKeyring
    assert isinstance(auth.system_backend('nt'), WinVaultKeyring)
    # Pretend to be a Mac whose Security framework loaded.
    monkeypatch.setattr(macOS.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(macOS, 'api', object(), raising=False)
    assert isinstance(auth.system_backend('darwin'), macOS.Keyring)
    with pytest.raises(auth.AuthRequired, match='credential_store_unsupported'):
        auth.system_backend('linux')


def test_unusable_macos_keychain_is_reported_safely(monkeypatch):
    from goco.models.integrations.mail import auth
    # On a non-Mac, keyring's macOS backend refuses: the same path as a missing Security framework.
    with pytest.raises(auth.AuthRequired, match='credential_store_unavailable'):
        auth.system_backend('darwin')


def test_keychain_round_trip_uses_service_and_secret_ref():
    from goco.models.integrations.mail.auth import CredentialStore

    class Vault:
        def __init__(self): self.items = {}
        def set_password(self, service, user, value): self.items[(service, user)] = value
        def get_password(self, service, user): return self.items.get((service, user))

    vault = Vault()
    store = CredentialStore(vault)
    assert store.get('goco-manager-gmail') is None
    store.put('goco-manager-gmail', {'token': 'x'})
    assert list(vault.items) == [('goco-autoinvoices', 'goco-manager-gmail')]
    assert store.get('goco-manager-gmail') == {'token': 'x'}


def _client_file(tmp_path):
    path = tmp_path / 'oauth-client.json'
    path.write_text(json.dumps({'installed': {
        'client_id': 'id', 'client_secret': 'secret', 'auth_uri': 'https://accounts.google.com/o/oauth2/auth',
        'token_uri': 'https://oauth2.googleapis.com/token', 'redirect_uris': ['http://localhost']}}))
    return str(path)


@pytest.mark.parametrize('profile, stored', [('manager@example.test', True), ('Manager@Example.test', True),
                                              ('someone-else@example.test', False)])
def test_login_stores_consent_only_for_the_configured_address(tmp_path, monkeypatch, profile, stored):
    from google_auth_oauthlib.flow import InstalledAppFlow
    from goco.models.integrations.mail import auth, gmail
    from goco.models.integrations.mail.auth import AuthRequired, READONLY, login

    def run_local_server(self, **options):
        assert options['login_hint'] == 'manager@example.test'
        return Credentials('token', refresh_token='refresh', token_uri=auth.TOKEN_URI,
                           client_id='id', client_secret='secret', scopes=[READONLY])

    monkeypatch.setattr(InstalledAppFlow, 'run_local_server', run_local_server)
    monkeypatch.setattr(gmail.GmailClient, '_get', lambda self, resource, params=None: {'emailAddress': profile})
    secrets = Secrets()
    mailbox = {'address': 'manager@example.test', 'oauth_client_file': _client_file(tmp_path), 'secret_ref': 'ref'}
    if stored:
        login(mailbox, secrets)
        assert secrets.writes == 1 and secrets.value['refresh_token'] == 'refresh'
    else:
        with pytest.raises(AuthRequired, match='mailbox_identity_mismatch'):
            login(mailbox, secrets)
        assert secrets.writes == 0
