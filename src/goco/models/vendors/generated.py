"""Deterministic views of the checked-in vendor catalog."""
from copy import deepcopy
import re
from . import catalog

def validate_catalog(services=None):
    rows = catalog.SERVICES if services is None else services
    seen = set()
    for row in rows:
        account = row['account']
        if account['id'] in seen:
            raise ValueError('duplicate catalog account: ' + account['id'])
        seen.add(account['id'])
        if row['validation'] not in ('live', 'pending'):
            raise ValueError('invalid catalog validation: ' + account['id'])
        if row['delivery'] not in ('attachment', 'link', 'unconfirmed'):
            raise ValueError('invalid catalog delivery: ' + account['id'])
        if row['api'] not in (None, 'aws', 'azure', 'google_ads'):
            raise ValueError('invalid catalog API: ' + account['id'])
        for text in (row['label'], row['note']):
            if not isinstance(text, str) or not text.strip() or any(c in text for c in ('|', chr(10), chr(13))):
                raise ValueError('invalid catalog display text')
    vendors = {row['account']['vendor_id'] for row in rows}
    if services is None:
        for vendor, pattern in catalog.FILENAME_SHAPES.items():
            if vendor not in vendors:
                raise ValueError('pattern has no configured vendor: ' + vendor)
            re.compile(pattern['shape'])

def manager_template():
    validate_catalog()
    data = deepcopy(catalog.TEMPLATE_SETTINGS)
    data['accounts'] = [deepcopy(row['account']) for row in catalog.SERVICES]
    return data

def render_coverage():
    validate_catalog()
    count = sum(not row['account'].get('company_only') for row in catalog.SERVICES)
    fallback = len(catalog.SERVICES) - count
    lines = [
        'This section is generated from src/goco/models/vendors/catalog.py.',
        '',
        f'The catalog contains **{count} service/search entries and {fallback} company fallback entries**.',
        '',
        'Configured means the shared Gmail search is prepared. Successful collection depends on the',
        'documents arriving in an authorized mailbox and an available PDF attachment or supported link.',
        'Anthropic/Claude has live acceptance evidence. Other services still need vendor live acceptance.',
        '',
        '| Service | Delivery evidence | Live check | Optional API | Remaining work / evidence |',
        '|---|---|---|---|---|',
    ]
    delivery = {'attachment': 'PDF attachment documented', 'link': 'Email link documented',
                'unconfirmed': 'Delivery unconfirmed'}
    for row in catalog.SERVICES:
        route = 'Company fallback' if row['account'].get('company_only') else delivery[row['delivery']]
        lines.append('| ' + ' | '.join((row['label'], route,
            'Passed' if row['validation'] == 'live' else 'Pending',
            row['api'] or '—', row['note'])) + ' |')
    lines += ['', 'Scope follows the service rows in Zustellwege und Quellen (2026-11-05).',
              'Repeated PRM and t3n evidence counts once per service. Group headings do not add services.', '']
    if catalog.UNCONFIGURED_SERVICES:
        lines += ['### Service identities still open', '',
                  '| Service | Remaining work |', '|---|---|']
        for row in catalog.UNCONFIGURED_SERVICES:
            lines.append('| ' + row['label'] + ' | ' + row['note'] + ' |')
    else:
        lines.append('All 38 listed service identities are configured; live delivery coverage remains subject to acceptance.')
    lines += ['', 'Google and Microsoft company fallbacks retain uncertain services under',
              'nicht-zugeordnet. Optional API collectors require separate credentials and live acceptance.',
              'Authenticated portals, OCR, native Mac acceptance, scheduling and direct shared-drive',
              'delivery remain open.', '']
    return chr(10).join(lines)
