from collections import Counter
from datetime import date
import re

from goco.models.time import parse_month
from goco.models.persistence.storage import atomic_json


def select_month_documents(month, documents):
    """Partition presentation only; never filter the obligation evaluator's input.

    The existing verification flag is document-level, not a new field-level
    attestation. Require an actual valid issue date as well, and expose that
    limitation in the report. Source, service and payment dates are not fallbacks.
    """
    parse_month(month, 'UTC')
    year, number = map(int, month.split('-'))
    start = date(year, number, 1)
    end = date(year + (number == 12), number % 12 + 1, 1)
    in_period, review, outside = [], [], []
    for document in documents:
        value = document.metadata.get('issue_date')
        reason = None
        if document.conflict:
            reason = 'document_conflict'
        elif value is None:
            reason = 'missing_issue_date'
        else:
            try:
                if not isinstance(value, str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
                    raise ValueError()
                issued = date.fromisoformat(value)
            except ValueError:
                reason = 'invalid_issue_date'
            else:
                if document.metadata.get('verified') is not True:
                    reason = 'unverified_issue_date'
                elif document.document_type == 'unknown':
                    reason = 'unknown_document_type'
        if reason:
            review.append((document, reason))
        elif start <= issued < end:
            in_period.append(document)
        else:
            outside.append(document)
    in_period.sort(key=lambda d: (d.metadata['issue_date'], d.document_id))
    review.sort(key=lambda item: item[0].document_id)
    outside.sort(key=lambda d: (d.metadata['issue_date'], d.document_id))
    return in_period, review, outside


def _document_record(document):
    return dict(document_id=document.document_id, account_id=document.account_id,
                document_type=document.document_type, original_path=document.original_path,
                sha256=document.sha256, metadata=document.metadata)


def build_report(month, results, runs, documents=()):
    documents = list(documents)
    in_period, review, outside = select_month_documents(month, documents)
    year, number = map(int, month.split('-'))
    return dict(schema_version=1,month=month,obligations=results,counts=dict(Counter(r['status'] for r in results)),
        # Preserve the documented schema-1 archive inventory and its consumers.
        documents=[_document_record(d) for d in documents],
        period_documents=[_document_record(d) for d in in_period],
        review_documents=[{**_document_record(d), 'review_reason': reason} for d, reason in review],
        document_selection=dict(
            date_basis='issue_date', verification_basis='legacy_document_flag_with_issue_date',
            start_date=f'{month}-01',
            end_date_exclusive=date(year + (number == 12), number % 12 + 1, 1).isoformat(),
            documents_scope='archive_inventory', period_documents_scope='selected_issue_month',
            review_documents_scope='archive_unknown_period_relevance', run_scope='archive_history',
            counts=dict(in_period=len(in_period), review_required=len(review),
                        out_of_period=len(outside), archive_total=len(documents))),
        runs=[dict(run_id=r['run_id'],started_at=r['started_at'],completed_at=r['completed_at'],outcomes=r['outcomes'],interrupted=r.get('interrupted',False)) for r in runs])


def write_report(report,path): atomic_json(path,report)
