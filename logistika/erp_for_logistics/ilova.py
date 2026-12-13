# Frappe v16 bosh sahifasi (/desk) — "Logistika" plitkasi (hooks.add_to_apps_screen, 2026-12-13).

import frappe


def has_app_permission():
	"""Plitka tizim (desk) foydalanuvchilariga ko'rinadi; sayt foydalanuvchilari va Guest'ga — yo'q."""
	user = frappe.session.user
	if user == "Administrator":
		return True
	if user == "Guest":
		return False
	return frappe.db.get_value("User", user, "user_type") == "System User"
