"""Haydovchi kartasida mashina raqami tuzatilsa (2026-12-03) — shu haydovchining fura qatorlari va
ularga bog'langan hamma hujjatlarda eski raqam yangisiga almashadi (dashboard, mini app shu nusxalardan o'qiydi)."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.tests import test_ld_qatorlar as tq
from logistika.erp_for_logistics.tests import test_zavodlar as tz

NEW = "_TZV1YANGI"  # 2026-12-06: haydovchi raqami tozalanadi (tire, bo'shliq tushadi)


class TestFuraRaqam(tq.LdQatorBase):
	def _counts(self, plate):
		od = self.order2.name
		ods = frappe.get_all("Order Detail", filters={"order": od}, pluck="name")
		return {
			"od_fura": frappe.db.count("Order Detail Fura", {"parent": ["in", ods], "xitoy_mashina_nomeri": plate}),
			"pekin": frappe.db.count("Ichki Deklaratsiya", {"order_detail": ["in", ods], "xitoy_mashina_nomeri": plate}),
			"ombor": frappe.db.count("Ombor Harakati", {"order": ["in", ods], "fura": plate}),
			"wi": len(frappe.db.sql(
				"""select distinct w.name from `tabWarehouse Intake` w inner join `tabWarehouse Intake Item` i on i.parent = w.name
				where w.fura = %s and i.`order` in %s""",
				(plate, tuple(ods)),
			)),
			"kz_load": frappe.db.count("KZ Load Item", {"order": ["in", ods], "china_truck": plate}),
		}

	def test_plate_fix_cascades(self):
		self._load()
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", tz.PLATE)
		before = self._counts(tz.PLATE)
		self.assertTrue(all(before.values()), before)
		driver = frappe.get_doc("Supplier", self.driver)
		driver.xitoy_mashina_nomeri = NEW
		driver.save(ignore_permissions=True)
		self.assertEqual(self._counts(NEW), before)
		self.assertFalse(any(self._counts(tz.PLATE).values()))

	def test_other_driver_rows_untouched(self):
		self._load()
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", "_T BOSHQA RAQAM")
		driver = frappe.get_doc("Supplier", self.driver)
		driver.xitoy_mashina_nomeri = NEW
		driver.save(ignore_permissions=True)  # eski raqam ("_T BOSHQA RAQAM") qatorlarda yo'q — hech narsa o'zgarmaydi
		self.assertTrue(self._counts(tz.PLATE)["od_fura"])
		self.assertFalse(self._counts(NEW)["od_fura"])

	def test_plate_fix_on_other_card_points_to_linked_card(self):
		"""2026-12-12 (prod: J5418): ikkita kartada bir xil raqam — fura qatori boshqa kartaga bog'langan; bog'lanmagan
		kartada raqam o'zgarsa qatorlar o'zgarmaydi, lekin qaysi kartada tuzatish kerakligi aytiladi."""
		from logistika.erp_for_logistics.tests.utils import ensure_supplier

		self._load()
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", tz.PLATE)
		other = ensure_supplier("_T FR Ikkinchi karta", frappe.db.get_value("Supplier", self.driver, "supplier_group"))
		frappe.db.set_value("Supplier", other, "xitoy_mashina_nomeri", tz.PLATE)
		frappe.clear_messages()
		card = frappe.get_doc("Supplier", other)
		card.xitoy_mashina_nomeri = NEW
		card.save(ignore_permissions=True)
		self.assertTrue(self._counts(tz.PLATE)["od_fura"])
		self.assertFalse(self._counts(NEW)["od_fura"])
		messages = " ".join(str(m) for m in frappe.get_message_log())
		self.assertIn(self.driver, messages)

	def test_merge_into_other_card_updates_plate(self):
		"""2026-12-12 (prod: 鲁H155E5 → 鲁H166E5): karta boshqa kartaga birlashtirilsa (Rename + Merge) — fura qatorlari
		yangi kartaga o'tadi; raqam nusxalari ham hamma hujjatda o'sha kartaning raqamiga almashadi."""
		from logistika.erp_for_logistics.tests.utils import ensure_supplier

		self._load()
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", tz.PLATE)
		before = self._counts(tz.PLATE)
		target = ensure_supplier("_T FR Birlashgan", frappe.db.get_value("Supplier", self.driver, "supplier_group"), plate=NEW)
		plate = frappe.db.get_value("Supplier", target, "xitoy_mashina_nomeri")
		frappe.rename_doc("Supplier", self.driver, target, merge=True, force=True)
		self.assertEqual(self._counts(plate), before)
		self.assertFalse(any(self._counts(tz.PLATE).values()))

	def test_patch_aligns_rows_left_by_old_merge(self):
		"""Avvalgi merge'dan qolgan holat: qator yangi kartada, raqami eski — patch kartadagi raqamga almashtiradi."""
		from logistika.patches.v1_1 import haydovchi_raqam_moslash

		self._load()
		before = self._counts(tz.PLATE)
		frappe.db.set_value("Supplier", self.driver, "xitoy_mashina_nomeri", NEW)  # hook'siz — merge natijasidek
		haydovchi_raqam_moslash.execute()
		self.assertEqual(self._counts(NEW), before)
		self.assertFalse(any(self._counts(tz.PLATE).values()))

	def test_name_change_updates_plate(self):
		self._load()
		frappe.db.set_value("Supplier", self.driver, {"xitoy_mashina_nomeri": tz.PLATE, "supplier_name": tz.PLATE})
		driver = frappe.get_doc("Supplier", self.driver)
		driver.supplier_name = NEW  # haydovchi nomi — raqam: nom tuzatilsa raqam ham
		driver.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("Supplier", self.driver, "xitoy_mashina_nomeri"), NEW)
		self.assertTrue(self._counts(NEW)["od_fura"])


class TestKzFuraRaqam(tq.LdQatorBase):
	def test_kz_plate_fix_cascades(self):
		from logistika.erp_for_logistics import quick_create
		from logistika.erp_for_logistics.tests import test_tannarx as base

		from logistika.erp_for_logistics.tests.utils import ensure_supplier_group

		ld = self._load()
		frappe.db.set_single_value("Logistika Settings", "kz_haydovchi_supplier_group", ensure_supplier_group("_T KZ haydovchilar"))
		kz_driver = quick_create.create_kz_driver("_T KZ Haydovchi", "Alisher", "+77010000001")
		old = base.KZ_A
		frappe.db.set_value("Supplier", kz_driver, "kz_mashina_raqami", old)
		td = frappe.db.get_value("Truck Dispatch", {"order": self.order2.name, "mashina_raqami": old})
		frappe.db.set_value("Truck Dispatch", td, "haydovchi_ismi", kz_driver)
		driver = frappe.get_doc("Supplier", kz_driver)
		driver.kz_mashina_raqami = "_T 01240XLA"
		driver.save(ignore_permissions=True)
		new = "_T 01240XLA"
		self.assertEqual(frappe.db.get_value("Truck Dispatch", td, "mashina_raqami"), new)
		self.assertEqual(frappe.db.get_value("Logistic Documentation", ld.name, "kz_truck"), new)
		self.assertFalse(frappe.db.exists("KZ Truck Loading", {"kz_truck": old, "order": self.order2.name}))
		self.assertTrue(frappe.get_all("KZ Truck Loading", filters={"kz_truck": new}))
		self.assertFalse(frappe.get_all("Xitoy Eksport Fura", filters={"fura": old, "order_detail": ["like", f"{self.order2.name}%"]}))
		self.assertEqual(frappe.db.get_value("Xitoy Eksport Paketi", {"order": self.order2.name}, "kz_truck"), new)

	def test_kz_card_merge_updates_plate(self):
		"""2026-12-12: KZ haydovchi kartasi boshqa kartaga birlashtirilsa — Truck Dispatch va KZ hujjatlarida raqam
		o'sha kartaning KZ raqamiga almashadi."""
		from logistika.erp_for_logistics import quick_create
		from logistika.erp_for_logistics.tests import test_tannarx as base
		from logistika.erp_for_logistics.tests.utils import ensure_supplier_group

		ld = self._load()
		frappe.db.set_single_value("Logistika Settings", "kz_haydovchi_supplier_group", ensure_supplier_group("_T KZ haydovchilar"))
		kz_driver = quick_create.create_kz_driver("_T KZ Haydovchi", "Alisher", "+77010000001")
		target = quick_create.create_kz_driver("_T KZ Haydovchi 2", "Alisher", "+77010000002")
		frappe.db.set_value("Supplier", kz_driver, "kz_mashina_raqami", base.KZ_A)
		frappe.db.set_value("Supplier", target, "kz_mashina_raqami", "_T 01240XLA")
		td = frappe.db.get_value("Truck Dispatch", {"order": self.order2.name, "mashina_raqami": base.KZ_A})
		frappe.db.set_value("Truck Dispatch", td, "haydovchi_ismi", kz_driver)
		frappe.rename_doc("Supplier", kz_driver, target, merge=True, force=True)
		self.assertEqual(frappe.db.get_value("Truck Dispatch", td, ["haydovchi_ismi", "mashina_raqami"]), (target, "_T 01240XLA"))
		self.assertEqual(frappe.db.get_value("Logistic Documentation", ld.name, "kz_truck"), "_T 01240XLA")


class TestPlateNormalize(FrappeTestCase):
	"""Haydovchi kartasida raqam tozalanadi va takrorlanmaydi (2026-12-06)."""

	def setUp(self):
		from logistika.erp_for_logistics.tests.utils import setup_logistika_settings

		frappe.db.savepoint("pn")
		self.group = setup_logistika_settings().haydovchi_supplier_group

	def tearDown(self):
		frappe.db.rollback(save_point="pn")

	def driver(self, name, plate, group=None):
		from logistika.erp_for_logistics.tests.utils import ensure_supplier

		return ensure_supplier(name, group or self.group, plate=plate)

	def test_driver_plate_normalized_on_save(self):
		name = self.driver("_T NP1", "b7r 332/13M")
		self.assertEqual(frappe.db.get_value("Supplier", name, "xitoy_mashina_nomeri"), "B7R332")

	def test_duplicate_driver_plate_rejected(self):
		self.driver("_T NP1", "B7R332")
		with self.assertRaises(frappe.ValidationError):
			self.driver("_T NP2", "B7R-332")

	def test_non_driver_supplier_untouched(self):
		from logistika.erp_for_logistics.tests.utils import ensure_supplier_group

		name = self.driver("_T NP3", "b7 r", group=ensure_supplier_group("_T Boshqa guruh"))
		self.assertEqual(frappe.db.get_value("Supplier", name, "xitoy_mashina_nomeri"), "b7 r")

	def test_empty_plates_not_duplicates(self):
		self.driver("_T NP4", None)
		self.driver("_T NP5", None)
		self.assertTrue(frappe.db.exists("Supplier", "_T NP5"))
