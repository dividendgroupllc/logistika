"""Xitoy Eksport Paketi holati (2026-12-12): paket sarlavhasida va ro'yxatda holat ko'rinsin — zavod qatorlari
(XEH) holatidan eng shoshilinchi: qo'shimcha hujjat kerak → qoralama → to'lovchi tanlanmoqda → brokerda →
yakunlandi ("biz qilmaymiz" — faqat hammasi shunday bo'lsa). XEH holati o'zgarsa — paket ham; eski paketlar — patch."""

import frappe

from logistika.erp_for_logistics import xeh_paket
from logistika.erp_for_logistics.tests.test_ld_qatorlar import JarayonBase

PAKET, XEH = "Xitoy Eksport Paketi", "Xitoy Eksport Hujjati"


class TestXepHolat(JarayonBase):
	def paket(self):
		return frappe.db.get_value(PAKET, {"order": self.order2.name})

	def test_most_urgent_status(self):
		f = xeh_paket.paket_holat
		self.assertEqual(f(["Yakunlandi", "Brokerda"]), "Brokerda")
		self.assertEqual(f(["Brokerda", "To'lovchi tanlanmoqda"]), "To'lovchi tanlanmoqda")
		self.assertEqual(f(["Yakunlandi", "Qo'shimcha hujjat kerak", "Qoralama"]), "Qo'shimcha hujjat kerak")
		self.assertEqual(f(["Yakunlandi", "Biz qilmaymiz"]), "Yakunlandi")
		self.assertEqual(f(["Biz qilmaymiz"]), "Biz qilmaymiz")
		self.assertIsNone(f([]))

	def test_package_follows_export_documents(self):
		paket = self.paket()
		xehs = frappe.get_all(XEH, filters={"order": self.order2.name}, pluck="name")
		self.assertEqual(frappe.db.get_value(PAKET, paket, "holat"), "Qoralama")
		for name in xehs:
			doc = frappe.get_doc(XEH, name)
			doc.status = "Brokerda"
			doc.flags.status_transition = True
			doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value(PAKET, paket, "holat"), "Brokerda")

	def test_patch_fills_old_packages(self):
		from logistika.patches.v1_1 import xep_holat

		paket = self.paket()
		frappe.db.set_value(PAKET, paket, "holat", None)
		xep_holat.execute()
		self.assertEqual(frappe.db.get_value(PAKET, paket, "holat"), "Qoralama")

	def test_form_and_list_show_status(self):
		df = frappe.get_meta(PAKET).get_field("holat")
		self.assertTrue(df.read_only and df.in_list_view and df.in_standard_filter)
		base = frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "xitoy_eksport_paketi")
		self.assertIn("set_indicator", open(f"{base}/xitoy_eksport_paketi.js").read())
		self.assertIn("get_indicator", open(f"{base}/xitoy_eksport_paketi_list.js").read())


for _name in [n for n in dir(JarayonBase) if n.startswith("test_")]:
	if _name not in vars(TestXepHolat):
		setattr(TestXepHolat, _name, None)
