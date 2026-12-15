"""Readable skipped-document diagnostics shared by both CLI entry points."""
from urllib.parse import quote

REASONS = {
    'service_unrecognized':'Beleg eines nicht konfigurierten Dienstes oder Dienst nicht eindeutig zugeordnet; Originalquelle manuell prüfen.',
    'unrelated_pdf':'PDF ohne Belegmerkmal (z. B. AGB, Plan, Bordkarte); nicht als Beleg behandelt.',
    'pdf_text_unavailable':'PDF ohne auswertbaren Text; kann ein Beleg sein, manuell prüfen.',
    'pdf_invalid_structure':'PDF-Struktur nicht lesbar; Originalquelle manuell prüfen.',
    'pdf_no_pages':'PDF enthält keine Seiten.',
    'pdf_encrypted_unsupported':'Verschlüsselte PDF wird nicht unterstützt; keine Korruptionsfeststellung.',
    'pdf_validation_timeout':'PDF-Prüfung nach 10 Sekunden beendet; erneuter Versuch erforderlich.',
    'pdf_validation_error':'PDF-Prüfung nicht abgeschlossen; erneuter Versuch erforderlich.',
    'pdf_validation_limit':'PDF-Prüfung überschreitet das Ressourcenlimit; Ergebnis unbestimmt.',
    'pdf_worker_failed':'PDF-Prüfprozess fehlgeschlagen; Ergebnis unbestimmt.',
    'pdf_recovered_structure':'PDF lesbar mit Struktur- oder Textwarnung; Original unverändert, manuell prüfen.',
    'pdf_text_timeout': 'PDF-Auswertung nach 10 Sekunden beendet; Datei manuell prüfen.',
    'pdf_text_worker_failed': 'PDF-Auswertung fehlgeschlagen; Datei manuell prüfen.',
    'no_invoice_feature': 'Kein Rechnungsmerkmal in Dateiname, E-Mail oder auswertbarem PDF-Text erkannt.',
    'no_document_link': 'E-Mail ohne Rechnungs-PDF und ohne erkennbaren Rechnungslink.',
}

def safe_text(value):
    return ''.join(char if char.isprintable() else '?' for char in str(value))

def skipped_lines(outcomes, products=None):
    return _detail_lines([item for item in outcomes if item.get('outcome') == 'skipped'], products)

def pdf_problem_lines(outcomes, products=None):
    reasons = {'pdf_text_timeout', 'pdf_text_worker_failed','service_unrecognized','pdf_text_unavailable'}
    return _detail_lines([item for item in outcomes if item.get('reason') in reasons or str(item.get('reason','')).startswith('pdf_')], products)

def _detail_lines(outcomes, products=None):
    products = products or {}
    lines = []
    for item in outcomes:
        details = item.get('details') or {}
        reason = REASONS.get(item.get('reason'), item.get('reason', 'Unbekannter Grund'))
        account = item['account_id']
        label = products.get(account, account)
        filename = details.get('filename') or 'E-Mail ohne passenden Anhang'
        lines.append(safe_text(f'  {label} · {filename}'))
        lines.append(safe_text(f'    Grund: {reason}'))
        if details.get('mailbox_address'):
            lines.append(safe_text('    Postfach: ' + details['mailbox_address']))
        if details.get('subject'):
            lines.append(safe_text('    Betreff: ' + details['subject']))
        if details.get('sender'):
            lines.append(safe_text('    Absender: ' + details['sender']))
        if details.get('message_id'):
            address = quote(details.get('mailbox_address', ''), safe='')
            message_id = quote(details['message_id'], safe='')
            lines.append('    Gmail: https://mail.google.com/mail/u/?authuser=' + address + '#all/' + message_id)
        else:
            lines.append('    Für diesen älteren Abruf sind keine E-Mail-Details gespeichert.')
    return lines


MONTHS_DE = ('Januar', 'Februar', 'März', 'April', 'Mai', 'Juni', 'Juli', 'August', 'September',
             'Oktober', 'November', 'Dezember')
SOURCE_NAMES = {'gmail': 'Gmail', 'google_drive': 'Google Drive'}
SOURCE_STATUS = {'completed': 'abgeschlossen', 'partial': 'teilweise abgeschlossen',
                 'failed': 'fehlgeschlagen', 'not_configured': 'nicht eingerichtet'}


def period_label(period, months):
    if len(period) == 4:
        last = months[-1]
        until = '' if last.endswith('-12') else f' (bis {MONTHS_DE[int(last[5:]) - 1]})'
        return f'Jahr {period}{until}'
    return f'{MONTHS_DE[int(period[5:]) - 1]} {period[:4]}'


def _count_line(counts):
    return (f"neu gespeichert {counts['new']} · bereits im Archiv {counts['archived']} · "
            f"zur Prüfung {counts['review']} · kein Beleg {counts['not_receipt']} · Fehler {counts['failed']}")


def period_summary_lines(summary, reason_text=lambda reason: reason):
    """German combined summary of a month or year collection from Gmail and Google Drive."""
    lines = [f'Zeitraum: {period_label(summary.period, summary.months)}']
    for source, result in summary.sources.items():
        name = SOURCE_NAMES.get(source, source)
        status = SOURCE_STATUS.get(result.status, result.status)
        if result.status == 'not_configured':
            lines.append(f'{name}: {status}')
            continue
        lines.append(f'{name}: {status}' + (f' – {reason_text(result.reason)}' if result.reason else ''))
        lines.append('  ' + _count_line(result.counts))
        affected = result.affected_services
        if affected:
            kinds = ', '.join(result.error_types)
            lines.append(f'  Betroffene Dienste: {len(affected)}' + (f' (Fehlerart: {kinds})' if kinds else ''))
        stats = result.stats
        if stats:
            lines.append(f"  {stats.get('files', 0)} PDF-Dateien im Ordner, davon {stats.get('outside_period', 0)} "
                         f"außerhalb des Zeitraums; im Zeitraum {stats.get('downloaded', 0)} heruntergeladen und "
                         f"{stats.get('unchanged', 0)} unverändert aus früheren Läufen übernommen")
            if stats.get('period_unknown'):
                lines.append(f"  {stats['period_unknown']} Datei(en) ohne Drive-Zeitangabe: Zeitraum unbekannt, "
                             'trotzdem geprüft')
    counts = summary.counts
    lines.append(f'Gesamt: {summary.new_documents} neue Originale · bereits im Archiv {counts["archived"]} · '
                 f'zur Prüfung {counts["review"]} · kein Beleg {counts["not_receipt"]} · Fehler {counts["failed"]}')
    lines.append('Hinweis: Der Zeitraum richtet sich nach dem E-Mail-Eingang bzw. dem Hochladen/Ändern in '
                 'Google Drive, nicht nach dem Rechnungsdatum.')
    return lines


def zip_summary_lines(result):
    """German result of a period ZIP export."""
    if not result['documents']:
        return ['ZIP-Datei: Für diesen Zeitraum liegen noch keine gesammelten Belege vor. '
                'Bitte zuerst „collect-period“ ausführen.', f"Leere ZIP-Datei: {result['path']}"]
    services = ', '.join(f'{name} {count}' for name, count in sorted(result['services'].items()))
    lines = [f"ZIP-Datei erstellt: {result['path']}",
             f"  {result['documents']} Originale ({services})"]
    if result['duplicates']:
        lines.append(f"  {result['duplicates']} doppelte Einträge nur einmal aufgenommen")
    if result['failed']:
        lines.append(f"  {result['failed']} Originale nicht lesbar oder verändert – nicht aufgenommen")
    lines.append('  Zeitraum nach E-Mail-Eingang bzw. Drive-Hochladen, nicht nach Rechnungsdatum; '
                 'Dateien ohne Zeitangabe sind nicht enthalten.')
    return lines
