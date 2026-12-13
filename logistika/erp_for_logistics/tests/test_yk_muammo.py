"""Yuklar kuzatuvi — muammolar bitta joyda (2026-12-12, prod: Ulugbek Jihozvent-2 — KZ furalar yetib borgan, lekin
KZ Truck Loading qilinmagan). Har qatorda jarayonda tashlab ketilgan qadam qizil bilan yoziladi va sahifada
"Muammolar" tugmasi bilan hammasi birdan topiladi. KZ fura qatorida Xitoy eksport hujjati va LD'ga ham havola."""

import frappe
from frappe.utils import add_days, today

from logistika.erp_for_logistics.tests import test_yuklar_kuzatuvi as base
from logistika.erp_for_logistics.tests.mini_app_utils import raw_insert

KZ = base.KZ


class TestYkMuammo(base.TestYuklarKuzatuvi):
	def codes(self):
		return sorted({m["kod"] for m in self.row()["muammolar"]})

	def transit(self, holati="Yakunlangan", **extra):
		doc = raw_insert({"doctype": "KZ Transit", "order": self.order.name, "kz_truck": KZ, "holati": holati, "yolga_chiqqan_vaqt": add_days(today(), -3), **extra}, docstatus=0)
		# Bugun qo'lda kiritilgan joy — 2026-12-14 "24 soat joy yo'q" qoidasi bu testlarga aralashmasin.
		frappe.get_doc({"doctype": "KZ Route Point", "parent": doc.name, "parenttype": "KZ Transit", "parentfield": "slijeniya", "sana": today(), "joylashuv": "Almaty"}).db_insert()

	def documents(self):
		raw_insert({"doctype": "Logistic Documentation", "order": self.order.name, "kz_truck": KZ, "status": "Tranzitniy oformleniya qilinyapti", "ed_cmr_tayyor": 1}, docstatus=0)
		raw_insert({"doctype": "Xitoy Eksport Hujjati", "order": self.order.name, "status": "Yakunlandi", "furalar": [{"fura": KZ, "order_detail": self.od.name}]}, docstatus=0)

	def intake(self):
		raw_insert({"doctype": "Warehouse Intake", "sana": today(), "fura": base.PLATE, "ombor": self.ombor, "items": [{"order": self.od.name, "part_name": "P0", "quantity": 10, "fakt_qty": 10}]})

	def test_departed_without_loading_flagged(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -9), fakt_kelish_sanasi=add_days(today(), -7))
		self.intake()
		raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": KZ}, docstatus=0)
		self.documents()
		self.transit(fakt_yetib_borgan=add_days(today(), -1))
		self.assertEqual(self.codes(), ["ortish_yoq"])
		self.assertIn(KZ, self.row()["muammolar"][0]["matn"])

	def test_loaded_without_intake_flagged(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		self.load_kz()
		self.assertEqual(self.codes(), ["qabul_yoq"])

	def test_departed_without_ld_and_export_flagged(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		self.intake()
		self.load_kz()
		self.transit("Yo'lda")
		self.assertEqual(self.codes(), ["ld_yoq", "xeh_yoq"])
		frappe.db.set_value("Order", self.order.name, {"xitoy_eksport_bizda": 0, "ed_cmr_bizda": 0})  # mijozning o'zi qiladi
		self.assertEqual(self.codes(), [])

	def test_clean_flow_has_no_problems(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		self.intake()
		self.load_kz()
		self.documents()
		self.transit("Yo'lda")
		self.assertEqual(self.codes(), [])

	def test_factory_row_has_no_problems(self):
		self.assertEqual(self.row()["muammolar"], [])

	def test_partly_loaded_truck_still_shows_planned_kz_truck(self):
		"""2026-12-12 (prod AQ3060): Xitoy fura yukining bir qismi bir KZ furaga ortilgan, qolgani boshqa KZ furaga rejada —
		rejadagi KZ fura ham ko'rinadi va yuk "yetkazildi" bo'lib qolmaydi (bir qismi hali omborda)."""
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -9), fakt_kelish_sanasi=add_days(today(), -7))
		self.intake()
		self.load_kz()
		self.documents()
		self.transit(fakt_yetib_borgan=add_days(today(), -1))  # ortilgan qismi yetib bordi
		raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": "_T YK KZ2", "xitoy_furalar": [{"china_truck": base.PLATE}]}, docstatus=0)
		r = self.row()
		self.assertEqual([(k["truck"], k["reja"]) for k in r["kz"]], [(KZ, False), ("_T YK KZ2", True)])
		self.assertEqual(r["bosqich"], "omborda")

	def test_general_dispatch_not_added_to_loaded_row(self):
		"""Aniq Xitoy furalar biriktirilmagan (umumiy) Truck Dispatch ortilgan qatorga qo'shilmaydi."""
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		self.intake()
		self.load_kz()
		raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": "_T YK KZ3"}, docstatus=0)
		self.assertEqual([k["truck"] for k in self.row()["kz"]], [KZ])

	def test_page_filters_problems_and_links_documents(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		self.assertIn('data-stage="muammo"', js)
		self.assertIn("r.muammolar", js)
		self.assertIn('chip("Xitoy Eksport Paketi", h.xep', js)
		self.assertIn('chip("Logistic Documentation", h.ld', js)


for _name in [n for n in dir(base.TestYuklarKuzatuvi) if n.startswith("test_")]:
	if _name not in vars(TestYkMuammo):
		setattr(TestYkMuammo, _name, None)
