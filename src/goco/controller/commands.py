"""Application commands. Each command owns its inputs and execution."""

from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol
from zoneinfo import ZoneInfo

from goco.models.reporting.expectations import evaluate, select_expectations
from goco.models.documents.importer import ImportMetadata, import_file
from goco.models.persistence.index import Index
from goco.models.persistence.locking import WriterLock
from ..models import AppConfig, CollectRequest, InvoiceMetadata, parse_month
from goco.models.reporting.reports import build_report, write_report
from goco.models.persistence.storage import DocumentStore, read_runs
from goco.models.documents.validation import metadata_valid


@dataclass(frozen=True)
class Context:
    config: AppConfig
    store: DocumentStore
    index: Index
    card_user: object = None  # person from card_users.json; None: no mapping configured

    def expectation(self, expectation_id):
        if not expectation_id:
            return None
        for expectation in self.config.expectations:
            if expectation['id'] == expectation_id:
                return expectation
        raise ValueError('unknown_expectation')


@dataclass(frozen=True)
class CommandResult:
    data: object = None
    exit_code: int = 0
    error: str | None = None


class Command(Protocol):
    def execute(self, context: Context) -> CommandResult: ...


@dataclass(frozen=True)
class ValidateConfig:
    def execute(self, context):
        return CommandResult()


@dataclass(frozen=True)
class ListServices:
    def execute(self, context):
        return CommandResult(context.config.accounts)


@dataclass(frozen=True)
class Login:
    mailbox_id: str

    def execute(self, context):
        from goco.models.integrations.mail.auth import CredentialStore, login

        mailbox = context.config.mailbox(self.mailbox_id)
        with WriterLock(context.config.state_dir):
            login(mailbox, CredentialStore())
        return CommandResult()


@dataclass(frozen=True)
class Collect:
    month: str
    selector: str
    value: str | None
    dry_run: bool

    def execute(self, context):
        from goco.controller.runner import Runner

        config = context.config
        parse_month(self.month, config.timezone)
        fields = {'all': None, 'service': 'vendor_id', 'owner': 'owner_id', 'account': 'id'}
        if self.selector not in fields:
            raise ValueError('invalid_account_selector')
        field = fields[self.selector]
        selected = tuple(account['id'] for account in config.accounts
                         if field is None or account[field] == self.value)
        if not selected:
            raise ValueError('selector_matched_no_accounts')
        request = CollectRequest(self.month, selected, self.dry_run)
        runner = Runner(config, {}, context.store)
        if self.dry_run:
            summary = runner.collect(request)
        else:
            with WriterLock(config.state_dir):
                summary = runner.collect(request)
        failed = summary.interrupted or any(
            item['outcome'] in ('failed', 'auth_required') for item in summary.outcomes
        )
        return CommandResult(summary, int(failed))


@dataclass(frozen=True)
class DocumentFields:
    document_type: str
    issue_date: str | None
    period_start: str | None
    period_end: str | None
    invoice_id: str | None
    amount: str | None
    currency: str | None
    expectation_id: str | None

    def metadata(self):
        metadata = InvoiceMetadata(
            issue_date=self.issue_date, period_start=self.period_start, period_end=self.period_end,
            invoice_id=self.invoice_id, amount=self.amount, currency=self.currency,
            provenance='manual',
            verified=bool(self.period_start and self.period_end and self.document_type != 'unknown'),
        )
        metadata_valid(asdict(metadata))
        return metadata


@dataclass(frozen=True)
class ImportDocument:
    path: Path
    account_id: str
    fields: DocumentFields

    def execute(self, context):
        account = context.config.account(self.account_id)
        metadata = self.fields.metadata()
        expectation = context.expectation(self.fields.expectation_id)
        request = ImportMetadata(account, self.fields.document_type, metadata, expectation)
        with WriterLock(context.config.state_dir):
            outcome = import_file(self.path, request, context.store)
        return CommandResult(asdict(outcome))


@dataclass(frozen=True)
class VerifyDocument:
    document_id: str
    reviewed_by: str
    fields: DocumentFields

    def execute(self, context):
        update = {key: value for key, value in asdict(self.fields.metadata()).items() if value is not None}
        update.update(document_type=self.fields.document_type, reviewed_by=self.reviewed_by)
        expectation = context.expectation(self.fields.expectation_id)
        with WriterLock(context.config.state_dir):
            outcome = context.store.verify(self.document_id, update, expectation)
        return CommandResult(asdict(outcome))


def _report(context, month):
    config = context.config
    parse_month(month, config.timezone)
    runs = read_runs(config.storage_root)
    documents = context.store.documents()
    api_accounts = {account['id'] for account in config.accounts
                    if account['collection'] in ('aws', 'azure', 'google_ads')}
    coverage = [item for run in runs for item in run['coverage'] if item['account_id'] not in api_accounts]
    obligations = evaluate(
        select_expectations(config.expectations, month), documents,
        datetime.now(ZoneInfo(config.timezone)).date(), coverage,
    )
    report = build_report(month, obligations, runs, documents)
    configured = {item['account_id'] for item in obligations}
    report['accounts'] = [
        {'account_id': account['id'], 'status': 'configured_obligations' if account['id'] in configured else 'unknown'}
        for account in config.accounts
    ]
    report['document_counts'] = {
        'total': len(documents),
        'review_required': sum(not doc.metadata.get('verified') or doc.conflict for doc in documents),
    }
    return report


@dataclass(frozen=True)
class Status:
    month: str

    def execute(self, context):
        return CommandResult(_report(context, self.month))


@dataclass(frozen=True)
class ExportReport:
    month: str
    path: Path

    def execute(self, context):
        report = _report(context, self.month)
        output = self.path.resolve()
        config = context.config
        protected = (config.state_dir, config.storage_root / 'documents', config.storage_root / 'runs')
        if output.exists() or any(output.is_relative_to(path) for path in protected):
            raise ValueError('report_output_must_be_new_and_outside_records')
        write_report(report, output)
        return CommandResult({'schema_version': 1, 'report_written': True})


@dataclass(frozen=True)
class RebuildIndex:
    def execute(self, context):
        with WriterLock(context.config.state_dir):
            result = context.index.rebuild(context.config.storage_root)
        return CommandResult(result)


def _drive_mailbox(config, mailbox_id):
    if mailbox_id:
        return config.mailbox(mailbox_id)
    if len(config.mailboxes) != 1:
        raise ValueError('drive_mailbox_required')
    return config.mailboxes[0]


@dataclass(frozen=True)
class SetDriveFolder:
    """Save or change the Google Drive folder link of one mailbox account."""
    link: str
    mailbox_id: str | None = None
    account: str | None = None

    def execute(self, context):
        import json
        from goco.models.accounts.profiles import _save
        from goco.models.integrations.drive import folder_id_from_link

        folder_id = folder_id_from_link(self.link)
        mailbox = _drive_mailbox(context.config, self.mailbox_id)
        path = context.config.path
        with WriterLock(context.config.state_dir):
            data = json.loads(path.read_text(encoding='utf-8-sig'))
            row = next(box for box in data['mailboxes'] if box['id'] == mailbox['id'])
            previous = row.get('drive_folder_url')
            row['drive_folder_url'] = self.link.strip()
            if self.account:
                row['drive_account'] = self.account.strip()
            _save(path, data)
        return CommandResult({'mailbox_id': mailbox['id'], 'folder_id': folder_id, 'account': row.get('drive_account') or row['address'],
                              'changed': previous is not None and previous != row['drive_folder_url']})


@dataclass(frozen=True)
class CollectPeriod:
    """One collection for a month (YYYY-MM) or year (YYYY): Gmail and Google Drive concurrently.

    No browser opens here; missing sign-ins are reported per source and the other source continues.
    """
    period: str
    zip: bool = False

    def execute(self, context):
        from goco.controller.collect_period import PeriodCollector, period_months
        from goco.controller.guided import connect_drive

        config = context.config
        period_months(self.period, config.timezone)
        with WriterLock(config.state_dir):
            drive_clients, drive_errors = connect_drive(config, interactive=False)
            summary = PeriodCollector(config, context.store, drive_clients=drive_clients,
                                      drive_errors=drive_errors, card_user=context.card_user).collect(self.period)
            if self.zip:
                summary.export = context.store.export_period_zip(self.period, summary.months,
                                                                 month_of=receipt_month_of(config))
        return CommandResult(summary, int(summary.failed))


@dataclass(frozen=True)
class ExportPeriod:
    """ZIP of the receipts already collected for a month or year; nothing is downloaded."""
    period: str

    def execute(self, context):
        from goco.controller.collect_period import period_months

        months = period_months(self.period, context.config.timezone)
        with WriterLock(context.config.state_dir):
            return CommandResult(context.store.export_period_zip(self.period, months,
                                                                 month_of=receipt_month_of(context.config)))


def receipt_month_of(config):
    """A receipt's own month for the ZIP (Drive month folder, month in the file name, e-mail month)."""
    from goco.models.receipt_scope import drive_folders, receipt_month
    paths = drive_folders(config)
    return lambda doc, collected: receipt_month(doc, paths, collected)


@dataclass(frozen=True)
class DriveLogin:
    mailbox_id: str | None = None

    def execute(self, context):
        from goco.models.integrations.mail.auth import DRIVE_READONLY, CredentialStore, login

        mailbox = _drive_mailbox(context.config, self.mailbox_id)
        with WriterLock(context.config.state_dir):
            login(mailbox, CredentialStore(), scope=DRIVE_READONLY)
        from goco.models.integrations.mail.auth import drive_account
        return CommandResult({'mailbox_id': mailbox['id'], 'address': drive_account(mailbox)})


@dataclass(frozen=True)
class DriveCheck:
    mailbox_id: str | None = None

    def execute(self, context):
        from goco.controller.drive import DriveCollector

        mailbox = _drive_mailbox(context.config, self.mailbox_id)
        return CommandResult(DriveCollector(context.config, context.store, mailbox['id']).check())


@dataclass(frozen=True)
class DriveCollect:
    mailbox_id: str | None = None

    def execute(self, context):
        from goco.controller.drive import DriveCollector

        mailbox = _drive_mailbox(context.config, self.mailbox_id)
        with WriterLock(context.config.state_dir):
            summary, stats = DriveCollector(context.config, context.store, mailbox['id'],
                                            card_user=context.card_user).collect()
        failed = any(item['outcome'] in ('failed', 'auth_required') for item in summary.outcomes)
        return CommandResult({'summary': summary, 'stats': stats}, int(failed))


@dataclass(frozen=True)
class BankCheck:
    """Card payments of a month or year compared with the collected receipts; no download."""
    period: str
    paths: tuple

    def execute(self, context):
        from goco.controller.collect_period import period_months
        from goco.models import bank

        months = period_months(self.period, context.config.timezone)
        start, end = bank.month_range(months)
        result = {'period': self.period, 'months': months, 'start': start, 'end': end, 'errors': []}
        statements = []
        for path in self.paths:
            name = Path(path).name
            try:
                statements.append(bank.parse_statement(Path(path).read_bytes()))
            except OSError:
                result['errors'].append({'file': name, 'reason': 'unreadable'})
            except bank.StatementError as error:
                result['errors'].append({'file': name, 'reason': str(error)})
        if result['errors']:
            return CommandResult(result, 1)
        try:
            result.update(bank.reconcile(statements, context.store.period_receipts(months),
                                         bank.provider_names(context.config.accounts), start, end))
        except bank.StatementError as error:
            result['errors'].append({'file': None, 'reason': str(error)})
            return CommandResult(result, 1)
        return CommandResult(result)


@dataclass(frozen=True)
class ReconcilePeriod:
    """Card comparison again for a period; receipts are not collected again.

    Optional local statement PDFs are validated and kept like Drive statements; with
    rescan_drive only the Drive folder's Kreditkartenabrechnung files are looked at again.
    """
    period: str
    paths: tuple = ()
    rescan_drive: bool = False
    card_user: object = None  # the identified person; None: every card

    def execute(self, context):
        from goco.controller.collect_period import period_months, reconcile_period, statement_discovery
        from goco.controller.drive import STATEMENT_FOLDER, DriveCollector
        from goco.models import bank
        from goco.models.persistence.storage import atomic_bytes

        config = context.config
        months = period_months(self.period, config.timezone)
        card_user = self.card_user if self.card_user is not None else context.card_user
        provided, discovery = [], None
        with WriterLock(config.state_dir):
            if self.rescan_drive:
                from goco.controller.guided import connect_drive
                clients, errors = connect_drive(config, interactive=False)
                entries = []
                for mailbox in (m for m in config.mailboxes if m.get('drive_folder_url')):
                    if mailbox['id'] in errors:
                        provided.append({'file': None, 'status': 'drive_unavailable'})
                        continue
                    collector = DriveCollector(config, context.store, mailbox['id'], client=clients.get(mailbox['id']),
                                               card_user=card_user)
                    try:
                        collector.collect(statements_only=True)
                    except Exception:
                        provided.append({'file': None, 'status': 'drive_unavailable'})
                    entries.extend(collector.statements)
                discovery = statement_discovery(entries)
            for path in self.paths:
                item = {'file': Path(path).name}
                try:
                    owner = None
                    if card_user is not None:
                        from goco.models.card_users import owns_card
                        owner = lambda card: owns_card(card_user, card)
                    statement, item['status'] = bank.keep_statement(
                        context.store.root / STATEMENT_FOLDER, Path(path).read_bytes(), atomic_bytes, owner=owner)
                    item.update(card=statement.card, start=statement.start, end=statement.end)
                except OSError:
                    item['status'] = 'unreadable'
                except bank.StatementError as error:
                    item['status'] = str(error)
                provided.append(item)
            result = reconcile_period(config, context.store, self.period, months, discovery, card_user)
        result['provided'] = provided
        rejected = any(item['status'] not in ('added', 'duplicate') for item in provided)
        return CommandResult(result, int(rejected))
