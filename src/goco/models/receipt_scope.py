"""Which stored receipts belong to which person (VA, VL), from the receipts' own source metadata.

Evidence, strongest first:
- a Drive source whose file lies in a person's folder (the folder named in card_users.json;
  the card folders hold the person's receipts and statements, month by month);
- a Gmail source from a mailbox of this profile, a manual import or a provider API: these were
  collected for the person working with this profile and may serve any card shown here.
A receipt with neither (e.g. a Drive file outside every person's folder, or Gmail from a mailbox
that is no longer part of the profile) has no owner. It is never matched automatically and is
never shown in a personal view; it is only counted for review.
"""
import json

EVERYONE = '*'
GMAIL_METHODS = ('gmail', 'gmail_link')
DRIVE_METHOD = 'google_drive'


def top_folder(folder_path):
    return str(folder_path or '').strip('/').split('/')[0]


def drive_folders(config):
    """Drive file id -> top-level folder name inside the configured folder, from the Drive state."""
    found = {}
    for path in sorted((config.state_dir / 'drive').glob('*.json')):
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        folders = state.get('folders') if isinstance(state, dict) else None
        if isinstance(folders, dict):
            found.update({str(k): str(v) for k, v in folders.items()})
    return found


class ReceiptScope:
    """people: {name: (folders, cards)} of the personal entries; mailbox_ids: this profile's mailboxes."""

    def __init__(self, people, folders, mailbox_ids):
        from goco.models.card_users import normalize_folder
        self._normalize = normalize_folder
        self.people = people
        self.folder_owner = {normalize_folder(f): name for name, (fs, _) in people.items() for f in fs}
        self.card_owner = {c: name for name, (_, cs) in people.items() for c in cs}
        self.folders = folders
        self.mailbox_ids = set(mailbox_ids)

    def owners(self, doc):
        """Names of the people the receipt belongs to; EVERYONE when it serves any card shown."""
        found = set()
        for source in doc.sources:
            method = source.get('method')
            if method in GMAIL_METHODS:
                if source.get('mailbox_id') in self.mailbox_ids:
                    found.add(EVERYONE)
            elif method == DRIVE_METHOD:
                folder = self.folders.get(str(source.get('attachment_id') or ''))
                owner = self.folder_owner.get(self._normalize(folder)) if folder is not None else None
                if owner:
                    found.add(owner)
            else:  # manual import or a provider API of this profile
                found.add(EVERYONE)
        return found

    def allowed(self, owners, card):
        return EVERYONE in owners or self.card_owner.get(card) in owners

    def visible(self, owners, person):
        return EVERYONE in owners or person in owners
