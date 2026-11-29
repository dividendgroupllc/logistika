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
		wi.append("rasmlar", photo("Kirish"))
		wi.save(ignore_permissions=True)
		wi.submit()  # endi o'tadi
		kz = self.loading_doc(od.reload(), bosh_vazn=15, chiqish_vazn=35, rasmlar=[photo("Bo'sh tarozi")])
		with self.assertRaisesRegex(frappe.ValidationError, "Chiqish tarozi"):
			kz.submit()
		kz.reload()
		kz.append("rasmlar", photo("Chiqish tarozi"))
		kz.save(ignore_permissions=True)
		kz.submit()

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

	def test_has_photo(self):
		doc = frappe._dict(rasmlar=[frappe._dict(bosqich="Kirish", rasm=PHOTO)])
		self.assertTrue(ombor_tarozi.has_photo(doc, "Kirish"))
		self.assertFalse(ombor_tarozi.has_photo(doc, "Tushirilgan"))


for _name in dir(base.TestTannarx):
	if _name.startswith("test_") and _name not in TestOmborTarozi.__dict__:
		setattr(TestOmborTarozi, _name, None)
