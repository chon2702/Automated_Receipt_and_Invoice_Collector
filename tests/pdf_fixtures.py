"""Deterministic, structurally real PDFs for pre-existing positive byte fixtures."""
from io import BytesIO
from pypdf import PdfWriter

def valid_pdf(marker=b'fixture'):
    if isinstance(marker,str):marker=marker.encode()
    writer=PdfWriter();writer.add_blank_page(width=100,height=100)
    writer.add_metadata({'/Fixture':marker.hex()})
    out=BytesIO();writer.write(out);return out.getvalue()


def receipt_pdf(marker=b'fixture',issuer='Example Vendor',kind='Invoice',product=''):
    """Positive classifier fixtures carry receipt evidence in actual PDF text."""
    from pypdf.generic import DictionaryObject,NameObject,DecodedStreamObject
    if isinstance(marker,str):marker=marker.encode()
    writer=PdfWriter();page=writer.add_blank_page(width=600,height=800)
    writer.add_metadata({'/Fixture':marker.hex()})
    font=DictionaryObject({NameObject('/Type'):NameObject('/Font'),NameObject('/Subtype'):NameObject('/Type1'),NameObject('/BaseFont'):NameObject('/Helvetica')})
    page[NameObject('/Resources')]=DictionaryObject({NameObject('/Font'):DictionaryObject({NameObject('/F1'):writer._add_object(font)})})
    stream=DecodedStreamObject();commands=['BT /F1 12 Tf 40 750 Td 16 TL']
    commands.extend('<'+line.encode().hex()+'> Tj T*' for line in (issuer,kind,product))
    stream.set_data(('\n'.join(commands)+'\nET').encode());page[NameObject('/Contents')]=writer._add_object(stream)
    out=BytesIO();writer.write(out);return out.getvalue()
