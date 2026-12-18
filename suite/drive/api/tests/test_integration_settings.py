import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, call, patch

from suite.drive.api import integration_settings
from suite.drive.patches import migrate_integration_settings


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


class FakeMigrationDB:
    def __init__(self, old_values, current):
        self.old_values = old_values
        self.current = current
        self.writes = []

    def sql(self, query, params):
        if "field IN %s" in query:
            fields = params[1]
            return [(field, value) for field, value in self.old_values.items() if field in fields]
        field = params[1]
        return [(self.old_values[field],)] if field in self.old_values else []

    def get_single_value(self, doctype, field):
        return self.current.get(field)

    def set_single_value(self, doctype, field, value, update_modified=True):
        self.current[field] = value
        self.writes.append((field, value, update_modified))


class TestMigrateIntegrationSettings(TestCase):
    def run_migration(self, old_values, current, new_passwords=None, old_passwords=None):
        self.db = FakeMigrationDB(old_values, current)

        def decrypt(doctype, name, fieldname, raise_exception=False):
            if doctype == migrate_integration_settings.NEW_DOCTYPE:
                return (new_passwords or {}).get(fieldname)
            return (old_passwords or {}).get(fieldname)

        with (
            patch.object(
                migrate_integration_settings,
                "frappe",
                SimpleNamespace(db=self.db),
            ),
            patch.object(
                migrate_integration_settings,
                "get_decrypted_password",
                side_effect=decrypt,
            ),
            patch.object(migrate_integration_settings, "set_encrypted_password") as store_password,
        ):
            migrate_integration_settings.execute()
        return store_password

    def test_copies_legacy_values_and_writes_password_masks(self):
        current = {
            "onlyoffice_server_url": "",
            "stirling_pdf_enabled": 0,
            "stirling_pdf_server_url": "",
            "onlyoffice_jwt_secret": None,
            "stirling_pdf_api_key": None,
        }
        store_password = self.run_migration(
            old_values={
                "onlyoffice_server_url": "http://office.old:8086",
                "stirling_pdf_enabled": "1",
                "stirling_pdf_server_url": "http://pdf.old:8081/",
            },
            current=current,
            old_passwords={
                "onlyoffice_jwt_secret": "jwt-secret",
                "stirling_pdf_api_key": "stirling-key",
            },
        )
        self.assertEqual(current["onlyoffice_server_url"], "http://office.old:8086")
        self.assertEqual(current["stirling_pdf_enabled"], 1)
        self.assertEqual(current["stirling_pdf_server_url"], "http://pdf.old:8081/")
        self.assertEqual(current["onlyoffice_jwt_secret"], "*" * len("jwt-secret"))
        self.assertEqual(current["stirling_pdf_api_key"], "*" * len("stirling-key"))
        self.assertEqual(
            store_password.call_args_list,
            [
                call(
                    migrate_integration_settings.NEW_DOCTYPE,
                    migrate_integration_settings.NEW_DOCTYPE,
                    "jwt-secret",
                    "onlyoffice_jwt_secret",
                ),
                call(
                    migrate_integration_settings.NEW_DOCTYPE,
                    migrate_integration_settings.NEW_DOCTYPE,
                    "stirling-key",
                    "stirling_pdf_api_key",
                ),
            ],
        )

    def test_preserves_new_values_and_repairs_missing_mask(self):
        current = {
            "onlyoffice_server_url": "http://office.new:8086",
            "stirling_pdf_enabled": 1,
            "stirling_pdf_server_url": "http://pdf.new:8081/",
            "onlyoffice_jwt_secret": None,
            "stirling_pdf_api_key": "****",
        }
        store_password = self.run_migration(
            old_values={
                "onlyoffice_server_url": "http://office.old:8086",
                "stirling_pdf_enabled": "0",
                "stirling_pdf_server_url": "http://pdf.old:8081/",
            },
            current=current,
            new_passwords={
                "onlyoffice_jwt_secret": "existing-jwt",
                "stirling_pdf_api_key": "existing-key",
            },
            old_passwords={
                "onlyoffice_jwt_secret": "stale-jwt",
                "stirling_pdf_api_key": "stale-key",
            },
        )
        self.assertEqual(current["onlyoffice_server_url"], "http://office.new:8086")
        self.assertEqual(current["stirling_pdf_enabled"], 1)
        self.assertEqual(current["stirling_pdf_server_url"], "http://pdf.new:8081/")
        self.assertEqual(current["onlyoffice_jwt_secret"], "*" * len("existing-jwt"))
        self.assertEqual(current["stirling_pdf_api_key"], "****")
        store_password.assert_not_called()

    def test_does_not_enable_from_legacy_zero_and_uses_raw_password_fallback(self):
        current = {
            "onlyoffice_server_url": "",
            "stirling_pdf_enabled": 0,
            "stirling_pdf_server_url": "",
            "onlyoffice_jwt_secret": None,
            "stirling_pdf_api_key": None,
        }
        store_password = self.run_migration(
            old_values={
                "stirling_pdf_enabled": "0",
                "stirling_pdf_api_key": "raw-legacy-key",
            },
            current=current,
        )
        self.assertEqual(current["stirling_pdf_enabled"], 0)
        self.assertEqual(current["stirling_pdf_api_key"], "*" * len("raw-legacy-key"))
        store_password.assert_called_once_with(
            migrate_integration_settings.NEW_DOCTYPE,
            migrate_integration_settings.NEW_DOCTYPE,
            "raw-legacy-key",
            "stirling_pdf_api_key",
        )
