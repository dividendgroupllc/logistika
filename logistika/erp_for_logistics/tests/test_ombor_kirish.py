"""Omborchi kirish himoyasi (2026-11-29): parol bilan kirgandan keyin joylashuv + selfi + Face ID
(passkey) — tasdiqlanmaguncha hamma narsa yopiq (faqat ruxsat etilgan yo'llar ochiq), yangi
telefonni admin tasdiqlaydi; har urinish jurnalga yoziladi."""

import base64
from io import BytesIO
from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from PIL import Image
from werkzeug.routing import RequestRedirect

from logistika.erp_for_logistics import ombor_kirish
from logistika.erp_for_logistics.tests.test_passkey import FakeAuthenticator

OMB = "_t_omb_kirish@example.com"
SID = "_t_sid_omborchi"


def selfie():
	buf = BytesIO()
	Image.new("RGB", (8, 8), (200, 150, 120)).save(buf, "JPEG")
	return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


class FakeRequest:
	def __init__(self, path, method="GET"):
		self.path = path
		self.method = method


class TestOmborKirish(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("omb_kirish")
		if not frappe.db.exists("User", OMB):
			user = frappe.get_doc({"doctype": "User", "email": OMB, "first_name": "Omb", "send_welcome_email": 0})
			user.append("roles", {"role": "Omborchi"})
			user.insert(ignore_permissions=True)
		frappe.db.set_single_value("Logistika Settings", "omborchi_kirish_himoyasi", 1)
		self.auth = FakeAuthenticator(b"omb-phone")
		patch("frappe.db.commit").start()
		self.notify = patch.object(ombor_kirish, "_notify_admins").start()
		frappe.form_dict.pop("cmd", None)

	def tearDown(self):
		patch.stopall()
		frappe.form_dict.pop("cmd", None)
		frappe.set_user("Administrator")
		frappe.cache().delete_keys("ombor_kirish:")
		frappe.cache().delete_keys("passkey:")
		frappe.db.rollback(save_point="omb_kirish")

	def as_omb(self, fn, *args, **kwargs):
		frappe.set_user(OMB)
		frappe.session.sid = SID
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def guard(self, path, method="GET", cmd=None):
		frappe.local.request = FakeRequest(path, method)

		def run():
			if cmd:  # set_user form_dict'ni tozalaydi — shundan keyin
				frappe.form_dict.cmd = cmd
			return ombor_kirish.guard_request()

		try:
			return self.as_omb(run)
		finally:
			frappe.local.request = None
			frappe.form_dict.pop("cmd", None)

	def steps(self):
		self.as_omb(ombor_kirish.save_location, 43.2567, 76.9286, 12)
		self.as_omb(ombor_kirish.save_selfie, selfie())
		return self.as_omb(ombor_kirish.begin_passkey)

	def enroll_and_approve(self):
		"""Birinchi kirish: telefon bog'lanadi → admin tasdiqlaydi."""
		begin = self.steps()
		self.assertEqual(begin["mode"], "create")
		result = self.as_omb(ombor_kirish.finish_passkey, frappe.as_json(self.auth.register(begin["options"])), "iPhone")
		self.assertFalse(result["ok"])
		ombor_kirish.approve_passkey(frappe.db.get_value("Omborchi Passkey", {"user": OMB}))

	def login(self):
		begin = self.steps()
		return self.as_omb(ombor_kirish.finish_passkey, frappe.as_json(self.auth.assert_(begin["options"])), "iPhone")

	# ---------- kim himoyalanadi ----------
	def test_unprotected_users_untouched(self):
		self.assertFalse(ombor_kirish.is_protected("Administrator"))
		self.assertTrue(ombor_kirish.is_protected(OMB))
		frappe.db.set_single_value("Logistika Settings", "omborchi_kirish_himoyasi", 0)
		self.assertFalse(ombor_kirish.is_protected(OMB))
		self.guard("/api/method/frappe.client.get_list")  # himoya o'chiq — o'tadi

	def test_missing_setting_field_is_safe(self):  # migrate'dan oldin kod yuklansa
		with patch.object(ombor_kirish.frappe.db, "get_single_value", side_effect=frappe.ValidationError):
			self.assertFalse(ombor_kirish.is_protected(OMB))

	# ---------- hammasi yopiq, ruxsat etilganlari ochiq ----------
	def test_protected_session_blocks_api_and_files(self):
		for path in ("/api/method/frappe.client.get_list", "/api/resource/Order", "/api/v2/document/Order", "/private/files/x.jpg",
				"/api/method/frappe.realtime.can_subscribe_doc", "/api/method/upload_file"):
			with self.assertRaises(frappe.PermissionError, msg=path):
				self.guard(path)

	def test_html_pages_redirect_to_verification(self):
		for path in ("/app/omborchi", "/printview", "/app", "/me", "/list"):
			with self.assertRaises(RequestRedirect, msg=path) as ctx:
				self.guard(path)
			self.assertTrue(ctx.exception.new_url.endswith("/ombor-kirish"))
		with self.assertRaises(frappe.PermissionError):
			self.guard("/printview", method="POST")

	def test_cmd_bypass_blocked(self):
		for path in ("/ombor-kirish", "/api/method/logistika.erp_for_logistics.ombor_kirish.status", "/assets/x.js", "/api/method/login"):
			with self.assertRaises(frappe.PermissionError, msg=path):
				self.guard(path, method="POST", cmd="frappe.client.get_list")
		self.guard("/api/method/login", method="POST", cmd="login")  # oddiy login

	def test_allowed_paths_pass(self):
		for path in ("/ombor-kirish", "/api/method/logistika.erp_for_logistics.ombor_kirish.status", "/api/method/login",
				"/api/method/logout", "/assets/x.js", "/files/logo.png", "/login"):
			self.guard(path)

	def test_token_auth_rejected_for_protected_user(self):
		with patch.object(ombor_kirish.frappe, "get_request_header", return_value="token abc:def"):
			with self.assertRaises(frappe.PermissionError):
				self.as_omb(ombor_kirish.auth_hook)
			ombor_kirish.auth_hook()  # Administrator — o'tadi

	# ---------- kirish oqimi ----------
	def test_new_phone_waits_for_admin_then_login(self):
		begin = self.steps()
		result = self.as_omb(ombor_kirish.finish_passkey, frappe.as_json(self.auth.register(begin["options"])), "iPhone")
		self.assertFalse(result["ok"])
		self.assertTrue(result["pending"])
		self.notify.assert_called_once()
		with self.assertRaises(frappe.PermissionError):
			self.guard("/api/method/frappe.client.get_list")
		with self.assertRaisesRegex(frappe.ValidationError, "admin"):
			self.as_omb(ombor_kirish.begin_passkey)  # tasdiqlanmagan telefon
		ombor_kirish.approve_passkey(frappe.db.get_value("Omborchi Passkey", {"user": OMB}))
		result = self.login()
		self.assertEqual((result["ok"], result["redirect"]), (True, "/app/omborchi-telefon"))
		self.guard("/api/method/frappe.client.get_list")  # endi o'tadi
		log = frappe.get_last_doc("Omborchi Kirish", filters={"user": OMB, "natija": "Muvaffaqiyatli"})
		self.assertEqual((round(log.lat, 4), round(log.lng, 4)), (43.2567, 76.9286))
		self.assertTrue(log.selfi and log.selfi.startswith("/private/files/"))
		self.assertTrue(log.passkey)

	def test_only_system_manager_approves(self):
		self.steps()
		with self.assertRaises(frappe.PermissionError):
			self.as_omb(ombor_kirish.approve_passkey, "x")

	def test_steps_after_verified_rejected(self):
		self.enroll_and_approve()
		self.login()
		with self.assertRaises(frappe.ValidationError):
			self.as_omb(ombor_kirish.save_location, 1, 1, 5)

	def test_steps_only_for_protected_users(self):
		with self.assertRaises(frappe.PermissionError):
			ombor_kirish.save_location(43.2, 76.9, 10)  # Administrator

	def test_passkey_without_location_or_selfie_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.as_omb(ombor_kirish.begin_passkey)
		self.as_omb(ombor_kirish.save_location, 43.2, 76.9, 20)
		with self.assertRaises(frappe.ValidationError):
			self.as_omb(ombor_kirish.begin_passkey)

	def test_failed_attempt_logged_separately(self):
		self.enroll_and_approve()
		begin = self.steps()
		other = FakeAuthenticator(b"boshqa-telefon")
		with self.assertRaises(frappe.ValidationError):
			self.as_omb(ombor_kirish.finish_passkey, frappe.as_json(other.assert_(begin["options"])), "Android")
		self.assertTrue(frappe.db.exists("Omborchi Kirish", {"user": OMB, "natija": "Rad etildi"}))
		with self.assertRaises(frappe.PermissionError):
			self.guard("/api/method/frappe.client.get_list")
		# keyin to'g'ri telefon bilan — kiradi, rad etilgan yozuv saqlanib qoladi
		self.as_omb(ombor_kirish.finish_passkey, frappe.as_json(self.auth.assert_(self.as_omb(ombor_kirish.begin_passkey)["options"])), "iPhone")
		self.assertTrue(frappe.db.exists("Omborchi Kirish", {"user": OMB, "natija": "Rad etildi"}))

	def test_garbage_credential_is_validation_error_and_logged(self):
		self.enroll_and_approve()
		self.steps()
		for garbage in ("[]", '{"id": "%%%", "response": {"clientDataJSON": "!!"}}'):
			with self.assertRaises(frappe.ValidationError):
				self.as_omb(ombor_kirish.finish_passkey, garbage)
		self.assertEqual(frappe.db.count("Omborchi Kirish", {"user": OMB, "natija": "Rad etildi"}), 2)

	def test_bad_location_and_selfie_rejected(self):
		with self.assertRaises(frappe.ValidationError):
			self.as_omb(ombor_kirish.save_location, 200, 76.9, 10)
		self.as_omb(ombor_kirish.save_location, 43.2, 76.9, 10)
		with self.assertRaises(frappe.ValidationError):
			self.as_omb(ombor_kirish.save_selfie, "data:image/jpeg;base64," + base64.b64encode(b"rasm emas").decode())

	def test_login_resets_state_and_boot_flag(self):
		self.enroll_and_approve()
		self.login()
		self.as_omb(ombor_kirish.on_session_creation)  # yangi login — qayta tasdiqlash
		boot = frappe._dict()
		self.as_omb(ombor_kirish.boot, boot)
		self.assertEqual(boot.ombor_kirish_kerak, "/ombor-kirish")

	# ---------- Face ID'siz: telefon kaliti (2026-12-09) ----------
	# iPhone'da iCloud Keychain o'chiq bo'lsa passkey yaratilmaydi — telefon brauzeriga HttpOnly cookie
	# bilan maxfiy kalit beriladi; admin bir marta tasdiqlaydi; keyin joylashuv + selfi + shu telefon.
	def dev_login(self, token=None):
		self.as_omb(ombor_kirish.save_location, 43.2567, 76.9286, 12)
		self.as_omb(ombor_kirish.save_selfie, selfie())
		with patch.object(ombor_kirish, "_cookie_token", return_value=token), patch.object(ombor_kirish, "_set_cookie_token") as set_cookie:
			result = self.as_omb(ombor_kirish.device_login, "iPhone Safari")
		return result, (set_cookie.call_args[0][0] if set_cookie.called else None)

	def dev_enroll_and_approve(self):
		result, token = self.dev_login()
		ombor_kirish.approve_passkey(frappe.db.get_value("Omborchi Passkey", {"user": OMB}))
		return token

	def test_device_key_new_phone_waits_for_admin_then_login(self):
		result, token = self.dev_login()
		self.assertEqual((result["ok"], result["pending"]), (False, True))
		self.assertTrue(token and len(token) >= 32)
		row = frappe.get_doc("Omborchi Passkey", {"user": OMB})
		self.assertEqual((row.turi, row.holat), ("Telefon kaliti", "Kutilmoqda"))
		self.assertNotIn(token, row.credential_id)  # bazada faqat xeshi
		self.notify.assert_called_once()
		with self.assertRaisesRegex(frappe.ValidationError, "admin"):
			self.dev_login(token)
		with self.assertRaises(frappe.PermissionError):
			self.guard("/api/method/frappe.client.get_list")
		ombor_kirish.approve_passkey(row.name)
		result, new_cookie = self.dev_login(token)
		self.assertEqual((result["ok"], result["redirect"]), (True, "/app/omborchi-telefon"))
		self.assertIsNone(new_cookie)
		self.guard("/api/method/frappe.client.get_list")  # endi o'tadi
		log = frappe.get_last_doc("Omborchi Kirish", filters={"user": OMB, "natija": "Muvaffaqiyatli"})
		self.assertEqual(log.passkey, row.name)
		self.assertTrue(log.selfi)

	def test_device_key_other_phone_rejected_and_logged(self):
		self.dev_enroll_and_approve()
		for token in (None, "boshqa-telefon-kaliti-" + "x" * 30):
			with self.assertRaisesRegex(frappe.ValidationError, "bog'lanmagan"):
				self.dev_login(token)
		self.assertEqual(frappe.db.count("Omborchi Kirish", {"user": OMB, "natija": "Rad etildi"}), 2)
		self.assertEqual(frappe.db.count("Omborchi Passkey", {"user": OMB}), 1)  # yangi telefon o'zi qo'shilmaydi
		with self.assertRaises(frappe.PermissionError):
			self.guard("/api/method/frappe.client.get_list")

	def test_device_key_needs_location_and_selfie(self):
		with patch.object(ombor_kirish, "_cookie_token", return_value=None), patch.object(ombor_kirish, "_set_cookie_token"):
			with self.assertRaises(frappe.ValidationError):
				self.as_omb(ombor_kirish.device_login)
			self.as_omb(ombor_kirish.save_location, 43.2, 76.9, 20)
			with self.assertRaises(frappe.ValidationError):
				self.as_omb(ombor_kirish.device_login)
		self.assertFalse(frappe.db.exists("Omborchi Passkey", {"user": OMB}))

	def test_face_id_path_ignores_device_key(self):
		from logistika.erp_for_logistics import passkey

		self.dev_enroll_and_approve()
		self.assertEqual(self.as_omb(ombor_kirish.status)["usul"], "kalit")
		with self.assertRaisesRegex(frappe.ValidationError, "telefon kaliti"):
			self.as_omb(ombor_kirish.begin_passkey)
		self.assertEqual(passkey.assertion_options(OMB)["allowCredentials"], [])

	def test_face_id_account_cannot_switch_to_device_key(self):
		self.enroll_and_approve()
		self.assertEqual(self.as_omb(ombor_kirish.status)["usul"], "faceid")
		with self.assertRaisesRegex(frappe.ValidationError, "bog'lanmagan"):
			self.dev_login()


class TestOmborKirishChegara(FrappeTestCase):
	"""2026-12-10: urinishlar chegarasi IP bo'yicha emas, akkaunt bo'yicha — ombordagi hamma telefon
	bitta Wi-Fi / operator IP'sidan chiqadi; IP bo'yicha bo'lsa bir omborchi hammasini bloklardi."""

	def setUp(self):
		frappe.cache().delete_keys("ombor_kirish_rl:")
		frappe.local.request = FakeRequest("/api/method/x", "POST")
		frappe.local.request_ip = "10.0.0.1"
		self.fn = ombor_kirish._per_user_limit(2, 60)(lambda: "ok")

	def tearDown(self):
		frappe.local.request = None
		frappe.set_user("Administrator")
		frappe.cache().delete_keys("ombor_kirish_rl:")

	def call_as(self, user):
		frappe.set_user(user)
		try:
			return self.fn()
		finally:
			frappe.set_user("Administrator")

	def test_limit_is_per_account_not_per_ip(self):
		self.assertEqual([self.call_as("Guest"), self.call_as("Guest")], ["ok", "ok"])
		with self.assertRaises(frappe.RateLimitExceededError):
			self.call_as("Guest")
		self.assertEqual(self.call_as("Administrator"), "ok")  # xuddi shu IP, boshqa akkaunt — ochiq

	def test_login_endpoints_use_account_limit(self):
		import inspect

		src = inspect.getsource(ombor_kirish)
		self.assertNotIn("@rate_limit(", src)
		self.assertEqual(src.count("@_per_user_limit("), 5)
