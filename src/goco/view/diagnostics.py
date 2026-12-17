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
            if stats.get('statements'):
                lines.append(f"  davon {stats['statements']} Kreditkartenabrechnung(en), getrennt von den Belegen: "
                             f"{stats.get('statements_downloaded', 0)} heruntergeladen, "
                             f"{stats['statements'] - stats.get('statements_downloaded', 0)} unverändert übernommen")
            if stats.get('period_unknown'):
                lines.append(f"  {stats['period_unknown']} Datei(en) ohne Drive-Zeitangabe: Zeitraum unbekannt, "
                             'trotzdem geprüft')
    counts = summary.counts
    lines.append(f'Gesamt: {summary.new_documents} neue Originale · bereits im Archiv {counts["archived"]} · '
                 f'zur Prüfung {counts["review"]} · kein Beleg {counts["not_receipt"]} · Fehler {counts["failed"]}')
    lines.append('Hinweis: Der Zeitraum richtet sich nach dem E-Mail-Eingang bzw. dem Hochladen/Ändern in '
                 'Google Drive, nicht nach dem Rechnungsdatum.')
    if summary.bank is not None:
        lines.extend(period_bank_lines(summary.bank))
    return lines


def card_name(card, labels):
    return f"…{card}" + (f" ({labels[card]})" if card in labels else '') if card else 'unbekannte Karte'


def missing_statement_lines(result):
    """Actionable request for statements of expected cards that are missing in the period."""
    lines = []
    for card, start, end in result.get('gaps') or ():
        lines += ['', 'Kreditkartenabrechnung fehlt',
                  f"  Karte: {card_name(card, result.get('labels') or {})}",
                  f'  Fehlender Zeitraum: {_day(start)}–{_day(end)}']
    if lines:
        lines += ['Bitte stelle die entsprechende Kreditkartenabrechnung bereit:',
                  '  – PDF im konfigurierten Drive-Ordner ablegen (wird beim nächsten Abruf automatisch gefunden),',
                  f"  – oder eine lokale PDF-Datei angeben: goco reconcile-period {result['period']} --statement <PDF>,",
                  '  – oder überspringen: der Zahlungsabgleich bleibt dann unvollständig.']
    return lines


def provided_lines(result):
    lines = []
    for item in result.get('provided') or ():
        if item['status'] == 'added':
            lines.append(f"Abrechnung {item['file']}: übernommen ({card_name(item['card'], {})}, "
                         f"{_day(item['start'])}–{_day(item['end'])})")
        else:
            prefix = f"Abrechnung {item['file']}: " if item['file'] else ''
            lines.append(prefix + BANK_REASONS.get(item['status'], item['status']))
    return lines


def period_bank_lines(result):
    """Automatic card comparison after a collection; problems here never hide the receipts."""
    lines = ['']
    if result.get('found') is not None:
        lines.append(f"Kreditkartenabrechnungen im Drive-Ordner: {result['found']} gefunden, {result['valid']} gültig")
    for name, reason in result['unsupported']:
        lines.append(f'  nicht auswertbar: {name} – {BANK_REASONS.get(reason, reason)}')
    for name in result['download_failed']:
        lines.append(f'  nicht heruntergeladen: {name} – beim nächsten Lauf neuer Versuch')
    status = result['status']
    if status == 'completed':
        return lines + bank_check_lines(result) + missing_statement_lines(result)
    lines.append(f"Kartenabgleich {period_label(result['period'], result['months'])}: nicht durchgeführt")
    if status == 'no_coverage':
        lines.append('  Keine gültige Kreditkartenabrechnung deckt diesen Zeitraum ab.')
    elif status == 'unavailable':
        lines.append('  Google Drive war nicht erreichbar, daher keine Abrechnungen.')
    else:
        lines.append('  ' + BANK_REASONS.get(result.get('reason'), 'Unerwarteter Fehler im Abgleich.'))
    lines.append('  Die Belege sind trotzdem gesammelt.')
    return lines + missing_statement_lines(result)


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
    lines.append('  Monat nach Drive-Monatsordner, sonst Monat im Dateinamen, sonst E-Mail-Eingang; '
                 'Belege mit unklarem Monat sind nicht enthalten.')
    return lines


BANK_REASONS = {
    'unreadable': 'Datei nicht lesbar.',
    'encrypted': 'PDF ist verschlüsselt.',
    'no_text': 'PDF enthält keinen auswertbaren Text (Scan?).',
    'unsupported_format': 'Format nicht unterstützt – erwartet wird eine BW-Bank/LBBW CorporateWorld '
                          'Mastercard-Abrechnung.',
    'unrecognized_line': 'Eine Buchungszeile konnte nicht gelesen werden – Auslesen unvollständig.',
    'fee_without_transaction': 'Auslandseinsatzentgelt ohne vorangehende Buchung – Auslesen unvollständig.',
    'balance_missing': 'Kontostände fehlen oder widersprechen sich.',
    'balance_mismatch': 'Die gelesenen Buchungen ergeben nicht die Kontostände der Abrechnung – '
                        'Auslesen unvollständig.',
    'overlapping_statements': 'Abrechnungen derselben Karte überschneiden sich zeitlich, haben aber '
                              'unterschiedlichen Inhalt.',
    'no_coverage': 'Keine Abrechnung deckt den gewählten Zeitraum ab.',
    'statement_other_card': 'Abrechnung einer anderen Karte als der des angemeldeten Nutzers – nicht übernommen.',
    'card_user_unconfigured': 'card_users.json enthält noch Platzhalter – kein Kartenabgleich, damit VA und VL '
                              'nicht vermischt werden.',
    'card_user_unknown': 'Die Gmail-Adresse des Profils ist in card_users.json keiner Person zugeordnet – kein Kartenabgleich.',
    'card_user_ambiguous': 'Die Gmail-Adresse des Profils passt zu mehreren Personen in card_users.json – kein Kartenabgleich.',
    'card_users_ambiguous': 'card_users.json ist nicht eindeutig – kein Kartenabgleich.',
    'card_users_invalid': 'card_users.json kann nicht gelesen werden – kein Kartenabgleich.',
    'card_user_card_ambiguous': 'Im Kartenordner liegen Abrechnungen mehrerer Karten – card_last4 in card_users.json eintragen.',
    'card_user_no_statements': 'Für die angemeldete Person liegt noch keine Kreditkartenabrechnung vor.',
    'duplicate': 'bereits vorhanden – nicht doppelt gespeichert.',
    'drive_unavailable': 'Google Drive war nicht erreichbar.',
}


def _eur(value):
    return f'{value:,.2f}'.replace(',', '#').replace('.', ',').replace('#', '.') + ' EUR'


def _day(value):
    return value.strftime('%d.%m.%Y')


def bank_check_lines(result):
    """German report of a card statement check; counts are review hints, not invoice matches."""
    incomplete = bool(result.get('gaps'))
    lines = [f"Kartenabgleich {period_label(result['period'], result['months'])}"
             + (' – UNVOLLSTÄNDIG' if incomplete else '')]
    if result['errors']:
        for error in result['errors']:
            prefix = f"  {error['file']}: " if error['file'] else '  '
            lines.append(prefix + BANK_REASONS.get(error['reason'], error['reason']))
        lines.append('Kein Abgleich erstellt.')
        return lines
    for item in result['statements']:
        card = f"Karte …{item['card']}" if item['card'] else 'Karte unbekannt'
        lines.append(f"  Abrechnung {card}: {_day(item['start'])}–{_day(item['end'])}, "
                     f"{item['transactions']} Buchungen, Kontostände geprüft")
    if result['duplicates']:
        lines.append(f"  {result['duplicates']} doppelt angegebene Abrechnung(en) nur einmal gezählt")
    for card, start, end in result['gaps']:
        lines.append(f"  Nicht abgedeckt{f' (Karte …{card})' if card else ''}: {_day(start)}–{_day(end)} – "
                     f"Zahlungen aus diesem Zeitraum fehlen im Abgleich.")
    if incomplete:
        lines.append('  Achtung: Es fehlen Abrechnungen. Die folgenden Listen sind kein vollständiger Abgleich; '
                     '„keine Zahlung erkannt“ kann an der fehlenden Abrechnung liegen.')
    providers = result['providers']

    def block(title, vendors):
        lines.append(f'{title} ({len(vendors)}):')
        for vendor in vendors:
            entry = providers[vendor]
            paid = f"{entry['payments']} Zahlung(en) {_eur(entry['amount'])}" if entry['payments'] else ''
            lines.append(f"  {vendor:<16} {paid:<28} {entry['receipts']} Beleg(e)".rstrip())

    block('Bezahlt, Beleg vorhanden', result['paid_with_receipts'])
    block('Bezahlt, kein Beleg im Zeitraum', result['paid_without_receipts'])
    block('Beleg vorhanden, keine Zahlung auf der Karte erkannt', result['receipts_without_payment'])
    if result.get('receipts_unchecked'):
        block('Beleg vorhanden, Zahlung nicht prüfbar (Abrechnung fehlt)', result['receipts_unchecked'])
    for title, items in (('Zahlungen ohne erkannten Dienst', result['unknown']),
                         ('Mehrdeutige Zahlungen', result['ambiguous'])):
        lines.append(f'{title} ({len(items)}):')
        for item in items:
            also = f" ({', '.join(item['providers'])})" if item['providers'] else ''
            lines.append(f"  {_day(item['booking_date'])}  {item['text']}  {_eur(item['amount'])}{also}")
    lines.append(f"Außerdem: {result['credits']} Gutschrift(en), {result['outside_period']} Buchung(en) außerhalb "
                 f"des Zeitraums, Auslandseinsatzentgelte {_eur(result['fees'])} (keine Dienstzahlungen).")
    lines.append('Hinweis: Zahlungen nach Buchungsdatum der Abrechnung, Belege nach Sammelzeitraum '
                 '(E-Mail-Eingang bzw. Drive-Hochladen), nicht nach Rechnungsdatum. Abweichende Anzahlen '
                 'sind Prüfhinweise, kein Nachweis fehlender Rechnungen; Zahlungen werden keiner einzelnen '
                 'Rechnung zugeordnet.')
    return lines
