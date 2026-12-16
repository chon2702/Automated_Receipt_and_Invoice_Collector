"""Which person's credit card the application shows, chosen by the signed-in Gmail address.

The optional file card_users.json lies next to config.json and maps each person (e.g. VA and
VL) to their Gmail address and the Drive folder that holds their card statements. Without
the file nothing is filtered (earlier behaviour). With the file, an address that is missing,
a placeholder, unknown or matching more than one person identifies nobody, and no person's
payments are shown.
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
        users = []
        for name, entry in data.items():
            card = str(entry.get('card_last4') or '').strip() or None
            if not (isinstance(entry, dict) and str(entry.get('statement_folder') or '').strip()) \
                    or (card is not None and not (card.isdigit() and len(card) == 4)):
                raise ValueError
            users.append(CardUser(str(name), normalize_email(entry.get('email')),
                                  str(entry['statement_folder']).strip(), card))
    except (OSError, ValueError, AttributeError, TypeError):
        raise CardUserError('card_users_invalid') from None
    folders = [normalize_folder(u.statement_folder) for u in users]
    cards = [u.card for u in users if u.card]
    if not users or len(set(folders)) != len(folders) or len(set(cards)) != len(cards):
        raise CardUserError('card_users_ambiguous')
    return users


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
    if user.card:
        return user
    cards = set()
    for folder, found in folder_cards.items():
        if normalize_folder(folder) == normalize_folder(user.statement_folder):
            cards |= set(found)
    if len(cards) > 1:
        raise CardUserError('card_user_card_ambiguous')
    if cards and next(iter(cards)) in {u.card for u in users if u.name != user.name}:
        raise CardUserError('card_users_ambiguous')
    return replace(user, card=next(iter(cards), None))


def owns_folder(user, folder):
    return bool(user.statement_folder) and normalize_folder(folder) == normalize_folder(user.statement_folder)


def owns_card(user, card):
    return user.card is not None and card == user.card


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
