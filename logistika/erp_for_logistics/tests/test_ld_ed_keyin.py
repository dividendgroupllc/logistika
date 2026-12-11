"""LD (2026-12-11, prod LD-2026-00029): CMR yuklangach "CMR tayyor" bosiladi va LD darhol tashqi brokerga jo'natiladi —
ED kutilmaydi. ED keyin, eng oxirida yuklanadi (brokerda yoki yakunlangandan keyin ham) va alohida "ED tayyor" deb
belgilanadi. ED/CMR xodimining "Mening ishim"ida ED navbati "ED tayyor" bosilguncha turadi."""

import frappe

from logistika.erp_for_logistics.tests.test_ld_ed_cmr import ROW, ld_module
from logistika.erp_for_logistics.tests.test_ld_qatorlar import LD, JarayonBase


class TestLdEdKeyin(JarayonBase):
	def setUp(self):
		from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user

		super().setUp()
		self.broker = ensure_user("_t_ld_broker@example.com", "Tashqi broker")
		frappe.db.set_single_value("Logistika Settings", "ld_tashqi_broker", self.broker)
		for i in (0, 1):
			self.send(i)
			self.invoice(i)
		self.q(self.edc, "attach_selected", "cmr", self.file("cmr.pdf"), self.rows)

	def m(self, method, user=None):
		return self.as_(user or self.edc, getattr(ld_module(), method), self.ld)

	def ed(self, rows=None, name="ed.pdf"):
		return self.q(self.edc, "attach_selected", "ed", self.file(name), rows or self.rows)

	def flag(self, field):
		return frappe.db.get_value(LD, self.ld, field)

	def test_cmr_ready_and_broker_without_ed(self):
		self.m("mark_ed_cmr_ready")
		self.assertEqual(self.flag("ed_cmr_tayyor"), 1)
		self.m("send_to_broker")
		self.assertEqual(self.status(), "Tranzitniy oformleniya qilinyapti")
		self.assertEqual(self.flag("ed_tayyor"), 0)

	def test_ed_uploaded_later_and_marked_ready(self):
		self.m("mark_ed_cmr_ready")
		self.m("send_to_broker")
		self.ed()  # brokerda turganda ham
		self.m("mark_ed_ready")
		self.assertEqual(self.flag("ed_tayyor"), 1)
		self.assertEqual(self.status(), "Tranzitniy oformleniya qilinyapti")  # holat o'zgarmaydi

	def test_ed_after_ld_finished(self):
		self.m("mark_ed_cmr_ready")
		frappe.db.set_value(LD, self.ld, "status", "Yakunlandi")
		self.ed()
		self.m("mark_ed_ready")
		self.assertEqual(self.flag("ed_tayyor"), 1)

	def test_ed_ready_names_missing_rows(self):
		from logistika.erp_for_logistics import ld_qatorlar

		self.m("mark_ed_cmr_ready")
		self.ed([self.rows[0]])
		with self.assertRaises(frappe.ValidationError) as e:
			self.m("mark_ed_ready")
		row = frappe.db.get_value(ROW, self.rows[1], ["zavod", "pekin_raqami", "ichki_deklaratsiya"], as_dict=True)
		self.assertIn("ED: ", str(e.exception))
		self.assertIn(ld_qatorlar._label(row), str(e.exception))

	def test_ed_locked_after_ed_ready(self):
		self.ed()
		self.m("mark_ed_ready")
		with self.assertRaises(frappe.ValidationError):
			self.ed(name="ed2.pdf")
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "clear_row_file", self.rows[0], "ed")

	def test_ed_replaceable_after_cmr_ready(self):
		self.ed()
		self.m("mark_ed_cmr_ready")
		self.ed(name="ed2.pdf")  # CMR qulflangan, ED — hali "ED tayyor"gacha ochiq
		with self.assertRaises(frappe.ValidationError):
			self.q(self.edc, "clear_row_file", self.rows[0], "cmr")

	def test_only_ed_cmr_user_marks_ed(self):
		self.ed()
		with self.assertRaises(frappe.PermissionError):
			self.m("mark_ed_ready", user=self.per)

	def test_no_ed_step_when_client_does_ed(self):
		frappe.db.set_value("Order", frappe.db.get_value(LD, self.ld, "order"), "ed_cmr_bizda", 0)
		with self.assertRaises(frappe.ValidationError):
			self.m("mark_ed_ready")

	def test_my_work_keeps_ed_until_ready(self):
		from logistika.erp_for_logistics import ish_stoli

		self.m("mark_ed_cmr_ready")
		self.m("send_to_broker")

		def cells():
			return [r["cells"] for rows in ish_stoli._ld_tasks("ed_cmr").values() for r in rows if r["cells"][0] == self.ld]

		self.assertTrue(any("ED kerak" in c for c in cells()))
		self.ed()
		self.assertTrue(cells())  # ED bor, lekin "ED tayyor" bosilmagan
		self.m("mark_ed_ready")
		self.assertEqual(cells(), [])

	def test_patch_marks_old_ready_lds(self):
		from logistika.patches.v1_1 import ld_ed_tayyor

		frappe.db.set_value(LD, self.ld, {"ed_cmr_tayyor": 1, "ed_tayyor": 0})
		ld_ed_tayyor.execute()
		self.assertEqual(self.flag("ed_tayyor"), 1)  # eski tartibda "ED va CMR tayyor" ED'ni ham o'z ichiga olgan

	def test_form_has_cmr_and_ed_steps(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "logistic_documentation", "logistic_documentation.js")).read()
		self.assertIn('"mark_ed_ready"', js)
		self.assertIn("ed_tayyor", js)
		meta = frappe.get_meta(LD)
		self.assertTrue(meta.get_field("ed_tayyor").read_only)
		self.assertEqual(meta.get_field("ed_cmr_tayyor").label, "CMR tayyor ✓")


# JarayonBase testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(JarayonBase) if n.startswith("test_")]:
	if _name not in vars(TestLdEdKeyin):
		setattr(TestLdEdKeyin, _name, None)
