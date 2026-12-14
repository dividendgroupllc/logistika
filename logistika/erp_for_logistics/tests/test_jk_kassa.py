"""JK Kassa (2026-12-14): Logistika Settings'da tanlangan roldagi xodim Kassa'da faqat Приход / Расход qiladi;
Supplier — "JK Kassa Supplier group"dan, Расходы — "JK xarajatlar guruhi" (masalan "JK Logistik - HL") ichidagi
hisoblardan, to'lov usuli — Settings'da tanlanganlardan."""

import frappe

from logistika.erp_for_logistics import jk_kassa
from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user
from logistika.erp_for_logistics.tests.utils import TEST_COMPANY, ensure_account, ensure_supplier, ensure_supplier_group
from logistika.testing import LogistikaTestCase as FrappeTestCase

ROLE = "_T JK Kassachi"
USER = "_t_jk_kassa@example.com"


def ensure_role(name):
	if not frappe.db.exists("Role", name):
		frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1}).insert(ignore_permissions=True)
	return name


def ensure_mop(name):
	if not frappe.db.exists("Mode of Payment", name):
		frappe.get_doc({"doctype": "Mode of Payment", "mode_of_payment": name, "type": "Cash", "enabled": 1}).insert(ignore_permissions=True)
	return name


class TestJkKassa(FrappeTestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		frappe.db.savepoint("jk_kassa")
		ensure_role(ROLE)
		ensure_user(USER, "Accounts User", ROLE)
		self.group = ensure_supplier_group("_T JK Supplierlar")
		self.supplier = ensure_supplier("_T JK Supplier", self.group)
		self.other_supplier = ensure_supplier("_T JK Begona", ensure_supplier_group("_T JK Boshqa"))
		indirect = frappe.db.get_value("Account", {"company": TEST_COMPANY, "account_name": "Indirect Expenses", "is_group": 1}, "name")
		self.xarajat_guruhi = ensure_account("_T JK Logistik", indirect, is_group=1)
		self.jk_xarajat = ensure_account("_T JK Solyarka", self.xarajat_guruhi)
		self.begona_xarajat = ensure_account("_T JK Boshqa xarajat", indirect)
		self.naqd = ensure_mop("_T JK Naqd")
		self.bank = ensure_mop("_T JK Bank")
		settings = frappe.get_single("Logistika Settings")
		settings.jk_kassa_roli = ROLE
		settings.jk_kassa_supplier_group = self.group
		settings.jk_kassa_xarajat_guruhi = self.xarajat_guruhi
		settings.set("jk_kassa_tolov_usullari", [{"mode_of_payment": self.naqd}])
		settings.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="jk_kassa")

	def kassa(self, **values):
		data = {"doctype": "Kassa", "transaction_type": "Расход", "mode_of_payment": self.naqd, "party_type": "Supplier", "party": self.supplier}
		data.update(values)
		return frappe.get_doc(data)

	def test_rule_applies_only_to_role(self):
		self.assertIsNone(jk_kassa.cheklov("Administrator"))
		rule = jk_kassa.cheklov(USER)
		self.assertEqual(rule["supplier_group"], self.group)
		self.assertEqual(rule["xarajat_guruhi"], self.xarajat_guruhi)
		self.assertEqual(rule["tolov_usullari"], [self.naqd])
		frappe.db.set_single_value("Logistika Settings", "jk_kassa_roli", None)
		self.assertIsNone(jk_kassa.cheklov(USER))

	def test_allowed_entries_pass(self):
		frappe.set_user(USER)
		jk_kassa.validate_kassa(self.kassa(transaction_type="Приход"))
		jk_kassa.validate_kassa(self.kassa())
		jk_kassa.validate_kassa(self.kassa(party_type="Расходы", party=None, expense_account=self.jk_xarajat))

	def test_only_income_and_expense(self):
		frappe.set_user(USER)
		for turi in ("Перемещения", "Конвертация"):
			with self.assertRaises(frappe.ValidationError):
				jk_kassa.validate_kassa(self.kassa(transaction_type=turi))

	def test_supplier_must_be_in_group(self):
		frappe.set_user(USER)
		with self.assertRaises(frappe.ValidationError):
			jk_kassa.validate_kassa(self.kassa(party=self.other_supplier))
		with self.assertRaises(frappe.ValidationError):
			jk_kassa.validate_kassa(self.kassa(party_type="Customer", party="_T Mijoz"))

	def test_expense_must_be_in_group(self):
		frappe.set_user(USER)
		with self.assertRaises(frappe.ValidationError):
			jk_kassa.validate_kassa(self.kassa(party_type="Расходы", party=None, expense_account=self.begona_xarajat))
		with self.assertRaises(frappe.ValidationError):  # xarajat — faqat Расход'da
			jk_kassa.validate_kassa(self.kassa(transaction_type="Приход", party_type="Расходы", party=None, expense_account=self.jk_xarajat))

	def test_mode_of_payment_must_be_selected_one(self):
		frappe.set_user(USER)
		with self.assertRaises(frappe.ValidationError):
			jk_kassa.validate_kassa(self.kassa(mode_of_payment=self.bank))

	def test_other_users_not_limited(self):
		jk_kassa.validate_kassa(self.kassa(transaction_type="Перемещения", party=self.other_supplier, mode_of_payment=self.bank))

	def test_kassa_validate_calls_rule(self):
		from logistika.erp_for_logistics.doctype.kassa import kassa

		src = open(kassa.__file__).read()
		self.assertIn("jk_kassa.validate_kassa(self)", src)

	def test_queries_limited_to_settings(self):
		frappe.set_user(USER)
		suppliers = [r[0] for r in jk_kassa.supplier_query("Supplier", "_T JK", "name", 0, 20, {})]
		self.assertEqual(suppliers, [self.supplier])
		accounts = [r[0] for r in jk_kassa.expense_query("Account", "", "name", 0, 50, {})]
		self.assertIn(self.jk_xarajat, accounts)
		self.assertNotIn(self.begona_xarajat, accounts)
		self.assertNotIn(self.xarajat_guruhi, accounts)  # guruhning o'zi emas
		self.assertEqual([r[0] for r in jk_kassa.mop_query("Mode of Payment", "", "name", 0, 20, {})], [self.naqd])

	def test_boot_and_form(self):
		frappe.set_user(USER)
		boot = frappe._dict()
		from logistika.boot import extend_bootinfo

		extend_bootinfo(boot)
		self.assertEqual(boot.jk_kassa["supplier_group"], self.group)
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kassa", "kassa.js")).read()
		self.assertIn("frappe.boot.jk_kassa", js)
		self.assertIn("logistika.erp_for_logistics.jk_kassa.supplier_query", js)
		self.assertIn("logistika.erp_for_logistics.jk_kassa.expense_query", js)
		self.assertIn("logistika.erp_for_logistics.jk_kassa.mop_query", js)
