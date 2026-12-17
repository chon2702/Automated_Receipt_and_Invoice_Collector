"""Which person's credit card the application shows, chosen by the signed-in Gmail address.

The optional file card_users.json lies next to config.json and maps each person (e.g. VA and
VL) to their Gmail address and the Drive folder that holds their card statements. Without
the file nothing is filtered (earlier behaviour). With the file, an address that is missing,
a placeholder, unknown or matching more than one person identifies nobody, and no person's
payments are shown.

An entry may list several folders and cards (e.g. Admin with both cards):
"statement_folder": [...], "card_last4": [...], paired by position. Each pair must agree
with the personal single-card entries.
"""
import json
from dataclasses import dataclass, replace
from pathlib import Path

FILENAME = 'card_users.json'


class CardUserError(ValueError):
    pass


@dataclass(frozen=True)
class CardUser:
    name: str
    email: str
    statement_folder: str
    card: str | None = None  # last four digits; from the file or from the person's Drive statements
    problem: str = ''         # set only on NOBODY: why no person was identified
    more: tuple = ()          # further (folder, card) pairs of a multi-card entry such as Admin

    @property
    def folders(self):
        return tuple(f for f in (self.statement_folder, *(f for f, _ in self.more)) if f)

    @property
    def cards(self):
        return tuple(c for c in (self.card, *(c for _, c in self.more)) if c)


def normalize_email(value):
    return str(value or '').strip().casefold()


def normalize_folder(value):
    return ' '.join(str(value or '').split()).casefold()


def is_placeholder(email):
    return '@' not in email or 'placeholder' in email


def path_for(config_path):
    return Path(config_path).parent / FILENAME


def load(path):
    """People from card_users.json, or None when the file does not exist."""
    path = Path(path)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        users = [_entry(str(name), entry) for name, entry in data.items()]
    except (OSError, ValueError, AttributeError, TypeError):
        raise CardUserError('card_users_invalid') from None
    personal = [u for u in users if not u.more]
    folders = [normalize_folder(u.statement_folder) for u in personal]
    cards = [u.card for u in personal if u.card]
    if not users or len(set(folders)) != len(folders) or len(set(cards)) != len(cards):
        raise CardUserError('card_users_ambiguous')
    # A multi-card entry may only name folder/card pairs that agree with the personal entries.
    folder_card = {normalize_folder(u.statement_folder): u.card for u in personal}
    card_folder = {u.card: normalize_folder(u.statement_folder) for u in personal if u.card}
    for user in users:
        if not user.more:
            continue
        pairs = [(normalize_folder(f), c) for f, c in zip(user.folders, user.cards)]
        if len(set(pairs)) != len(pairs) or len({c for _, c in pairs}) != len(pairs):
            raise CardUserError('card_users_ambiguous')
        for folder, card in pairs:
            if folder_card.get(folder) not in (None, card) or card_folder.get(card, folder) != folder:
                raise CardUserError('card_users_ambiguous')
    return users


def _entry(name, entry):
    if not isinstance(entry, dict):
        raise ValueError
    folder, card = entry.get('statement_folder'), entry.get('card_last4')
    if isinstance(folder, list):
        # Several cards: every folder needs its card, paired by position.
        folders = [str(f or '').strip() for f in folder]
        cards = [str(c or '').strip() for c in card] if isinstance(card, list) else []
        if not folders or len(cards) != len(folders) or not all(folders) \
                or not all(c.isdigit() and len(c) == 4 for c in cards):
            raise ValueError
        return CardUser(name, normalize_email(entry.get('email')), folders[0], cards[0],
                        more=tuple(zip(folders[1:], cards[1:])))
    card = str(card or '').strip() or None
    if not str(folder or '').strip() or isinstance(card, list) \
            or (card is not None and not (card.isdigit() and len(card) == 4)):
        raise ValueError
    return CardUser(name, normalize_email(entry.get('email')), str(folder).strip(), card)


def identify(users, emails):
    """The one person whose configured address is among the signed-in Gmail addresses."""
    signed_in = {normalize_email(e) for e in emails if normalize_email(e)}
    configured = [u for u in users if not is_placeholder(u.email)]
    if not configured:
        raise CardUserError('card_user_unconfigured')
    if len({u.email for u in configured}) != len(configured):
        raise CardUserError('card_users_ambiguous')
    matches = [u for u in configured if u.email in signed_in]
    if not matches:
        raise CardUserError('card_user_unknown')
    if len(matches) > 1:
        raise CardUserError('card_user_ambiguous')
    return matches[0]


def with_card(user, users, folder_cards):
    """The person with their card; folder_cards maps a Drive folder name to the cards found in it.

    A card named in the file wins. Otherwise the person's folder must hold statements of
    exactly one card that is not the other person's.
    """
    if user.card or user.more:
        return user
    cards = set()
    for folder, found in folder_cards.items():
        if normalize_folder(folder) == normalize_folder(user.statement_folder):
            cards |= set(found)
    if len(cards) > 1:
        raise CardUserError('card_user_card_ambiguous')
    if cards and next(iter(cards)) in {u.card for u in users if u.name != user.name and not u.more}:
        raise CardUserError('card_users_ambiguous')
    return replace(user, card=next(iter(cards), None))


def owns_folder(user, folder):
    return normalize_folder(folder) in {normalize_folder(f) for f in user.folders}


def owns_card(user, card):
    return card is not None and card in user.cards


def card_owners(config_path, user):
    """Card -> name of the personal entry that owns it, for the cards this user may see."""
    try:
        users = load(path_for(config_path)) or []
    except CardUserError:
        users = []
    names = {u.card: u.name for u in users if not u.more and u.card}
    return {card: names.get(card, '') for card in (user.cards if user else ())}


# Identifies nobody: no statement folder and no card match, receipts stay usable.
NOBODY = CardUser('', '', '', None)


def resolve(config_path, config, emails=None, required=False):
    """The person for this profile: None (no file and not required), a person, or NOBODY with a problem.

    emails defaults to the profile's Gmail addresses, which every Gmail connection verifies.
    """
    from goco.controller.collect_period import folder_cards
    try:
        users = load(path_for(config_path))
        if users is None:
            if required:
                raise CardUserError('card_users_missing')
            return None
        if emails is None:
            emails = [m['address'] for m in config.mailboxes]
        return with_card(identify(users, emails), users, folder_cards(config))
    except CardUserError as error:
        return replace(NOBODY, problem=str(error))


def personal_entries(config_path, config):
    """The single-card entries (VA, VL) with their cards; unreadable files give none."""
    from goco.controller.collect_period import folder_cards
    try:
        users = load(path_for(config_path)) or []
    except CardUserError:
        return []
    found = []
    for user in users:
        if user.more:
            continue
        try:
            found.append(with_card(user, users, folder_cards(config)))
        except CardUserError:
            found.append(user)
    return found


def working_people(config_path, config, identity):
    """People whose view a multi-card identity (Admin) may choose, in file order."""
    if identity is None or not identity.more:
        return []
    return [u for u in personal_entries(config_path, config) if owns_folder(identity, u.statement_folder)]


def working_context(config_path, config, identity, name):
    """The person whose data is shown: the identity itself, or for Admin the chosen person (default: first)."""
    if identity is None or not identity.more:
        return identity
    people = working_people(config_path, config, identity)
    chosen = next((u for u in people if u.name == name), people[0] if people else None)
    if chosen is None:
        return replace(NOBODY, problem='card_users_ambiguous')
    return chosen
