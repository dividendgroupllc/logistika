"""Frappe v16 bosh sahifasi (/desk): "Logistika" plitkasi (2026-12-13)."""

import os

import frappe

from logistika.testing import LogistikaTestCase as FrappeTestCase


class TestIlovaPlitka(FrappeTestCase):
	def _entry(self):
		entries = frappe.get_hooks("add_to_apps_screen", app_name="logistika")
		self.assertEqual(len(entries), 1)
		return entries[0]

	def test_tile_opens_mening_ishim(self):
		entry = self._entry()
		self.assertEqual(entry["name"], "logistika")
		self.assertEqual(entry["title"], "Logistika")
		self.assertEqual(entry["route"], "/desk/mening-ishim")
		self.assertTrue(frappe.db.exists("Workspace", "Mening ishim"))

	def test_logo_file_exists(self):
		logo = self._entry()["logo"]
		self.assertTrue(logo.startswith("/assets/logistika/"))
		path = frappe.get_app_path("logistika", "public", logo.removeprefix("/assets/logistika/"))
		self.assertTrue(os.path.exists(path), path)

	def test_permission_desk_users_only(self):
		check = frappe.get_attr(self._entry()["has_permission"])
		self.assertTrue(check())
		frappe.set_user("Guest")
		try:
			self.assertFalse(check())
		finally:
			frappe.set_user("Administrator")
