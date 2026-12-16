"""Persistent, validated mailbox profiles shared by the Windows and Mac starters."""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

from .config import load_config, resolve_account_defaults
from ..vendors.catalog import RETIRED_SERVICES
from ..persistence.locking import WriterLock
from ..persistence.storage import atomic_json

PLACEHOLDER = 'manager@example.test'

def _account_id(base, suffix):
    base = re.sub(r'-[0-9a-f]{10}$', '', base)
    return base[:50] + '-' + suffix


def profile_directory():
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Application Support' / 'goco_invoice_collector'
    if os.name == 'nt':
        return Path(os.environ.get('LOCALAPPDATA', Path.home() / 'AppData' / 'Local')) / 'goco_invoice_collector'
    return Path(os.environ.get('XDG_CONFIG_HOME', Path.home() / '.config')) / 'goco_invoice_collector'

def _raw(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))

def _save(path, data):
    # Validate a sibling temporary file before publishing the replacement.
    path = Path(path)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        json.dump(data, file, ensure_ascii=False, indent=2)
    try:
        load_config(temporary)
        atomic_json(path, data)
    finally:
        temporary.unlink(missing_ok=True)

def needs_setup(path):
    boxes = load_config(path).mailboxes
    return not boxes or all(box['address'].casefold() == PLACEHOLDER for box in boxes)

def prepare_profile(template, directory=None):
    template = Path(template).resolve()
    source = _raw(template)
    if not source.get('persistent_profile'):
        return template
    load_config(template)
    root = Path(directory) if directory is not None else profile_directory()
    root.mkdir(parents=True, exist_ok=True)
    path = root / 'config.json'
    with WriterLock(root / 'Daten'):
        if not path.exists():
            source.pop('persistent_profile', None)
            source['storage_root'] = str(Path.home() / 'Documents' / 'goco_invoice_collector' / 'Belege')
            source['state_dir'] = str(root / 'Daten')
            for box in source['mailboxes']:
                box['oauth_client_file'] = str(root / 'oauth-client.json')
            _save(path, source)
        # Add newly shipped providers to every existing mailbox during updates.
        data = _raw(path)
        accounts = resolve_account_defaults(data)
        catalog = resolve_account_defaults(_raw(template))
        # Remove only prior auto-generated provider accounts retired from the
        # manager scope. Existing document files and user-owned custom IDs stay.
        retired_ids = set()
        for account in accounts:
            for retired in RETIRED_SERVICES:
                generated_id = re.fullmatch(re.escape(retired['id']) + r'(?:-[0-9a-f]{10})?', account['id'])
                if (generated_id and account.get('collection') == 'gmail'
                        and account['vendor_id'] == retired['vendor_id']
                        and account['product'] == retired['product']):
                    retired_ids.add(account['id'])
        changed = bool(retired_ids)
        if retired_ids:
            accounts = [account for account in accounts if account['id'] not in retired_ids]
            for group in ('rules', 'expectations'):
                data[group] = [row for row in data[group] if row['account_id'] not in retired_ids]

        for box in data['mailboxes']:
            family = [a for a in accounts if a.get('mailbox_id') == box['id'] and a['collection'] == 'gmail']
            if not family:
                continue
            known = {(a['vendor_id'], a['product']) for a in family}
            for item in catalog:
                if item['collection'] != 'gmail' or (item['vendor_id'], item['product']) in known:
                    continue
                account = deepcopy(item)
                suffix = hashlib.sha256(box['address'].casefold().encode()).hexdigest()[:10]
                account.update(id=_account_id(item['id'], suffix), mailbox_id=box['id'], owner_id=family[0]['owner_id'])
                accounts.append(account)
                known.add((item['vendor_id'], item['product']))
                changed = True
        if changed:
            data['accounts'] = accounts
            data.pop('account_defaults', None)
            _save(path, data)
        source_client = template.parent / 'oauth-client.json'
        target_client = root / 'oauth-client.json'
        if source_client.is_file() and not target_client.exists():
            # Copy only the client definition; tokens live in the operating-system vault.
            client = _raw(source_client)
            if not isinstance(client.get('installed'), dict):
                raise ValueError('OAuth-Datei muss zu einer Desktop-App gehören.')
            atomic_json(target_client, client)
        install_card_users(template.parent, root)
    return path


def install_card_users(package_dir, root):
    """First start of an internal build: copy its card_users.json unless the profile has one.

    An existing local file always wins, so updates never overwrite it.
    """
    from goco.models import card_users
    source = Path(package_dir) / card_users.FILENAME
    target = Path(root) / card_users.FILENAME
    if not source.is_file() or target.exists():
        return False
    card_users.load(source)  # a damaged packaged file is not installed
    atomic_json(target, _raw(source))
    return True

def add_mailbox(path, address):
    path = Path(path)
    address = address.strip().casefold()
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', address) or address == PLACEHOLDER:
        raise ValueError('Bitte eine gültige Gmail- oder Google-Workspace-Adresse eingeben.')
    config = load_config(path)
    with WriterLock(config.state_dir):
        data = _raw(path)
        if any(box['address'].casefold() == address for box in data['mailboxes']):
            raise ValueError('Dieses Postfach ist bereits eingerichtet.')
        accounts = resolve_account_defaults(data)
        placeholders = [box for box in data['mailboxes'] if box['address'].casefold() == PLACEHOLDER]
        if placeholders:
            box = placeholders[0]
            old_mailbox_id = box['id']
            suffix = hashlib.sha256(address.encode()).hexdigest()[:10]
            mailbox_id = 'mail-' + suffix
            owner_id = 'owner-' + suffix
            box.update(id=mailbox_id, address=address,
                       secret_ref='goco-' + hashlib.sha256(address.encode()).hexdigest()[:20])
            old_owners = {a['owner_id'] for a in accounts if a.get('mailbox_id') == old_mailbox_id}
            changed_ids = {}
            for account in accounts:
                if account.get('mailbox_id') == old_mailbox_id:
                    old_id = account['id']
                    account.update(id=_account_id(old_id, suffix), mailbox_id=mailbox_id, owner_id=owner_id)
                    changed_ids[old_id] = account['id']
            retained_owners = {a['owner_id'] for a in accounts}
            data['owners'] = [o for o in data['owners'] if o['id'] not in old_owners or o['id'] in retained_owners]
            data['owners'].append(dict(id=owner_id, display_name=address))
            for group in ('rules', 'expectations'):
                for row in data[group]:
                    if row['account_id'] in changed_ids:
                        row['account_id'] = changed_ids[row['account_id']]
            data['accounts'] = accounts
            data.pop('account_defaults', None)
            _save(path, data)
            return
        if not data['mailboxes']:
            raise ValueError('Die Vorlage enthält kein Gmail-Postfach.')
        base = data['mailboxes'][0]
        suffix = hashlib.sha256(address.encode()).hexdigest()[:10]
        mailbox_id = 'mail-' + suffix
        owner_id = 'owner-' + suffix
        if not any(owner['id'] == owner_id for owner in data['owners']):
            data['owners'].append(dict(id=owner_id, display_name=address))
        secret_ref = 'goco-' + hashlib.sha256(address.encode()).hexdigest()[:20]
        data['mailboxes'].append(dict(base, id=mailbox_id, address=address, secret_ref=secret_ref))
        account_ids = {}
        cloned = []
        for item in accounts:
            if item.get('mailbox_id') != base['id'] or item['collection'] != 'gmail':
                continue
            account = deepcopy(item)
            account['id'] = _account_id(item['id'], suffix)
            account.update(owner_id=owner_id, mailbox_id=mailbox_id)
            account_ids[item['id']] = account['id']
            cloned.append(account)
        if not cloned:
            raise ValueError('Keine Gmail-Dienste zum Einrichten vorhanden.')
        for rule in list(data['rules']):
            if rule['account_id'] in account_ids:
                copied = deepcopy(rule)
                copied.update(id=rule['id'][:50] + '-' + suffix, account_id=account_ids[rule['account_id']])
                if 'recipient_addresses' in copied:
                    copied['recipient_addresses'] = [address]
                data['rules'].append(copied)
        data['accounts'] = accounts + cloned
        data.pop('account_defaults', None)
        _save(path, data)

def remove_mailbox(path, mailbox_id):
    path = Path(path)
    config = load_config(path)
    with WriterLock(config.state_dir):
        data = _raw(path)
        if len(data['mailboxes']) <= 1:
            raise ValueError('Zuerst ein weiteres Postfach hinzufügen, bevor das letzte entfernt wird.')
        if mailbox_id not in {box['id'] for box in data['mailboxes']}:
            raise ValueError('Das Postfach ist nicht eingerichtet.')
        accounts = resolve_account_defaults(data)
        removed = {a['id'] for a in accounts if a.get('mailbox_id') == mailbox_id}
        data['accounts'] = [a for a in accounts if a['id'] not in removed]
        data['mailboxes'] = [box for box in data['mailboxes'] if box['id'] != mailbox_id]
        data['rules'] = [row for row in data['rules'] if row['account_id'] not in removed]
        data['expectations'] = [row for row in data['expectations'] if row['account_id'] not in removed]
        data.pop('account_defaults', None)
        _save(path, data)
