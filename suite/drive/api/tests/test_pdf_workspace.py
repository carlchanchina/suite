from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import pymupdf

from suite.drive.extensions.pdf import workspace as pdf_workspace
from suite.drive.extensions.pdf.engine import EngineError, operation_request
from suite.drive.extensions.pdf.page_plan import combine_preview, edit_pages


def sample_pdf():
    with pymupdf.open() as document:
        for text in ("First page", "Second page", "Third page"):
            document.new_page().insert_text((36, 36), text)
        return document.tobytes()


class TestPdfWorkspace(TestCase):
    def test_page_plan_extracts_reorders_and_rotates_without_changing_source(self):
        source = sample_pdf()
        edited = edit_pages(source, [[3, 90], [1, 270]])
        with pymupdf.open(stream=edited) as pdf:
            self.assertEqual(
                [(p.get_text().strip(), p.rotation) for p in pdf],
                [("Third page", 90), ("First page", 270)],
            )
        with pymupdf.open(stream=source) as original:
            self.assertEqual(
                [(p.get_text().strip(), p.rotation) for p in original],
                [("First page", 0), ("Second page", 0), ("Third page", 0)],
            )

    def test_combined_preview_keeps_split_output_order(self):
        source = sample_pdf()
        merged = combine_preview([edit_pages(source, [[2, 0]]), edit_pages(source, [[1, 180]])])
        with pymupdf.open(stream=merged) as pdf:
            self.assertEqual(
                [(p.get_text().strip(), p.rotation) for p in pdf],
                [("Second page", 0), ("First page", 180)],
            )

    def test_rejects_invalid_page_plans_and_duplicate_batch_ops(self):
        for order in ([], [[1, 0], [1, 90]], [[True, 0]], [[1, 45]], [[0, 0]]):
            with self.subTest(order=order), self.assertRaises(EngineError):
                pdf_workspace._validate_request("pages", ["source"], {"order": order})
        for batch_only in ("compress", "watermark", "ocr", "word", "excel"):
            with self.subTest(op=batch_only), self.assertRaises(EngineError):
                pdf_workspace._validate_request(batch_only, ["source"], {})
        with self.assertRaises(EngineError):
            edit_pages(sample_pdf(), [[4, 0]])

    def test_rotate_contract(self):
        for angle in (90, 180, 270):
            self.assertEqual(
                operation_request("rotate", {"angle": angle}),
                ("/api/v1/general/rotate-pdf", {"angle": str(angle)}),
            )
        with self.assertRaises(EngineError):
            operation_request("rotate", {"angle": 360})

    def test_input_size_checks_actual_bytes(self):
        source = SimpleNamespace(file_size=0)
        manager = Mock()
        manager.get_file.return_value = BytesIO(sample_pdf())
        with (
            patch.object(pdf_workspace, "FileManager", return_value=manager),
            self.assertRaisesRegex(EngineError, "size limit"),
        ):
            pdf_workspace._read_sources([source], 50)
