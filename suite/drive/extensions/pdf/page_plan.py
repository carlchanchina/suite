"""Apply ordered page selection and per-page rotation using Suite's existing PDF dependency."""

import pymupdf

from suite.drive.extensions.pdf.engine import EngineError


def edit_pages(data, pages):
    with pymupdf.open(stream=data, filetype="pdf") as pdf:
        if any(number > pdf.page_count for number, _ in pages):
            raise EngineError("The page selection no longer matches the original PDF")
        pdf.select([number - 1 for number, _ in pages])
        for page, (_, angle) in zip(pdf, pages, strict=True):
            if angle:
                page.set_rotation((page.rotation + angle) % 360)
        return pdf.tobytes(garbage=3, deflate=True)


def combine_preview(outputs):
    if len(outputs) == 1:
        return outputs[0]
    with pymupdf.open() as preview:
        for data in outputs:
            with pymupdf.open(stream=data, filetype="pdf") as part:
                preview.insert_pdf(part)
        return preview.tobytes(garbage=3, deflate=True)
