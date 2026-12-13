# Test bazaviy klassi (2026-12-13): Frappe v16'da FrappeTestCase eskirgan — u "eski" toifaga tushadi va
# ilovadagi HAMMA doctype testlari uchun test yozuvlarini oldindan yaratadi (Link'lar bo'ylab ERPNext/HRMS
# test ma'lumotlarigacha). v16'da IntegrationTestCase; v15'da (lokal bench) u yo'q — FrappeTestCase.

from contextlib import ExitStack, contextmanager
from unittest.mock import patch

import frappe

try:
	from frappe.tests import IntegrationTestCase
except ImportError:  # Frappe v15
	from frappe.tests.utils import FrappeTestCase as LogistikaTestCase
else:

	class LogistikaTestCase(IntegrationTestCase):
		"""Ilova testlari o'z ma'lumotini o'zi yaratadi. v16 doctype papkasidagi testlar uchun Link'lar
		bo'ylab ERPNext/HRMS test yozuvlarini yaratmoqchi bo'ladi (Payment Gateway va h.k.) — o'chiriladi."""

		@classmethod
		def setUpClass(cls):
			with patch("frappe.tests.classes.integration_test_case.make_test_records", return_value=[]):
				super().setUpClass()

__all__ = ["LogistikaTestCase", "prod_like"]


@contextmanager
def prod_like():
	"""Test ichida "test emas" rejimi (masalan forma tarixi — Version yozilsin).
	Frappe v15: frappe.flags.in_test; v16: frappe.in_test."""
	with ExitStack() as stack:
		stack.enter_context(patch.dict(frappe.flags, {"in_test": False}))
		if hasattr(frappe, "in_test"):
			stack.enter_context(patch.object(frappe, "in_test", False))
		yield
