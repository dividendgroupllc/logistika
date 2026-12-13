"""/privacy — maxfiylik siyosati (2026-11-29): Meta WhatsApp ilovasini Live qilish uchun ochiq
sahifa; kompaniya nomi va aloqa ma'lumotlari tizimdan."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase


class TestPrivacy(FrappeTestCase):
	def test_context_has_company_and_contacts(self):
		import importlib

		from unittest.mock import patch

		page = importlib.import_module("logistika.www.privacy")
		with patch.object(page, "_phone", return_value="+998901112233"):
			context = page.get_context(frappe._dict())
		self.assertTrue(context.company)
		self.assertEqual(context.phone, "+998901112233")
		self.assertTrue(context.updated)

	def test_guest_can_open(self):
		from werkzeug.test import Client

		from frappe.app import application

		frappe.db.commit()  # Client alohida ulanish ochadi
		response = Client(application).get("/privacy", headers={"Host": frappe.local.site})
		frappe.connect()
		body = response.get_data(as_text=True)
		self.assertEqual(response.status_code, 200)
		for marker in ('id="en"', 'id="ru"', 'id="uz"', 'id="delete"', "WhatsApp"):
			self.assertIn(marker, body)
