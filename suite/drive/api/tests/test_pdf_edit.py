from io import BytesIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from suite.drive.extensions.pdf import edit as pdf_edit
from suite.drive.api.tests.test_stirling_pdf import pdf
from suite.drive.extensions.pdf.engine import EngineError


class TestPdfEdit(TestCase):
    def test_checkin_keeps_failed_ticket_and_rejects_committed_replay(self):
        ticket = "a" * 64
        content = pdf()
        session = {"file": "source"}
        with (
            patch.object(pdf_edit, "frappe") as framework,
            patch.object(pdf_edit, "_ticket", return_value=(pdf_edit._cache_key(ticket), session)),
            patch.object(pdf_edit, "_snapshot", return_value=(object(), content)),
            patch.object(pdf_edit, "acquire_owner_storage_lock"),
            patch.object(
                pdf_edit, "_publish", side_effect=[RuntimeError("quota"), {"file": "new"}]
            ) as publish,
        ):
            framework.PermissionError = PermissionError
            framework.db.get_value.side_effect = ["source", None, "source", None, "source", "audit"]
            for expected in (RuntimeError, None, PermissionError):
                framework.request.files = {"file": SimpleNamespace(stream=BytesIO(content))}
                if expected:
                    with self.assertRaises(expected):
                        pdf_edit.checkin.__wrapped__(ticket)
                else:
                    self.assertEqual(pdf_edit.checkin.__wrapped__(ticket), {"file": "new"})
            self.assertEqual(publish.call_count, 2)
            framework.cache.delete_value.assert_not_called()

    def test_pdf_validator_rejects_non_pdf(self):
        with self.assertRaises(EngineError):
            pdf_edit.validate_pdf(b"not a PDF")

    def test_ticket_key_does_not_expose_secret(self):
        ticket = "b" * 64
        self.assertNotIn(ticket, pdf_edit._cache_key(ticket))
