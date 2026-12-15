"""Independent structural and text assessment through a bounded private worker."""
from io import BytesIO
import hashlib
import math
import json
import logging
import sys
import warnings
import subprocess  # compatibility for existing process instrumentation
from pypdf import PdfReader, PageObject, __version__ as PARSER_VERSION
from pypdf.errors import PyPdfError
from pypdf.generic import DictionaryObject, ArrayObject
from .pdf_process import run_worker

MAX_PAGES=30
MAX_TEXT=200_000
MAX_STRUCTURAL_PAGES=1000
MAX_PDF_BYTES=25*1024*1024
PDF_TIMEOUT_SECONDS=10
POLICY='goco-pdf-structure-1'
LIMITS=dict(input_bytes=MAX_PDF_BYTES,deadline_seconds=10,structural_pages=1000,
            text_pages=30,text_characters=MAX_TEXT,windows_memory_bytes=512*1024*1024,
            ipc_bytes=2*1024*1024,diagnostic_codes=16)


class PdfTextError(ValueError):
    """Compatibility error for text-only callers."""


class PdfAdmissionError(ValueError):
    def __init__(self, assessment):
        self.assessment=assessment
        self.outcome='failed' if assessment['structure']=='inconclusive' else 'review_required'
        super().__init__(assessment['reason'])


def base_assessment(content):
    return dict(protocol_version=1,sha256=hashlib.sha256(content).hexdigest(),byte_count=len(content),
        parser='pypdf',parser_version=PARSER_VERSION,policy=POLICY,structure='inconclusive',
        reason='pdf_validation_error',text_status='not_attempted',text='',encrypted=False,
        page_count=None,traversal_complete=False,diagnostics=[],diagnostic_count=0,
        diagnostics_truncated=False,limits=dict(LIMITS),processing='failed')


def safe_details(result):
    return {key:value for key,value in result.items() if key!='text'}


def _assess(content):
    result=base_assessment(content)
    codes=[]; total=0
    def diagnostic(code):
        nonlocal total
        total+=1
        if code not in codes and len(codes)<16: codes.append(code)
    class Capture(logging.Handler):
        def emit(self,record): diagnostic('pdf_parser_warning')
    logger=logging.getLogger('pypdf');old=(logger.handlers,logger.propagate,logger.level)
    logger.handlers=[Capture()];logger.propagate=False;logger.setLevel(logging.WARNING)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('always')
            def warning(*args,**kwargs): diagnostic('pdf_parser_warning')
            warnings.showwarning=warning
            if not content or len(content)>MAX_PDF_BYTES or not content.startswith(b'%PDF-'):
                result.update(structure='invalid',reason='pdf_invalid_structure',processing='completed')
                return result
            reader=PdfReader(BytesIO(content),strict=False,root_object_recovery_limit=10000,
                             xref_stream_maximum_entries=200000)
            result['encrypted']=reader.is_encrypted
            if reader.is_encrypted:
                result.update(structure='not_assessed',reason='pdf_encrypted_unsupported',processing='completed')
                return result
            root=reader.trailer.get('/Root')
            if root is None:raise PyPdfError('missing root')
            root=root.get_object()
            if not isinstance(root,DictionaryObject) or '/Pages' not in root:raise PyPdfError('missing page tree')
            stack=[(root['/Pages'],{})];seen=set();pages=[];nodes=0
            while stack:
                ref,inherited=stack.pop();nodes+=1
                if nodes>20000:
                    result['reason']='pdf_validation_limit';return result
                identity=(getattr(ref,'idnum',None),getattr(ref,'generation',None))
                if identity[0] is not None:
                    if identity in seen: raise PyPdfError('page tree cycle')
                    seen.add(identity)
                node=ref.get_object()
                if not isinstance(node,DictionaryObject): raise PyPdfError('page tree object')
                inherited=dict(inherited)
                for key in ('/Resources','/MediaBox','/CropBox','/Rotate'):
                    if key in node: inherited[key]=node[key]
                if node.get('/Type')=='/Pages':
                    children=node.get('/Kids')
                    if hasattr(children,'get_object'):children=children.get_object()
                    if not isinstance(children,ArrayObject):raise PyPdfError('page tree children')
                    if len(children)>20000 or len(stack)+len(children)>20000:
                        result['reason']='pdf_validation_limit';return result
                    stack.extend((child,inherited) for child in reversed(children))
                elif node.get('/Type')=='/Page':
                    if len(pages)>=MAX_STRUCTURAL_PAGES:
                        result.update(reason='pdf_validation_limit',page_count=len(pages));return result
                    box=inherited.get('/MediaBox')
                    if box is None or len(box)!=4:raise PyPdfError('page box missing')
                    try:
                        if not all(math.isfinite(float(value)) for value in box):raise ValueError()
                    except (ValueError,TypeError):raise PyPdfError('page box invalid')
                    page=PageObject(reader);page.update(node)
                    from pypdf.generic import NameObject
                    for key,value in inherited.items():
                        if key not in page:page[NameObject(key)]=value
                    pages.append(page)
                else:raise PyPdfError('page tree type')
            result.update(page_count=len(pages),traversal_complete=True,processing='completed')
            if not pages:
                result.update(structure='empty',reason='pdf_no_pages',text_status='none');return result
            result.update(structure='accessible_with_warnings' if total else 'accessible',
                          reason='pdf_recovered_structure' if total else 'pdf_accessible')
            chunks=[];length=0;limited=len(pages)>MAX_PAGES
            try:
                for page in pages[:MAX_PAGES]:
                    stream=page.get_contents()
                    if stream is not None and len(stream.get_data())>2_000_000:
                        limited=True;break
                    chunk=page.extract_text() or ''
                    remaining=MAX_TEXT-length
                    # Include separators in the character budget.
                    if chunks and remaining:
                        chunks.append('\n');length+=1;remaining-=1
                    chunks.append(chunk[:remaining]);length+=len(chunks[-1])
                    if len(chunk)>remaining or length>=MAX_TEXT:limited=True;break
                result['text']=''.join(chunks)
                result['text_status']='limited' if limited else ('present' if result['text'].strip() else 'none')
            except MemoryError:
                result.update(structure='inconclusive',reason='pdf_validation_limit',processing='failed',text_status='failed',text='')
                return result
            except Exception:
                diagnostic('pdf_text_extraction_failed');result['text_status']='failed';result['text']=''
            return result
    except MemoryError:
        result.update(structure='inconclusive',reason='pdf_validation_limit',processing='failed')
        return result
    except PyPdfError:
        result.update(structure='invalid',reason='pdf_invalid_structure',processing='completed')
        return result
    except Exception:
        result.update(structure='inconclusive',reason='pdf_validation_error',processing='failed')
        return result
    finally:
        result.update(diagnostics=codes,diagnostic_count=total,diagnostics_truncated=total>16)
        if result['structure']=='accessible' and 'pdf_parser_warning' in codes:
            result.update(structure='accessible_with_warnings',reason='pdf_recovered_structure')
        logger.handlers,logger.propagate,logger.level=old


def _worker_command():
    return [sys.executable,'-I','-m','goco.models.documents.pdf_worker']


def _valid_result(result,content):
    """Total validation over JSON values; never trust a field's claimed type."""
    base=base_assessment(content)
    if type(result) is not dict or set(result)!=set(base):return False
    strings=('sha256','parser','parser_version','policy','structure','reason','text_status','text','processing')
    if any(type(result[key]) is not str for key in strings):return False
    if any(type(result[key]) is not int for key in ('protocol_version','byte_count','diagnostic_count')):return False
    if any(type(result[key]) is not bool for key in ('encrypted','traversal_complete','diagnostics_truncated')):return False
    if type(result['limits']) is not dict or set(result['limits'])!=set(LIMITS):return False
    if any(type(value) is not int for value in result['limits'].values()):return False
    for key in ('protocol_version','sha256','byte_count','parser','parser_version','policy','limits'):
        if result[key]!=base[key]:return False
    if result['page_count'] is not None and (type(result['page_count']) is not int or not 0<=result['page_count']<=MAX_STRUCTURAL_PAGES):return False
    if len(result['text'])>MAX_TEXT:return False
    diagnostics=result['diagnostics'];count=result['diagnostic_count']
    if type(diagnostics) is not list or len(diagnostics)>16:return False
    if any(type(code) is not str or code not in ('pdf_parser_warning','pdf_text_extraction_failed') for code in diagnostics):return False
    if len(set(diagnostics))!=len(diagnostics) or count<len(diagnostics):return False
    if bool(count)!=bool(diagnostics):return False
    if result['diagnostics_truncated']!=(count>16):return False
    text_status=result['text_status']
    if text_status not in ('present','none','limited','failed','not_attempted'):return False
    if text_status=='present' and not result['text'].strip():return False
    if text_status in ('none','failed','not_attempted') and result['text'].strip():return False
    if (text_status=='failed') != ('pdf_text_extraction_failed' in diagnostics) and result['structure']!='inconclusive':return False
    structure=result['structure'];reason=result['reason'];completed=result['processing']=='completed'
    if result['processing'] not in ('completed','failed'):return False
    if structure in ('accessible','accessible_with_warnings'):
        if not completed or result['encrypted'] or not result['traversal_complete'] or not result['page_count']:return False
        if text_status=='not_attempted':return False
        warning='pdf_parser_warning' in diagnostics
        if (structure=='accessible_with_warnings')!=warning:return False
        return reason==('pdf_recovered_structure' if warning else 'pdf_accessible')
    if structure=='empty':
        return completed and not result['encrypted'] and result['traversal_complete'] and result['page_count']==0 and text_status=='none' and reason=='pdf_no_pages'
    if structure=='not_assessed':
        return completed and result['encrypted'] and not result['traversal_complete'] and result['page_count'] is None and text_status=='not_attempted' and reason=='pdf_encrypted_unsupported'
    if structure=='invalid':
        return completed and not result['encrypted'] and not result['traversal_complete'] and result['page_count'] is None and text_status=='not_attempted' and reason=='pdf_invalid_structure'
    if structure=='inconclusive':
        if completed or result['encrypted'] or result['text']:return False
        if reason not in ('pdf_validation_error','pdf_validation_limit','pdf_validation_timeout','pdf_worker_failed'):return False
        if result['traversal_complete']:
            return reason=='pdf_validation_limit' and bool(result['page_count']) and text_status=='failed'
        return text_status=='not_attempted'
    return False


def inspect_pdf(content,timeout=PDF_TIMEOUT_SECONDS):
    if timeout<=0:raise ValueError('PDF timeout must be positive')
    result=base_assessment(content)
    if not content or len(content)>MAX_PDF_BYTES or not content.startswith(b'%PDF-'):
        result.update(structure='invalid',reason='pdf_invalid_structure',processing='completed');return result
    try:
        output=run_worker(_worker_command(),content,min(timeout,PDF_TIMEOUT_SECONDS))
        if type(output) is not bytes or len(output)>LIMITS['ipc_bytes']:
            raise ValueError('pdf_worker_protocol')
        try:
            parsed=json.loads(output)
        except RecursionError:
            raise ValueError('pdf_worker_protocol') from None
        if not _valid_result(parsed,content):raise ValueError('pdf_worker_protocol')
        return parsed
    except TimeoutError:
        result['reason']='pdf_validation_timeout'
    except MemoryError:
        result['reason']='pdf_validation_limit'
    except (OSError,ValueError,UnicodeDecodeError):
        result['reason']='pdf_worker_failed'
    return result


def extract_pdf_text(content,timeout=PDF_TIMEOUT_SECONDS):
    result=inspect_pdf(content,timeout)
    if result['structure']=='inconclusive':
        raise PdfTextError('pdf_text_timeout' if result['reason']=='pdf_validation_timeout' else 'pdf_text_worker_failed')
    return result['text']


def _extract_pdf_text(content):
    """Private compatibility helper; production inspection always runs isolated."""
    return _assess(content)['text']
