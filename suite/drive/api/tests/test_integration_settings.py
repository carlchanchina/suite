import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from suite.drive.api import integration_settings


class Settings(dict):
    def __init__(self, **values):
        super().__init__(**values)
        self.saved = None

    def set(self, key, value):
        self[key] = value

    def save(self, **kwargs):
        self.saved = kwargs


class TestDriveIntegrationSettings(TestCase):
    def setUp(self):
        self.doc = Settings()
        self.frappe = SimpleNamespace(
            _=lambda text: text,
            PermissionError=PermissionError,
            get_single=Mock(return_value=self.doc),
        )
        self.addCleanup(patch.stopall)
        patch.object(integration_settings, "frappe", self.frappe).start()
        self.admin = patch.object(integration_settings, "is_drive_site_admin", return_value=True).start()

    def test_doctype_is_independent_single_doctype(self):
        path = (
            Path(__file__).resolve().parents[2]
            / "doctype/drive_integration_settings/drive_integration_settings.json"
        )
        data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["name"], "Drive Integration Settings")
        self.assertEqual(data["module"], "Drive")
        self.assertEqual(data["issingle"], 1)
        fieldnames = {field["fieldname"] for field in data["fields"]}
        self.assertTrue(
            {
                "onlyoffice_server_url",
                "onlyoffice_jwt_secret",
                "stirling_pdf_enabled",
                "stirling_pdf_server_url",
                "stirling_pdf_api_key",
            }
            <= fieldnames
        )

    def test_get_settings_masks_secret_and_normalizes_url(self):
        self.doc.update(
            onlyoffice_server_url="https://office.example/ ",
            onlyoffice_jwt_secret="configured-secret",
        )
        result = integration_settings.get_settings()
        self.assertEqual(result["onlyoffice_server_url"], "https://office.example")
        self.assertEqual(result["onlyoffice_jwt_secret"], integration_settings.JWT_SECRET_MASK)

    def test_get_settings_hides_unset_secret(self):
        self.doc.update(onlyoffice_server_url="", onlyoffice_jwt_secret="")
        self.assertEqual(integration_settings.get_settings()["onlyoffice_jwt_secret"], "")

    def test_save_settings_normalizes_url_and_keeps_secret_when_blank_or_masked(self):
        self.doc.update(
            onlyoffice_server_url="https://old.example",
            onlyoffice_jwt_secret="existing-secret",
        )
        for submitted in ("", integration_settings.JWT_SECRET_MASK, None):
            with self.subTest(submitted=submitted):
                self.doc["onlyoffice_jwt_secret"] = "existing-secret"
                integration_settings.save_settings(
                    onlyoffice_server_url=" https://new.example/ ",
                    onlyoffice_jwt_secret=submitted,
                )
                self.assertEqual(self.doc["onlyoffice_server_url"], "https://new.example")
                self.assertEqual(self.doc["onlyoffice_jwt_secret"], "existing-secret")
                self.assertEqual(self.doc.saved, {"ignore_permissions": True})

    def test_save_settings_updates_secret_when_new_value_supplied(self):
        integration_settings.save_settings(
            onlyoffice_server_url="https://new.example",
            onlyoffice_jwt_secret="new-secret",
        )
        self.assertEqual(self.doc["onlyoffice_jwt_secret"], "new-secret")

    def test_admin_required(self):
        self.admin.return_value = False
        with self.assertRaises(PermissionError):
            integration_settings.get_settings()
        with self.assertRaises(PermissionError):
            integration_settings.save_settings(onlyoffice_server_url="https://office.example")