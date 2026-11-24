# Copyright (c) 2026, Suite contributors
# See license.txt

"""Pure tests for the allowlisted source adapter.

These run without frappe installed: `suite.document_studio.sources` is
imported once against a minimal `frappe` stub, which the tests then patch
per test. Integration coverage against a real site lives in
test_generation.py and needs the bench.
"""

import importlib
import sys
import types
from datetime import datetime
from types import SimpleNamespace

import pytest


def _make_fake_frappe():
    fake = types.ModuleType("frappe")

    class ValidationError(Exception):
        pass

    class PermissionError(ValidationError):
        pass

    class DoesNotExistError(ValidationError):
        pass

    fake.ValidationError = ValidationError
    fake.PermissionError = PermissionError
    fake.DoesNotExistError = DoesNotExistError
    fake._ = lambda msg: msg

    def throw(msg, exc=None):
        raise (exc or ValidationError)(msg)

    fake.throw = throw
    return fake


def _load_sources():
    """Import sources.py against the frappe stub without leaking it.

    The stub is swapped in only for the import; `sys.modules` is restored
    afterwards so other test modules (e.g. on the bench) still see real
    frappe. The returned module keeps its reference to the stub.
    """
    fake = _make_fake_frappe()
    saved_frappe = sys.modules.pop("frappe", None)
    saved_sources = sys.modules.pop("suite.document_studio.sources", None)
    sys.modules["frappe"] = fake
    try:
        module = importlib.import_module("suite.document_studio.sources")
    finally:
        sys.modules.pop("frappe", None)
        if saved_frappe is not None:
            sys.modules["frappe"] = saved_frappe
        if saved_sources is not None:
            sys.modules["suite.document_studio.sources"] = saved_sources
    return module, fake


sources, fake_frappe = _load_sources()


class FakeField:
    def __init__(self, fieldname, fieldtype="Data", label=None, hidden=0, permlevel=0, options=None):
        self.fieldname = fieldname
        self.fieldtype = fieldtype
        self.label = label
        self.hidden = hidden
        self.permlevel = permlevel
        self.options = options


class FakePerm:
    def __init__(self, role, read=1, permlevel=0):
        self.role = role
        self.read = read
        self.permlevel = permlevel

    def get(self, key, default=None):
        return getattr(self, key, default)


class FakeMeta:
    def __init__(self, fields, permissions=(), title_field=None, show_title_field_in_link=0):
        self.fields = fields
        self.permissions = list(permissions)
        self.title_field = title_field
        self.show_title_field_in_link = show_title_field_in_link


class FakeDoc:
    def __init__(self, values=None, modified="2026-11-16 10:00:00.000000", readable_permlevels=(0,)):
        self.values = dict(values or {})
        self.modified = modified
        self.readable_permlevels = set(readable_permlevels)
        self.permission_checks = []

    def has_permission(self, permtype="read", **kwargs):
        self.permission_checks.append((permtype, kwargs))
        return kwargs.get("permlevel", 0) in self.readable_permlevels

    def has_permlevel_access_to(self, fieldname, df=None, permission_type="read"):
        return ((df.permlevel if df else 0) or 0) in self.readable_permlevels

    def get(self, fieldname):
        return self.values.get(fieldname)


@pytest.fixture
def stub(monkeypatch):
    """Default optimistic stubs; individual tests override what they probe."""
    monkeypatch.setattr(fake_frappe, "has_permission", lambda *args, **kwargs: True, raising=False)
    monkeypatch.setattr(
        fake_frappe,
        "get_roles",
        lambda user=None: ["Suite User"],
        raising=False,
    )
    monkeypatch.setattr(
        fake_frappe,
        "db",
        SimpleNamespace(exists=lambda doctype, name=None: True),
        raising=False,
    )
    monkeypatch.setattr(fake_frappe, "get_meta", lambda doctype: FakeMeta([]), raising=False)
    monkeypatch.setattr(fake_frappe, "get_doc", lambda doctype, name: FakeDoc(), raising=False)
    return fake_frappe


class TestAllowlist:
    def test_disallowed_doctype_is_rejected_even_with_permission(self, stub):
        with pytest.raises(stub.PermissionError, match="allowlist"):
            sources.get_source_fields("Lead")
        with pytest.raises(stub.PermissionError, match="allowlist"):
            sources.build_snapshot("Lead", "LEAD-1", "2026-11-16 10:00:00.000000")

    def test_allowed_doctypes_pass_the_allowlist(self, stub):
        for doctype in sources.ALLOWED_SOURCE_DOCTYPES:
            assert sources.get_source_fields(doctype) == []

    def test_allowlist_covers_exactly_the_quotation_sources(self):
        assert sources.ALLOWED_SOURCE_DOCTYPES == (
            "Customer",
            "Quotation",
            "Quotation Item",
            "Test Request",
        )

    def test_test_request_traverses_only_its_own_child_tables(self):
        assert sources.ALLOWED_CHILD_TABLES["Test Request"] == (
            "Test Request Item",
            "Test Request Sample",
        )
        # A commission form is a source in its own right, never a child table
        # of another document.
        children = {
            child for kids in sources.ALLOWED_CHILD_TABLES.values() for child in kids
        }
        assert "Test Request" not in children


class TestSourceAvailability:
    def test_missing_doctype_is_source_unavailable(self, stub, monkeypatch):
        monkeypatch.setattr(
            stub.db, "exists", lambda doctype, name=None: not (doctype == "DocType" and name == "Customer")
        )
        with pytest.raises(sources.SourceUnavailableError, match="unavailable") as excinfo:
            sources.get_source_fields("Customer")
        assert isinstance(excinfo.value, stub.ValidationError)
        assert "ERPNext" in str(excinfo.value)

    def test_missing_record_is_source_unavailable(self, stub, monkeypatch):
        monkeypatch.setattr(
            stub.db, "exists", lambda doctype, name=None: not (doctype == "Customer" and name == "CUST-404")
        )
        with pytest.raises(sources.SourceUnavailableError, match="does not exist"):
            sources.build_snapshot("Customer", "CUST-404", "2026-11-16 10:00:00.000000")


class TestGetSourceFields:
    def test_denies_user_without_doctype_read_permission(self, stub, monkeypatch):
        monkeypatch.setattr(stub, "has_permission", lambda *args, **kwargs: False)
        with pytest.raises(stub.PermissionError, match="No permission"):
            sources.get_source_fields("Quotation")

    def test_excludes_hidden_table_and_layout_fields(self, stub, monkeypatch):
        monkeypatch.setattr(
            stub,
            "get_meta",
            lambda doctype: FakeMeta(
                [
                    FakeField("customer_name", label="Customer Name"),
                    FakeField("internal_notes", hidden=1),
                    FakeField("items", fieldtype="Table"),
                    FakeField("tags", fieldtype="Table MultiSelect"),
                    FakeField("address_block", fieldtype="HTML"),
                    FakeField("spacer", fieldtype="Section Break"),
                ]
            ),
        )
        fields = sources.get_source_fields("Customer")
        assert [field["fieldname"] for field in fields] == ["customer_name"]
        assert fields[0]["label"] == "Customer Name"
        assert fields[0]["fieldtype"] == "Data"

    def test_respects_permlevel_read_access(self, stub, monkeypatch):
        monkeypatch.setattr(
            stub,
            "get_meta",
            lambda doctype: FakeMeta(
                [
                    FakeField("customer_name"),
                    FakeField("internal_notes", permlevel=2),
                    FakeField("audit_trail", permlevel=3),
                ],
                permissions=[
                    FakePerm("Suite User", read=1, permlevel=0),
                    FakePerm("Suite User", read=1, permlevel=2),
                ],
            ),
        )
        fields = sources.get_source_fields("Customer")
        assert [field["fieldname"] for field in fields] == ["customer_name", "internal_notes"]
        assert fields[1]["permlevel"] == 2


class TestBuildSnapshot:
    def test_denies_user_without_record_read_permission(self, stub, monkeypatch):
        doc = FakeDoc(readable_permlevels=())
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        with pytest.raises(stub.PermissionError, match="No permission"):
            sources.build_snapshot("Quotation", "QTN-1", doc.modified)
        assert doc.permission_checks == [("read", {})]  # record read was checked first

    def test_rejects_stale_modified(self, stub, monkeypatch):
        doc = FakeDoc(modified="2026-11-16 10:00:00.000000")
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        with pytest.raises(sources.StaleSourceRecordError, match="changed") as excinfo:
            sources.build_snapshot("Quotation", "QTN-1", "2026-11-15 09:00:00.000000")
        assert isinstance(excinfo.value, stub.ValidationError)
        assert "2026-11-15 09:00:00.000000" in str(excinfo.value)
        # the record read happened before the staleness check, but no values were read
        assert doc.permission_checks == [("read", {})]

    def test_accepts_exact_modified_and_reads_values(self, stub, monkeypatch):
        doc = FakeDoc(
            values={
                "customer_name": "Alice <Accounts>",
                "hidden_note": "secret",
                "level2_note": "leaked",
                "creation": datetime(2026, 11, 16, 10, 0, 0),
            },
            modified="2026-11-16 10:00:00.000000",
        )
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        monkeypatch.setattr(
            stub,
            "get_meta",
            lambda doctype: FakeMeta(
                [
                    FakeField("customer_name"),
                    FakeField("hidden_note", hidden=1),
                    FakeField("items", fieldtype="Table"),
                    FakeField("level2_note", permlevel=2),
                ]
            ),
        )
        snapshot = sources.build_snapshot("Customer", "CUST-1", "2026-11-16 10:00:00.000000")

        assert snapshot["customer_name"] == "Alice <Accounts>"
        assert snapshot["creation"] == "2026-11-16T10:00:00"
        # standard columns are part of the snapshot; missing values canonicalize to ""
        assert snapshot["name"] == ""
        assert "hidden_note" not in snapshot
        assert "level2_note" not in snapshot  # permlevel 2, fake doc grants none
        assert "items" not in snapshot  # child tables are not snapshotted

    def test_snapshot_digest_is_deterministic_and_order_independent(self):
        first = sources.snapshot_digest({"a": 1, "b": "x"})
        second = sources.snapshot_digest({"b": "x", "a": 1})
        assert first == second
        assert len(first) == 64
        assert first != sources.snapshot_digest({"a": 2, "b": "x"})


class TestLinkTitles:
    """A Link prints the title its target opts into, and keeps the id otherwise."""

    def _meta(self, title="object_name", show=1):
        return FakeMeta([], title_field=title, show_title_field_in_link=show)

    def test_title_is_used_only_when_the_target_opts_in(self, stub, monkeypatch):
        monkeypatch.setattr(stub, "get_meta", lambda doctype: self._meta(show=1))
        assert sources._link_title_field("Test Object") == "object_name"

        monkeypatch.setattr(stub, "get_meta", lambda doctype: self._meta(show=0))
        # Quotation does not opt in, so a source reference keeps printing
        # SAL-QTN-… instead of the customer name.
        assert sources._link_title_field("Quotation") is None

    def test_target_without_title_field_falls_back_to_the_id(self, stub, monkeypatch):
        monkeypatch.setattr(stub, "get_meta", lambda doctype: self._meta(title=None, show=1))
        assert sources._link_title_field("Test Object") is None

    def test_missing_target_doctype_does_not_break_the_snapshot(self, stub, monkeypatch):
        def boom(doctype):
            raise Exception("no such doctype")

        monkeypatch.setattr(stub, "get_meta", boom)
        assert sources._link_title_field("Lead") is None

    def test_snapshot_keeps_the_id_and_adds_the_title(self, stub, monkeypatch):
        doc = FakeDoc(values={"test_object": "TOBJ-0007"}, modified="2026-11-16 10:00:00.000000")
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        monkeypatch.setattr(
            stub,
            "get_meta",
            lambda doctype: FakeMeta(
                [FakeField("test_object", fieldtype="Link", options="Test Object")],
                title_field="object_name",
                show_title_field_in_link=1,
            ),
        )
        monkeypatch.setattr(
            stub,
            "get_all",
            lambda *args, **kwargs: [{"name": "TOBJ-0007", "object_name": "发动机缸体"}],
            raising=False,
        )

        snapshot = sources.build_snapshot("Test Request", "REQ-1", "2026-11-16 10:00:00.000000")

        assert snapshot["test_object"] == "TOBJ-0007"
        assert snapshot["test_object__display"] == "发动机缸体"

    def test_unreadable_link_target_leaves_the_id_alone(self, stub, monkeypatch):
        doc = FakeDoc(values={"test_object": "TOBJ-0099"}, modified="2026-11-16 10:00:00.000000")
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        monkeypatch.setattr(
            stub,
            "get_meta",
            lambda doctype: FakeMeta(
                [FakeField("test_object", fieldtype="Link", options="Test Object")],
                title_field="object_name",
                show_title_field_in_link=1,
            ),
        )
        # get_all returns nothing when the caller cannot read the target row.
        monkeypatch.setattr(stub, "get_all", lambda *args, **kwargs: [], raising=False)

        snapshot = sources.build_snapshot("Test Request", "REQ-1", "2026-11-16 10:00:00.000000")

        assert snapshot["test_object"] == "TOBJ-0099"
        assert "test_object__display" not in snapshot

    def test_rows_resolve_in_one_query_per_doctype(self, stub, monkeypatch):
        calls = []

        def fake_get_all(doctype, **kwargs):
            ids = list(kwargs["filters"]["name"][1])
            calls.append((doctype, ids))
            return [{"name": name, "object_name": f"对象{name}"} for name in ids]

        monkeypatch.setattr(stub, "get_all", fake_get_all, raising=False)
        monkeypatch.setattr(stub, "get_meta", lambda doctype: self._meta())
        df = FakeField("test_object", fieldtype="Link", options="Test Object")

        resolved = sources._resolve_link_titles(
            [
                ("test_object", df, "TOBJ-1"),
                ("test_object", df, "TOBJ-2"),
                ("test_object", df, "TOBJ-1"),
            ]
        )

        assert len(calls) == 1, "a repeated id must not issue a second query"
        assert sorted(calls[0][1]) == ["TOBJ-1", "TOBJ-2"]
        assert resolved[("test_object", "TOBJ-1")] == "对象TOBJ-1"
        assert resolved[("test_object", "TOBJ-2")] == "对象TOBJ-2"

    def test_digest_ignores_resolved_titles(self):
        # Renaming a test object must not change the digest of a commission
        # form that never itself changed.
        base = {"name": "REQ-1", "test_object": "TOBJ-1"}
        assert sources.snapshot_digest({**base, "test_object__display": "旧名"}) == sources.snapshot_digest(
            {**base, "test_object__display": "新名"}
        )
        assert sources.snapshot_digest({**base, "test_object__display": "旧名"}) == sources.snapshot_digest(base)


class TestStudioSourceChoices:
    def test_quotation_search_preserves_customer_filter_and_returns_revision(self, stub, monkeypatch):
        captured = {}

        def record_get_list(doctype, **kwargs):
            captured.update(doctype=doctype, **kwargs)
            return []

        monkeypatch.setattr(stub, "get_list", record_get_list, raising=False)
        monkeypatch.setattr(
            sources,
            "get_source_fields",
            lambda doctype: [
                {"fieldname": field}
                for field in ("party_name", "transaction_date", "grand_total", "docstatus", "modified")
            ],
        )
        result = sources.list_source_records("Quotation", search="QTN-", customer="CUST-1")

        assert result == []
        assert captured["doctype"] == "Quotation"
        assert captured["filters"] == [
            ["Quotation", "quotation_to", "=", "Customer"],
            ["Quotation", "party_name", "=", "CUST-1"],
            ["Quotation", "name", "like", "%QTN-%"],
        ]
        assert "party_name" in captured["fields"]
        assert "modified" in captured["fields"]
        assert captured["limit_page_length"] == 50

    def test_quotation_choice_requires_customer_read_access(self, stub, monkeypatch):
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: FakeDoc(readable_permlevels=()))
        with pytest.raises(stub.PermissionError, match="No permission to read Customer"):
            sources.list_source_records("Quotation", customer="CUST-1")

    def test_quotation_workbook_data_maps_erpnext_party_name_to_customer(self, stub, monkeypatch):
        modified = "2026-11-18 10:00:00.000000"
        doc = FakeDoc(values={"items": []}, modified=modified)
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        monkeypatch.setattr(stub.db, "get_value", lambda *args: modified, raising=False)
        monkeypatch.setattr(
            sources,
            "build_snapshot",
            lambda doctype, name, expected_modified: {
                "party_name": "CUST-1",
                "transaction_date": "2026-11-18",
                "grand_total": 2500,
            },
        )

        result = sources.get_quotation_workbook_data("QTN-1", modified)

        assert result["customer"] == "CUST-1"
        assert result["transaction_date"] == "2026-11-18"
        assert result["grand_total"] == 2500


class TestChildTableSupport:
    """P2: child rows are read only through an allowlisted parent."""

    def test_relationship_allowlist_is_exact(self):
        assert sources.ALLOWED_CHILD_TABLES == {
            "Quotation": ("Quotation Item",),
            "Test Request": ("Test Request Item", "Test Request Sample"),
        }

    def test_unreachable_child_table_rejected(self, stub):
        with pytest.raises(stub.PermissionError, match="not reachable"):
            sources.get_child_table_fields("Customer", "Quotation Item")
        with pytest.raises(stub.PermissionError, match="not reachable"):
            sources.get_child_table_fields("Quotation", "Sales Invoice Item")

    def test_child_fields_exclude_hidden_and_permlevel(self, stub, monkeypatch):
        monkeypatch.setattr(
            stub,
            "get_meta",
            lambda doctype: FakeMeta(
                [
                    FakeField("item_code", label="Item"),
                    FakeField("secret", hidden=1),
                    FakeField("cost", permlevel=2),
                    FakeField("qty", fieldtype="Float"),
                ]
            ),
        )
        monkeypatch.setattr(stub, "get_roles", lambda *a, **k: ["Suite User"], raising=False)
        fields = sources.get_child_table_fields("Quotation", "Quotation Item")
        names = [f["fieldname"] for f in fields]
        assert "item_code" in names and "qty" in names
        assert "secret" not in names and "cost" not in names

    @staticmethod
    def _parent_meta(doctype):
        """Parent Quotation meta declares the child table under fieldname 'items'."""
        if doctype == "Quotation":
            field = FakeField("items", fieldtype="Table")
            field.options = "Quotation Item"
            return FakeMeta([field])
        return FakeMeta([FakeField("item_code"), FakeField("qty", fieldtype="Float")])

    def test_child_snapshot_rejects_stale_parent(self, stub, monkeypatch):
        doc = FakeDoc(values={"items": []}, modified="2026-11-22 11:00:00.000000")
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        monkeypatch.setattr(stub, "get_meta", self._parent_meta)
        with pytest.raises(sources.StaleSourceRecordError, match="changed since"):
            sources.build_child_snapshot(
                "Quotation", "QTN-1", "Quotation Item", "2026-11-22 10:00:00.000000"
            )

    def test_child_snapshot_rejects_unreadable_parent(self, stub, monkeypatch):
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: FakeDoc(readable_permlevels=()))
        monkeypatch.setattr(stub, "get_meta", self._parent_meta)
        with pytest.raises(stub.PermissionError, match="No permission to read"):
            sources.build_child_snapshot(
                "Quotation", "QTN-1", "Quotation Item", "2026-11-22 10:00:00.000000"
            )

    def test_child_snapshot_returns_canonical_rows(self, stub, monkeypatch):
        modified = "2026-11-22 10:00:00.000000"
        doc = FakeDoc(
            values={"items": [{"item_code": "A", "qty": 2}, {"item_code": "B", "qty": None}]},
            modified=modified,
        )
        monkeypatch.setattr(stub, "get_doc", lambda doctype, name: doc)
        monkeypatch.setattr(stub, "get_meta", self._parent_meta)
        monkeypatch.setattr(stub, "get_roles", lambda *a, **k: ["Suite User"], raising=False)
        rows = sources.build_child_snapshot("Quotation", "QTN-1", "Quotation Item", modified)
        assert rows == [{"item_code": "A", "qty": 2}, {"item_code": "B", "qty": ""}]
