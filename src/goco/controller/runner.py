from dataclasses import asdict
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
import re
import sqlite3
import uuid

from goco.models import RunSummary, CollectionOutcome, DocumentCandidate, SourceRef, parse_month, utcnow
from goco.models.integrations.mail.auth import AuthRequired, make_client
from goco.models.integrations.mail.gmail import TransportError
from goco.models.integrations.mail.mime import attachment_source, normalize_message
from goco.models.integrations.download import LinkFetcher, LinkFetchError
from goco.models.integrations.mail.search import (build_candidate, build_link_candidate, decide_attachments,
                                                  decide_links, is_pdf, link_search_queries, link_source,
                                                  pattern_search_names, search_names, search_queries)
from goco.models.integrations.mail.pdf_classification import (
    classify_candidate, company_search_names, pdf_decisions)
from goco.models.integrations.vendors.rules import match_rules
from goco.models.integrations.vendors import load_collectors
from goco.models.persistence.storage import atomic_json
from goco.models.documents.pdf_text import PdfAdmissionError, safe_details


def failure_details(error, mailbox_id, month):
    """Diagnostics for an unexpected failure: error class and OS error number only.

    Exception messages can contain URLs, paths or search terms, so they are not stored.
    """
    details = {'scope': 'mailbox', 'mailbox_id': mailbox_id, 'month': month, 'error_type': type(error).__name__}
    cause = error.__cause__ or error.__context__
    if cause is not None:
        details['cause_type'] = type(cause).__name__
    for key in ('errno', 'winerror'):
        value = getattr(error, key, None)
        if isinstance(value, int):
            details[key] = value
    return details


class Runner:
    def __init__(self, config, clients, store, progress=None, fetcher=None, mailbox_errors=None):
        self.config = config
        self.clients = clients
        self.store = store
        # Optional callback for interactive views: progress(mailbox_id, messages_checked).
        self.progress = progress or (lambda mailbox_id, messages_checked: None)
        # Downloader for document links in mails; created on first real download only.
        self._fetcher = fetcher
        self.mailbox_errors = mailbox_errors or {}

    @property
    def fetcher(self):
        if self._fetcher is None:
            self._fetcher = LinkFetcher()
        return self._fetcher

    def collect(self, request):
        with self.store.pdf_operation():
            return self._collect(request)

    def _collect(self, request):
        window = parse_month(request.month, self.config.timezone)
        started = utcnow()
        # A scan cannot certify messages which have not arrived yet. Freeze the
        # received cutoff before fetching the first page, not at the end.
        elapsed_end = min(window.end_epoch, int(datetime.fromisoformat(started).timestamp()))
        zone = ZoneInfo(self.config.timezone)
        outcomes, coverage = [], []
        interrupted = False
        selected = [self.config.account(i) for i in request.account_ids]
        accounts = {a['id']: a for a in self.config.accounts}
        extract = load_collectors()['gmail']

        def source(mailbox_id, message_id):
            return SourceRef('gmail', f'{mailbox_id}:{message_id}',
                             mailbox_id=mailbox_id, message_id=message_id)

        def record(account, kind, reason, document=None, source_ref=None, details=None):
            outcome = CollectionOutcome(account, kind, reason, document, details=details)
            if source_ref is not None and not request.dry_run:
                outcome.review_id = str(uuid.uuid4())
                atomic_json(self.store.root / 'review' / (outcome.review_id + '.json'),
                            dict(schema_version=1, review_id=outcome.review_id,
                                 account_id=account, reason=reason, source=asdict(source_ref), details=details))
            outcomes.append(asdict(outcome))

        def pdf_failure(account, error, source_ref, details=None):
            record(account,error.outcome,str(error),source_ref=source_ref,
                   details={**(details or {}),'pdf_validation':safe_details(error.assessment)})

        def coverage_record(account, success):
            end = elapsed_end if success else window.end_epoch
            return dict(account_id=account['id'], mailbox_id=account['mailbox_id'],
                        start=f'{request.month}-01',
                        # Date windows only certify complete elapsed local days.
                        end=datetime.fromtimestamp(end, timezone.utc).astimezone(zone).date().isoformat(),
                        start_epoch=window.start_epoch, end_epoch=end,
                        success=bool(success and elapsed_end > window.start_epoch),
                        completed_at=utcnow())

        for account in selected:
            if account['collection'] == 'manual':
                record(account['id'], 'manual_required', 'manual_account')

        mailbox_ids = list(dict.fromkeys(a['mailbox_id'] for a in selected if a['collection'] == 'gmail'))
        # Sender rules remain useful for notices, but every enabled Gmail account
        # also participates in sender-independent attachment-name discovery.
        ruled_accounts = {r['account_id'] for r in self.config.rules}
        for mailbox_id in mailbox_ids:
            group = [a for a in selected if a.get('mailbox_id') == mailbox_id and a['collection'] == 'gmail']
            mailbox_accounts = {a['id'] for a in self.config.accounts
                                if a.get('mailbox_id') == mailbox_id and a['collection'] == 'gmail'}
            if mailbox_id in self.mailbox_errors:
                for account in group:
                    record(account['id'], 'auth_required', self.mailbox_errors[mailbox_id])
                    coverage.append(coverage_record(account, False))
                continue
            all_rules = [r for r in self.config.rules if r['account_id'] in mailbox_accounts]
            # All name-search accounts of the mailbox take part in vendor matching, so an
            # ambiguous PDF is detected even when only one account is selected.
            name_accounts = [a for a in self.config.accounts
                             if a['id'] in mailbox_accounts]
            usable = {a['id'] for a in group
                      if a['id'] not in ruled_accounts
                      or any(r['enabled'] and r['account_id'] == a['id'] for r in all_rules)}
            usable_names = set(usable)
            success = {a['id']: a['id'] in usable for a in group}
            for account in group:
                if account['id'] not in usable:
                    record(account['id'], 'manual_required', 'no_enabled_rules')
            if not usable:
                coverage.extend(coverage_record(a, False) for a in group)
                continue
            if elapsed_end <= window.start_epoch:
                for account_id in sorted(usable):
                    record(account_id, 'review_required', 'received_window_not_elapsed')
                coverage.extend(coverage_record(a, False) for a in group)
                continue

            def message_details(message, part=None):
                details = dict(
                    mailbox_id=mailbox_id,
                    mailbox_address=self.config.mailbox(mailbox_id)['address'],
                    message_id=message.message_id,
                    subject=message.subject,
                    sender=message.sender_header,
                )
                if part is not None:
                    details['filename'] = part['filename']
                    details['attachment_id'] = part.get('body', {}).get('attachmentId') or part.get('partId')
                return details

            def collect_links(message, report_missing=True):
                for item in decide_links(message, name_accounts):
                    targets = [account_id for account_id in item.account_ids if account_id in usable_names]
                    if not targets:
                        continue
                    message_ref = source(mailbox_id, message.message_id)
                    if item.reason in ('ambiguous_vendor', 'ambiguous_document_link'):
                        for account_id in targets if item.reason == 'ambiguous_vendor' else targets[:1]:
                            record(account_id, 'review_required', item.reason, source_ref=message_ref)
                            success[account_id] = False
                        continue
                    account_id = targets[0]
                    if item.reason == 'no_document_link':
                        if report_missing:
                            record(account_id, 'skipped', 'no_document_link', details=message_details(message))
                        continue
                    link_ref = link_source(mailbox_id, message, item.links[0])
                    # A link that was saved before is not called again: it may have expired by now.
                    existing = self.store.document_for_source(link_ref.method, link_ref.origin_id)
                    if existing is not None:
                        record(account_id, 'duplicate', 'already_present', existing.document_id)
                        continue
                    if request.dry_run:
                        # Links are recognized, but their targets are never called in a dry run.
                        record(account_id, 'review_required', 'dry_run_potential_link_' + (item.document_type or 'unclear'))
                        continue
                    try:
                        fetched = self.fetcher.fetch(item.links[0].url, self.config.max_bytes)
                    except LinkFetchError as error:
                        record(account_id, 'review_required', error.reason, source_ref=link_ref)
                        success[account_id] = False
                        continue
                    candidate = build_link_candidate(item, accounts[account_id], fetched, link_ref)
                    candidate, pdf_decision = classify_candidate(candidate, message, name_accounts, self.store.assess_pdf)
                    if candidate.account_id not in usable_names:
                        continue
                    if pdf_decision.reason != 'matched':
                        record(account_id, 'failed' if (pdf_decision.pdf_validation or {}).get('structure')=='inconclusive' else 'review_required', pdf_decision.reason, source_ref=link_ref,
                               details={**message_details(message), 'filename': candidate.original_filename,'pdf_validation':pdf_decision.pdf_validation})
                        success[account_id] = False
                        continue
                    try:
                        outcome = asdict(self.store.ingest(candidate))
                    except PdfAdmissionError as error:
                        pdf_failure(account_id,error,link_ref,message_details(message))
                        success[account_id]=False
                        continue
                    except ValueError:
                        record(account_id, 'review_required', 'invalid_document', source_ref=link_ref)
                        success[account_id] = False
                        continue
                    if candidate.document_type == 'unknown' and outcome['outcome'] == 'review_required':
                        outcome['reason'] = 'document_type_unclear'  # the PDF is kept: the link may expire
                        success[account_id] = False
                    outcomes.append(outcome)

            def collect_named(message, client):
                attachment_decisions = decide_attachments(message, name_accounts)
                fetch_attachment = client.get_attachment
                if not request.dry_run:
                    attachment_decisions, fetch_attachment = pdf_decisions(
                        message, name_accounts, attachment_decisions, client.get_attachment, self.config.max_bytes, usable_names, self.store.assess_pdf)
                # Mails whose PDFs are not invoices may still link to one; mails with an
                # invoice PDF are handled by the attachment path alone.
                if not any(item.reason not in ('no_invoice_feature','unrelated_pdf','pdf_text_unavailable') for item in attachment_decisions):
                    # A skipped PDF is already reported; then a missing link is not reported again.
                    collect_links(message, report_missing=not any(is_pdf(part) for part in message.attachments))
                for item in attachment_decisions:
                    targets = [account_id for account_id in item.account_ids if account_id in usable_names]
                    if item.reason=='unrelated_pdf':
                        # Readable PDF without receipt evidence: listed, never a review.
                        record('', 'skipped', item.reason, details=message_details(message, item.part))
                        continue
                    if item.reason in ('service_unrecognized','pdf_text_unavailable'):
                        ref=attachment_source(mailbox_id,message,item.part)
                        record('', 'review_required',item.reason,source_ref=ref,
                               details={**message_details(message,item.part),'candidate_account_ids':sorted(usable_names)})
                        for selected_id in usable_names:success[selected_id]=False
                        continue
                    # Assessment failure says nothing about which billing account owns it.
                    if (item.pdf_validation or item.reason=='invalid_message_or_attachment') and len(set(item.account_ids)) != 1:
                        affected=targets if item.account_ids else sorted(usable_names)
                        if affected:
                            ref=attachment_source(mailbox_id,message,item.part)
                            record('', 'failed' if (item.pdf_validation or {}).get('structure')=='inconclusive' else 'review_required',
                                   item.reason,source_ref=ref,details={**message_details(message,item.part),
                                   'pdf_validation':item.pdf_validation,'candidate_account_ids':sorted(set(item.account_ids) or usable_names)})
                            for selected_id in affected:success[selected_id]=False
                        continue
                    if item.reason == 'no_invoice_feature' and not item.account_ids:
                        record('', 'skipped', item.reason, details=message_details(message, item.part))
                        continue
                    if not targets:
                        continue
                    attachment_ref = attachment_source(mailbox_id, message, item.part)
                    if item.reason == 'ambiguous_vendor':
                        for account_id in targets:
                            record(account_id, 'review_required', 'ambiguous_vendor', source_ref=attachment_ref)
                            success[account_id] = False
                        continue
                    account_id = targets[0]
                    if item.pdf_validation:
                        record(account_id,'failed' if item.pdf_validation['structure']=='inconclusive' else 'review_required',
                               item.reason,source_ref=attachment_ref,details={**message_details(message,item.part),'pdf_validation':item.pdf_validation})
                        success[account_id]=False
                        continue
                    if item.reason in ('document_type_unclear', 'invalid_message_or_attachment',
                                       'pdf_text_timeout', 'pdf_text_worker_failed'):
                        record(account_id, 'review_required', item.reason, source_ref=attachment_ref,
                               details=message_details(message, item.part))
                        success[account_id] = False
                        continue
                    if item.reason == 'no_invoice_feature':
                        record(account_id, 'skipped', 'no_invoice_feature', details=message_details(message, item.part))
                        continue
                    if request.dry_run:
                        record(account_id, 'review_required', 'dry_run_potential_' + item.document_type)
                        continue
                    try:
                        candidate = build_candidate(message, item, accounts[account_id], mailbox_id,
                                                    fetch_attachment, self.config.max_bytes)
                    except ValueError:
                        record(account_id, 'review_required', 'invalid_message_or_attachment', source_ref=attachment_ref)
                        success[account_id] = False
                        continue
                    try:
                        outcomes.append(asdict(self.store.ingest(candidate)))
                    except PdfAdmissionError as error:
                        pdf_failure(account_id,error,candidate.source,message_details(message, item.part))
                        success[account_id]=False
                        continue
                    except ValueError:
                        record(account_id, 'review_required', 'invalid_document', source_ref=candidate.source)
                        success[account_id] = False

            try:
                client = self.clients.get(mailbox_id)
                if client is None:
                    client = make_client(self.config.mailbox(mailbox_id), request.dry_run)
                queries = []
                if usable.intersection(ruled_accounts):
                    query = f'after:{window.start_epoch - 1} before:{elapsed_end}'
                    senders = sorted({address.casefold() for rule in all_rules
                                      if rule['enabled'] and rule['account_id'] in usable
                                      for address in rule['sender_addresses']})
                    # Keep the local rule matcher authoritative. Skip the query optimization
                    # if a configured address could be interpreted as Gmail search syntax.
                    if senders and all(re.fullmatch(r'[a-z0-9_.+-]+@[a-z0-9.-]+', address) for address in senders):
                        query += ' {' + ' '.join(f'from:{address}' for address in senders) + '}'
                    queries.append(query)
                if usable_names:
                    names = [name for account in group if account['id'] in usable_names
                             for name in search_names(account)]
                    # File name patterns may name a vendor differently ("PRM GmbH"); their
                    # names widen only the PDF preselection, the local check stays authoritative.
                    pattern_names = pattern_search_names([a for a in group if a['id'] in usable_names])
                    queries.extend(search_queries(window.start_epoch, elapsed_end, names + pattern_names + company_search_names([a for a in name_accounts if a['id'] in usable_names])))
                    # Invoice mails without PDF attachment; hits of both families are merged below.
                    queries.extend(link_search_queries(window.start_epoch, elapsed_end, names))
                    # Generic filenames and unindexed PDF text must reach local recognition.
                    queries.append(f'after:{window.start_epoch - 1} before:{elapsed_end} has:attachment filename:pdf')
                # Name search needs attachment names and message text even in a dry run;
                # attachment contents are still never downloaded or decoded then.
                metadata_only = request.dry_run and not usable_names
                seen_messages = set()
                self.progress(mailbox_id, 0)
                for query in queries:
                    token, seen_tokens = None, set()
                    while True:
                        page = client.list_messages(query, token)
                        for item in page.get('messages', []):
                            ident = item['id']
                            # Several queries can return the same message; handle it once.
                            if ident in seen_messages:
                                continue
                            seen_messages.add(ident)
                            self.progress(mailbox_id, len(seen_messages))
                            message_source = source(mailbox_id, ident)
                            try:
                                message = normalize_message(client.get_message(ident, metadata_only=metadata_only))
                                # Use the server-returned identifier for actionable provenance.
                                message_source = source(mailbox_id, message.message_id)
                                if not window.start_epoch <= message.received_epoch < elapsed_end:
                                    continue
                                # A matching sender rule is never an attachment-owner rule.
                                if usable_names and any(is_pdf(part) for part in message.attachments):
                                    collect_named(message,client)
                                    continue
                                decision = match_rules(message, all_rules)
                                if decision.reason == 'ambiguous_account':
                                    for account_id in sorted(usable):
                                        record(account_id, 'review_required', 'ambiguous_account', source_ref=message_source)
                                        success[account_id] = False
                                    continue
                                if not decision.rules:
                                    if usable_names:
                                        collect_named(message, client)
                                    continue
                                account_id = decision.rules[0]['account_id']
                                if account_id not in usable:
                                    continue
                                if request.dry_run:
                                    record(account_id, 'review_required', 'dry_run_potential_match')
                                    continue
                                candidates = extract(message, decision, client.get_attachment, accounts,
                                                     mailbox_id, self.config.max_bytes)
                                if not candidates:
                                    record(account_id, 'manual_required', 'no_supported_attachment', source_ref=message_source)
                                    success[account_id] = False
                                for candidate in candidates:
                                    try:
                                        outcomes.append(asdict(self.store.ingest(candidate)))
                                    except PdfAdmissionError as error:
                                        pdf_failure(account_id,error,candidate.source,None)
                                        success[account_id]=False
                                        continue
                                    except ValueError:
                                        record(account_id, 'review_required', 'invalid_document', source_ref=candidate.source)
                                        success[account_id] = False
                            except (ValueError, KeyError, TypeError, RecursionError):
                                for account_id in sorted(usable):
                                    record(account_id, 'review_required', 'invalid_message_or_attachment', source_ref=message_source)
                                    success[account_id] = False
                        next_token = page.get('nextPageToken')
                        if not next_token:
                            break
                        if next_token in seen_tokens:
                            raise TransportError('gmail_repeated_page_token')
                        seen_tokens.add(next_token)
                        token = next_token
            except (AuthRequired, TransportError, OSError, sqlite3.Error) as exc:
                reason = str(exc) if isinstance(exc, AuthRequired) else 'collection_failed'
                if isinstance(exc, TransportError) and str(exc) in {
                    'gmail_access_denied', 'gmail_daily_limit_exceeded', 'gmail_rate_limit_exceeded',
                    'gmail_retry_exhausted', 'gmail_response_too_large', 'gmail_network_failed',
                }:
                    reason = str(exc)
                # One mailbox-level failure, recorded for every affected service so each scope stays visible.
                details = failure_details(exc, mailbox_id, request.month)
                for account_id in sorted(usable):
                    record(account_id, 'auth_required' if isinstance(exc, AuthRequired) else 'failed', reason,
                           details=details)
                    success[account_id] = False
            except KeyboardInterrupt:
                interrupted = True
                for account_id in sorted(usable):
                    record(account_id, 'failed', 'interrupted')
                    success[account_id] = False
            coverage.extend(coverage_record(a, success[a['id']]) for a in group)
            if interrupted:
                break

        if interrupted:
            processed = {c['account_id'] for c in coverage}
            for account in selected:
                if account['collection'] == 'gmail' and account['id'] not in processed:
                    record(account['id'], 'failed', 'interrupted')
                    coverage.append(coverage_record(account, False))
        from goco.models.integrations.vendors import aws, azure, google_ads
        from goco.models.integrations.vendors.errors import CollectionError

        api_collectors = {'aws': aws.collect, 'azure': azure.collect, 'google_ads': google_ads.collect}

        for account in selected:
            collect_api = api_collectors.get(account['collection'])
            if collect_api is None:
                continue
            account_id = account['id']
            if interrupted:
                record(account_id, 'failed', 'interrupted')
                continue
            try:
                for item in collect_api(account, request.month, request.dry_run, self.config.max_bytes):
                    if isinstance(item, DocumentCandidate):
                        try:
                            item = self.store.ingest(item)
                        except PdfAdmissionError as error:
                            pdf_failure(account_id,error,item.source,None)
                            continue
                        except ValueError:
                            record(account_id, 'review_required', 'invalid_document', source_ref=item.source)
                            continue
                    outcomes.append(asdict(item))
            except CollectionError as error:
                record(account_id, error.outcome, error.reason)
            except (KeyError, TypeError, ValueError):
                record(account_id, 'failed', f"{account['collection']}_invalid_response")
            except (OSError, sqlite3.Error):
                record(account_id, 'failed', 'collection_failed')
            except KeyboardInterrupt:
                interrupted = True
                record(account_id, 'failed', 'interrupted')
        if not request.dry_run:
            document_ids = {item['document_id'] for item in outcomes if item.get('document_id')}
            for account_id, document_id in self.store.export_month(request.month, document_ids):
                record(account_id, 'failed', 'monthly_output_failed', document_id)
                for item in coverage:
                    if item['account_id'] == account_id:
                        item['success'] = False
        summary = RunSummary(str(uuid.uuid4()), started, utcnow(), outcomes, coverage, interrupted,
                             account_ids=list(request.account_ids))
        if not request.dry_run:
            run_path = self.store.root / 'runs' / (summary.run_id + '.json')
            raw = asdict(summary)
            raw['counts'] = summary.counts
            atomic_json(run_path, raw)
            try:
                self.store.index.add_run(raw)
            except (sqlite3.Error, OSError):
                # Portable records remain authoritative when the local cache fails.
                for account in selected:
                    record(account['id'], 'failed', 'run_index_failed')
                for item in coverage:
                    item['success'] = False
                raw = asdict(summary)
                raw['counts'] = summary.counts
                atomic_json(run_path, raw)
        return summary
