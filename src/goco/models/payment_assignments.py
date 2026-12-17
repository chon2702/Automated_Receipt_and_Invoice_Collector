"""Small local review file. Document UUIDs and row identities never depend on display text."""
import json
from pathlib import Path

from goco.models.persistence.locking import WriterLock
from goco.models.persistence.storage import atomic_json


class AssignmentStore:
    def __init__(self, state_dir):
        self.state_dir = Path(state_dir)
        self.path = self.state_dir / 'payment-assignments.json'

    def load(self):
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text(encoding='utf-8'))
            if data['schema_version'] != 1 or not isinstance(data['assignments'], dict):
                raise ValueError()
            for key, value in data['assignments'].items():
                if not isinstance(key, str) or not isinstance(value, dict):
                    raise ValueError()
                if value.get('document_id') is not None and not isinstance(value['document_id'], str):
                    raise ValueError()
            return data['assignments']
        except (ValueError, KeyError, TypeError):
            raise ValueError('assignment_file_invalid') from None

    def set(self, key, document_id, sha256=None):
        # A null reference is an explicit removal, suppressing automatic re-assignment.
        with WriterLock(self.state_dir):
            rows = self.load()
            if document_id and any(k != key and (v.get('document_id') == document_id or (sha256 and v.get('sha256') == sha256)) for k, v in rows.items()):
                raise ValueError('document_already_assigned')
            rows[key] = {'document_id': document_id, 'sha256': sha256}
            atomic_json(self.path, {'schema_version': 1, 'assignments': rows})
