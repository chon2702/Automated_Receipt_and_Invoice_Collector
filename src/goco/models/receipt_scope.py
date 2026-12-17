"""Which stored receipts belong to which person (VA, VL), from the receipts' own source metadata.

Evidence, strongest first:
- a Drive source whose file lies in a person's folder (the folder named in card_users.json;
  the card folders hold the person's receipts and statements, month by month);
- a Gmail source from a mailbox of this profile, a manual import or a provider API: these were
  collected for the person working with this profile and may serve any card shown here.
A receipt with neither (e.g. a Drive file outside every person's folder, or Gmail from a mailbox
that is no longer part of the profile) has no owner. It is never matched automatically and is
never shown in a personal view; it is only counted for review.

A receipt's month (receipt_month) comes from the Drive month folder it is filed in (e.g.
"Kreditkarte LBBW VA/2026/10_26", "Kreditkarte LBBW VL -5384/2026_10"), else from one explicit
month in its file name ("Adobe_Okt_2026.pdf", "receipt-2026-10-11.pdf"), else from the collection
month of a Gmail message or import. A Drive upload or collection run date is never the month.
"""
import json
import re

EVERYONE = '*'
GMAIL_METHODS = ('gmail', 'gmail_link')
DRIVE_METHOD = 'google_drive'


_NAMES = {'januar': 1, 'january': 1, 'jan': 1, 'februar': 2, 'february': 2, 'feb': 2, 'märz': 3, 'maerz': 3,
          'march': 3, 'mär': 3, 'mar': 3, 'april': 4, 'apr': 4, 'mai': 5, 'may': 5, 'juni': 6, 'june': 6, 'jun': 6,
          'juli': 7, 'july': 7, 'jul': 7, 'august': 8, 'aug': 8, 'september': 9, 'sept': 9, 'sep': 9,
          'oktober': 10, 'october': 10, 'okt': 10, 'oct': 10, 'november': 11, 'nov': 11, 'dezember': 12,
          'december': 12, 'dez': 12, 'dec': 12}
_NAMED = re.compile(r'(?i)(?<![a-zäöü])(' + '|'.join(sorted(_NAMES, key=len, reverse=True))
                    + r')(?![a-zäöü])\.?[\s_.-]*(20\d\d)(?!\d)')
_ISO = re.compile(r'(?<!\d)(20\d\d)[-_.](0[1-9]|1[0-2])(?:[-_.](?:0[1-9]|[12]\d|3[01]))?(?!\d)')
_MONTH_YEAR = re.compile(r'(?<!\d)(0[1-9]|1[0-2])[-_.](20\d\d)(?!\d)')


def top_folder(folder_path):
    return str(folder_path or '').strip('/').split('/')[0]


def folder_month(folder_path):
    """Month of a Drive month folder: .../2026/10_26, .../2026_10, .../2026-10, .../10_2026; else None."""
    parts = [p.strip() for p in str(folder_path or '').strip('/').split('/') if p.strip()]
    for index in range(len(parts) - 1, -1, -1):
        part = parts[index]
        if m := re.fullmatch(r'(20\d\d)[-_. ](0[1-9]|1[0-2])', part):
            return f'{m[1]}-{m[2]}'
        if m := re.fullmatch(r'(0[1-9]|1[0-2])[-_. ](20\d\d)', part):
            return f'{m[2]}-{m[1]}'
        if m := re.fullmatch(r'(0[1-9]|1[0-2])[-_. ](\d\d)', part):
            year = next((p for p in reversed(parts[:index]) if re.fullmatch(r'20\d\d', p)), None)
            if year is not None and year[2:] != m[2]:
                return None  # 10_25 inside 2026: contradictory
            return f'{year or "20" + m[2]}-{m[1]}'
    return None


def filename_month(name):
    """The one month a file name states explicitly (2026-10-11, Okt_2026, 10_2026); None if none or several."""
    stem = re.sub(r'\.[A-Za-z0-9]{1,5}$', '', str(name or ''))
    found = {f'{m[1]}-{m[2]}' for m in _ISO.finditer(stem)}
    found |= {f'{m[2]}-{m[1]}' for m in _MONTH_YEAR.finditer(stem)}
    found |= {f'{m[2]}-{_NAMES[m[1].lower()]:02d}' for m in _NAMED.finditer(stem)}
    return found.pop() if len(found) == 1 else None


def receipt_month(doc, drive_paths, collected=()):
    """The month a receipt belongs to, or None when it is not reliably known (see module doc).

    drive_paths: Drive file id -> folder path; collected: the collection month folders holding a copy.
    """
    drive = {folder_month(drive_paths.get(str(s.get('attachment_id') or '')))
             for s in doc.sources if s.get('method') == DRIVE_METHOD}
    drive.discard(None)
    if drive:
        return drive.pop() if len(drive) == 1 else None
    named = filename_month(doc.original_filename)
    if named:
        return named
    collected = set(collected)
    if any(s.get('method') != DRIVE_METHOD for s in doc.sources) and len(collected) == 1:
        return collected.pop()  # Gmail: the month of the e-mail; import: the month it was added for
    return None


def drive_folders(config):
    """Drive file id -> folder path inside the configured folder.

    From the Drive state (the last scan lists every file); older states kept the top folder
    only, so the folder paths recorded in earlier collection runs fill the gap.
    """
    found, recorded = {}, []
    runs = config.storage_root / 'runs'
    for path in runs.glob('*.json') if runs.is_dir() else []:
        try:
            run = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        if isinstance(run, dict):
            recorded.append((str(run.get('started_at') or ''), path.name, run))
    for _started, _name, run in sorted(recorded, key=lambda r: r[:2]):  # the latest run's folder wins
        for outcome in run.get('outcomes', []):
            details = outcome.get('details') or {} if isinstance(outcome, dict) else {}
            if isinstance(details, dict) and details.get('drive_file_id') and details.get('drive_folder_path') is not None:
                found[str(details['drive_file_id'])] = str(details['drive_folder_path']).strip('/')
    for path in sorted((config.state_dir / 'drive').glob('*.json')):
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        folders = state.get('folders') if isinstance(state, dict) else None
        if isinstance(folders, dict):
            for key, value in folders.items():
                value = str(value)
                if '/' in value or str(key) not in found or top_folder(found[str(key)]) != value:
                    found[str(key)] = value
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
                owner = self.folder_owner.get(self._normalize(top_folder(folder))) if folder is not None else None
                if owner:
                    found.add(owner)
            else:  # manual import or a provider API of this profile
                found.add(EVERYONE)
        return found

    def allowed(self, owners, card):
        return EVERYONE in owners or self.card_owner.get(card) in owners

    def visible(self, owners, person):
        return EVERYONE in owners or person in owners
