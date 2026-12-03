"""Order'da "Hujjatlarni kim qiladi" (2026-12-03): peregruz, pekin invoice va CMR — har doim biz;
ED, CO va tranzit rasmiylashtiruvi — Order belgisiga qarab (belgi olinsa — mijoz qiladi)."""

from unittest.mock import patch

import frappe

from logistika.erp_for_logistics import hujjat_belgisi
from logistika.erp_for_logistics.doctype.logistic_documentation import logistic_documentation as ld_module
from logistika.erp_for_logistics.tests import test_ld_qatorlar as tq

LD = "Logistic Documentation"


class TestHujjatKim(tq.JarayonBase):
	def flags(self, **values):
		frappe.db.set_value("Order", self.order2.name, values)

	def ready_rows(self):
		for i in (0, 1):
			self.send(i)
			self.invoice(i)
			self.q(self.edc, "attach_row_file", self.rows[i], "cmr", self.file(f"c{i}.pdf"))

	def test_order_flags(self):
		meta = frappe.get_meta("Order")
		for field in ("ed_cmr_bizda", "co_bizda", "tranzit_bizda"):
			self.assertEqual(str(meta.get_field(field).default), "1")
			self.assertTrue(meta.get_field(field).allow_on_submit)
		self.assertEqual(hujjat_belgisi.ld_steps(self.order2.name), {"ed": True, "co": True, "tranzit": True})
		self.flags(co_bizda=0, tranzit_bizda=0)
		self.assertEqual(hujjat_belgisi.ld_steps(self.order2.name), {"ed": True, "co": False, "tranzit": False})
		doc = frappe.get_doc(LD, self.ld)
		doc.run_method("onload")
		self.assertEqual(doc.get_onload("ld_steps"), {"ed": True, "co": False, "tranzit": False})

	def test_ed_by_client_cmr_still_ours(self):
		self.flags(ed_cmr_bizda=0)
		self.ready_rows()
		frappe.db.set_value(LD, self.ld, "status", "Hujjatlar tayyorlanmoqda")
		with self.assertRaises(frappe.ValidationError):
			ld_module._require_ready(frappe.get_doc(LD, self.ld))  # CMR tayyor deb belgilanmagan
		self.as_(self.edc, ld_module.mark_ed_cmr_ready, self.ld)  # ED'siz — faqat CMR
		self.assertEqual(frappe.db.get_value(LD, self.ld, "ed_cmr_tayyor"), 1)

	def test_ld_created_even_if_client_does_ed_and_export(self):
		from logistika.erp_for_logistics import kz_fura

		self.flags(ed_cmr_bizda=0, xitoy_eksport_bizda=0)
		loading = frappe.get_last_doc("KZ Truck Loading", filters={"docstatus": 1})
		frappe.delete_doc(LD, self.ld, ignore_permissions=True, force=True)
		kz_fura.ensure_lds(loading)
		self.assertTrue(frappe.db.exists(LD, {"order": self.order2.name, "kz_truck": loading.kz_truck}))

	def test_transit_by_client_finishes_without_broker(self):
		self.flags(tranzit_bizda=0)
		self.ready_rows()
		doc = frappe.get_doc(LD, self.ld)
		doc.ed = self.file("ed.pdf")
		self.as_(self.edc, doc.save)
		self.as_(self.edc, ld_module.mark_ed_cmr_ready, self.ld)
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.edc, ld_module.send_to_broker, self.ld)  # tranzitni mijoz qiladi
		self.as_(self.edc, ld_module.finish_without_broker, self.ld)
		self.assertEqual(frappe.db.get_value(LD, self.ld, "status"), "Yakunlandi")

	def test_finish_without_broker_only_when_transit_by_client(self):
		self.ready_rows()
		doc = frappe.get_doc(LD, self.ld)
		doc.ed = self.file("ed.pdf")
		self.as_(self.edc, doc.save)
		self.as_(self.edc, ld_module.mark_ed_cmr_ready, self.ld)
		with self.assertRaises(frappe.ValidationError):
			self.as_(self.edc, ld_module.finish_without_broker, self.ld)

	def test_co_by_client_ready_without_files(self):
		self.flags(co_bizda=0)
		frappe.db.set_value(LD, self.ld, "status", "Hujjatlar tayyorlanmoqda")
		self.assertEqual(frappe.get_doc(LD, self.ld).get("co_zavodlar")[0].co, None)
		from logistika.erp_for_logistics import ld_zavodlar

		self.assertEqual(ld_zavodlar.missing_co(frappe.get_doc(LD, self.ld)), [])

	def test_export_flag_turned_on_creates_missing_xeh(self):
		"""Ortish paytida eksportni mijoz qilardi (XEH ochilmagan); keyin belgi yoqilsa — ortilgan pekin
		listlarga eksport hujjati va paket o'zi ochiladi."""
		xehs = frappe.get_all("Xitoy Eksport Hujjati", filters={"order": self.order2.name}, pluck="name")
		self.assertTrue(xehs)
		for x in xehs:
			frappe.delete_doc("Xitoy Eksport Hujjati", x, ignore_permissions=True, force=True)
		order = frappe.get_doc("Order", self.order2.name)
		order.xitoy_eksport_bizda = 0
		order.save(ignore_permissions=True)
		self.assertFalse(frappe.get_all("Xitoy Eksport Hujjati", filters={"order": self.order2.name}))
		order.reload()
		order.xitoy_eksport_bizda = 1
		order.save(ignore_permissions=True)
		self.assertEqual(len(frappe.get_all("Xitoy Eksport Hujjati", filters={"order": self.order2.name})), len(xehs))
		self.assertTrue(frappe.db.exists("Xitoy Eksport Paketi", {"order": self.order2.name}))
