"""Textual application adapter; collection, import and export use the accepted backend."""
import hashlib
import json
from pathlib import Path

from goco.controller.commands import Context, ReconcilePeriod, ExportPeriod
from goco.controller.collect_period import PeriodCollector, period_months
from goco.controller.payments import build_overview
from goco.models.accounts.config import load_config
from goco.models import parse_month
from goco.models.documents.pdf_text import extract_pdf_text
from goco.models.documents.importer import ImportMetadata, import_file
from goco.models.payment_assignments import AssignmentStore
from goco.models.persistence.index import Index
from goco.models.persistence.locking import WriterLock
from goco.models.persistence.storage import DocumentStore, atomic_json


class Workflows:
    def __init__(self, config_path, signed_in_email=None, require_card_users=False):
        self.config_path = Path(config_path)
        # The Textual app requires card_users.json: without a mapping no person's payments are shown.
        self.require_card_users = require_card_users
        # Tests and acceptance harnesses may pass the signed-in address; the app uses the
        # Gmail address of the profile, which every Gmail connection verifies against Google.
        self.signed_in_email = signed_in_email
        self.cache = {}
        self.refresh()

    def refresh(self):
        self.config = load_config(self.config_path)
        self.store = DocumentStore(self.config.storage_root, Index(self.config.state_dir / 'index.sqlite3'),
                                   self.config.max_bytes)
        self.assignments = AssignmentStore(self.config.state_dir)
        from goco.models import card_users
        from goco.models.receipt_scope import ReceiptScope, drive_folders
        # identity: the signed-in person (VA, VL or Admin); card_user: the person whose data is
        # shown. Admin chooses VA or VL in Einstellungen; the Gmail connection stays Admin's.
        self.identity = card_users.resolve(self.config_path, self.config,
                                           None if self.signed_in_email is None else [self.signed_in_email],
                                           self.require_card_users)
        self.people = card_users.working_people(self.config_path, self.config, self.identity)
        self.card_user = card_users.working_context(self.config_path, self.config, self.identity,
                                                    self.saved_context())
        self.user_problem = self.card_user.problem if self.card_user is not None else ''
        self.receipt_scope = None
        if self.identity is not None:
            entries = card_users.personal_entries(self.config_path, self.config)
            self.receipt_scope = ReceiptScope({u.name: (u.folders, u.cards) for u in entries}, drive_folders(self.config),
                                      [m['id'] for m in self.config.mailboxes])
        self.context = Context(self.config, self.store, self.store.index, self.card_user)

    @property
    def context_path(self):
        return self.config.state_dir / 'working_context.json'

    def saved_context(self):
        try:
            return json.loads(self.context_path.read_text(encoding='utf-8')).get('person')
        except (OSError, ValueError, AttributeError):
            return None

    def set_context(self, name):
        """Admin only: show VA's or VL's data; kept locally for the next start."""
        if name not in {u.name for u in self.people}:
            raise ValueError('context_unknown')
        atomic_json(self.context_path, {'schema_version': 1, 'person': name})
        self.refresh()

    def scope(self, period):
        """The months collected and reconciled for a period: only its own months."""
        return period_months(period, self.config.timezone)

    @property
    def fingerprint(self):
        # A mailbox/rule/folder change invalidates previous collection coverage.
        return hashlib.sha256(self.config_path.read_bytes()).hexdigest()

    @property
    def coverage_path(self):
        # Per person: each person's collection covers other Drive folders.
        name = self.card_user.name if self.card_user is not None and self.card_user.name else ''
        return self.config.state_dir / ('payment-collection-coverage' + (f'-{name}' if name else '') + '.json')

    def run_fingerprint(self):
        rows = [(p.name, p.stat().st_size, p.stat().st_mtime_ns) for p in sorted((self.store.root / 'runs').glob('*.json'))]
        return hashlib.sha256(json.dumps(rows).encode()).hexdigest()

    def coverage(self, key='months'):
        if not self.coverage_path.exists():
            return {}
        data = json.loads(self.coverage_path.read_text(encoding='utf-8'))
        return data.get(key, {}) if (data.get('config_sha256') == self.fingerprint
                and data.get('runs_sha256') == self.run_fingerprint()) else {}

    def overview(self, period, progress=lambda done, total: None):
        self.refresh()
        coverage = self.coverage()
        complete = all(coverage.get(month) is True for month in self.scope(period))
        def text(path):
            key = (str(path), path.stat().st_mtime_ns, path.stat().st_size)
            if key not in self.cache:
                self.cache[key] = extract_pdf_text(path.read_bytes())
            return self.cache[key]
        # Gmail searches the Gmail-collected services; a Drive folder scan covers every service.
        searched = ({a['vendor_id'] for a in self.config.accounts}
                    if any(m.get('drive_folder_url') for m in self.config.mailboxes)
                    else {a['vendor_id'] for a in self.config.accounts if a['collection'] == 'gmail'})
        complete_vendors = searched if complete else set()
        # A whole year shows the receipt inventory only: no amounts are read for a card comparison.
        overview = build_overview(self.config, self.store, period, period_months(period, self.config.timezone),
                                  (lambda path: '') if len(period) == 4 else text, self.assignments.load(), progress, complete_vendors, self.card_user,
                                  self.receipt_scope)
        by_source = self.coverage('sources')
        overview.source_complete = {source: all((by_source.get(month) or {}).get(source) is True
                                                for month in self.scope(period))
                                    for source in ('gmail', 'google_drive')}
        overview.email = self.account_email()
        # For the status line only: was this period's collection never run, run incompletely or completely?
        states = [coverage.get(month) for month in self.scope(period)]
        overview.collection_state = ('never' if all(s is None for s in states) else
                                     'incomplete' if any(s is False for s in states) else 'stored')
        # Missing statements are reported only after this period's statement search ran.
        states = [self.coverage('statements').get(month) for month in self.scope(period)]
        overview.statement_search = ('failed' if 'failed' in states else
                                     'not_configured' if 'not_configured' in states else
                                     'searched' if states and all(s == 'searched' for s in states) else '')
        if self.card_user is not None:
            overview.own_cards = list(self.card_user.cards)
            overview.user = self.identity.name if self.identity is not None else self.card_user.name
            overview.context = self.card_user.name if self.people else ''
            overview.user_problem = self.user_problem or ('' if self.card_user.cards else 'card_user_no_statements')
            from goco.models.card_users import card_owners
            overview.card_owners = card_owners(self.config_path, self.card_user)
        return overview

    def account_email(self):
        """The authenticated Gmail address; Admin keeps it whichever person is shown."""
        if self.signed_in_email:
            return self.signed_in_email
        if self.identity is not None and self.identity.email:
            return self.identity.email
        return self.config.mailboxes[0]['address'] if self.config.mailboxes else ''

    def collect(self, period, progress=lambda message: None):
        from goco.controller.guided import connect_drive
        self.refresh()
        months = self.scope(period)
        central = period_months(period, self.config.timezone)
        # A whole year collects and lists receipts only: no card statements, no card comparison.
        receipts_only = len(period) == 4
        results = []
        with WriterLock(self.config.state_dir):
            coverage = self.coverage()
            runs_before = self.run_fingerprint()
            targets = [(period, central)]
            requested = {month for _, group in targets for month in group}
            # Invalidate first; interrupted or later failing scans cannot leave stale success.
            for month in requested:
                coverage[month] = False
            sources = self.coverage('sources')
            statements = self.coverage('statements')
            for month in requested:
                sources[month] = {'gmail': False, 'google_drive': False}
                if not receipts_only:
                    statements.pop(month, None)  # an interrupted run leaves the statement search undone
            def save():
                atomic_json(self.coverage_path, {'schema_version': 1, 'config_sha256': self.fingerprint,
                                                'months': coverage, 'sources': sources, 'statements': statements,
                                                'runs_sha256': self.run_fingerprint()})
            save()
            clients, errors = connect_drive(self.config, interactive=False)
            for target, covered in targets:
                progress(f'Abruf {target}: Gmail und Drive …')
                summary = PeriodCollector(self.config, self.store, drive_clients=clients, drive_errors=errors,
                    card_user=self.card_user, receipts_only=receipts_only,
                    progress=lambda box, count: progress(f'Gmail: {count} Nachrichten geprüft'),
                    drive_progress=lambda stats: progress('Drive: Dateien werden geprüft …')).collect(target)
                source_ok = any(s.status == 'completed' for s in summary.sources.values())
                # A file still to be decided leaves its month incomplete. A settled classification
                # (not a receipt, unclear provider ...) is final: a later run skips the unchanged
                # file, so the first run must not judge the month differently. Without a known
                # month the whole period stays incomplete.
                from goco.controller.drive import FINAL_REASONS
                unresolved = [item for item in getattr(summary, 'outcomes', [])
                              if item['outcome'] in ('review_required', 'manual_required') and not item.get('document_id')
                              and item.get('reason') not in FINAL_REASONS]
                unresolved_months = {(item.get('details') or {}).get('drive_month') for item in unresolved}
                accounts = [a['id'] for a in self.config.accounts if a['collection'] == 'gmail']
                for month in covered:
                    window = parse_month(month, self.config.timezone)
                    gmail_complete = all(any(item.get('account_id') == account and item.get('success') is True
                        and item.get('start_epoch', window.start_epoch + 1) <= window.start_epoch
                        and item.get('end_epoch', 0) >= window.end_epoch
                        for item in getattr(summary, 'coverage', [])) for account in accounts)
                    open_here = None in unresolved_months or month in unresolved_months
                    coverage[month] = bool(source_ok and not summary.failed and not open_here and gmail_complete)
                    # Per source: a failed source is "not searched", not "searched without result".
                    status = lambda name: getattr(summary.sources.get(name), 'status', 'not_configured')
                    sources[month] = {'gmail': bool(status('gmail') == 'completed' and gmail_complete),
                                      'google_drive': status('google_drive') in ('completed', 'not_configured')}
                    # The card statement search: a failed Drive scan or download is no "not found".
                    drive = summary.sources.get('google_drive')
                    failed_download = any(item.get('status') == 'download_failed'
                                          for item in getattr(drive, 'statements', []) or [])
                    if receipts_only:
                        continue
                    statements[month] = ('not_configured' if status('google_drive') == 'not_configured' else
                                         'searched' if status('google_drive') == 'completed' and not failed_download
                                         else 'failed')
                save()
                results.append(summary)
            self.carry_other_coverage(runs_before)
        return results

    def carry_other_coverage(self, runs_before):
        """This app's own runs for one person keep the other people's coverage valid (it covers other folders)."""
        for path in self.config.state_dir.glob('payment-collection-coverage-*.json'):
            if path == self.coverage_path:
                continue
            try:
                data = json.loads(path.read_text(encoding='utf-8'))
            except (OSError, ValueError):
                continue
            if data.get('runs_sha256') == runs_before and data.get('config_sha256') == self.fingerprint:
                data['runs_sha256'] = self.run_fingerprint()
                atomic_json(path, data)

    def check_connections(self, mailbox_id):
        from goco.controller.guided import _connect
        from goco.controller.drive import make_drive_client
        mailbox = self.config.mailbox(mailbox_id)
        if _connect(mailbox) is None:
            raise ValueError('gmail_unavailable')
        drive = False
        if mailbox.get('drive_folder_url'):
            from goco.models.integrations.drive import folder_id_from_link
            make_drive_client(mailbox).folder(folder_id_from_link(mailbox['drive_folder_url']))
            drive = True
        return {'gmail_connected': True, 'drive_connected': drive}

    def set_storage(self, directory):
        from goco.models.accounts.profiles import _raw, _save
        directory = Path(directory).expanduser().resolve()
        if directory.exists() and not directory.is_dir():
            raise ValueError('storage_not_directory')
        # Switch the validated profile pointer only. Never copy, merge or delete archives.
        with WriterLock(self.config.state_dir):
            data = _raw(self.config_path)
            data['storage_root'] = str(directory)
            _save(self.config_path, data)
        self.refresh()

    def assign(self, payment, document_id):
        invoice = next((d for d in self.store.documents() if d.document_id == document_id), None)
        if document_id and invoice is None:
            raise ValueError('document_missing')
        if invoice and (invoice.conflict or invoice.document_type not in ('invoice', 'receipt')):
            raise ValueError('document_not_eligible')
        # Check current automatic claims across the search window and across both people's
        # cards (the overview assigns over all kept statements); the JSON file also
        # reserves manual claims made in any other period.
        if document_id:
            overview = self.overview(f'{payment.booking_date:%Y-%m}')
            selected = next((i for i in overview.invoices if i.document_id == document_id or document_id in i.aliases), None)
            if selected and any(key != payment.key for key in selected.assigned_to):
                raise ValueError('document_already_assigned')
        self.assignments.set(payment.key, document_id, invoice.sha256 if invoice else None)

    def import_invoice(self, path, account_id, period):
        account = self.config.account(account_id)
        with WriterLock(self.config.state_dir):
            result = import_file(path, ImportMetadata(account, 'invoice'), self.store)
            if result.document_id:
                # Import uses the same original validation and atomic output as the CLI.
                self.store.export_month(period_months(period, self.config.timezone)[-1], [result.document_id])
        if not result.document_id:
            raise ValueError(result.reason)
        return result.document_id

    def reconcile(self, period, path=None, drive=False):
        self.refresh()
        return ReconcilePeriod(period, (path,) if path else (), drive, self.card_user).execute(self.context)

    def export(self, period):
        """ZIP of the period's receipts of the person shown (all receipts without card_users.json)."""
        if self.receipt_scope is None:
            return ExportPeriod(period).execute(self.context).data
        months = period_months(period, self.config.timezone)
        person = self.card_user.name if self.card_user is not None else ''
        include = lambda doc: self.receipt_scope.visible(self.receipt_scope.owners(doc), person)
        from goco.controller.commands import receipt_month_of
        with WriterLock(self.config.state_dir):
            return self.store.export_period_zip(period, months, include=include, label=person or None,
                                                month_of=receipt_month_of(self.config))
