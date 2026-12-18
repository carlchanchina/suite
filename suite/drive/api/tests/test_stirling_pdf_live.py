"""Opt-in acceptance using only fictitious PDFs in an explicitly flagged test site.

Set STIRLING_PDF_LIVE_TESTS=1, STIRLING_PDF_TEST_SITE and a restricted
STIRLING_PDF_KEY_FILE. Requires an installed Suite test site with a test-only
S3 prefix configured for the S3 case. Never run this against a business site.
"""

import inspect
import json
import os
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

import frappe
import pymupdf

from suite.drive.extensions.pdf import service as api
from suite.drive.api.tests.test_stirling_pdf import pdf, response
from suite.drive.extensions.pdf.engine import Client
from suite.drive.utils import get_user_folder
from suite.drive.utils.files import FileManager


@unittest.skipUnless(os.environ.get("STIRLING_PDF_LIVE_TESTS") == "1", "Live PDF tests are opt-in")
class TestStirlingPDFLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        site = os.environ.get("STIRLING_PDF_TEST_SITE")
        if not site or frappe.local.site != site or not frappe.conf.get("stirling_pdf_test_mode"):
            raise unittest.SkipTest("An explicitly flagged disposable Suite site is required")
        cls.key = Path(os.environ["STIRLING_PDF_KEY_FILE"]).read_text().strip()
        cls.url = os.environ["STIRLING_PDF_SERVER_URL"]
        frappe.conf.update(
            stirling_pdf_enabled=1, stirling_pdf_server_url=cls.url, stirling_pdf_api_key=cls.key
        )
        cls.owner = "stirling-live-owner@example.test"
        cls.reader = "stirling-live-reader@example.test"
        frappe.set_user("Administrator")
        for user in [cls.owner, cls.reader]:
            if not frappe.db.exists("User", user):
                frappe.get_doc(
                    {
                        "doctype": "User",
                        "email": user,
                        "first_name": "Fictitious PDF Tester",
                        "send_welcome_email": 0,
                        "roles": [{"role": "Suite User"}],
                    }
                ).insert(ignore_permissions=True)
        frappe.db.commit()
        frappe.set_user(cls.owner)
        cls.folder = get_user_folder().name
        frappe.db.commit()

    def setUp(self):
        frappe.set_user(self.owner)

    def tearDown(self):
        frappe.db.rollback()
        frappe.set_user(self.owner)

    def client(self):
        return Client(self.url, self.key, lambda: None, timeout=180)

    def fixture(self, content=None):
        from frappe.utils.file_manager import save_file

        data = content or pdf("FICTITIOUS LIVE SOURCE")
        file = save_file(
            "FICTITIOUS-" + frappe.generate_hash(10) + ".pdf",
            data,
            None,
            None,
            folder=self.folder,
            is_private=1,
        )
        frappe.db.commit()
        return file, data

    def new_job(self, source, actor=None):
        frappe.set_user(actor or self.owner)
        with patch.object(frappe, "enqueue"):
            result = inspect.unwrap(api.start_job)("compress", [source.name], folder=self.folder)
        frappe.db.commit()
        return result["name"]

    def grant(self, source):
        frappe.set_user("Administrator")
        source_grant = frappe.get_doc(
            {"doctype": "Drive Permission", "entity": source.name, "user": self.reader, "read": 1}
        ).insert(ignore_permissions=True)
        folder_grant = frappe.get_doc(
            {"doctype": "Drive Permission", "entity": self.folder, "user": self.reader, "upload": 1}
        ).insert(ignore_permissions=True)
        frappe.db.commit()
        return source_grant.name, folder_grant.name

    def test_six_live_operations_validate_output_content(self):
        with pymupdf.open() as doc:
            for i in range(2):
                doc.new_page().insert_text((72, 72), f"FICTITIOUS PAGE {i + 1}", fontsize=20)
            original = doc.tobytes()
        for operation in ["compress", "merge", "split", "ocr", "word", "watermark"]:
            with self.subTest(operation=operation):
                client = self.client()
                try:
                    sources = [("fictional-a.pdf", BytesIO(original))]
                    if operation == "merge":
                        sources.append(("fictional-b.pdf", BytesIO(original)))
                    outputs = client.process(
                        operation, sources, {"text": "FICTITIOUS WATERMARK"}, force_async=operation == "split"
                    )
                    self.assertEqual(len(outputs), 2 if operation == "split" else 1)
                    if operation == "word":
                        from zipfile import ZipFile

                        with ZipFile(BytesIO(outputs[0])) as archive:
                            self.assertIn(b"FICTITIOUS", archive.read("word/document.xml"))
                    else:
                        pages = 0
                        text = ""
                        for data in outputs:
                            with pymupdf.open(stream=data, filetype="pdf") as document:
                                pages += document.page_count
                                text += "".join(page.get_text() for page in document)
                        self.assertEqual(pages, 4 if operation == "merge" else 2)
                        self.assertIn("FICTITIOUS", text)
                        if operation == "watermark":
                            self.assertIn("WATERMARK", text)
                finally:
                    client.close()

    def test_scanned_ocr_produces_searchable_text(self):
        with pymupdf.open() as source, pymupdf.open() as scan:
            page = source.new_page()
            page.insert_text((72, 120), "FICTITIOUS OCR ACCEPTANCE", fontsize=24)
            scan.new_page().insert_image(page.rect, pixmap=page.get_pixmap(matrix=pymupdf.Matrix(3, 3)))
            data = scan.tobytes()
        client = self.client()
        try:
            output = client.process("ocr", [("fictional-scan.pdf", BytesIO(data))], {"languages": ["eng"]})[0]
            with pymupdf.open(stream=output, filetype="pdf") as result:
                self.assertIn("FICTITIOUS", result[0].get_text().upper())
        finally:
            client.close()

    def test_large_valid_pdf_uses_real_async_job(self):
        with pymupdf.open() as doc:
            doc.new_page().insert_text((72, 72), "FICTITIOUS LARGE PDF")
            doc.set_metadata({"subject": "FICTITIOUS " + "x" * (9 * 1024 * 1024)})
            data = doc.tobytes(deflate=False)
        self.assertGreater(len(data), 8 * 1024 * 1024)
        client = self.client()
        submitted_async = []
        request = client.session.request

        def observe(*args, **kwargs):
            if args[0] == "POST":
                submitted_async.append(kwargs.get("params", {}).get("async"))
            return request(*args, **kwargs)

        client.session.request = observe
        try:
            outputs = client.process("compress", [("fictional-large.pdf", BytesIO(data))], {})
            self.assertEqual(submitted_async, ["true"])
            with pymupdf.open(stream=outputs[0], filetype="pdf") as result:
                self.assertEqual(result.page_count, 1)
        finally:
            client.close()

    def test_real_database_and_s3_output_preserve_disk_source(self):
        if not frappe.get_single("Drive Disk Settings").enabled:
            self.skipTest("Configure a test-only S3 prefix for this case")
        source, before = self.fixture()
        job_name = self.new_job(source)
        isolation = frappe.db.sql("SELECT @@tx_isolation")[0][0]
        api.execute_job(job_name)
        frappe.db.commit()
        self.assertEqual(frappe.db.sql("SELECT @@tx_isolation")[0][0], isolation)
        job = frappe.get_doc(api.DOCTYPE, job_name)
        self.assertEqual(job.status, "Completed")
        self.assertEqual(json.loads(job.source_file_ids), [source.name])
        self.assertTrue(self.key not in job.as_json(), "Credentials must not enter audit records")
        outputs = json.loads(job.output_file_ids)
        self.assertNotIn(source.name, outputs)
        for name in outputs:
            file = frappe.get_doc("File", name)
            self.assertTrue(file.is_private)
            self.assertNotEqual(file.file_url, source.file_url)
            with FileManager().get_file(file, stream=True) as stream:
                with pymupdf.open(stream=stream.read(), filetype="pdf") as result:
                    self.assertIn("FICTITIOUS", result[0].get_text())
        with FileManager().get_file(source, stream=True) as stream:
            self.assertEqual(stream.read(), before)

    def test_second_connection_revocation_stops_poll_or_publication(self):
        for revoke in ["read", "upload", "enabled"]:
            with self.subTest(revoke=revoke):
                frappe.set_user(self.owner)
                source, _ = self.fixture()
                source_grant, folder_grant = self.grant(source)
                job_name = self.new_job(source, self.reader)
                second = frappe.db.get_connection()

                def engine_reply(*args, **kwargs):
                    with second.cursor() as cursor:
                        if revoke == "enabled":
                            cursor.execute("UPDATE `tabUser` SET enabled=0 WHERE name=%s", (self.reader,))
                        else:
                            field = "read" if revoke == "read" else "upload"
                            grant = source_grant if revoke == "read" else folder_grant
                            cursor.execute(
                                f"UPDATE `tabDrive Permission` SET `{field}`=0 WHERE name=%s", (grant,)
                            )
                    second.commit()
                    return (
                        response(pdf("FICTITIOUS OUTPUT"))
                        if revoke == "upload"
                        else response(b'{"async":true,"jobId":"fake-job"}', kind="application/json")
                    )

                session = Mock()
                session.request.side_effect = engine_reply
                try:
                    isolation = frappe.db.sql("SELECT @@tx_isolation")[0][0]
                    with patch("suite.drive.extensions.pdf.engine.requests.Session", return_value=session):
                        api.execute_job(job_name)
                    frappe.db.commit()
                    self.assertEqual(frappe.db.sql("SELECT @@tx_isolation")[0][0], isolation)
                    job = frappe.get_doc(api.DOCTYPE, job_name)
                    self.assertEqual(job.status, "Failed")
                    self.assertFalse(json.loads(job.output_file_ids or "[]"))
                    self.assertEqual(session.request.call_count, 1)
                finally:
                    with second.cursor() as cursor:
                        cursor.execute("UPDATE `tabUser` SET enabled=1 WHERE name=%s", (self.reader,))
                        cursor.execute(
                            "DELETE FROM `tabDrive Permission` WHERE name IN (%s,%s)",
                            (source_grant, folder_grant),
                        )
                    second.commit()
                    second.close()
                    frappe.db.rollback()

    def test_stale_workers_reach_terminal_audit_state(self):
        source, _ = self.fixture()
        name = self.new_job(source)
        frappe.db.set_value(
            api.DOCTYPE, name, {"status": "Running", "modified": "2020-01-01 00:00:00"}, update_modified=False
        )
        frappe.db.commit()
        api.expire_stale_jobs()
        self.assertEqual(frappe.db.get_value(api.DOCTYPE, name, "status"), "Failed")
        frappe.db.commit()

    def test_concurrent_storage_usage_is_seen_before_output_publication(self):
        from suite.drive.utils import create_drive_file

        source, _ = self.fixture()
        old_quota = frappe.db.get_value("Drive Settings", self.owner, "quota")
        frappe.set_user("Administrator")
        frappe.db.set_value("Drive Settings", self.owner, "quota", 1)
        frappe.set_user(self.owner)
        reservation = create_drive_file(
            "FICTITIOUS-QUOTA-" + frappe.generate_hash(8) + ".bin",
            self.folder,
            "Text",
            None,
            "application/octet-stream",
            0,
        )
        frappe.db.commit()
        name = self.new_job(source)
        second = frappe.db.get_connection()

        def changed_usage(*args, **kwargs):
            with second.cursor() as cursor:
                cursor.execute(
                    "UPDATE `tabFile` SET file_size=%s WHERE name=%s", (1024 * 1024, reservation.name)
                )
            second.commit()
            return response(pdf("FICTITIOUS OUTPUT"))

        session = Mock()
        session.request.side_effect = changed_usage
        try:
            with patch("suite.drive.extensions.pdf.engine.requests.Session", return_value=session):
                api.execute_job(name)
            frappe.db.commit()
            job = frappe.get_doc(api.DOCTYPE, name)
            self.assertEqual(job.status, "Failed")
            self.assertFalse(json.loads(job.output_file_ids or "[]"))
        finally:
            with second.cursor() as cursor:
                cursor.execute("UPDATE `tabFile` SET file_size=0 WHERE name=%s", (reservation.name,))
                cursor.execute(
                    "UPDATE `tabDrive Settings` SET quota=%s WHERE name=%s", (old_quota or 0, self.owner)
                )
            second.commit()
            second.close()
            frappe.db.rollback()

    def test_readonly_source_can_be_processed_into_personal_folder(self):
        source, before = self.fixture()
        frappe.set_user("Administrator")
        frappe.get_doc(
            {"doctype": "Drive Permission", "entity": source.name, "user": self.reader, "read": 1}
        ).insert(ignore_permissions=True)
        frappe.db.commit()
        frappe.set_user(self.reader)
        with patch.object(frappe, "enqueue"):
            result = inspect.unwrap(api.start_job)("compress", [source.name], folder="__personal__")
        frappe.db.commit()
        api.execute_job(result["name"])
        frappe.db.commit()
        job = frappe.get_doc(api.DOCTYPE, result["name"])
        self.assertEqual(job.status, "Completed")
        self.assertEqual(job.owner, self.reader)
        self.assertNotEqual(job.folder, self.folder)
        with FileManager().get_file(source, stream=True) as stream:
            self.assertEqual(stream.read(), before)
