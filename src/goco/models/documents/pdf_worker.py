"""Private worker: wait for guarded input before importing the PDF parser."""
import sys
import json

def main():
    content=sys.stdin.buffer.read(25*1024*1024+1)
    if len(content)>25*1024*1024:raise SystemExit(2)
    from .pdf_text import _assess
    result=_assess(content)
    sys.stdout.buffer.write(json.dumps(result,ensure_ascii=True,allow_nan=False).encode('ascii'))

if __name__=='__main__':main()
