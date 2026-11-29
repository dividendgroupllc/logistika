# Copyright (c) 2026, sardorbek qamchibekov and contributors
# For license information, please see license.txt

# /ombor-kirish — omborchi kirishini tasdiqlash (2026-11-29): joylashuv → selfi → Face ID.
# API: logistika.erp_for_logistics.ombor_kirish.

import frappe

from logistika.erp_for_logistics import ombor_kirish

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/ombor-kirish"
		raise frappe.Redirect
	if not ombor_kirish.is_protected(frappe.session.user) or ombor_kirish.verified():
		frappe.local.flags.redirect_location = ombor_kirish.HOME
		raise frappe.Redirect
	context.no_cache = 1
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.user_name = frappe.utils.get_fullname(frappe.session.user)
	return context
