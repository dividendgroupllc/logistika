"""Xitoy mashina raqamini tozalash (2026-12-06): bir fura har xil yozilmasin."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics.furalar import normalize_plate, truck_type_for_length


class TestNormalizePlate(FrappeTestCase):
	def test_cases(self):
		cases = {
			"B7R332/13M": ("B7R332", "13"),
			"装宁D6267": ("宁D6267", None),
			" b9s 005 ": ("B9S005", None),
			"HU6080/13m": ("HU6080", "13"),
			"AS5158/17.5M": ("AS5158", "17.5"),
			"D92627/17.5": ("D92627", "17.5"),
			"B0831L/13": ("B0831L", "13"),
			"冀B8318J": ("冀B8318J", None),
			"As1011": ("AS1011", None),
			"B-7R.332": ("B7R332", None),
			None: ("", None),
		}
		for raw, expected in cases.items():
			self.assertEqual(normalize_plate(raw), expected, raw)

	def test_truck_type_for_length(self):
		frappe.db.savepoint("np")
		try:
			name = "_T China 13.6m"
			if not frappe.db.exists("Truck Type", name):
				frappe.get_doc(
					{"doctype": "Truck Type", "davlat": "China", "turi": name, "tonna": 20, "kub": 80, "ichki_uzunlik": 1360}
				).insert(ignore_permissions=True, set_name=name)
			self.assertEqual(truck_type_for_length("13.6"), name)
			self.assertIsNone(truck_type_for_length("99"))
			self.assertIsNone(truck_type_for_length(None))
		finally:
			frappe.db.rollback(save_point="np")
