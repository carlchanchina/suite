"""Independent HTTP contract and input/output safety tests; no business files."""

import json
from io import BytesIO
from unittest import TestCase
from unittest.mock import Mock
from zipfile import ZipFile

import pymupdf as fitz
import requests

from suite.drive.extensions.pdf.engine import (
    Client,
    EngineError,
    operation_request,
    unpack_outputs,
    validate_pdf,
)


def pdf(text="FICTITIOUS PDF ACCEPTANCE"):
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((72, 72), text)
        return doc.tobytes()


def response(body=b"", status=200, kind="application/pdf"):
    r = Mock(status_code=status, headers={"Content-Type": kind})
    r.iter_content.return_value = iter([body])
    r.json.return_value = json.loads(body) if kind == "application/json" else None
    return r


class TestStirlingEngine(TestCase):
    def client(self, replies, check=None):
        session = Mock()
        session.request.side_effect = replies
        client = Client("http://engine.example:8080", "unit-test-key", check or Mock(), session=session)
        return client, session

    def test_multipart_merge_preserves_order_and_server_auth(self):
        data = pdf()
        client, session = self.client([response(data)])
        client.process("merge", [("second.pdf", BytesIO(data)), ("first.pdf", BytesIO(data))], {})
        kwargs = session.request.call_args.kwargs
        self.assertEqual([f[1][0] for f in kwargs["files"]], ["second.pdf", "first.pdf"])
        self.assertEqual(kwargs["headers"]["X-API-KEY"], "unit-test-key")
        self.assertEqual(kwargs["data"]["sortType"], "orderProvided")
        self.assertFalse(kwargs["allow_redirects"])

    def test_async_status_and_download_recheck_source_permissions(self):
        check = Mock()
        replies = [
            response(b'{"jobId":"job-123","async":true}', kind="application/json"),
            response(b'{"complete":true,"error":null}', kind="application/json"),
            response(b'{"files":[{"fileId":"output-1"}]}', kind="application/json"),
            response(pdf()),
        ]
        client, session = self.client(replies, check)
        client.process("ocr", [("a.pdf", BytesIO(pdf()))], {})
        self.assertEqual(check.call_count, 4)
        self.assertTrue(session.request.call_args.args[1].endswith("/files/output-1"))

    def test_revoked_permission_prevents_request(self):
        check = Mock(side_effect=PermissionError("revoked"))
        client, session = self.client([], check)
        with self.assertRaises(PermissionError):
            client.process("compress", [], {})
        session.request.assert_not_called()

    def test_auth_failure_is_sanitized(self):
        client, _ = self.client([response(b"secret upstream detail", status=401)])
        with self.assertRaisesRegex(EngineError, "authentication"):
            client.process("compress", [], {})

    def test_timeout_does_not_expose_request_or_secret(self):
        client, session = self.client([])
        session.request.side_effect = requests.Timeout("key=should-never-appear")
        with self.assertRaises(EngineError) as caught:
            client.process("compress", [], {})
        self.assertNotIn("should-never-appear", str(caught.exception))

    def test_redirect_is_rejected(self):
        client, _ = self.client([response(status=302)])
        with self.assertRaises(EngineError):
            client.process("compress", [], {})

    def test_invalid_file_is_not_pdf(self):
        for data in [b"not a PDF", b"%PDF-1.7 corrupt"]:
            with self.subTest(data=data), self.assertRaises(EngineError):
                validate_pdf(data)

    def test_split_archive_is_unpacked_without_using_paths(self):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("../../untrusted.pdf", pdf())
        outputs = unpack_outputs("split", stream.getvalue(), max_bytes=100000)
        self.assertEqual(len(outputs), 1)
        self.assertTrue(outputs[0].startswith(b"%PDF-"))

    def test_zip_bomb_limit_and_non_pdf_entries_are_rejected(self):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("a.txt", b"not pdf")
        with self.assertRaises(EngineError):
            unpack_outputs("split", stream.getvalue(), max_bytes=100000)
        with self.assertRaises(EngineError):
            unpack_outputs("compress", pdf(), max_bytes=10)

    def test_docx_output_must_contain_word_content(self):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("word/document.xml", "<document/>")
        self.assertEqual(unpack_outputs("word", stream.getvalue(), max_bytes=100000), [stream.getvalue()])
        with self.assertRaises(EngineError):
            unpack_outputs("word", pdf(), max_bytes=100000)

    def test_xlsx_output_must_contain_workbook_content(self):
        stream = BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("xl/workbook.xml", "<workbook/>")
        self.assertEqual(unpack_outputs("excel", stream.getvalue(), max_bytes=100000), [stream.getvalue()])
        # A DOCX or a bare PDF is not an Excel workbook, whatever the engine claims.
        with self.assertRaises(EngineError):
            unpack_outputs("excel", pdf(), max_bytes=100000)
        with self.assertRaises(EngineError):
            unpack_outputs("excel", b"", max_bytes=100000)

    def test_excel_without_tables_is_reported_as_such(self):
        with self.assertRaises(EngineError) as empty:
            unpack_outputs("excel", b"", max_bytes=100000)
        self.assertIn("no table", str(empty.exception))

    def test_only_seven_operations_and_safe_parameters(self):
        with self.assertRaises(EngineError):
            operation_request("arbitrary-endpoint", {})
        with self.assertRaises(EngineError):
            operation_request("watermark", {"text": ""})
        self.assertEqual(operation_request("word", {})[1]["outputFormat"], "docx")
        self.assertEqual(operation_request("excel", {})[0], "/api/v1/convert/pdf/xlsx")


class TestDrivePDFPermissions(TestCase):
    def setUp(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        from suite.drive.extensions.pdf import service

        self.service = service
        self.fake = SimpleNamespace(
            session=SimpleNamespace(user="reader@example.test"),
            conf={},
            utils=SimpleNamespace(cint=int, nowdate=lambda: "2026-11-02"),
            db=Mock(),
            get_doc=Mock(),
            get_single=Mock(),
            enqueue=Mock(),
            parse_json=json.loads,
            PermissionError=PermissionError,
            _=lambda s: s,
            throw=lambda text: (_ for _ in ()).throw(ValueError(text)),
        )
        self.fake.db.get_value.return_value = True
        self.addCleanup(patch.stopall)
        patch.object(service, "frappe", self.fake).start()
        self.permission = patch.object(service, "user_has_permission", return_value=True).start()
        self.file = Mock(name="source")
        self.file.name = "source-1"
        self.file.file_name = "fictional.pdf"
        self.file.file_url = "/private/files/source.pdf"
        self.file.status = "Active"
        self.file.is_folder = False
        self.file.content_doctype = None
        self.file.folder = "folder-1"
        self.folder = Mock(is_folder=True, status="Active")
        self.fake.get_doc.side_effect = lambda kind, name: self.file if name == "source-1" else self.folder

    def test_queued_worker_is_enqueued_by_dotted_path_and_receives_job_id(self):
        import inspect
        from unittest.mock import patch

        import frappe

        enqueue_signature = inspect.signature(frappe.enqueue)
        job = Mock()
        job.name, job.status = "pdf-job-1", "Queued"
        self.fake.get_doc.side_effect = None
        self.fake.get_doc.return_value = job
        with (
            patch.object(self.service, "_config", return_value={"enabled": True}),
            patch.object(self.service, "_sources", return_value=[self.file]),
            patch.object(self.service, "_target"),
        ):
            inspect.unwrap(self.service.start_job)("compress", ["source-1"])

        call = self.fake.enqueue.call_args
        queued = enqueue_signature.bind(*call.args, **call.kwargs)
        worker_arguments = queued.arguments.get("kwargs", {})
        worker = queued.arguments["method"]
        self.assertIsInstance(worker, str)
        self.assertEqual(worker, self.service.EXECUTE_JOB_METHOD)
        self.assertEqual(worker, "suite.drive.extensions.pdf.service.execute_job")
        inspect.signature(self.service.execute_job).bind(**worker_arguments)
        self.assertIn("pdf-job-1", worker_arguments.values())

    def test_no_read_permission_denied_before_loading_source(self):
        self.permission.return_value = False
        with self.assertRaises(PermissionError):
            self.service._sources(["source-1"])
        self.fake.get_doc.assert_not_called()

    def test_readonly_user_cannot_publish_into_readonly_folder(self):
        self.permission.side_effect = lambda name, action: action == "read"
        self.assertEqual(self.service._sources(["source-1"]), [self.file])
        with self.assertRaises(PermissionError):
            self.service._target("folder-1")

    def test_disabled_user_cannot_process(self):
        self.fake.db.get_value.return_value = False
        with self.assertRaises(PermissionError):
            self.service._sources(["source-1"])

    def test_non_pdf_and_native_or_trashed_sources_denied(self):
        for attr, value in [
            ("file_name", "not-pdf.docx"),
            ("content_doctype", "Writer Document"),
            ("status", "Trashed"),
        ]:
            original = getattr(self.file, attr)
            setattr(self.file, attr, value)
            with self.subTest(attr=attr), self.assertRaises(ValueError):
                self.service._sources(["source-1"])
            setattr(self.file, attr, original)

    def test_merge_requires_distinct_sources(self):
        for names in [[], ["one"], ["one", "one"]]:
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.service._arguments("merge", names, {})

    def test_unknown_options_are_not_persisted(self):
        _names, options = self.service._arguments(
            "watermark", ["one"], {"text": "sample", "api_key": "never-persist"}
        )
        self.assertEqual(options, {"text": "sample"})

    def test_output_names_never_accept_paths(self):
        for name in ["../source.pdf", "/tmp/evil.pdf", "a\\b.pdf", "bad\n.pdf"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.service._output_name("compress", self.file, name)
        self.assertEqual(self.service._output_name("word", self.file, ""), "fictional.docx")

    def test_job_status_cannot_be_read_by_another_user(self):
        self.fake.get_doc.side_effect = None
        self.fake.get_doc.return_value = Mock(owner="someone-else@example.test")
        with self.assertRaises(PermissionError):
            self.service.get_job("not-my-job")

    def test_site_overrides_including_disabled_and_empty_key(self):
        from unittest.mock import patch

        self.fake.conf = {
            "stirling_pdf_enabled": 0,
            "stirling_pdf_server_url": "https://override.example",
            "stirling_pdf_api_key": "",
        }
        self.fake.get_single.return_value = {
            "stirling_pdf_enabled": 1,
            "stirling_pdf_server_url": "http://stored.example",
            "stirling_pdf_api_key": "***",
        }
        config = self.service._config()
        self.assertFalse(config["enabled"])
        self.assertEqual(config["key"], "")
        self.assertEqual(config["url"], "https://override.example")

    def test_settings_and_health_are_admin_only(self):
        from unittest.mock import patch

        with patch.object(self.service, "is_drive_site_admin", return_value=False):
            for fn in [self.service.get_settings, self.service.test_connection]:
                with self.assertRaises(PermissionError):
                    fn()


class TestDrivePDFStorage(TestCase):
    def test_new_outputs_support_disk_and_s3_without_mutating_sources(self):
        import hashlib
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from unittest.mock import patch

        from suite.drive.extensions.pdf import service
        from suite.drive.utils.files import FileManager, storage_key

        original = pdf("FICTIONAL SOURCE - NEVER OVERWRITE")
        processed = pdf("FICTIONAL PROCESSED OUTPUT")
        for s3 in [False, True]:
            with self.subTest(s3=s3), TemporaryDirectory() as temp:
                root = Path(temp)
                (root / "private/files").mkdir(parents=True)
                (root / "private/files/source.pdf").write_bytes(original)
                objects = {"source": original}
                manager = FileManager.__new__(FileManager)
                manager.s3_enabled = s3
                manager.site_folder = root
                manager.flat = True
                manager.bucket = "test-only"
                manager.get_root_storage_key = lambda: "private/files"
                manager.conn = Mock()
                manager.conn.get_object.side_effect = lambda **kw: {"Body": BytesIO(objects[kw["Key"]])}
                manager.conn.upload_file.side_effect = lambda path, bucket, key: objects.__setitem__(
                    key, Path(path).read_bytes()
                )
                source = SimpleNamespace(
                    name="source",
                    file_name="fictional.pdf",
                    file_url="/api/method/suite.drive.api.s3.fetch?path=source"
                    if s3
                    else "/private/files/source.pdf",
                )
                before = manager.get_file(source).read()
                created = []

                def create(name, folder, kind, path, mime, size):
                    file = SimpleNamespace(
                        name="new-output",
                        file_name=name,
                        folder=folder,
                        mime_type=mime,
                        file_size=size,
                        save=Mock(),
                    )
                    file.file_url = path(file)
                    created.append(file)
                    return file

                fake = SimpleNamespace(
                    session=SimpleNamespace(user="normal-user@example.test"),
                    db=SimpleNamespace(after_rollback=Mock()),
                    get_hooks=lambda _: [],
                    _=lambda s: s,
                    utils=SimpleNamespace(nowdate=lambda: "2026-11-02"),
                )
                job = SimpleNamespace(
                    source_file_ids='["source"]',
                    folder="folder",
                    operation="compress",
                    output_name="result.pdf",
                )
                with (
                    patch.object(service, "frappe", fake),
                    patch.object(service, "FileManager", return_value=manager),
                    patch.object(service, "_sources", return_value=[source]),
                    patch.object(service, "_target"),
                    patch.object(service, "create_drive_file", side_effect=create),
                    patch.object(service, "get_new_file_name", side_effect=lambda n, f: n),
                    patch.object(service, "acquire_owner_storage_lock"),
                    patch.object(service, "validate_quota") as quota,
                    patch.object(service, "apply_file_size_delta"),
                ):
                    result = service._save_outputs([processed], job, [source])
                self.assertEqual(result, ["new-output"])
                quota.assert_called_once_with(incoming_size=len(processed))
                self.assertNotEqual(created[0].file_url, source.file_url)
                self.assertEqual(manager.get_file(created[0]).read(), processed)
                self.assertEqual(
                    hashlib.sha256(manager.get_file(source).read()).hexdigest(),
                    hashlib.sha256(before).hexdigest(),
                )
                self.assertEqual((root / "private/files/source.pdf").read_bytes(), original)

    def test_large_disk_source_is_opened_as_a_real_bounded_stream(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace

        from suite.drive.utils.files import FileManager

        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "private/files").mkdir(parents=True)
            path = root / "private/files/large.pdf"
            with path.open("wb") as file:
                file.write(b"%PDF-")
                file.truncate(20 * 1024 * 1024)
            manager = FileManager.__new__(FileManager)
            manager.s3_enabled = False
            manager.site_folder = root
            source = SimpleNamespace(file_url="/private/files/large.pdf")
            with manager.get_file(source, stream=True) as stream:
                # A disk-backed descriptor, not a fully materialized BytesIO.
                self.assertGreaterEqual(stream.fileno(), 0)
                self.assertEqual(len(stream.read(1025)), 1025)
                self.assertEqual(stream.tell(), 1025)


class TestPDFJobWorker(TestCase):
    def _run(self, failure=None, content=None):
        from types import SimpleNamespace
        from unittest.mock import patch

        from suite.drive.extensions.pdf import service

        job = SimpleNamespace(
            name="job-1",
            owner="normal@example.test",
            status="Queued",
            source_file_ids='["source"]',
            parameters="{}",
            operation="compress",
            folder="folder",
            output_name="result.pdf",
            save=Mock(),
        )
        fake = SimpleNamespace(
            session=SimpleNamespace(user="worker@example.test"),
            conf={},
            db=Mock(),
            get_doc=Mock(return_value=job),
            set_user=Mock(),
            PermissionError=PermissionError,
            _=lambda s: s,
        )
        fake.db.sql.side_effect = lambda sql: [["REPEATABLE-READ"]] if sql.startswith("SELECT") else None
        source = SimpleNamespace(name="source", file_name="fictional.pdf", file_size=1024)
        config = {
            "enabled": True,
            "url": "http://engine.example",
            "key": "not-in-job-or-errors",
            "max_bytes": 100000,
            "timeout": 30,
        }
        client = Mock()
        client.process.return_value = [pdf("FICTITIOUS OUTPUT")]
        if failure:
            client.process.side_effect = failure
        manager = Mock()
        manager.get_file.return_value = BytesIO(pdf() if content is None else content)
        self.engine = client
        with (
            patch.object(service, "frappe", fake),
            patch.object(service, "_sources", return_value=[source]),
            patch.object(service, "_target"),
            patch.object(service, "_config", return_value=config),
            patch.object(service, "Client", return_value=client),
            patch.object(service, "FileManager", return_value=manager),
            patch.object(service, "_save_outputs", return_value=["new-file-1"]) as publish,
        ):
            service.execute_job("job-1")
        return fake, job, publish, manager

    def test_worker_publishes_new_output_ids_and_preserves_actor_provenance(self):
        fake, job, _publish, manager = self._run()
        self.assertEqual(job.status, "Completed")
        self.assertEqual(json.loads(job.output_file_ids), ["new-file-1"])
        self.assertEqual(job.owner, "normal@example.test")
        self.assertTrue(manager.get_file.call_args.kwargs["stream"])
        self.assertNotIn("not-in-job-or-errors", json.dumps(job.__dict__, default=str))
        self.assertIn(
            "SET SESSION TRANSACTION ISOLATION LEVEL READ COMMITTED",
            [call.args[0] for call in fake.db.sql.call_args_list],
        )
        self.assertEqual(
            fake.db.sql.call_args.args[0], "SET SESSION TRANSACTION ISOLATION LEVEL REPEATABLE READ"
        )

    def test_unexpected_worker_failure_is_sanitized_and_does_not_publish(self):
        fake, _job, publish, _ = self._run(RuntimeError("secret upstream url?key=not-in-job-or-errors"))
        publish.assert_not_called()
        fake.db.rollback.assert_called_once()
        update = fake.db.set_value.call_args.args[2]
        self.assertEqual(update["status"], "Failed")
        self.assertNotIn("not-in-job-or-errors", update["error_message"])

    def test_actual_read_limit_stops_before_any_engine_call(self):
        fake, _job, publish, _manager = self._run(content=b"%PDF-" + b"x" * 100000)
        self.engine.process.assert_not_called()
        publish.assert_not_called()
        self.assertEqual(fake.db.set_value.call_args.args[2]["status"], "Failed")


class TestStirlingFailureBoundaries(TestCase):
    def test_health_does_not_claim_public_status_authenticates_key(self):
        session = Mock()
        session.request.side_effect = [
            response(b'{"status":"UP","version":"3.2.2"}', kind="application/json"),
            response(status=401),
        ]
        client = Client("https://engine.example", "wrong-test-key", Mock(), session=session)
        with self.assertRaisesRegex(EngineError, "authentication"):
            client.health()
        self.assertEqual(session.request.call_count, 2)

    def test_unreachable_engine_is_sanitized(self):
        session = Mock()
        session.request.side_effect = requests.ConnectionError("http://private/?key=secret")
        client = Client("https://engine.example", "secret", Mock(), session=session)
        with self.assertRaisesRegex(EngineError, "^Stirling-PDF is unavailable$"):
            client.process("compress", [], {})

    def test_expired_polling_deadline_stops_without_another_request(self):
        from unittest.mock import patch

        session = Mock()
        client = Client("https://engine.example", "", Mock(), session=session, timeout=0)
        with self.assertRaisesRegex(EngineError, "timed out"):
            client.process("compress", [], {})
        session.request.assert_not_called()

    def test_large_upload_automatically_uses_async_protocol(self):
        session = Mock()
        session.request.return_value = response(pdf())
        client = Client("https://engine.example", "", Mock(), session=session)
        client.process("compress", [("large.pdf", BytesIO(b"%PDF-" + b"0" * (8 * 1024 * 1024)))], {})
        self.assertEqual(session.request.call_args.kwargs["params"], {"async": "true"})

    def test_permission_revocation_during_polling_stops_further_network_io(self):
        check = Mock(side_effect=[None, PermissionError("revoked")])
        session = Mock()
        session.request.return_value = response(b'{"async":true,"jobId":"job-1"}', kind="application/json")
        client = Client("https://engine.example", "", check, session=session)
        with self.assertRaises(PermissionError):
            client.process("ocr", [("a.pdf", BytesIO(pdf()))], {})
        self.assertEqual(session.request.call_count, 1)

    def test_remote_result_urls_are_never_followed(self):
        session = Mock()
        session.request.side_effect = [
            response(b'{"async":true,"jobId":"job-1"}', kind="application/json"),
            response(b'{"complete":true}', kind="application/json"),
            response(
                b'{"files":[{"fileId":"file-1","url":"http://untrusted.example/secret"}]}',
                kind="application/json",
            ),
            response(pdf()),
        ]
        client = Client("https://engine.example", "", Mock(), session=session)
        client.process("split", [("a.pdf", BytesIO(pdf()))], {})
        self.assertTrue(
            all(c.args[1].startswith("https://engine.example/") for c in session.request.call_args_list)
        )

    def test_result_response_size_is_limited_while_streaming(self):
        session = Mock()
        session.request.return_value = response(b"x" * 1025)
        client = Client("https://engine.example", "", Mock(), session=session, max_bytes=1024)
        with self.assertRaisesRegex(EngineError, "size limit"):
            client.process("compress", [], {})

    def test_only_admin_configured_http_origins_are_accepted(self):
        for url in [
            "file:///private/file",
            "https://user:secret@example.test",
            "http://example.test/?key=secret",
        ]:
            with self.subTest(url=url), self.assertRaises(EngineError):
                Client(url, "", Mock())


class TestActualStirlingContract(TestCase):
    def test_namespaced_job_ids_are_encoded_as_one_path_segment(self):
        self.assertEqual(Client._id("admin:1234-5678"), "admin%3A1234-5678")
        for value in ["../escape", "..", "https://untrusted.example/key"]:
            with self.assertRaises(EngineError):
                Client._id(value)

    def test_watermark_sends_required_defaults_not_applied_by_server(self):
        _, fields = operation_request("watermark", {"text": "FICTITIOUS"})
        self.assertEqual(fields["customColor"], "#d3d3d3")
        self.assertEqual(fields["widthSpacer"], "50")
