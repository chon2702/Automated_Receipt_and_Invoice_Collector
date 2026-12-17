from dataclasses import asdict
from pathlib import Path
from copy import deepcopy
from collections import OrderedDict
from contextlib import contextmanager
import hashlib
import json
import os
import re
import shutil
import threading
import uuid
from goco.models import StoredDocument, CollectionOutcome, MAX_BYTES, parse_month, utcnow
from goco.models.documents.validation import validate_content, metadata_valid, confined, expectation_matches
from goco.models.accounts.config import slug
from goco.models.documents import pdf_text


def atomic_json(path, data):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temporary.open('x',encoding='utf-8') as stream:
            json.dump(data,stream,ensure_ascii=True,indent=2,allow_nan=False)
            stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        temporary.unlink(missing_ok=True)


def atomic_bytes(path, content):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name('.'+path.name+'.'+uuid.uuid4().hex+'.tmp')
    try:
        with temporary.open('xb') as stream:
            stream.write(content);stream.flush();os.fsync(stream.fileno())
        os.replace(temporary,path)
    finally:
        temporary.unlink(missing_ok=True)


def publish_directory(stage, final):
    os.rename(stage,final)


def read_documents(root):
    root=Path(root).resolve()
    result=[]
    seen=set()
    for sidecar in sorted((root/'documents').rglob('metadata.json')):
        if any(part.startswith('.stage-') for part in sidecar.relative_to(root).parts): continue
        if not sidecar.resolve().is_relative_to(root): raise ValueError('unsafe_sidecar_path')
        try:
            raw=json.loads(sidecar.read_text(encoding='utf-8'))
            document=StoredDocument(**raw)
            if document.schema_version != 1: raise ValueError()
            uuid.UUID(document.document_id)
            if document.document_id in seen: raise ValueError()
            slug(document.account_id,'account_id');slug(document.vendor_id,'vendor_id')
            original=confined(root,document.original_path)
            if original.parent != sidecar.parent.resolve(): raise ValueError()
            if document.byte_count>MAX_BYTES or original.stat().st_size != document.byte_count: raise ValueError()
            content=original.read_bytes()
            if hashlib.sha256(content).hexdigest()!=document.sha256: raise ValueError()
            metadata_valid(document.metadata)
            validate_content(content,original.suffix,document.document_type)
            if not isinstance(document.sources,list) or not document.sources: raise ValueError()
            if not isinstance(document.history,list) or not isinstance(document.expectation_ids,list): raise ValueError()
        except (OSError,ValueError,TypeError,KeyError):
            raise ValueError('document_integrity_failed') from None
        seen.add(document.document_id);result.append(document)
    return result


def read_runs(root):
    result=[]
    for file in sorted((Path(root)/'runs').glob('*.json')):
        if not file.resolve().is_relative_to(Path(root).resolve()): raise ValueError('unsafe_run_path')
        try:
            run=json.loads(file.read_text(encoding='utf-8'))
            if run['schema_version']!=1 or str(uuid.UUID(run['run_id']))!=file.stem: raise ValueError()
            if not isinstance(run['outcomes'],list) or not isinstance(run['coverage'],list): raise ValueError()
            result.append(run)
        except (OSError,ValueError,TypeError,KeyError): raise ValueError('run_integrity_failed') from None
    return result


class DocumentStore:
    def __init__(self, root, index, maximum=MAX_BYTES):
        self.root=Path(root).resolve();self.index=index;self.maximum=maximum
        self._pdf_cache=OrderedDict()
        self._pdf_operation_depth=0
        # Gmail and Drive can collect concurrently in one process: the duplicate
        # check and the write of a new original must happen as one step.
        self._lock=threading.RLock()

    @contextmanager
    def pdf_operation(self):
        with self._lock:
            self._pdf_operation_depth+=1
        try:
            yield
        finally:
            with self._lock:
                self._pdf_operation_depth-=1
                if not self._pdf_operation_depth:
                    self._pdf_cache.clear()

    def assess_pdf(self, content):
        key=(hashlib.sha256(content).hexdigest(),len(content),pdf_text.POLICY,pdf_text.PARSER_VERSION)
        with self._lock:
            if self._pdf_operation_depth and key in self._pdf_cache:
                self._pdf_cache.move_to_end(key)
                return deepcopy(self._pdf_cache[key])
        result=pdf_text.inspect_pdf(content)
        if not pdf_text._valid_result(result,content):
            result=pdf_text.base_assessment(content)
            result['reason']='pdf_worker_failed'
        with self._lock:
            if self._pdf_operation_depth and result['structure']!='inconclusive':
                self._pdf_cache[key]=deepcopy(result)
                while len(self._pdf_cache)>16:self._pdf_cache.popitem(last=False)
        return result

    def documents(self):
        # Sidecars are authoritative, including after an interrupted index update.
        return read_documents(self.root)

    def document_for_source(self, method, origin_id):
        """The stored document that already has this exact source, if any."""
        for doc in self.documents():
            if any(s.get('method') == method and s.get('origin_id') == origin_id for s in doc.sources):
                return doc
        return None

    def ingest(self, candidate):
        with self._lock:
            return self._ingest(candidate)

    def _ingest(self, candidate):
        slug(candidate.account_id,'account_id');slug(candidate.vendor_id,'vendor_id')
        extension=Path(candidate.original_filename).suffix.lower()
        validate_content(candidate.content,extension,candidate.document_type,self.maximum)
        metadata=asdict(candidate.metadata);metadata_valid(metadata)
        digest=hashlib.sha256(candidate.content).hexdigest()
        existing=self.documents()
        for doc in existing:
            if doc.account_id==candidate.account_id and doc.document_type==candidate.document_type and doc.sha256==digest:
                source=asdict(candidate.source)
                key=lambda s: tuple(s.get(k) for k in ('method','origin_id','mailbox_id','message_id','attachment_id'))
                if key(source) not in [key(s) for s in doc.sources]:
                    doc.sources.append(source)
                    atomic_json(confined(self.root,doc.original_path).parent/'metadata.json',asdict(doc))
                self.index.upsert(doc)
                return CollectionOutcome(candidate.account_id,'duplicate','already_present',doc.document_id)
        assessment=None
        if extension=='.pdf':
            assessment=self.assess_pdf(candidate.content)
            if assessment['structure'] not in ('accessible','accessible_with_warnings'):
                raise pdf_text.PdfAdmissionError(assessment)
        invoice_id=metadata.get('invoice_id')
        conflict=bool(invoice_id and any(d.account_id==candidate.account_id and d.document_type==candidate.document_type and d.metadata.get('invoice_id')==invoice_id for d in existing))
        ident=str(uuid.uuid4())
        month=metadata['issue_date'][:7] if metadata.get('issue_date') else 'unknown'
        company_root = self.root / 'documents' / candidate.vendor_id
        service_folder = 'nicht-zugeordnet' if candidate.service_unassigned else candidate.account_id
        parent = company_root / service_folder / month
        if not parent.resolve().is_relative_to(self.root): raise ValueError('unsafe_document_path')
        parent.mkdir(parents=True,exist_ok=True)
        final=parent/ident;stage=parent/('.stage-'+ident);stage.mkdir()
        original_path=(final/('original'+extension)).relative_to(self.root).as_posix()
        doc=StoredDocument(ident,candidate.account_id,candidate.vendor_id,candidate.document_type,digest,len(candidate.content),original_path,
            Path(candidate.original_filename.replace('\\','/')).name,metadata,[asdict(candidate.source)],candidate.owner_id,
            [candidate.expectation_id] if candidate.expectation_id else [],conflict=conflict,service_unassigned=candidate.service_unassigned)
        with (stage/('original'+extension)).open('xb') as stream:
            stream.write(candidate.content);stream.flush();os.fsync(stream.fileno())
        atomic_json(stage/'metadata.json',asdict(doc))
        publish_directory(stage,final)
        self.index.upsert(doc)
        structural_review=bool(assessment and (assessment['structure']=='accessible_with_warnings' or assessment['text_status']=='failed'))
        needs_review=conflict or candidate.service_unassigned or not metadata.get('verified') or candidate.document_type=='unknown' or structural_review
        reason='business_key_conflict' if conflict else ('pdf_recovered_structure' if structural_review else ('service_unassigned' if candidate.service_unassigned else ('metadata_unverified' if needs_review else 'original_saved')))
        details={'pdf_validation':pdf_text.safe_details(assessment)} if assessment else None
        if details: details['metadata_review']=bool(conflict or candidate.service_unassigned or not metadata.get('verified') or candidate.document_type=='unknown')
        return CollectionOutcome(candidate.account_id,'review_required' if needs_review else 'saved',reason,ident,details=details)

    def export_period_zip(self, period, months, include=None, label=None, month_of=None):
        """include(doc) limits the ZIP to one person's receipts; label names the person in the file name.

        month_of(doc, collected_months) gives a receipt's own month (receipt_scope.receipt_month): with it
        the ZIP holds exactly the receipts of these months, whichever collection folder they were filed in.
        """
        return self._export_period_zip(period, months, include, label, month_of)

    def month_names(self):
        """The monthly collection folders that exist (YYYY-MM)."""
        if not self.root.is_dir():
            return []
        return sorted(p.name for p in self.root.iterdir() if p.is_dir() and re.fullmatch(r'\d{4}-\d{2}', p.name))

    def _export_period_zip(self, period, months, include, label, month_of=None):
        """Write <root>/exports/Belege-<period>.zip from the monthly collection folders.

        The month folders already hold one copy per collected document of that collection
        month (Gmail: e-mail receipt month, Drive: upload/change month). The ZIP takes the
        exact original bytes from the archive, keeps <vendor>/<service>/ folders and contains
        each original once, also across months and identical bytes stored twice. Files in
        the month folders that belong to no stored document are not included. No download.
        """
        import zipfile
        chosen, seen_ids, seen_hashes = [], set(), set()
        if month_of is None:
            entries, not_archived, found = self.period_files(months)
        else:
            # The whole archive, by each receipt's own month: not only receipts with a month folder copy.
            not_archived = self.period_files(self.month_names())[1]
            entries = [(None, name, doc) for collected, name, doc in self.inventory()
                       if month_of(doc, collected) in months]
            found = sorted({month for month in months if (self.root / month).is_dir()})
        result = {'documents': 0, 'duplicates': 0, 'not_archived': not_archived, 'failed': 0, 'services': {},
                  'months': found}
        for folder, path, doc in entries:
            if include is not None and not include(doc):
                result['other_person'] = result.get('other_person', 0) + 1
                continue
            if doc.document_id in seen_ids or doc.sha256 in seen_hashes:
                result['duplicates'] += 1
                continue
            try:
                content = confined(self.root, doc.original_path).read_bytes()
            except (OSError, ValueError):
                content = None
            if content is None or hashlib.sha256(content).hexdigest() != doc.sha256:
                result['failed'] += 1
                continue
            seen_ids.add(doc.document_id)
            seen_hashes.add(doc.sha256)
            arcname = path if folder is None else path.relative_to(folder).as_posix()
            chosen.append((arcname, content))
            key = arcname.split('/')[0]
            result['services'][key] = result['services'].get(key, 0) + 1
        result['documents'] = len(chosen)
        target = self.root / 'exports' / (f'Belege-{label}-{period}.zip' if label else f'Belege-{period}.zip')
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.parent / ('.' + uuid.uuid4().hex + '.tmp')
        note = ('Belege für ' + period + '\r\n\r\n'
                + ('Der Monat eines Belegs richtet sich nach seinem Monatsordner in Google Drive, sonst nach\r\n'
                   'einem Monat im Dateinamen, sonst nach dem Eingang der E-Mail. Belege mit unklarem Monat\r\n'
                   'sind nicht enthalten.\r\n' if month_of is not None else
                   'Der Zeitraum richtet sich nach dem Eingang der E-Mail (Gmail) bzw. dem Hochladen oder\r\n'
                   'Ändern der Datei (Google Drive). Er ist kein geprüftes Rechnungsdatum.\r\n'
                   'Dateien ohne Zeitangabe sind keinem Zeitraum zugeordnet und hier nicht enthalten.\r\n')
                + 'Jede Datei ist ein unverändertes Original; Ordner: Anbieter/Dienst.\r\n')
        try:
            with zipfile.ZipFile(temporary, 'x', zipfile.ZIP_DEFLATED) as archive:
                archive.writestr('LIESMICH.txt', note.encode('utf-8'))
                for arcname, content in chosen:  # names carry the document UUID: unique
                    archive.writestr(arcname, content)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        result['path'] = str(target)
        return result

    def period_files(self, months):
        """Files of the monthly collection folders that belong to a stored document.

        Returns ([(month folder, file, document)], files without a document, months found),
        in folder order; the same document can appear in several months.
        """
        documents = {doc.document_id: doc for doc in self.documents()}
        pattern = re.compile(r'-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$')
        entries, not_archived, found = [], 0, []
        for month in months:
            parse_month(month, 'UTC')
            folder = self.root / month
            if not folder.is_dir():
                continue
            found.append(month)
            for path in sorted(p for p in folder.rglob('*') if p.is_file()):
                match = pattern.search(path.stem)
                doc = documents.get(match.group(1)) if match else None
                if doc is None:
                    not_archived += 1
                else:
                    entries.append((folder, path, doc))
        return entries, not_archived, found

    def inventory(self):
        """Every archived document once, with the collection month folders holding a copy of it.

        Returns [(set of month folder names, ZIP path <vendor>/<service>/<file>, document)]. Unlike
        period_files this does not depend on a month folder copy: a receipt stored by any earlier
        run (a full Drive scan, another period's collection) is part of the inventory, and its
        month comes from receipt_scope.receipt_month.
        """
        entries = self.period_files(self.month_names())[0]
        folders, names = {}, {}
        for folder, path, doc in entries:
            folders.setdefault(doc.document_id, set()).add(folder.name)
            names.setdefault(doc.document_id, path.relative_to(folder).as_posix())
        result = []
        for doc in self.documents():
            name = names.get(doc.document_id) or self._month_relative(doc).as_posix()
            result.append((folders.get(doc.document_id, set()), name, doc))
        return result

    @staticmethod
    def _month_relative(doc):
        """<vendor>/<service>/<file> as a month folder copy of this document is named."""
        stem = re.sub(r'[^A-Za-z0-9._ -]', '_', Path(doc.original_filename).stem)[:40].strip(' .') or 'Beleg'
        service = 'nicht-zugeordnet' if doc.service_unassigned else doc.account_id
        return Path(doc.vendor_id) / service / (stem + '-' + doc.document_id + Path(doc.original_path).suffix)

    def period_receipts(self, months):
        """Collected receipts per provider for these collection months, each original once."""
        counts, seen = {}, set()
        for _folder, _path, doc in self.period_files(months)[0]:
            if doc.document_id in seen or doc.sha256 in seen:
                continue
            seen.update((doc.document_id, doc.sha256))
            counts[doc.vendor_id] = counts.get(doc.vendor_id, 0) + 1
        return counts

    def export_month(self, month, document_ids):
        with self._lock:
            return self._export_month(month, document_ids)

    def _export_month(self, month, document_ids):
        """Publish original bytes for this collection month, including prior duplicates.

        These output copies carry no metadata sidecars and create no additional
        document records. The authoritative archive remains readable at its old paths.
        Each file is atomically replaced, so a failed copy can be retried safely.
        """
        parse_month(month, 'UTC')
        selected = set(document_ids)
        failures = []
        for doc in self.documents():
            if doc.document_id not in selected:
                continue
            temporary = None
            try:
                original = confined(self.root, doc.original_path)
                stem = re.sub(r'[^A-Za-z0-9._ -]', '_', Path(doc.original_filename).stem)[:40].strip(' .') or 'Beleg'
                filename = stem + '-' + doc.document_id + original.suffix
                service = 'nicht-zugeordnet' if doc.service_unassigned else doc.account_id
                relative = Path(month) / doc.vendor_id / service / filename
                destination = confined(self.root, relative.as_posix())
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.is_file() and hashlib.sha256(destination.read_bytes()).hexdigest() == doc.sha256:
                    continue
                temporary = destination.parent / ('.' + uuid.uuid4().hex + '.tmp')
                with original.open('rb') as source, temporary.open('xb') as target:
                    shutil.copyfileobj(source, target)
                    target.flush()
                    os.fsync(target.fileno())
                os.replace(temporary, destination)
            except (OSError, ValueError):
                failures.append((doc.account_id, doc.document_id))
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        return failures

    def verify(self, document_id, update, expectation=None):
        docs=self.documents()
        doc=next((d for d in docs if d.document_id==document_id),None)
        if doc is None: raise ValueError('unknown_document_id')
        if Path(doc.original_path).suffix=='.eml': raise ValueError('source_message_cannot_satisfy_invoice')
        reviewer=update.get('reviewed_by')
        if not isinstance(reviewer,str) or not reviewer.strip(): raise ValueError('reviewed_by_required')
        kind=update.get('document_type')
        if kind=='unknown': raise ValueError('verified_type_required')
        before=deepcopy(asdict(doc));metadata=dict(doc.metadata)
        metadata.update({k:v for k,v in update.items() if k in metadata})
        metadata.update(provenance='manual',verified=True)
        metadata_valid(metadata)
        if not metadata.get('period_start'): raise ValueError('verified_period_required')
        original=confined(self.root,doc.original_path)
        validate_content(original.read_bytes(),original.suffix,kind,self.maximum)
        for other in docs:
            if other.document_id==doc.document_id or other.account_id!=doc.account_id or other.document_type!=kind: continue
            if other.sha256==doc.sha256: return CollectionOutcome(doc.account_id,'review_required','type_change_duplicate',other.document_id)
            if metadata.get('invoice_id') and other.metadata.get('invoice_id')==metadata['invoice_id']:
                return CollectionOutcome(doc.account_id,'review_required','business_key_conflict',doc.document_id)
        if expectation:
            if not expectation_matches(expectation,doc.account_id,kind,metadata): raise ValueError('expectation_metadata_mismatch')
        doc.document_type=kind;doc.metadata=metadata
        if expectation and expectation['id'] not in doc.expectation_ids: doc.expectation_ids.append(expectation['id'])
        doc.history.append(dict(at=utcnow(),reviewed_by=reviewer,before={'document_type':before['document_type'],'metadata':before['metadata'],'expectation_ids':before['expectation_ids']},after={'document_type':kind,'metadata':metadata,'expectation_ids':list(doc.expectation_ids)}))
        atomic_json(original.parent/'metadata.json',asdict(doc));self.index.upsert(doc)
        return CollectionOutcome(doc.account_id,'saved','metadata_verified',doc.document_id)

