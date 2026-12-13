"""Workspace bosh sahifasi — bazadagi "Logistika bosh sahifa" Custom HTML Block o'rniga ilova kodi
(2026-12-14, spec docs/superpowers/specs/2026-12-14-bosh-sahifa-koddan-design.md)."""

import json

import frappe

from logistika.testing import LogistikaTestCase as FrappeTestCase

BLOCK = "Logistika bosh sahifa"
PROD_WORKSPACES = (
	"Order sozdat qilish", "Ichki logistika", "Ichki logistika bo'limi", "Omborchi", "Quralay oyna", "Tashqi operator",
	"Tashqi broker", "Broker", "Buxgalteriya", "Buxgalter yordamchisi", "Ombor xarajatlari",
)


def _js():
	return open(frappe.get_app_path("logistika", "public", "js", "logistika_bosh.js"), encoding="utf-8").read()


class TestBoshSahifa(FrappeTestCase):
	def test_script_is_loaded_on_every_desk_page(self):
		from logistika import hooks

		self.assertTrue(any("js/logistika_bosh.js" in path for path in hooks.app_include_js))

	def test_covers_all_prod_workspaces(self):
		js = _js()
		for name in PROD_WORKSPACES:
			self.assertIn(json.dumps(name, ensure_ascii=False) + ": {", js.replace("'", "'"), name)

	def test_phone_layout_and_no_db_block(self):
		js = _js()
		self.assertIn("@media (max-width: 767px)", js)
		self.assertIn("lx-nav-toggle", js)
		self.assertNotIn("Custom HTML Block", js)
		self.assertIn("attachShadow", js)

	def test_patch_removes_block_from_workspaces(self):
		from logistika.patches.v1_1 import bosh_sahifa_koddan

		if not frappe.db.exists("Custom HTML Block", BLOCK):
			frappe.get_doc({"doctype": "Custom HTML Block", "name": BLOCK, "html": "<div></div>", "script": "", "style": ""}).insert(ignore_permissions=True)
		label = "_T Bosh WS"
		frappe.delete_doc_if_exists("Workspace", label, force=True)
		content = [
			{"id": "h1", "type": "header", "data": {"text": "Salom", "col": 12}},
			{"id": "b1", "type": "custom_block", "data": {"custom_block_name": BLOCK, "col": 12}},
		]
		ws = frappe.get_doc({
			"doctype": "Workspace", "label": label, "title": label, "public": 1, "module": "Erp for logistics",
			"content": json.dumps(content), "custom_blocks": [{"custom_block_name": BLOCK, "label": BLOCK}],
		}).insert(ignore_permissions=True)
		bosh_sahifa_koddan.execute()
		ws.reload()
		self.assertEqual([b["type"] for b in json.loads(ws.content)], ["header"])
		self.assertFalse(ws.custom_blocks)
		self.assertFalse(frappe.db.exists("Custom HTML Block", BLOCK))
		bosh_sahifa_koddan.execute()  # ikkinchi marta — xatosiz
