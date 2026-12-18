import json
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from zipfile import ZipFile

import jwt
from werkzeug.wrappers import Request

from suite.drive.extensions.office import onlyoffice

SECRET = "onlyoffice-unit-test-secret-at-least-32-bytes"


class Row(dict):
    __getattr__ = dict.get


class TestOnlyOffice(TestCase):
    def setUp(self):
        self.file = Row(
            name="file-1",
            file_name="budget.xlsx",
            file_type="Spreadsheet",
            file_url="/private/files/budget.xlsx",
            mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            is_private=1,
            status="Active",
            modified="2026-10-28 12:00:00",
            content_hash="hash",
            content_doctype=None,
        )
        self.frappe = SimpleNamespace(
            session=SimpleNamespace(user="editor@example.com"),
            conf={},
            local=SimpleNamespace(lang="zh"),
            utils=SimpleNamespace(get_url=lambda: "https://drive.example"),
            get_value=Mock(return_value="Editor"),
            db=Mock(),
            cache=Mock(),
            PermissionError=PermissionError,
            ValidationError=ValueError,
            DoesNotExistError=LookupError,
            throw=lambda message, exc=ValueError: (_ for _ in ()).throw(exc(message)),
        )
        self.frappe.db.get_value.return_value = 1
        self.frappe.db.exists.return_value = False
        self.frappe.cache.get_value.return_value = None
        self.addCleanup(patch.stopall)
        patch.object(onlyoffice, "frappe", self.frappe).start()
        patch.object(onlyoffice, "_settings", return_value=("https://office.example", SECRET)).start()
        self.permission = patch.object(onlyoffice, "user_has_permission", return_value=True).start()

    def session_token(self, **updates):
        claims = {
            "purpose": "onlyoffice-session",
            "file": "file-1",
            "user": "editor@example.com",
            "key": "office-key",
            "write": True,
            "revision": "2026-10-28 12:00:00",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            **updates,
        }
        return jwt.encode(claims, SECRET, algorithm="HS256")

    def test_config_uses_sdk_document_type_and_actual_extension(self):
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        result = onlyoffice.get_config("file-1")["config"]
        self.assertEqual(result["type"], "desktop")
        self.assertEqual(result["documentType"], "cell")
        self.assertEqual(result["document"]["fileType"], "xlsx")
        self.assertIn("access_token=session-token", result["editorConfig"]["callbackUrl"])

    def test_mobile_editor_type_is_included_in_signed_configuration(self):
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        result = onlyoffice.get_config("file-1", editor_type="mobile")["config"]
        self.assertEqual(result["type"], "mobile")
        signed = jwt.decode(result["token"], SECRET, algorithms=["HS256"])
        self.assertEqual(signed["type"], "mobile")
        self.assertEqual(signed["editorConfig"]["mode"], "edit")

    def test_invalid_editor_type_is_rejected(self):
        with self.assertRaises(ValueError):
            onlyoffice.get_config("file-1", editor_type="embedded")

    def test_legacy_xls_keeps_real_extension_and_is_view_only(self):
        self.file["file_name"] = "budget.xls"
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        result = onlyoffice.get_config("file-1")["config"]
        self.assertEqual(result["document"]["fileType"], "xls")
        self.assertEqual(result["editorConfig"]["mode"], "view")

    def test_native_documents_cannot_be_opened_as_office_blobs(self):
        self.file["content_doctype"] = "Writer Document"
        self.frappe.get_value.return_value = self.file
        with self.assertRaises((LookupError, ValueError)):
            onlyoffice._get_office_file("file-1")

    def test_session_token_is_scoped_to_file(self):
        with self.assertRaises(PermissionError):
            onlyoffice._validate_token("other-file", self.session_token())

    def test_session_token_requires_session_purpose(self):
        with self.assertRaises(PermissionError):
            onlyoffice._validate_token("file-1", self.session_token(purpose="editor-config"))

    def test_expired_session_is_rejected(self):
        with self.assertRaises(PermissionError):
            onlyoffice._validate_token("file-1", self.session_token(exp=1))

    def test_callback_rejects_invalid_signature(self):
        self.frappe.request = Request.from_values(
            method="POST",
            json={
                "token": jwt.encode(
                    {"key": "office-key"}, "wrong-office-secret-at-least-32-bytes", algorithm="HS256"
                )
            },
        )
        with self.assertRaises(PermissionError):
            onlyoffice._callback_payload({"key": "office-key"})

    def test_callback_uses_signed_fields_not_unsigned_body(self):
        signed = {"key": "office-key", "status": 2, "url": "https://office.example/cache/saved.xlsx"}
        self.frappe.request = Request.from_values(
            method="POST",
            json={"token": jwt.encode(signed, SECRET, algorithm="HS256"), "url": "http://attacker.invalid/"},
        )
        self.assertEqual(onlyoffice._callback_payload({"key": "office-key"}), signed)

    def test_callback_rejects_another_document_key(self):
        self.frappe.request = Request.from_values(
            method="POST",
            json={"token": jwt.encode({"key": "other-key", "status": 2}, SECRET, algorithm="HS256")},
        )
        with self.assertRaises(PermissionError):
            onlyoffice._callback_payload({"key": "office-key"})

    def test_download_url_must_match_configured_origin(self):
        for url in [
            "https://attacker.invalid/a",
            "http://office.example/a",
            "https://office.example:8443/a",
            "https://user:pass@office.example/a",
            "file:///etc/passwd",
        ]:
            with self.subTest(url=url), self.assertRaises(ValueError):
                onlyoffice._validate_download_url(url)
        onlyoffice._validate_download_url("https://office.example/cache/saved.xlsx")

    def test_read_permission_is_checked_again_for_download(self):
        self.permission.return_value = False
        with self.assertRaises(PermissionError):
            onlyoffice.read_file("file-1", self.session_token())

    def test_readonly_close_callback_returns_raw_success_without_write(self):
        self.frappe.request = Request.from_values(method="POST")
        patch.object(onlyoffice, "_callback_payload", return_value={"key": "office-key", "status": 4}).start()
        self.permission.return_value = False
        response = onlyoffice.save_document("file-1", self.session_token(write=False))
        self.assertEqual(json.loads(response.get_data()), {"error": 0})
        self.assertEqual(response.mimetype, "application/json")

    def test_readonly_session_cannot_save(self):
        self.frappe.request = Request.from_values(method="POST")
        patch.object(onlyoffice, "_callback_payload", return_value={"key": "office-key", "status": 2}).start()
        with self.assertRaises(PermissionError):
            onlyoffice.save_document("file-1", self.session_token(write=False))

    def test_slow_callback_keeps_revision_captured_before_download(self):
        data = BytesIO()
        with ZipFile(data, "w") as archive:
            archive.writestr("xl/workbook.xml", "<workbook/>")
        revision = ["original-revision"]
        self.frappe.cache.get_value.side_effect = lambda key: revision[0]
        self.frappe.conf = {}
        response = Mock(status_code=200)

        def chunks(size):
            revision[0] = "newer-save-committed-during-download"
            yield data.getvalue()

        response.iter_content.side_effect = chunks
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "private" / "files").mkdir(parents=True)
            patch.object(onlyoffice, "FileManager", return_value=SimpleNamespace(site_folder=root)).start()
            patch.object(onlyoffice.requests, "get", return_value=nullcontext(response)).start()
            write = patch.object(onlyoffice, "_write_back", return_value="saved-revision").start()
            onlyoffice._download_and_save(
                self.file,
                {"key": "office-key", "user": "editor@example.com", "revision": "initial"},
                "https://office.example/cache/1.xlsx",
            )
            self.assertEqual(write.call_args.args[3], "original-revision")
            self.frappe.cache.set_value.assert_not_called()
            self.frappe.db.after_commit.add.assert_called_once()

    def test_download_rejects_redirects_without_writing(self):
        self.frappe.conf = {}
        response = Mock(status_code=302)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "private" / "files").mkdir(parents=True)
            patch.object(onlyoffice, "FileManager", return_value=SimpleNamespace(site_folder=root)).start()
            request = patch.object(onlyoffice.requests, "get", return_value=nullcontext(response)).start()
            write = patch.object(onlyoffice, "_write_back").start()
            with self.assertRaises(ValueError):
                onlyoffice._download_and_save(
                    self.file,
                    {"key": "office-key", "revision": "initial"},
                    "https://office.example/cache/1.xlsx",
                )
            self.assertFalse(request.call_args.kwargs["allow_redirects"])
            write.assert_not_called()

    def test_write_back_delegates_to_transactional_storage(self):
        with patch("suite.drive.webdav.put.overwrite_file", return_value="new-revision") as write:
            result = onlyoffice._write_back(
                "file-1", Path("/tmp/test.xlsx"), "editor@example.com", "old-revision"
            )
        self.assertEqual(result, "new-revision")
        write.assert_called_once_with(
            "file-1",
            Path("/tmp/test.xlsx"),
            actor="editor@example.com",
            expected_modified="old-revision",
            source="ONLYOFFICE",
        )

    def test_uploaded_docx_can_be_downloaded_for_office_fallback(self):
        from suite.drive.api import files

        self.file.update(file_name="contract.docx", file_type="Document")
        self.frappe.get_value.return_value = self.file
        with (
            patch.object(files, "frappe", self.frappe),
            patch.object(files, "user_has_permission", return_value=True),
            patch.object(files, "get_file_internal", return_value=b"office-bytes"),
        ):
            self.assertEqual(files.get_file_content("file-1"), b"office-bytes")

    def test_forward_only_storage_stream_is_buffered_for_download(self):
        """Object storage returns forward-only bodies; send_file needs tell/seek."""

        class ForwardOnly:
            def __init__(self, data):
                self._data = data

            def seekable(self):
                return False

            def read(self, *args):
                return self._data

        served = {}

        def fake_send_file(stream, **kwargs):
            served["stream"] = stream
            served["kwargs"] = kwargs
            return "response"

        self.frappe.request = SimpleNamespace(environ={"REQUEST_METHOD": "GET"})
        with (
            patch.object(onlyoffice, "_validate_token", return_value={"user": "editor@example.com"}),
            patch.object(onlyoffice, "_get_office_file", return_value=self.file),
            patch.object(
                onlyoffice,
                "FileManager",
                return_value=SimpleNamespace(get_file=lambda file: ForwardOnly(b"office-bytes")),
            ),
            patch.object(onlyoffice, "send_file", side_effect=fake_send_file),
        ):
            self.assertEqual(onlyoffice.read_file("file-1", "token"), "response")

        stream = served["stream"]
        self.assertTrue(stream.seekable())
        self.assertEqual(stream.read(), b"office-bytes")
        self.assertTrue(served["kwargs"]["conditional"])

    def test_native_writer_stays_blocked_from_binary_download(self):
        from suite.drive.api import files

        self.file.update(file_name="contract.docx", file_type="Document", content_doctype="Writer Document")
        self.frappe.get_value.return_value = self.file
        with (
            patch.object(files, "frappe", self.frappe),
            patch.object(files, "user_has_permission", return_value=True),
        ):
            with self.assertRaises(LookupError):
                files.get_file_content("file-1")

    def test_server_signed_download_is_scoped_and_recognized_by_frappe(self):
        from urllib.parse import urlencode

        token = self.session_token()
        query = urlencode({"entity_name": "file-1", "access_token": token})
        url = f"https://drive.example/api/method/suite.drive.api.onlyoffice.read_file?{query}"
        server_token = jwt.encode({"url": url}, SECRET, algorithm="HS256")
        self.frappe.request = Request.from_values(
            path="/api/method/suite.drive.api.onlyoffice.read_file",
            query_string=query,
            headers={"Authorization": f"Bearer {server_token}"},
        )
        arguments = {"entity_name": "file-1", "access_token": token}
        self.frappe.local.form_dict = arguments

        def set_user(user):
            self.frappe.session.user = user
            self.frappe.local.form_dict = {}

        self.frappe.set_user = Mock(side_effect=set_user)
        onlyoffice.authenticate_callback()
        self.frappe.set_user.assert_called_once_with("editor@example.com")
        self.assertIs(self.frappe.local.form_dict, arguments)

    def test_signed_download_rejects_mismatched_scope(self):
        from urllib.parse import urlencode

        token = self.session_token()
        query = urlencode({"entity_name": "file-1", "access_token": token})
        self.frappe.local.form_dict = {}
        self.frappe.set_user = Mock()
        for path, entity, access in [
            ("/api/method/frappe.client.get", "file-1", token),
            ("/api/method/suite.drive.api.onlyoffice.read_file", "other-file", token),
            ("/api/method/suite.drive.api.onlyoffice.read_file", "file-1", "other-token"),
        ]:
            signed_url = (
                "https://drive.example"
                + path
                + "?"
                + urlencode({"entity_name": entity, "access_token": access})
            )
            signed = jwt.encode({"url": signed_url}, SECRET, algorithm="HS256")
            self.frappe.request = Request.from_values(
                path="/api/method/suite.drive.api.onlyoffice.read_file",
                query_string=query,
                headers={"Authorization": f"Bearer {signed}"},
            )
            with self.subTest(path=path, entity=entity), self.assertRaises(PermissionError):
                onlyoffice.authenticate_callback()
        self.frappe.set_user.assert_not_called()

    def test_ordinary_api_does_not_accept_office_authentication(self):
        self.frappe.request = Request.from_values(
            path="/api/method/frappe.client.get", headers={"Authorization": "Bearer anything"}
        )
        self.frappe.set_user = Mock()
        onlyoffice.authenticate_callback()
        self.frappe.set_user.assert_not_called()

    def test_disabled_session_owner_is_rejected(self):
        self.frappe.db.get_value.return_value = 0
        with self.assertRaises(PermissionError):
            onlyoffice._validate_token("file-1", self.session_token())

    def test_internal_base_url_only_changes_service_urls(self):
        self.frappe.conf["onlyoffice_internal_base_url"] = "http://frappe.internal:8000"
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        response = onlyoffice.get_config("file-1")
        self.assertEqual(response["serverUrl"], "https://office.example")
        self.assertTrue(response["config"]["document"]["url"].startswith("http://frappe.internal:8000/"))
        self.assertTrue(
            response["config"]["editorConfig"]["callbackUrl"].startswith("http://frappe.internal:8000/")
        )

    def test_json_callback_reads_scope_from_query_not_rpc_arguments(self):
        from urllib.parse import urlencode

        access = self.session_token(write=False)
        signed = jwt.encode({"key": "office-key", "status": 4}, SECRET, algorithm="HS256")
        self.frappe.request = Request.from_values(
            method="POST",
            query_string=urlencode({"entity_name": "file-1", "access_token": access}),
            json={"token": signed},
        )
        response = onlyoffice.save_document()
        self.assertEqual(json.loads(response.get_data()), {"error": 0})

    def test_shared_private_blob_uses_editable_isolated_writes(self):
        self.frappe.db.exists.return_value = True
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        result = onlyoffice.get_config("file-1")["config"]
        self.assertTrue(result["document"]["permissions"]["edit"])
        self.assertEqual(result["editorConfig"]["mode"], "edit")

    def test_office_disk_generation_preserves_late_shared_reference(self):
        from suite.drive.webdav import put

        with TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "private" / "files").mkdir(parents=True)
            original = root / "private" / "files" / "original.docx"
            original.write_bytes(b"original-shared-content")
            scratch = root / "edited.docx"
            scratch.write_bytes(b"edited-office-content")
            manager = SimpleNamespace(
                s3_enabled=True, site_folder=root, get_local_path=lambda url: root / url.lstrip("/")
            )
            doc = Row(name="file-1", file_url="/private/files/original.docx", file_name="report.docx")
            self.frappe.generate_hash = lambda length: "new-generation"
            with patch.object(put, "frappe", self.frappe):
                new_url = put._stage_blob_swap(manager, doc, scratch, None, keep_original=True)
            late_reference = original
            self.assertEqual(late_reference.read_bytes(), b"original-shared-content")
            new_path = manager.get_local_path(new_url)
            self.assertNotEqual(new_path, original)
            self.assertEqual(new_path.read_bytes(), b"edited-office-content")
            self.frappe.db.after_rollback.add.call_args.args[0]()
            self.assertFalse(new_path.exists())
            self.assertEqual(original.read_bytes(), b"original-shared-content")

    def test_office_s3_generation_does_not_reap_shared_old_key(self):
        from suite.drive.webdav import put

        manager = SimpleNamespace(s3_enabled=True)
        doc = Row(name="file-1", file_url="/api/method/suite.drive.api.s3.fetch?path=/old-key")
        with patch.object(put, "_stage_s3_generation", return_value="new-key") as stage:
            put._stage_blob_swap(manager, doc, Path("/tmp/edited.xlsx"), None, keep_original=True)
        self.assertIsNone(stage.call_args.kwargs["replaces"])

    def test_field_bound_attachment_is_view_only(self):
        self.file["attached_to_field"] = "report_file"
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        self.assertEqual(onlyoffice.get_config("file-1")["config"]["editorConfig"]["mode"], "view")

    def test_public_attachment_is_view_only(self):
        self.file["is_private"] = 0
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        self.assertEqual(onlyoffice.get_config("file-1")["config"]["editorConfig"]["mode"], "view")

    def test_save_button_requests_immediate_writeback(self):
        patch.object(onlyoffice, "_get_office_file", return_value=self.file).start()
        patch.object(onlyoffice, "_mint_token", return_value="session-token").start()
        config = onlyoffice.get_config("file-1")["config"]
        self.assertTrue(config["editorConfig"]["customization"].get("forcesave"))
