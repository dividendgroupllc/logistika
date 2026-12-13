"""Web Telegram Mini App'ni iframe'da ochadi; prod nginx `X-Frame-Options: SAMEORIGIN` qo'yadi va
"Kabinet" ochilmaydi (2026-12-07). /tg javobiga CSP frame-ancestors qo'shiladi — u bor bo'lsa brauzer
X-Frame-Options'ni e'tiborsiz qoldiradi."""

from types import SimpleNamespace

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from werkzeug.wrappers import Response


def _run(path):
	from logistika.mini_app.iframe import allow_telegram_web

	response = Response("ok")
	allow_telegram_web(response=response, request=SimpleNamespace(path=path))
	return response


class TestMiniAppIframe(FrappeTestCase):
	def test_hook_registered(self):
		self.assertIn("logistika.mini_app.iframe.allow_telegram_web", frappe.get_hooks("after_request"))

	def test_tg_page_allows_web_telegram(self):
		csp = _run("/tg").headers.get("Content-Security-Policy")
		self.assertEqual(csp, "frame-ancestors 'self' https://web.telegram.org")

	def test_other_pages_untouched(self):
		for path in ("/app/order", "/api/method/ping", "/kabinet", "/tgx"):
			self.assertIsNone(_run(path).headers.get("Content-Security-Policy"), path)
