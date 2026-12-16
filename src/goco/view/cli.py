"""Translate command-line arguments into commands and render their results."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from ..controller import dispatch
from ..controller.commands import (
    BankCheck, Collect, CollectPeriod, DocumentFields, ExportPeriod, ReconcilePeriod, DriveCheck, DriveCollect, DriveLogin, ExportReport, ImportDocument,
    ListServices, Login, RebuildIndex, SetDriveFolder, Status, ValidateConfig, VerifyDocument,
)
from ..models import DOCUMENT_TYPES


def _store_name():
    from ..models.integrations.mail.auth import store_name
    return store_name()


def safe_text(value):
    return ''.join(char if char.isprintable() else '?' for char in str(value))


def _render_services(accounts, args):
    for account in accounts:
        print(safe_text(f"{account['id']} | {account['vendor_id']} | {account['owner_id']} | {account['collection']}"))


def _render_json(data, args):
    print(json.dumps(data, ensure_ascii=True))


ACCOUNT_STATUS = {
    'completed': 'ok', 'no_matches': 'ok, no matches',
    'failed': 'FAILED', 'auth_required': 'LOGIN REQUIRED',
}


def _render_collection(summary, args):
    if args.format == 'json':
        _render_json({**asdict(summary), 'counts': summary.counts, 'accounts': summary.account_results}, args)
        return
    print('Collection: ' + json.dumps(summary.counts))
    for row in summary.account_results:
        status = ACCOUNT_STATUS[row['status']] + (f" ({row['reason']})" if row['reason'] else '')
        counts = (f"saved={row['saved']} (metadata review {row['metadata_review']}) duplicate={row['duplicate']} "
                  f"review={row['review']} skipped={row['skipped']}")
        if row.get('structural_review'):
            counts += f" structural review={row['structural_review']}"
        if row['manual']:
            counts += f" manual={row['manual']}"
        print(safe_text(f"{row['account_id']} | {status} | {counts}"))
    if summary.outcomes:
        print('Details:')
    for item in summary.outcomes:
        print(safe_text(f"{item['account_id']} | {item['outcome']} | {item['reason']} | review={item.get('review_id') or '-'}"))
    from .diagnostics import pdf_problem_lines, skipped_lines
    skipped = skipped_lines(summary.outcomes)
    if skipped:
        print('Übersprungene Dateien und E-Mails:')
        for line in skipped:
            print(line)
    problems = pdf_problem_lines(summary.outcomes)
    if problems:
        print('PDF-Auswertung zur Prüfung:')
        for line in problems:
            print(line)



def _render_status(report, args):
    if args.format == 'json':
        _render_json(report, args)
        return
    print('Obligations: ' + json.dumps(report['counts']))
    for item in report['obligations']:
        print(safe_text(f"{item['account_id']} | {item['expectation_id']} | {item['status']}"))
    for item in report['accounts']:
        if item['status'] == 'unknown':
            print(safe_text(f"{item['account_id']} | unknown (no configured expectation for this month)"))
    print('Archivbestand (Metadatenstatus): ' + json.dumps(report['document_counts']))
    if 'period_documents' not in report:
        # Older schema-1 reports remain displayable as an inventory, not as proof
        # that every archived document belongs to the report's selected month.
        print('Archivbestand (alter Bericht; keine Monatszuordnung):')
        for document in report['documents']:
            print(safe_text(f"{document['document_id']} | {document['account_id']} | {document['document_type']} | {document['original_path']}"))
        return
    selection = report['document_selection']
    print(safe_text(f"Belege nach Ausstellungsdatum: {report['month']}"))
    print('Datumsprüfung: vorhandener Dokument-Prüfstatus und Ausstellungsdatum; keine gesonderte Feldprüfung.')
    print('Monatszuordnung: ' + json.dumps(selection['counts']))
    for document in report['period_documents']:
        print(safe_text(f"{document['document_id']} | {document['account_id']} | {document['document_type']} | {document['original_path']}"))
    print('Zur Prüfung – Zeitraum unklar (gesamtes Archiv; keine bestätigte Monatszuordnung):')
    reasons = {
        'document_conflict': 'Dokumentkonflikt',
        'missing_issue_date': 'Ausstellungsdatum fehlt',
        'invalid_issue_date': 'Ausstellungsdatum ungültig oder uneindeutig',
        'unverified_issue_date': 'Ausstellungsdatum nicht geprüft',
        'unknown_document_type': 'Dokumenttyp unklar',
    }
    for document in report['review_documents']:
        reason = reasons.get(document['review_reason'], document['review_reason'])
        print(safe_text(f"{document['document_id']} | {document['account_id']} | {document['document_type']} | {document['original_path']} | {reason}"))


DRIVE_MESSAGES = {
    'drive_link_invalid': 'Das ist kein Google-Drive-Ordnerlink. Bitte im Drive beim Ordner „Link kopieren“ wählen '
                          'und den Link (https://drive.google.com/drive/folders/…) einfügen.',
    'drive_folder_not_configured': 'Es ist noch kein Google-Drive-Ordner hinterlegt. Bitte zuerst '
                                   '„drive set-folder <Ordnerlink>“ ausführen.',
    'drive_login_required': 'Der Google-Drive-Lesezugriff fehlt oder ist abgelaufen. Bitte „drive login“ ausführen.',
    'drive_folder_not_accessible': 'Das angemeldete Google-Konto kann diesen Ordner nicht öffnen. Bitte die Person, '
                                   'die den Ordner pflegt, um eine Freigabe (Betrachter genügt) für dieses Konto bitten.',
    'drive_not_a_folder': 'Der Link zeigt nicht auf einen Ordner (oder der Ordner liegt im Papierkorb).',
    'drive_api_disabled': 'Die Google Drive API ist im Google-Cloud-Projekt der OAuth-Anmeldung nicht aktiviert. '
                          'Bitte dort „Google Drive API“ aktivieren und erneut versuchen.',
    'drive_mailbox_required': 'Es sind mehrere Postfächer eingerichtet. Bitte mit --mailbox angeben, für welches Konto.',
    'drive_network_failed': 'Google Drive war nicht erreichbar. Bitte Internetverbindung prüfen und erneut versuchen.',
    'drive_retry_exhausted': 'Google Drive antwortet gerade nicht zuverlässig. Bitte später erneut versuchen.',
    'drive_request_failed': 'Google Drive hat die Anfrage abgelehnt. Bitte später erneut versuchen.',
    'drive_invalid_response': 'Google Drive hat eine unerwartete Antwort geliefert. Bitte später erneut versuchen.',
    'mailbox_identity_mismatch': 'Im Browser wurde ein anderes Google-Konto bestätigt als das für den Ordner hinterlegte. '
                                 'Bitte „drive login“ wiederholen und das richtige Konto wählen.',
    'login_failed': 'Die Anmeldung wurde nicht abgeschlossen. Bitte erneut versuchen.',
    'offline_consent_required': 'Die Anmeldung muss dauerhaften Lesezugriff erlauben. Bitte erneut anmelden und zustimmen.',
}

DRIVE_REASONS = {
    'drive_unchanged': 'unverändert, nicht erneut geladen',
    'already_present': 'Inhalt bereits im Archiv',
    'service_unrecognized': 'Beleg eines nicht konfigurierten Dienstes',
    'unrelated_pdf': 'kein Beleg',
    'no_invoice_feature': 'kein Beleg',
    'pdf_text_unavailable': 'PDF ohne auswertbaren Text',
    'pdf_encrypted_unsupported': 'verschlüsselte PDF',
    'ambiguous_vendor': 'mehrere Dienste möglich',
}


def _render_drive_folder(data, args):
    print('Google-Drive-Ordner ' + ('geändert' if data['changed'] else 'gespeichert') + f" für Postfach {data['mailbox_id']}.")
    print(safe_text(f"Google-Konto für den Ordner: {data['account']}"))
    print('Nächster Schritt: „drive check“ prüft, ob das Konto den Ordner öffnen kann.')


def _render_drive_check(data, args):
    print(safe_text(f"Zugriff bestätigt: Konto {data['account']} kann den Ordner „{data['folder_name']}“ öffnen."))
    print(f"PDF-Dateien im Ordner (einschließlich Unterordner): {data['pdf_files']}")


def _render_drive_collection(data, args):
    summary, stats = data['summary'], data['stats']
    if args.format == 'json':
        _render_json({**asdict(summary), 'counts': summary.counts, 'stats': stats}, args)
        return
    outcomes = summary.outcomes
    new = [o for o in outcomes if o['document_id'] and o['outcome'] in ('saved', 'review_required')]
    print(f"Google Drive: {stats['files']} PDF-Dateien gefunden, {stats['downloaded']} heruntergeladen, "
          f"{stats['unchanged']} unverändert übersprungen.")
    print(f"Neu gespeichert: {len(new)}")
    print(f"Bereits im Archiv: {sum(o['outcome'] == 'duplicate' for o in outcomes)}")
    print(f"Zur Prüfung: {sum(o['outcome'] == 'review_required' and not o['document_id'] for o in outcomes)}")
    print(f"Kein Beleg: {sum(o['reason'] in ('unrelated_pdf', 'no_invoice_feature') for o in outcomes)}")
    print(f"Fehler: {sum(o['outcome'] in ('failed', 'auth_required') for o in outcomes)}")
    for item in outcomes:
        if item['reason'] == 'drive_unchanged':
            continue
        details = item.get('details') or {}
        name = (details.get('drive_folder_path') or '') + (details.get('filename') or '')
        if item['document_id'] and item['outcome'] != 'duplicate':
            text = 'gespeichert unter ' + (item['account_id'] or '-')
        else:
            text = DRIVE_REASONS.get(item['reason'], item['reason'])
        print(safe_text(f'  {name} · {text}'))


def _reason_text(reason):
    from .interactive import explain
    return DRIVE_MESSAGES.get(reason) or explain(reason)[0]


def _period_command(args):
    import re
    if not re.fullmatch(r'[0-9]{4}(-(0[1-9]|1[0-2]))?', args.period):
        raise ValueError('Zeitraum bitte als Monat (z. B. 2026-11) oder Jahr (z. B. 2026) angeben.')
    return CollectPeriod(args.period, getattr(args, 'zip', False))


def reconcile_lines(data):
    from .diagnostics import period_bank_lines, provided_lines
    return provided_lines(data) + period_bank_lines(data)


def bank_lines(data):
    from .diagnostics import bank_check_lines
    return bank_check_lines(data)


def zip_lines(data):
    from .diagnostics import zip_summary_lines
    return zip_summary_lines(data)


def _render_period(summary, args):
    from .diagnostics import period_summary_lines, pdf_problem_lines
    if args.format == 'json':
        _render_json({'period': summary.period, 'months': summary.months, 'new_documents': summary.new_documents,
                      'export': summary.export,
                      'counts': summary.counts, 'outcomes': summary.outcomes,
                      'sources': {name: {**asdict(result), 'counts': result.counts}
                                  for name, result in summary.sources.items()}}, args)
        return
    for line in period_summary_lines(summary, _reason_text):
        print(safe_text(line))
    if summary.export is not None:
        for line in zip_lines(summary.export):
            print(safe_text(line))
    problems = pdf_problem_lines(summary.outcomes)
    if problems:
        print('PDF-Auswertung zur Prüfung:')
        for line in problems:
            print(safe_text(line))


def _collect_command(args):
    if args.all:
        return Collect(args.month, 'all', None, args.dry_run)
    for selector in ('service', 'owner', 'account'):
        value = getattr(args, selector)
        if value is not None:
            return Collect(args.month, selector, value, args.dry_run)
    raise ValueError('selector_matched_no_accounts')


def _document_fields(args):
    return DocumentFields(
        document_type=args.type, issue_date=args.issue_date, period_start=args.period_start,
        period_end=args.period_end, invoice_id=args.invoice_id, amount=args.amount,
        currency=args.currency, expectation_id=args.expectation,
    )


def _parser():
    parser = argparse.ArgumentParser(prog='goco', description='Collect original invoices from Gmail, AWS, Azure, Google Ads, or manual files.')
    from goco.build_info import version_label
    parser.add_argument('--version', action='version', version=version_label())
    parser.add_argument('--config', required=True, help='Path to company configuration JSON')
    sub = parser.add_subparsers(dest='command', required=True)
    config = sub.add_parser('config').add_subparsers(dest='action', required=True)
    config.add_parser('validate').set_defaults(
        build=lambda args: ValidateConfig(), render=lambda data, args: print('Configuration valid'),
    )
    sub.add_parser('start', help='Interactive German start for the manager Gmail test').set_defaults(interactive=True)
    sub.add_parser('list-services').set_defaults(build=lambda args: ListServices(), render=_render_services)
    login = sub.add_parser('auth').add_subparsers(dest='action', required=True).add_parser('login')
    login.add_argument('--mailbox', required=True)
    login.set_defaults(
        build=lambda args: Login(args.mailbox),
        render=lambda data, args: print('Gmail consent saved in ' + _store_name()),
    )
    collect = sub.add_parser('collect')
    collect.add_argument('--month', required=True)
    selectors = collect.add_mutually_exclusive_group(required=True)
    selectors.add_argument('--all', action='store_true')
    for key in ('service', 'owner', 'account'):
        selectors.add_argument('--' + key)
    collect.add_argument('--dry-run', action='store_true')
    collect.add_argument('--format', choices=['text', 'json'], default='text')
    collect.set_defaults(build=_collect_command, render=_render_collection)

    manual = sub.add_parser('import')
    manual.add_argument('file', type=Path)
    manual.add_argument('--account', required=True)
    manual.set_defaults(
        build=lambda args: ImportDocument(args.file, args.account, _document_fields(args)), render=_render_json,
    )
    verify = sub.add_parser('document').add_subparsers(dest='action', required=True).add_parser('verify')
    verify.add_argument('--id', required=True)
    verify.add_argument('--reviewed-by', required=True)
    verify.set_defaults(
        build=lambda args: VerifyDocument(args.id, args.reviewed_by, _document_fields(args)), render=_render_json,
    )
    for command in (manual, verify):
        command.add_argument('--type', choices=sorted(DOCUMENT_TYPES), required=True)
        for key in ('issue-date', 'period-start', 'period-end', 'invoice-id', 'amount', 'currency', 'expectation'):
            command.add_argument('--' + key, required=command is verify and key in ('period-start', 'period-end'))

    status = sub.add_parser('status')
    report = sub.add_parser('report')
    for command in (status, report):
        command.add_argument('--month', required=True)
        command.add_argument('--format', choices=['text', 'json'], default='text')
    status.set_defaults(build=lambda args: Status(args.month), render=_render_status)
    report.add_argument('--output', type=Path, required=True)
    report.set_defaults(build=lambda args: ExportReport(args.month, args.output), render=_render_json)
    drive = sub.add_parser('drive', help='Belege aus einem freigegebenen Google-Drive-Ordner').add_subparsers(dest='action', required=True)
    folder = drive.add_parser('set-folder', help='Ordnerlink speichern oder ändern')
    folder.add_argument('link')
    folder.add_argument('--account', help='Google-Konto mit Zugriff auf den Ordner (Standard: Postfach-Konto)')
    folder.set_defaults(build=lambda args: SetDriveFolder(args.link, args.mailbox, args.account), render=_render_drive_folder)
    drive_login = drive.add_parser('login', help='Google-Drive-Lesezugriff erteilen')
    drive_login.set_defaults(build=lambda args: DriveLogin(args.mailbox),
                             render=lambda data, args: print('Google-Drive-Lesezugriff gespeichert in ' + _store_name() + '.'))
    drive_check = drive.add_parser('check', help='Zugriff auf den Ordner prüfen')
    drive_check.set_defaults(build=lambda args: DriveCheck(args.mailbox), render=_render_drive_check)
    drive_collect = drive.add_parser('collect', help='Neue Belege aus dem Ordner übernehmen')
    drive_collect.add_argument('--format', choices=['text', 'json'], default='text')
    drive_collect.set_defaults(build=lambda args: DriveCollect(args.mailbox), render=_render_drive_collection)
    for command in (folder, drive_login, drive_collect, drive_check):
        command.add_argument('--mailbox')
    period = sub.add_parser('collect-period', help='Belege eines Monats (JJJJ-MM) oder Jahres (JJJJ) '
                                                  'aus Gmail und Google Drive gleichzeitig abrufen')
    period.add_argument('period', help='z. B. 2026-11 oder 2026')
    period.add_argument('--format', choices=['text', 'json'], default='text')
    period.add_argument('--zip', action='store_true', help='danach die Belege des Zeitraums als ZIP-Datei ablegen')
    period.set_defaults(build=_period_command, render=_render_period)
    export = sub.add_parser('export-period', help='Bereits gesammelte Belege eines Monats oder Jahres als ZIP-Datei '
                                                  '(ohne erneuten Abruf)')
    export.add_argument('period', help='z. B. 2026-11 oder 2026')
    export.set_defaults(build=lambda args: ExportPeriod(_period_command(args).period),
                        render=lambda data, args: [print(safe_text(line)) for line in zip_lines(data)])
    bank = sub.add_parser('bank-check', help='Kartenzahlungen eines Monats oder Jahres mit den gesammelten Belegen '
                                             'vergleichen (BW-Bank/LBBW CorporateWorld Mastercard-PDF, nur lokal)')
    bank.add_argument('period', help='z. B. 2026-10 oder 2026')
    bank.add_argument('statements', nargs='+', help='eine oder mehrere Abrechnungen als PDF')
    bank.set_defaults(build=lambda args: BankCheck(_period_command(args).period, tuple(args.statements)),
                      render=lambda data, args: [print(safe_text(line)) for line in bank_lines(data)])
    again = sub.add_parser('reconcile-period', help='Kartenabgleich eines Zeitraums erneut ausführen, ohne Belege '
                                                    'neu zu sammeln; optional mit lokaler Kreditkartenabrechnung')
    again.add_argument('period', help='z. B. 2026-10 oder 2026')
    again.add_argument('--statement', action='append', default=[], help='Kreditkartenabrechnung als PDF (mehrfach möglich)')
    again.add_argument('--drive', action='store_true', help='Drive-Ordner nur nach neuen Kreditkartenabrechnungen durchsuchen')
    again.set_defaults(build=lambda args: ReconcilePeriod(_period_command(args).period, tuple(args.statement), args.drive),
                       render=lambda data, args: [print(safe_text(line)) for line in reconcile_lines(data)])
    index = sub.add_parser('index').add_subparsers(dest='action', required=True)
    index.add_parser('rebuild').set_defaults(build=lambda args: RebuildIndex(), render=_render_json)
    return parser


def _global_config_first(values):
    for index, value in enumerate(values):
        if value == '--config' and index + 1 < len(values):
            return values[index:index + 2] + values[:index] + values[index + 2:]
        if value.startswith('--config='):
            return [value] + values[:index] + values[index + 1:]
    return values


def main(argv=None):
    values = _global_config_first(list(sys.argv[1:] if argv is None else argv))
    try:
        args = _parser().parse_args(values)
    except SystemExit as error:
        return int(error.code)
    if getattr(args, 'interactive', False):
        from .interactive import run
        return run(args.config)
    try:
        command = args.build(args)
    except ValueError as error:
        print(safe_text(error), file=sys.stderr)
        return 2
    result = dispatch(args.config, command)
    if result.error is None:
        args.render(result.data, args)
    elif args.command in ('drive', 'collect-period') and result.error in DRIVE_MESSAGES:
        print(DRIVE_MESSAGES[result.error], file=sys.stderr)
    else:
        print(safe_text(result.error), file=sys.stderr)
    return result.exit_code


def entrypoint():
    raise SystemExit(main())
