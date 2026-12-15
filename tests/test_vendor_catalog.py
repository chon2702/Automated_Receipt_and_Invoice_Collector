"""One catalog drives runtime recognition and generated manager documentation."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from goco.models.vendors import catalog
from goco.models.vendors.generated import manager_template, render_coverage, validate_catalog

ROOT = Path(__file__).resolve().parents[1]

def test_generated_template_matches_checked_in_config():
    assert manager_template() == json.loads((ROOT / 'config/manager.example.json').read_text(encoding='utf-8'))

def test_generated_readme_matches_catalog():
    text = (ROOT / 'README.md').read_text(encoding='utf-8')
    content = text.split('<!-- vendor-catalog:start -->', 1)[1].split('<!-- vendor-catalog:end -->', 1)[0]
    assert content.strip() == render_coverage().strip()
    assert len(catalog.SERVICES) == 41
    assert sum(s['validation'] == 'live' for s in catalog.SERVICES) == 1

def test_runtime_patterns_and_company_names_come_from_catalog():
    from goco.models.integrations.mail.filename_patterns import FILENAME_SHAPES
    from goco.models.integrations.mail.pdf_classification import company_names
    assert {(p.vendor_id, p.shape) for p in FILENAME_SHAPES} == {
        (vendor, p['shape']) for vendor, p in catalog.FILENAME_SHAPES.items()}
    for vendor, names in catalog.COMPANY_NAMES.items():
        assert company_names({'vendor_id': vendor}) == tuple(names)

def test_template_returns_independent_copy():
    first = manager_template()
    first['accounts'][0]['product'] = 'changed'
    assert manager_template()['accounts'][0]['product'] == catalog.SERVICES[0]['account']['product']

def test_duplicate_ids_and_invalid_status_rejected():
    rows = deepcopy(catalog.SERVICES)
    rows.append(deepcopy(rows[0]))
    with pytest.raises(ValueError, match='duplicate'):
        validate_catalog(rows)
    rows = deepcopy(catalog.SERVICES)
    rows[0]['validation'] = 'invented'
    with pytest.raises(ValueError, match='validation'):
        validate_catalog(rows)

def test_catalog_patterns_are_valid_and_have_configured_vendor():
    validate_catalog()
    import re
    vendors = {row['account']['vendor_id'] for row in catalog.SERVICES}
    for vendor, pattern in catalog.FILENAME_SHAPES.items():
        assert vendor in vendors
        re.compile(pattern['shape'])

def test_check_mode_detects_stale_generated_file(tmp_path):
    import subprocess
    import sys
    readme = tmp_path / 'README.md'
    config = tmp_path / 'config/manager.example.json'
    config.parent.mkdir()
    readme.write_text('<!-- vendor-catalog:start -->stale<!-- vendor-catalog:end -->')
    config.write_text('{}')
    result = subprocess.run([sys.executable, str(ROOT / 'packaging/generate_catalog.py'),
                             '--check', '--root', str(tmp_path)], capture_output=True, text=True)
    assert result.returncode == 1
    assert 'stale' in result.stdout.lower()


def test_manager_scope_is_exactly_the_delivery_source_document():
    expected = {
        'adobe', 'aws', 'anthropic-claude', 'atlassian', 'calendly', 'canva',
        'craft-docs', 'elevenlabs', 'figma', 'freepik', 'github', 'godaddy',
        'google-ads', 'google-cloud', 'google-workspace', 'hostinger', 'hubspot',
        'jetbrains', 'joan-visionect', 'leadinfo', 'linkedin-ads', 'make-celonis',
        'meta-ads', 'microsoft-365', 'microsoft-azure', 'microsoft-ads', 'miro', 'motion',
        'netcup', 'nubigon', 'prm-parking', 'plaud', 'rapidmail', 'sonarcloud',
        'sprinto', 'surveymonkey', 't3n', 'voiceflow', 'webflow',
    }
    accounts = manager_template()['accounts']
    assert {a['id'] for a in accounts if not a.get('company_only')} == expected
    assert {a['id'] for a in accounts if a.get('company_only')} == {'google-unassigned', 'microsoft-unassigned'}
    deliveries = {kind: sum(row['delivery']==kind for row in catalog.SERVICES if not row['account'].get('company_only'))
                  for kind in ('attachment','link','unconfirmed')}
    assert deliveries == {'attachment':22, 'link':5, 'unconfirmed':12}
