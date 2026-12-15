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
