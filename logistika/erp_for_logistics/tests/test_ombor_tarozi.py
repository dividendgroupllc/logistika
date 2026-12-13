"""Ombor tarozisi va rasmlar (2026-11-29): Xitoy fura kirish vazni, KZ fura bo'sh/chiqish vazni,
har bosqich rasmlari. Majburiylik — Logistika Settings "ombor_tarozi_majburiy" bilan, submit'da."""

from unittest.mock import patch

import frappe
from frappe.utils import today

from logistika.erp_for_logistics import ombor_tarozi
from logistika.erp_for_logistics.tests import test_tannarx as base

KZ = base.KZ_A
PHOTO = "/private/files/_t_tarozi.jpg"


def photo(bosqich):
	return {"rasm": PHOTO, "bosqich": bosqich, "vaqt": frappe.utils.now_datetime()}


class TestOmborTarozi(base.TestTannarx):
	def setUp(self):
		super().setUp()
		frappe.db.set_single_value("Logistika Settings", "ombor_tarozi_majburiy", 0)

	def required(self, on=1):
		frappe.db.set_single_value("Logistika Settings", "ombor_tarozi_majburiy", on)

	def intake_doc(self, od, **extra):
		doc = self._intake([(od, 100)], submit=False)
		doc.update(extra)
		doc.save(ignore_permissions=True)
		return doc

	def loading_doc(self, od, **extra):
		doc = frappe.get_doc(
			{
				"doctype": "KZ Truck Loading",
				"sana": today(),
				"order": od.order,
				"kz_truck": KZ,
				"ombor": self.ombor,
				"yuklar": [{"order": od.name, "china_truck": base.PLATE, "part_name": "P0", "quantity": 100, "fakt_ortilgan": 100,
					"net_weight": self._row(od).fakt_tonna * 1000, "volume_cbm": self._row(od).fakt_kub}],
				**extra,
			}
		)
		return doc.insert(ignore_permissions=True)

	def test_loading_net_weight_computed(self):
		od = self._od(20)
		self.intake_doc(od).submit()
		doc = self.loading_doc(od.reload(), bosh_vazn=15, chiqish_vazn=35.5)
		self.assertEqual(doc.tarozi_yuk_vazni, 20.5)

	def test_required_on_submit_when_enabled(self):
		self.required()
		od = self._od(20)
		wi = self.intake_doc(od)
		with self.assertRaisesRegex(frappe.ValidationError, "Kirish vazni"):
			wi.submit()
		wi.reload()
		wi.kirish_vazni = 40
		wi.chiqish_vazni = 20
		wi.append("rasmlar", photo("Kirish"))
		wi.append("rasmlar", photo("Chiqish tarozi"))
		wi.save(ignore_permissions=True)
		wi.submit()  # endi o'tadi
		kz = self.loading_doc(od.reload(), bosh_vazn=15, chiqish_vazn=35, rasmlar=[photo("Fura oldi"), photo("Fura orqasi")])
		with self.assertRaisesRegex(frappe.ValidationError, "Chiqish tarozi"):
			kz.submit()
		kz.reload()
		kz.append("rasmlar", photo("Chiqish tarozi"))
		kz.save(ignore_permissions=True)
		kz.submit()

	def test_kz_entry_needs_front_and_rear_photo(self):
		"""2026-12-12: 车辆进场照片 — KZ fura kirishida 1 ta old (kabina) va 1 ta orqa rasm."""
		od = self._od(20)
		self.intake_doc(od).submit()
		self.required()
		kz = self.loading_doc(od.reload(), bosh_vazn=15, chiqish_vazn=35, rasmlar=[photo("Fura oldi"), photo("Chiqish tarozi")])
		with self.assertRaisesRegex(frappe.ValidationError, frappe._("Fura orqasi rasmi")):
			kz.submit()
		kz.reload()
		kz.append("rasmlar", photo("Fura orqasi"))
		kz.save(ignore_permissions=True)
		kz.submit()

	def test_omborchi_kz_entry_step_has_two_photos(self):
		from logistika.erp_for_logistics import omborchi

		self.assertEqual(omborchi.BOSQICHLAR["KZ Truck Loading"][:2], ("Fura oldi", "Fura orqasi"))
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "omborchi_telefon", "omborchi_telefon.js")).read()
		self.assertIn('photo: ["Fura oldi", "Fura orqasi"]', js)

	def test_not_required_when_disabled(self):
		od = self._od(20)
		self.intake_doc(od).submit()
		self.loading_doc(od.reload()).submit()

	def test_weight_mismatch_warns_not_blocks(self):
		od = self._od(20)
		self.intake_doc(od).submit()
		with patch.object(ombor_tarozi.frappe, "msgprint") as msg:
			doc = self.loading_doc(od.reload(), bosh_vazn=15, chiqish_vazn=40)  # tarozi 25 t, hisob 20 t
		self.assertTrue(any("25" in str(c.args[0]) for c in msg.call_args_list))
		doc.submit()

	# ---------- 2026-11-29: Xitoy fura chiqishda ham tortiladi ----------
	def test_intake_net_weight_and_difference(self):
		od = self._od(20)  # pekin list: 20 t
		wi = self.intake_doc(od, kirish_vazni=38, chiqish_vazni=15)  # tarozi: 23 t
		self.assertEqual(wi.tarozi_yuk_vazni, 23)
		self.assertEqual(round(wi.tarozi_farq), 15)  # (23 − 20) / 20
		with self.assertRaises(frappe.ValidationError):
			self.intake_doc(self._od(5), kirish_vazni=10, chiqish_vazni=12)  # chiqish > kirish

	def test_intake_exit_required_when_enabled(self):
		self.required()
		od = self._od(20)
		wi = self.intake_doc(od, kirish_vazni=40, rasmlar=[photo("Kirish")])
		with self.assertRaisesRegex(frappe.ValidationError, "Chiqish vazni"):
			wi.submit()
		wi.reload()
		wi.chiqish_vazni = 20
		wi.append("rasmlar", photo("Chiqish tarozi"))
		wi.save(ignore_permissions=True)
		wi.submit()

	def test_loading_difference_stored(self):
		od = self._od(20)
		self.intake_doc(od).submit()
		doc = self.loading_doc(od.reload(), bosh_vazn=15, chiqish_vazn=40)  # 25 t, hisob 20 t
		self.assertEqual(round(doc.tarozi_farq), 25)

	def test_loading_totals_from_rows(self):
		"""Prod KZL-2026-00039 (2026-12-11): qatorlarda 37.764 t / 210 m³, sarlavhada "Jami" 0 edi."""
		od = self._od(20)
		self.intake_doc(od).submit()
		doc = self.loading_doc(od.reload())
		self.assertAlmostEqual(doc.jami_tonna, 20, 3)
		self.assertAlmostEqual(doc.jami_tonna, sum(r.tonna for r in doc.yuklar), 3)
		self.assertAlmostEqual(doc.jami_kub, sum(r.kub for r in doc.yuklar), 3)

	def test_patch_fills_old_loading_totals(self):
		from logistika.patches.v1_1 import kzl_jami

		od = self._od(20)
		self.intake_doc(od).submit()
		doc = self.loading_doc(od.reload())
		doc.submit()
		frappe.db.set_value("KZ Truck Loading", doc.name, {"jami_tonna": 0, "jami_kub": 0})
		kzl_jami.execute()
		self.assertAlmostEqual(frappe.db.get_value("KZ Truck Loading", doc.name, "jami_tonna"), 20, 3)

	def test_accountants_can_read(self):
		for dt in ("Warehouse Intake", "KZ Truck Loading"):
			self.assertIn("Buxgalter yordamchisi", [p.role for p in frappe.get_meta(dt).permissions if p.read], dt)

	def test_has_photo(self):
		doc = frappe._dict(rasmlar=[frappe._dict(bosqich="Kirish", rasm=PHOTO)])
		self.assertTrue(ombor_tarozi.has_photo(doc, "Kirish"))
		self.assertFalse(ombor_tarozi.has_photo(doc, "Tushirilgan"))


for _name in dir(base.TestTannarx):
	if _name.startswith("test_") and _name not in TestOmborTarozi.__dict__:
		setattr(TestOmborTarozi, _name, None)
