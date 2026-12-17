"""One collection action for a month or a whole year: Gmail and Google Drive run concurrently.

Both sources use their existing collectors (Runner for Gmail, DriveCollector for Drive),
the same classifier and the same DocumentStore. The store serializes its duplicate check
and the write of a new original, so a receipt found by both sources at the same time is
stored once. A failing source is reported and does not stop the other one.
"""
from dataclasses import dataclass, field
from datetime import datetime
import json
import re
import threading
from zoneinfo import ZoneInfo

from goco.models import CollectRequest, parse_month, utcnow

GMAIL, DRIVE = 'gmail', 'google_drive'


def period_months(period, timezone, now=None):
    """Months to collect for 'YYYY-MM' or 'YYYY'; a year stops at the current month."""
    if re.fullmatch(r'[0-9]{4}', period or ''):
        now = now or datetime.now(ZoneInfo(timezone))
        months = [f'{period}-{m:02d}' for m in range(1, 13)
                  if parse_month(f'{period}-{m:02d}', timezone).start_epoch <= now.timestamp()]
        if not months:
            raise ValueError('period_not_started')
        return months
    parse_month(period, timezone)
    return [period]


# Earlier Drive results that stay reviews when the unchanged file is not downloaded again.
REVIEW_REASONS = {'service_unrecognized', 'ambiguous_vendor', 'document_type_unclear', 'pdf_text_unavailable',
                  'pdf_encrypted_unsupported'}


def category(item):
    """The summary column of one outcome; each file or message counts once."""
    if item['outcome'] in ('failed', 'auth_required'):
        return 'failed'
    if item['outcome'] == 'duplicate':
        return 'archived'
    if item.get('document_id') and item['outcome'] in ('saved', 'review_required'):
        return 'new'
    if item['outcome'] == 'review_required':
        return 'review'
    if item['outcome'] == 'manual_required':
        return 'manual'
    if item['outcome'] == 'skipped' and item['reason'] == 'drive_unchanged':
        # Not downloaded again: counted by its earlier result, not as a second transfer.
        return 'review' if (item.get('details') or {}).get('previous_reason') in REVIEW_REASONS else 'not_receipt'
    return 'not_receipt'


def failure_key(item, index):
    """One mailbox-level failure is recorded per affected service but counted once."""
    details = item.get('details') or {}
    if details.get('scope') == 'mailbox':
        return ('mailbox', details.get('mailbox_id'), details.get('month'), item['reason'])
    return ('item', index)


def tally(outcomes):
    counts = dict.fromkeys(('new', 'archived', 'review', 'not_receipt', 'manual', 'failed'), 0)
    failures = set()
    for index, item in enumerate(outcomes):
        kind = category(item)
        if kind == 'failed':
            key = failure_key(item, index)
            if key in failures:
                continue
            failures.add(key)
        counts[kind] += 1
    return counts


def affected_services(outcomes):
    return sorted({item['account_id'] for item in outcomes
                   if category(item) == 'failed' and item['account_id']})


@dataclass
class SourceResult:
    source: str
    status: str = 'not_configured'   # completed | partial | failed | not_configured
    reason: str | None = None
    outcomes: list = field(default_factory=list)
    coverage: list = field(default_factory=list)
    run_ids: list = field(default_factory=list)
    stats: dict = field(default_factory=dict)
    statements: list = field(default_factory=list)  # Drive card statements, never receipts
    interrupted: bool = False

    @property
    def counts(self):
        return tally(self.outcomes)

    @property
    def affected_services(self):
        return affected_services(self.outcomes)

    @property
    def error_types(self):
        return sorted({(item.get('details') or {}).get('error_type') for item in self.outcomes
                       if category(item) == 'failed'} - {None})


@dataclass
class PeriodSummary:
    """Combined result; outcomes/coverage/account_results keep the shape of a Gmail run."""
    period: str
    months: list
    started_at: str
    completed_at: str
    sources: dict
    account_ids: list
    export: dict | None = None  # result of an optional ZIP export after the collection
    bank: dict | None = None    # automatic card statement comparison after both sources

    @property
    def outcomes(self):
        return [item for result in self.sources.values() for item in result.outcomes]

    @property
    def coverage(self):
        return [item for result in self.sources.values() for item in result.coverage]

    @property
    def interrupted(self):
        return any(result.interrupted for result in self.sources.values())

    @property
    def counts(self):
        return tally(self.outcomes)

    @property
    def new_documents(self):
        """Distinct originals created in this collection, whichever source found them."""
        return len({item['document_id'] for item in self.outcomes if category(item) == 'new'})

    @property
    def account_results(self):
        from goco.models import RunSummary
        return RunSummary('', self.started_at, self.completed_at, self.outcomes, self.coverage,
                          self.interrupted, account_ids=self.account_ids).account_results

    @property
    def failed(self):
        return self.interrupted or any(r.status in ('failed', 'partial') for r in self.sources.values()) or any(
            item['outcome'] in ('failed', 'auth_required') for item in self.outcomes)


class PeriodCollector:
    """Run the configured sources for one period concurrently."""

    def __init__(self, config, store, gmail_clients=None, mailbox_errors=None, drive_clients=None,
                 drive_errors=None, progress=None, drive_progress=None, now=None, card_user=None,
                 receipts_only=False):
        self.config = config
        self.receipts_only = receipts_only  # receipts only: no card statements, no card comparison
        self.card_user = card_user
        self.store = store
        self.gmail_clients = gmail_clients or {}
        self.mailbox_errors = mailbox_errors or {}
        self.drive_clients = drive_clients or {}
        self.drive_errors = drive_errors or {}
        self.progress = progress
        self.drive_progress = drive_progress
        self.now = now

    def drive_mailboxes(self):
        return [m for m in self.config.mailboxes if m.get('drive_folder_url')]

    def collect(self, period):
        months = period_months(period, self.config.timezone, self.now)
        window = (parse_month(months[0], self.config.timezone).start_epoch,
                  parse_month(months[-1], self.config.timezone).end_epoch)
        account_ids = [a['id'] for a in self.config.accounts]
        has_gmail = any(a['collection'] == 'gmail' for a in self.config.accounts)
        sources = {GMAIL: SourceResult(GMAIL), DRIVE: SourceResult(DRIVE)}
        jobs = []
        if has_gmail:
            jobs.append(threading.Thread(target=self._guard, args=(sources[GMAIL], self._gmail, months, account_ids),
                                         name='goco-gmail', daemon=True))
        if self.drive_mailboxes():
            jobs.append(threading.Thread(target=self._guard, args=(sources[DRIVE], self._drive, window),
                                         name='goco-drive', daemon=True))
        started = utcnow()
        with self.store.pdf_operation():
            for job in jobs:
                job.start()
            for job in jobs:
                while job.is_alive():  # short joins keep Ctrl+C working on Windows
                    job.join(0.2)
        if sources[DRIVE].status != 'not_configured':
            self._export_drive(sources[DRIVE])
        summary = PeriodSummary(period, months, started, utcnow(), sources, account_ids)
        summary.bank = None if self.receipts_only else self._bank(sources[DRIVE], period, months)
        return summary

    def _bank(self, drive, period, months):
        """Compare card payments with the receipts of the period; never fails the collection."""
        if drive.status == 'not_configured':
            return None
        entries = drive.statements
        result = reconcile_period(self.config, self.store, period, months, statement_discovery(entries),
                                  self.card_user)
        if result['status'] == 'no_coverage' and drive.status == 'failed' and not entries:
            result['status'] = 'unavailable'
        return result


    def _guard(self, result, work, *args):
        try:
            work(result, *args)
        except Exception as error:  # one source failing never stops the other
            result.status = 'failed'
            from goco.models.integrations.mail.auth import AuthRequired
            # Stable codes only: other exception messages may contain paths, URLs or search terms.
            result.reason = str(error) if isinstance(error, AuthRequired) else 'collection_failed'
            result.outcomes.append(dict(account_id='', outcome='failed', reason=result.reason, document_id=None,
                                        review_id=None, details={'source': result.source,
                                                                 'error_type': type(error).__name__}))
            return
        failures = [item for item in result.outcomes if item['outcome'] in ('failed', 'auth_required')]
        if failures and result.status == 'completed':
            result.reason = failures[0]['reason']
            result.status = 'failed' if len(failures) == len(result.outcomes) else 'partial'

    def _gmail(self, result, months, account_ids):
        from goco.controller.runner import Runner
        result.status = 'completed'
        runner = Runner(self.config, self.gmail_clients, self.store, progress=self.progress,
                        mailbox_errors=self.mailbox_errors)
        for month in months:
            summary = runner.collect(CollectRequest(month, tuple(account_ids)))
            result.outcomes.extend(summary.outcomes)
            result.coverage.extend(summary.coverage)
            result.run_ids.append(summary.run_id)
            if summary.interrupted:
                result.interrupted = True
                result.status = 'failed'
                result.reason = 'interrupted'
                return
        gmail_boxes = {a['mailbox_id'] for a in self.config.accounts if a['collection'] == 'gmail'}
        if self.mailbox_errors and gmail_boxes <= set(self.mailbox_errors):
            result.status, result.reason = 'failed', next(iter(self.mailbox_errors.values()))
        elif self.mailbox_errors:
            result.status, result.reason = 'partial', next(iter(self.mailbox_errors.values()))

    def _drive(self, result, window):
        from goco.controller.drive import DriveCollector
        from goco.models.integrations.drive import DriveError
        result.status = 'completed'
        stats = {}
        failures = []
        for mailbox in self.drive_mailboxes():
            if mailbox['id'] in self.drive_errors:
                reason = self.drive_errors[mailbox['id']]
                failures.append(reason)
                result.outcomes.append(dict(account_id='', outcome='auth_required', reason=reason, document_id=None,
                                            review_id=None, details={'source': DRIVE, 'mailbox_id': mailbox['id']}))
                continue
            try:
                collector = DriveCollector(self.config, self.store, mailbox['id'],
                                           client=self.drive_clients.get(mailbox['id']), card_user=self.card_user)
                summary, mailbox_stats = collector.collect(window, on_progress=self.drive_progress,
                                                           receipts_only=self.receipts_only)
            except Exception as error:
                # Drive errors carry stable codes; anything else is reported by its class only.
                reason = str(error) if isinstance(error, DriveError) else 'collection_failed'
                failures.append(reason)
                result.outcomes.append(dict(account_id='', outcome='failed', reason=reason, document_id=None,
                                            review_id=None, details={'source': DRIVE, 'mailbox_id': mailbox['id'],
                                                                     'error_type': type(error).__name__}))
                continue
            result.outcomes.extend(summary.outcomes)
            result.run_ids.append(summary.run_id)
            result.statements.extend(collector.statements)
            for key, value in mailbox_stats.items():
                stats[key] = stats.get(key, 0) + value
        result.stats = stats
        if failures:
            result.reason = failures[0]
            result.status = 'failed' if len(failures) == len(self.drive_mailboxes()) else 'partial'

    def _export_drive(self, result):
        """Monthly copies like Gmail's, sorted by the Drive upload/change month (not an invoice date)."""
        by_month = {}
        for item in result.outcomes:
            month = (item.get('details') or {}).get('drive_month')
            if month and item.get('document_id'):
                by_month.setdefault(month, set()).add(item['document_id'])
        for month, ids in sorted(by_month.items()):
            for account_id, document_id in self.store.export_month(month, ids):
                result.outcomes.append(dict(account_id=account_id, outcome='failed', reason='monthly_output_failed',
                                            document_id=document_id, review_id=None, details={'source': DRIVE}))


def statement_discovery(entries):
    """What the Drive scan found among Kreditkartenabrechnung files."""
    return {'found': len(entries), 'valid': sum(e['status'] == 'valid' for e in entries),
            'downloaded': sum(e['downloaded'] for e in entries),
            'unsupported': sorted((e['name'], e['status']) for e in entries
                                  if e['status'] not in ('valid', 'download_failed')),
            'download_failed': sorted(e['name'] for e in entries if e['status'] == 'download_failed')}


def folder_cards(config):
    """Cards of the valid statements per Drive folder name, from the kept Drive state."""
    found = {}
    for path in (config.state_dir / 'drive').glob('*.json'):
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for entry in (state.get('statements') or {}).values():
            if entry.get('status') == 'valid' and entry.get('card'):
                found.setdefault(entry.get('folder') or '', set()).add(entry['card'])
    return found


def card_labels(config):
    """Drive folder name per card (e.g. the folder a card's statements are filed in), if unique."""
    labels = {}
    for path in (config.state_dir / 'drive').glob('*.json'):
        try:
            state = json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        for entry in (state.get('statements') or {}).values():
            if entry.get('card') and entry.get('folder'):
                labels.setdefault(entry['card'], set()).add(entry['folder'])
    return {card: names.pop() for card, names in labels.items() if len(names) == 1}


def reconcile_period(config, store, period, months, discovery=None, card_user=None):
    """Card comparison from the kept statements and the collected receipts; no Gmail or Drive call.

    Coverage is checked per card that is expected in the period. While any of it is missing,
    receipts without a detected payment are listed as unchecked, never as unpaid.
    """
    from goco.controller.drive import STATEMENT_FOLDER
    from goco.models import bank
    start, end = bank.month_range(months)
    kept = bank.kept_statements(store.root / STATEMENT_FOLDER)
    if card_user is not None:  # only the identified person's card counts
        kept = [item for item in kept if item.card is not None and item.card in card_user.cards]
    expected = bank.expected_cards(kept, start, end)
    result = {'period': period, 'months': months, 'start': start, 'end': end, 'errors': [],
              'found': None, 'valid': None, 'downloaded': 0, 'unsupported': [], 'download_failed': [],
              **(discovery or {}), 'labels': card_labels(config)}
    if card_user is not None and not card_user.cards:  # mapping configured, but nobody (or no card) identified
        result.update(status='failed', reason=card_user.problem or 'card_user_no_statements', complete=False, gaps=[])
        return result
    relevant = [item for item in kept if item.start <= end and start <= item.end]
    if not relevant:
        result.update(status='no_coverage', complete=False,
                      gaps=[(card, first, last) for card, (first, last) in sorted(expected.items())])
        return result
    try:
        statements = [bank.parse_statement(item.path.read_bytes()) for item in relevant]
        result.update(bank.reconcile(statements, store.period_receipts(months),
                                     bank.provider_names(config.accounts), start, end, expected))
        result['status'] = 'completed'
    except bank.StatementError as error:
        result.update(status='failed', reason=str(error))
    except Exception as error:  # the receipts stay collected whatever happens here
        result.update(status='failed', reason='reconciliation_failed', error_type=type(error).__name__)
    if result.get('gaps'):
        result['receipts_unchecked'] = result.get('receipts_without_payment', [])
        result['receipts_without_payment'] = []
    return result
