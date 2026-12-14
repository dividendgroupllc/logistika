# Copyright (c) 2026, sardorbek qamchibekov and Contributors
# See license.txt

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import ombor_xarajatlari
from logistika.erp_for_logistics.doctype.logistika_settings import logistika_settings
from logistika.erp_for_logistics.doctype.logistika_settings.logistika_settings import get_settings_account
from logistika.patches.v1_0 import prefill_logistika_settings

SETTINGS_FIELDS = (
	"ichki_logistika_xarajat_guruhi",
	"yuklash_xarajat_guruhi",
	"sugurta_xarajat_hisobi",
	"sugurta_tolov_hisobi",
)


def _company():
	return frappe.get_all("Company", pluck="name", limit=1)[0]


def _abbr(company):
	return frappe.get_cached_value("Company", company, "abbr")


def _root_group(company, root_type, account_type=None):
	filters = {"company": company, "root_type": root_type, "is_group": 1}
	if account_type:
		filters["account_type"] = account_type
	return frappe.get_all("Account", filters=filters, pluck="name", order_by="lft asc", limit=1)[0]


def make_account(account_name, parent_account, is_group=0, account_type=None, company=None):
	company = company or frappe.db.get_value("Account", parent_account, "company")
	name = f"{account_name} - {_abbr(company)}"
	if not frappe.db.exists("Account", name):
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": account_name,
				"parent_account": parent_account,
				"company": company,
				"is_group": is_group,
				"account_type": account_type,
			}
		).insert(ignore_permissions=True)
	return name


def clear_settings():
	for field in SETTINGS_FIELDS:
		frappe.db.set_single_value("Logistika Settings", field, None)


class TestLogistikaSettings(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.company = _company()
		expenses = _root_group(cls.company, "Expense")
		cls.group = make_account("_T Logistika Papka", expenses, is_group=1)
		cls.sub_group = make_account("_T Logistika Ichki Papka", cls.group, is_group=1)
		cls.leaf = make_account("_T Logistika Xarajat", cls.group)
		cls.nested_leaf = make_account("_T Logistika Ichki Xarajat", cls.sub_group)
		cls.other_leaf = make_account("_T Boshqa Xarajat", expenses)
		cls.cash = make_account("_T Sugurta Kassa", _root_group(cls.company, "Asset", "Cash"), account_type="Cash")
		cls.income_group = make_account("_T Daromad Papka", _root_group(cls.company, "Income"), is_group=1)

	def setUp(self):
		frappe.db.savepoint("logistika_settings_test")
		clear_settings()

	def tearDown(self):
		frappe.db.rollback(save_point="logistika_settings_test")

	def _settings(self, **values):
		doc = frappe.get_single("Logistika Settings")
		doc.update(values)
		return doc

	# --- Task 1: validation ---

	def test_valid_settings_save(self):
		self._settings(
			ichki_logistika_xarajat_guruhi=self.group,
			yuklash_xarajat_guruhi=self.sub_group,
			sugurta_xarajat_hisobi=self.leaf,
			sugurta_tolov_hisobi=self.cash,
		).save()
		self.assertEqual(get_settings_account("sugurta_tolov_hisobi"), self.cash)

	def test_group_field_rejects_leaf_account(self):
		with self.assertRaises(frappe.ValidationError):
			self._settings(ichki_logistika_xarajat_guruhi=self.leaf).save()

	def test_group_field_rejects_non_expense_group(self):
		with self.assertRaises(frappe.ValidationError):
			self._settings(yuklash_xarajat_guruhi=self.income_group).save()

	def test_insurance_expense_rejects_group(self):
		with self.assertRaises(frappe.ValidationError):
			self._settings(sugurta_xarajat_hisobi=self.group).save()

	def test_insurance_payment_must_be_cash_or_bank(self):
		with self.assertRaises(frappe.ValidationError):
			self._settings(sugurta_tolov_hisobi=self.leaf).save()

	def test_insurance_accounts_must_share_company(self):
		from unittest.mock import patch

		real = logistika_settings._get_account

		def fake(name):
			info = real(name)
			if name == self.cash:
				info.company = "_Other Company"
			return info

		doc = self._settings(sugurta_xarajat_hisobi=self.leaf, sugurta_tolov_hisobi=self.cash)
		with patch.object(logistika_settings, "_get_account", side_effect=fake):
			with self.assertRaises(frappe.ValidationError):
				doc.save()

	def test_get_settings_account_throws_when_empty(self):
		with self.assertRaises(frappe.ValidationError):
			get_settings_account("yuklash_xarajat_guruhi")

	# --- Task 2: Link queries ---

	def test_query_returns_leaves_including_nested(self):
		self._settings(ichki_logistika_xarajat_guruhi=self.group).save()
		names = [r[0] for r in ombor_xarajatlari.get_yetkazish_xarajati_accounts("Account", "", "name", 0, 50, {})]
		self.assertIn(self.leaf, names)
		self.assertIn(self.nested_leaf, names)
		self.assertNotIn(self.group, names)
		self.assertNotIn(self.sub_group, names)
		self.assertNotIn(self.other_leaf, names)

	def test_query_txt_filter(self):
		self._settings(yuklash_xarajat_guruhi=self.group).save()
		names = [r[0] for r in ombor_xarajatlari.get_ombor_xarajati_accounts("Account", "Ichki", "name", 0, 50, {})]
		self.assertEqual(names, [self.nested_leaf])

	def test_query_throws_when_group_not_set(self):
		with self.assertRaises(frappe.ValidationError):
			ombor_xarajatlari.get_ombor_xarajati_accounts("Account", "", "name", 0, 50, {})

	def test_patch_fills_from_legacy_names(self):
		expenses = _root_group(self.company, "Expense")
		legacy_group = make_account("Ombor xarajati", expenses, is_group=1)
		legacy_leaf = make_account("Ichki sugurta xarajati", expenses)
		prefill_logistika_settings.execute()
		settings = frappe.get_single("Logistika Settings")
		self.assertEqual(settings.yuklash_xarajat_guruhi, legacy_group)
		self.assertEqual(settings.sugurta_xarajat_hisobi, legacy_leaf)
		# "Yetkazish xarajatlari" va "Insurance" yo'q — bo'sh qoladi
		self.assertFalse(settings.ichki_logistika_xarajat_guruhi)
		self.assertFalse(settings.sugurta_tolov_hisobi)

	def test_patch_does_not_overwrite(self):
		expenses = _root_group(self.company, "Expense")
		make_account("Ombor xarajati", expenses, is_group=1)
		self._settings(yuklash_xarajat_guruhi=self.group).save()
		prefill_logistika_settings.execute()
		self.assertEqual(frappe.get_single("Logistika Settings").yuklash_xarajat_guruhi, self.group)


class TestXarajatGuruhlari(TestLogistikaSettings):
	"""6 ta guruh: papka (Expense guruh) + yo'ldagi aktiv hisob (Asset, oddiy)."""

	def test_six_groups_with_fields(self):
		from logistika.erp_for_logistics import xarajat_guruhlari as xg

		self.assertEqual(
			[g.kategoriya for g in xg.GROUPS],
			["Ichki logistika", "Yuk tushirib olish", "Yuk ortish", "Dokument", "Tashqi logistika", "Kutilmagan"],
		)
		meta = frappe.get_meta("Logistika Settings")
		for g in xg.GROUPS:
			self.assertTrue(meta.get_field(g.group_field), g.group_field)
			self.assertTrue(meta.get_field(g.wip_field), g.wip_field)
		for gone in ("wip_sugurta_hisobi", "wip_fura_hisobi", "wip_ombor_hisobi", "wip_kz_hisobi"):
			self.assertIsNone(meta.get_field(gone), gone)

	def test_wip_must_be_asset_leaf(self):
		with self.assertRaises(frappe.ValidationError):
			self._settings(wip_dokument_hisobi=self.leaf).save()

	def test_new_group_field_must_be_expense_group(self):
		with self.assertRaises(frappe.ValidationError):
			self._settings(kutilmagan_xarajat_guruhi=self.leaf).save()

	def test_query_by_guruh(self):
		from logistika.erp_for_logistics import xarajat_guruhlari as xg

		self._settings(dokument_xarajat_guruhi=self.sub_group).save()
		names = [r[0] for r in xg.xarajat_hisoblari("Account", "", "name", 0, 50, {"guruh": "dokument"})]
		self.assertEqual(names, [self.nested_leaf])

	def test_assert_in_group(self):
		from logistika.erp_for_logistics import xarajat_guruhlari as xg

		self._settings(tushirish_xarajat_guruhi=self.sub_group).save()
		xg.assert_in_group(self.nested_leaf, "tushirish")
		with self.assertRaises(frappe.ValidationError):
			xg.assert_in_group(self.other_leaf, "tushirish")


class TestFixtureFilter(FrappeTestCase):
	def test_every_custom_field_fixture_is_exported(self):
		import json
		import os

		from logistika import hooks

		path = os.path.join(os.path.dirname(hooks.__file__), "fixtures", "custom_field.json")
		names = {row["name"] for row in json.load(open(path))}
		exported = set(hooks.fixtures[0]["filters"][0][2])
		self.assertEqual(names - exported, set())


TABS = {
	"tab_hisoblar": ["xarajatlar_section", "sugurta_section", "cogs_section"],
	"tab_kontragentlar": ["qarz_section", "tolovchi_section", "kz_reys_section", "jk_kassa_section"],
	"tab_ombor": ["omborchi_section", "ombor_xizmat_section", "ombor_xizmat_qoshimcha_section", "ombor_section", "yuk_chiqish_section"],
	"tab_hujjatlar": ["broker_section", "ld_section"],
	"tab_mijozlar": ["guruhlar_section", "chat_section", "xarita_section"],
}


class TestSettingsTabs(FrappeTestCase):
	"""2026-12-07: Settings uzun va tartibsiz edi — Order Detail kabi tablarga ajratildi."""

	def test_sections_grouped_into_tabs(self):
		meta = frappe.get_meta("Logistika Settings")
		self.assertEqual(meta.fields[0].fieldtype, "Tab Break")
		tab, seen = None, {}
		for field in meta.fields:
			if field.fieldtype == "Tab Break":
				tab = field.fieldname
				seen[tab] = []
			elif field.fieldtype == "Section Break":
				seen[tab].append(field.fieldname)
		self.assertEqual(seen, TABS)
