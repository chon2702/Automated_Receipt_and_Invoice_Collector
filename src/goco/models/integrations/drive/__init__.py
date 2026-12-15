"""Read-only Google Drive access to one folder link given by the user.

Only GET requests are sent: nothing on Drive is created, changed or deleted.
Only the given folder and its subfolders are listed; the rest of the user's
Drive is never searched.
"""
import json
import random
import re
import time
from urllib.parse import parse_qs, urlparse

import requests

from goco.models import MAX_BYTES
from goco.models.integrations.mail.auth import AuthRequired

API = 'https://www.googleapis.com/drive/v3/'
FOLDER = 'application/vnd.google-apps.folder'
PDF = 'application/pdf'
MAX_DEPTH = 12
_ID = re.compile(r'[A-Za-z0-9_-]{10,200}')


class DriveError(AuthRequired):
    """A Drive problem with a stable code; the CLI explains it in German."""


def folder_id_from_link(link):
    """The folder ID of a Google Drive folder link; file links and other hosts are rejected."""
    if not isinstance(link, str) or not link.strip() or any(ord(c) < 32 for c in link):
        raise ValueError('drive_link_invalid')
    url = urlparse(link.strip())
    if url.scheme != 'https' or url.hostname != 'drive.google.com':
        raise ValueError('drive_link_invalid')
    parts = [p for p in url.path.split('/') if p]
    if 'folders' in parts and parts.index('folders') + 1 < len(parts):
        candidate = parts[parts.index('folders') + 1]
    elif parts == ['open']:
        candidate = (parse_qs(url.query).get('id') or [''])[0]
    else:
        raise ValueError('drive_link_invalid')
    if not _ID.fullmatch(candidate):
        raise ValueError('drive_link_invalid')
    return candidate


def _reason(response):
    try:
        errors = json.loads(response.content[:16384]).get('error', {}).get('errors', [])
        return {item.get('reason') for item in errors if isinstance(item, dict)}
    except (AttributeError, TypeError, ValueError):
        return set()


class DriveClient:
    def __init__(self, token, address, session=None, sleep=time.sleep):
        self.token = token
        self.session = session or requests.Session()
        self.sleep = sleep
        about = json.loads(self._get('about', {'fields': 'user(emailAddress)'}))
        self.address = about.get('user', {}).get('emailAddress', '')
        if self.address.casefold() != address.casefold():
            raise AuthRequired('mailbox_identity_mismatch')

    def _get(self, resource, params=None, maximum=4 * 1024 * 1024):
        for attempt in range(3):
            response = None
            try:
                response = self.session.get(API + resource, params=params or {},
                                            headers={'Authorization': 'Bearer ' + self.token},
                                            timeout=(10, 60), stream=True, allow_redirects=True)
                status = response.status_code
                if status == 401:
                    raise DriveError('drive_login_required')
                if status in (403, 429) or 500 <= status <= 599:
                    reasons = _reason(response) if status == 403 else set()
                    if 'accessNotConfigured' in reasons:
                        raise DriveError('drive_api_disabled')
                    if status == 403 and not reasons & {'rateLimitExceeded', 'userRateLimitExceeded'}:
                        raise DriveError('drive_folder_not_accessible')
                    if attempt == 2:
                        raise DriveError('drive_retry_exhausted')
                    self.sleep(min(60, 2 ** attempt + random.random()))
                    continue
                if status == 404:
                    raise DriveError('drive_folder_not_accessible')
                if status != 200:
                    raise DriveError('drive_request_failed')
                content = bytearray()
                for chunk in response.iter_content(65536):
                    content.extend(chunk)
                    if len(content) > maximum:
                        raise ValueError('invalid_document_size')
                return bytes(content)
            except requests.RequestException:
                if attempt == 2:
                    raise DriveError('drive_network_failed') from None
                self.sleep(min(60, 2 ** attempt + random.random()))
            finally:
                if response is not None:
                    response.close()

    def _json(self, resource, params):
        try:
            data = json.loads(self._get(resource, params))
        except ValueError:
            raise DriveError('drive_invalid_response') from None
        if not isinstance(data, dict):
            raise DriveError('drive_invalid_response')
        return data

    def folder(self, folder_id):
        """Metadata of the folder; raises unless the signed-in user can open it as a folder."""
        data = self._json('files/' + folder_id, {'fields': 'id,name,mimeType,trashed',
                                                 'supportsAllDrives': 'true'})
        if data.get('mimeType') != FOLDER or data.get('trashed'):
            raise DriveError('drive_not_a_folder')
        return data

    def _children(self, folder_id):
        token = None
        while True:
            params = {'q': f"'{folder_id}' in parents and trashed = false",
                      'fields': 'nextPageToken,files(id,name,mimeType,md5Checksum,size,createdTime,modifiedTime)',
                      'pageSize': 1000, 'supportsAllDrives': 'true', 'includeItemsFromAllDrives': 'true'}
            if token:
                params['pageToken'] = token
            page = self._json('files', params)
            yield from page.get('files', [])
            token = page.get('nextPageToken')
            if not token:
                return

    def pdf_files(self, folder_id):
        """All PDFs in the folder and its subfolders, with their folder path inside the given folder."""
        seen, result, pending = {folder_id}, [], [(folder_id, '', 0)]
        while pending:
            current, path, depth = pending.pop(0)
            for item in self._children(current):
                if not isinstance(item, dict) or not _ID.fullmatch(str(item.get('id', ''))):
                    continue
                if item.get('mimeType') == FOLDER:
                    if item['id'] not in seen and depth < MAX_DEPTH:
                        seen.add(item['id'])
                        pending.append((item['id'], path + str(item.get('name', '')) + '/', depth + 1))
                elif item.get('mimeType') == PDF or (
                        str(item.get('name', '')).casefold().endswith('.pdf')
                        and not str(item.get('mimeType', '')).startswith('application/vnd.google-apps.')):
                    result.append({**item, 'folder_path': path})
        return result

    def download(self, file_id, maximum=MAX_BYTES):
        return self._get('files/' + file_id, {'alt': 'media', 'supportsAllDrives': 'true'}, maximum)
