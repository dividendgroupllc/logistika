"""Bazadagi "Logistika bosh sahifa" Custom HTML Block o'rniga ilova kodi (2026-12-14,
public/js/logistika_bosh.js): blok workspace'lar kontentidan va "Custom Blocks" jadvalidan
olib tashlanadi, blok yozuvi o'chiriladi."""

import json

import frappe

BLOCK = "Logistika bosh sahifa"


def execute():
	for name in frappe.get_all("Workspace Custom Block", filters={"custom_block_name": BLOCK, "parenttype": "Workspace"}, pluck="parent", distinct=True) + frappe.get_all(
		"Workspace", filters={"content": ["like", f"%{BLOCK}%"]}, pluck="name"
	):
		_strip(name)
	if frappe.db.exists("Custom HTML Block", BLOCK):
		frappe.delete_doc("Custom HTML Block", BLOCK, force=True, ignore_permissions=True)
	frappe.clear_cache()


def _strip(workspace):
	content = frappe.db.get_value("Workspace", workspace, "content")
	try:
		blocks = json.loads(content or "[]")
	except ValueError:
		blocks = None
	if isinstance(blocks, list):
		kept = [b for b in blocks if not (b.get("type") == "custom_block" and (b.get("data") or {}).get("custom_block_name") == BLOCK)]
		if len(kept) != len(blocks):
			frappe.db.set_value("Workspace", workspace, "content", json.dumps(kept), update_modified=False)
	frappe.db.delete("Workspace Custom Block", {"parenttype": "Workspace", "parent": workspace, "custom_block_name": BLOCK})
