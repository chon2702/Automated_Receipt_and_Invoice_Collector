"""Collect receipts from one Google Drive folder link per mailbox account.

The Drive folder is maintained by someone else; no folder name, owner, year or
service structure is assumed. Each PDF goes through the same recognition and
storage as a Gmail attachment. Unchanged files that were already processed are
not downloaded again.
"""
from dataclasses import asdict
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import re
import uuid

from goco.models import bank
from goco.models.bank import STATEMENT_NAME
from goco.models import CollectionOutcome, DocumentCandidate, InvoiceMetadata, RunSummary, SourceRef, utcnow
from goco.models.documents import pdf_text
from goco.models.documents.pdf_text import PdfAdmissionError
from goco.models.integrations.drive import DriveClient, DriveError, folder_id_from_link
from goco.models.integrations.mail.auth import DRIVE_READONLY, CredentialStore, drive_account, ensure_credentials
from goco.models.integrations.mail.mime import MailMessage
from goco.models.integrations.mail.pdf_classification import CLASSIFIER_VERSION, resolve_pdf
from goco.models.integrations.mail.search import decide_attachments
from goco.models.persistence.storage import atomic_bytes, atomic_json

METHOD = 'google_drive'
# Validated credit card statements, kept apart from the receipt archive (no service folder, no ZIP).
STATEMENT_FOLDER = 'kartenabrechnungen'
# Results that stay valid for an unchanged file and an unchanged service catalog.
FINAL_REASONS = {'unrelated_pdf', 'no_invoice_feature', 'service_unrecognized', 'ambiguous_vendor',
                 'document_type_unclear', 'pdf_text_unavailable', 'pdf_encrypted_unsupported'}


def make_drive_client(mailbox):
    credentials = ensure_credentials(mailbox, CredentialStore(), scope=DRIVE_READONLY)
    return DriveClient(credentials.token, drive_account(mailbox))


def folder_link(mailbox):
    link = mailbox.get('drive_folder_url')
    if not link:
        raise DriveError('drive_folder_not_configured')
    return link, folder_id_from_link(link)


def file_version(item):
    """Content identity Drive reports without a download."""
    return item.get('md5Checksum') or f"{item.get('modifiedTime', '')}:{item.get('size', '')}"


def file_months(item, window, timezone):
    """Months of the Drive timestamps (upload or change) that fall into the window.

    None means Drive reported no usable timestamp, so the period is unknown. These
    are file times, never invoice dates.
    """
    stamps = []
    for key in ('createdTime', 'modifiedTime'):
        try:
            stamps.append(datetime.fromisoformat(str(item[key]).replace('Z', '+00:00')))
        except (KeyError, ValueError):
            continue
    if not stamps:
        return None
    start, end = window
    zone = ZoneInfo(timezone)
    return sorted({s.astimezone(zone).strftime('%Y-%m') for s in stamps if start <= s.timestamp() < end})


class DriveCollector:
    def __init__(self, config, store, mailbox_id, client=None, card_user=None):
        self.config = config
        self.card_user = card_user  # None: every card statement; else only this person's folder and card
        self.store = store
        self.mailbox = config.mailbox(mailbox_id)
        self.client = client
        self.state_path = config.state_dir / 'drive' / (mailbox_id + '.json')
        self.statement_dir = store.root / STATEMENT_FOLDER
        self.statements = []  # card statements found in this run, valid or not

    def _client(self):
        if self.client is None:
            self.client = make_drive_client(self.mailbox)
        return self.client

    def check(self):
        """Verify the signed-in account can open the configured folder; nothing is downloaded."""
        link, folder_id = folder_link(self.mailbox)
        client = self._client()
        folder = client.folder(folder_id)
        return {'folder_name': folder.get('name', ''), 'account': client.address, 'link': link,
                'pdf_files': len(client.pdf_files(folder_id))}

    def _accounts(self):
        return [a for a in self.config.accounts
                if a['collection'] == 'gmail' and a.get('mailbox_id') == self.mailbox['id']]

    def _fingerprint(self, accounts):
        data = json.dumps([accounts, pdf_text.POLICY, pdf_text.PARSER_VERSION, CLASSIFIER_VERSION], sort_keys=True, default=str)
        return hashlib.sha256(data.encode()).hexdigest()

    def _load_state(self, folder_id):
        try:
            state = json.loads(self.state_path.read_text(encoding='utf-8'))
            if state.get('schema_version') == 1 and state.get('folder_id') == folder_id:
                return state
        except (OSError, ValueError, AttributeError):
            pass
        return {'schema_version': 1, 'folder_id': folder_id, 'files': {}}

    def collect(self, window=None, on_progress=None, statements_only=False, receipts_only=False):
        """Collect PDFs of the folder; with window=(start_epoch, end_epoch) only files whose
        Drive upload or change time falls into it. Files without a Drive time are processed
        and counted as period_unknown instead of being dropped."""
        link, folder_id = folder_link(self.mailbox)
        client = self._client()
        client.folder(folder_id)
        accounts = self._accounts()
        by_id = {a['id']: a for a in accounts}
        fingerprint = self._fingerprint(accounts)
        state = self._load_state(folder_id)
        known_sources = {s.get('origin_id'): (doc.document_id, doc.account_id) for doc in self.store.documents()
                         for s in doc.sources if s.get('method') == METHOD}
        started, outcomes, files = utcnow(), [], client.pdf_files(folder_id)
        stats = {'files': len(files), 'downloaded': 0, 'unchanged': 0, 'outside_period': 0, 'period_unknown': 0,
                 'statements': 0, 'statements_downloaded': 0}
        from goco.models.receipt_scope import filename_month, folder_month, top_folder
        from goco.models import parse_month
        # Folder path per file: the top folder names the person, a month folder the receipt's month.
        state['folders'] = {item['id']: str(item.get('folder_path') or '').strip('/') for item in files}

        def record(account, kind, reason, document=None, source=None, details=None):
            outcome = CollectionOutcome(account, kind, reason, document, details=details)
            if source is not None and kind in ('review_required', 'failed') and not document:
                outcome.review_id = str(uuid.uuid4())
                atomic_json(self.store.root / 'review' / (outcome.review_id + '.json'),
                            dict(schema_version=1, review_id=outcome.review_id, account_id=account,
                                 reason=reason, source=asdict(source), details=details))
            outcomes.append(asdict(outcome))
            return outcomes[-1]

        from goco.models import card_users
        with self.store.pdf_operation():
            for item in files:
                file_id, name = item['id'], str(item.get('name') or 'document.pdf')
                version = file_version(item)
                origin = f'{folder_id}:{file_id}:{version}'
                source = SourceRef(METHOD, origin, mailbox_id=self.mailbox['id'], attachment_id=file_id)
                details = {'filename': name, 'drive_folder_path': item['folder_path'], 'drive_file_id': file_id}
                if STATEMENT_NAME.match(name):  # statements are never receipts; their period is in the content
                    if not receipts_only:  # the annual receipt inventory does not look at statements
                        self._statement(client, item, version, state, stats)
                    continue
                if statements_only:  # looking again for a statement the user just uploaded
                    continue
                if self.card_user is not None and not card_users.owns_folder(self.card_user, top_folder(item['folder_path'])):
                    stats['other_folder'] = stats.get('other_folder', 0) + 1  # not this person's receipt folder
                    continue
                if window is not None:
                    # The month folder (or a month in the file name) is the receipt's month; Drive
                    # upload/change times only when neither names one.
                    stated = folder_month(item.get('folder_path')) or filename_month(name)
                    if stated:
                        first = parse_month(stated, self.config.timezone).start_epoch
                        months = [stated] if window[0] <= first < window[1] else []
                    else:
                        months = file_months(item, window, self.config.timezone)
                    if months == []:
                        stats['outside_period'] += 1
                        continue
                    if months is None:
                        stats['period_unknown'] += 1
                        details['drive_period'] = 'unknown'
                    else:
                        details['drive_month'] = months[0]
                if on_progress:
                    on_progress(stats)
                previous = state['files'].get(file_id)
                if origin in known_sources:
                    stats['unchanged'] += 1
                    document_id, account_id = known_sources[origin]
                    record(account_id, 'duplicate', 'drive_unchanged', document_id, details=details)
                    continue
                if (previous and previous.get('version') == version and previous.get('fingerprint') == fingerprint
                        and previous.get('reason') in FINAL_REASONS):
                    stats['unchanged'] += 1
                    record('', 'skipped', 'drive_unchanged', details={**details, 'previous_reason': previous['reason']})
                    continue
                try:
                    size = int(item.get('size', 0))
                except (TypeError, ValueError):
                    size = 0
                if size > self.config.max_bytes:
                    record('', 'review_required', 'invalid_document_size', source=source, details=details)
                    continue
                try:
                    content = client.download(file_id, self.config.max_bytes)
                except ValueError:
                    record('', 'review_required', 'invalid_document_size', source=source, details=details)
                    continue
                except DriveError as error:
                    record('', 'failed', str(error), source=source, details=details)
                    continue
                stats['downloaded'] += 1
                result = self._process(name, file_id, content, accounts, by_id, source, details, record)
                if result['reason'] in FINAL_REASONS or result.get('document_id'):
                    state['files'][file_id] = {'version': version, 'fingerprint': fingerprint,
                                               'reason': result['reason'], 'account_id': result['account_id'],
                                               'document_id': result.get('document_id')}
        state['checked_at'] = utcnow()
        atomic_json(self.state_path, state)
        summary = RunSummary(str(uuid.uuid4()), started, utcnow(), outcomes, [],
                             account_ids=sorted({o['account_id'] for o in outcomes if o['account_id']}))
        raw = asdict(summary)
        raw['counts'] = summary.counts
        raw['source'] = {'method': METHOD, 'mailbox_id': self.mailbox['id'], 'folder_id': folder_id}
        if window is not None:
            raw['source']['window'] = list(window)
        atomic_json(self.store.root / 'runs' / (summary.run_id + '.json'), raw)
        return summary, stats

    def _statement(self, client, item, version, state, stats):
        """Keep a validated card statement locally; an unchanged one is not downloaded again."""
        from goco.models import card_users
        file_id, name = item['id'], str(item.get('name') or '')
        folder = str(item.get('folder_path') or '').strip('/').split('/')[0]  # e.g. the card's folder name
        if self.card_user is not None and not card_users.owns_folder(self.card_user, folder):
            stats['statements_other_user'] = stats.get('statements_other_user', 0) + 1  # another person's statement: not downloaded, state untouched
            return
        stats['statements'] += 1
        known = state.setdefault('statements', {}).get(file_id)
        same = known and known.get('version') == version
        local = self.statement_dir / known['file'] if same and known.get('status') == 'valid' else None
        if same and known.get('parser') == bank.PARSER_VERSION and (local is None or local.is_file()):
            known['folder'] = folder
            found = {**known, 'file_id': file_id, 'name': name, 'downloaded': False}
            if self.card_user is not None and found.get('status') == 'valid' \
                    and not card_users.owns_card(self.card_user, found.get('card')):
                found['status'] = 'statement_other_card'
            self.statements.append(found)
            return
        downloaded = not (local is not None and local.is_file())
        try:  # a newer parser re-reads the kept copy instead of downloading again
            content = client.download(file_id, self.config.max_bytes) if downloaded else local.read_bytes()
        except (ValueError, DriveError) as error:
            reason = str(error) if isinstance(error, DriveError) else 'invalid_document_size'
            self.statements.append({'status': 'download_failed', 'reason': reason, 'file_id': file_id, 'name': name,
                                    'downloaded': False})
            return  # not remembered: retried next time
        stats['statements_downloaded'] += downloaded
        entry = {'version': version, 'parser': bank.PARSER_VERSION, 'folder': folder}
        try:
            statement = bank.parse_statement(content)
        except bank.StatementError as error:
            entry['status'] = str(error)
        else:
            if self.card_user is not None and not card_users.owns_card(self.card_user, statement.card):
                entry['status'] = 'statement_other_card'  # in the person's folder, but another card: not kept
                state['statements'][file_id] = entry
                self.statements.append({**entry, 'file_id': file_id, 'name': name, 'downloaded': downloaded})
                return
            filename = bank.kept_name(statement)
            atomic_bytes(self.statement_dir / filename, content)
            entry.update(status='valid', file=filename, sha256=statement.sha256, card=statement.card,
                         start=statement.start.isoformat(), end=statement.end.isoformat())
        old = (known or {}).get('file')
        state['statements'][file_id] = entry
        if old and old != entry.get('file') and all(e.get('file') != old for e in state['statements'].values()):
            (self.statement_dir / old).unlink(missing_ok=True)  # replaced Drive version or renamed by a newer parser
        self.statements.append({**entry, 'file_id': file_id, 'name': name, 'downloaded': downloaded})

    def _process(self, name, file_id, content, accounts, by_id, source, details, record):
        part = {'filename': name, 'mimeType': 'application/pdf', 'partId': file_id, 'body': {'size': len(content)}}
        if re.search(r'(?i)kreditkartenabrechnung|bank[_ -]statement', name):
            return record('', 'skipped', 'no_invoice_feature', details=details)
        # A Drive file has no sender, subject or body: only file name and PDF text count.
        message = MailMessage(file_id, 0, (), (), '', (part,))
        previous = next(iter(decide_attachments(message, accounts)), None)
        decision = resolve_pdf(message, part, accounts, previous, content, self.store.assess_pdf)
        if decision is None or decision.reason in ('no_invoice_feature', 'unrelated_pdf'):
            return record('', 'skipped', decision.reason if decision else 'no_invoice_feature', details=details)
        if decision.reason != 'matched' or len(decision.account_ids) != 1:
            details = {**details, 'candidate_account_ids': list(decision.account_ids)}
            if decision.pdf_validation:
                details['pdf_validation'] = decision.pdf_validation
            kind = 'failed' if (decision.pdf_validation or {}).get('structure') == 'inconclusive' else 'review_required'
            return record('', kind, decision.reason, source=source, details=details)
        account = by_id[decision.account_ids[0]]
        candidate = DocumentCandidate(
            account['id'], account['vendor_id'], decision.document_type, name, content, source,
            InvoiceMetadata(provenance='google_drive'), owner_id=account['owner_id'],
            service_unassigned=account.get('company_only', False))
        try:
            outcome = asdict(self.store.ingest(candidate))
        except PdfAdmissionError as error:
            return record(account['id'], error.outcome, str(error), source=source,
                          details={**details, 'pdf_validation': pdf_text.safe_details(error.assessment)})
        except ValueError:
            return record(account['id'], 'review_required', 'invalid_document', source=source, details=details)
        outcome['details'] = {**(outcome.get('details') or {}), **details}
        return record(outcome['account_id'], outcome['outcome'], outcome['reason'],
                      outcome['document_id'], details=outcome['details'])
