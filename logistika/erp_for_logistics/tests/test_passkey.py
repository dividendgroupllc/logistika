"""Passkey (WebAuthn, Face ID) tekshiruvi (2026-11-29): telefon authenticator'i `cryptography`
bilan soxtalanadi — ES256 kalit, authenticatorData, clientDataJSON."""

import hashlib
import json
import struct

import frappe
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from logistika.testing import LogistikaTestCase as FrappeTestCase

from logistika.erp_for_logistics import passkey
from logistika.erp_for_logistics.passkey import b64d, b64e

USER = "_t_passkey@example.com"
OTHER = "_t_passkey2@example.com"


class FakeAuthenticator:
	def __init__(self, cred_id=b"cred-1"):
		self.key = ec.generate_private_key(ec.SECP256R1())
		self.cred_id = cred_id
		self.count = 0

	def auth_data(self, flags=0x05, count=None):
		rp_id = passkey.rp()[0]
		return hashlib.sha256(rp_id.encode()).digest() + bytes([flags]) + struct.pack(">I", self.count if count is None else count)

	def client_data(self, kind, challenge, origin=None):
		return json.dumps({"type": kind, "challenge": challenge, "origin": origin or passkey.rp()[1]}).encode()

	def register(self, options, **kw):
		spki = self.key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
		return {
			"id": b64e(self.cred_id),
			"type": "public-key",
			"response": {
				"clientDataJSON": b64e(self.client_data("webauthn.create", options["challenge"], kw.get("origin"))),
				"authenticatorData": b64e(self.auth_data(kw.get("flags", 0x45))),
				"publicKey": b64e(spki),
				"publicKeyAlgorithm": -7,
			},
		}

	def assert_(self, options, flags=0x05, count=None, origin=None, challenge=None):
		self.count += 1
		data = self.auth_data(flags, count)
		client = self.client_data("webauthn.get", challenge or options["challenge"], origin)
		sig = self.key.sign(data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
		return {
			"id": b64e(self.cred_id),
			"type": "public-key",
			"response": {"clientDataJSON": b64e(client), "authenticatorData": b64e(data), "signature": b64e(sig)},
		}


class TestPasskey(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("passkey")
		for email in (USER, OTHER):
			if not frappe.db.exists("User", email):
				frappe.get_doc({"doctype": "User", "email": email, "first_name": email.split("@")[0], "send_welcome_email": 0}).insert(ignore_permissions=True)
		self.auth = FakeAuthenticator()

	def tearDown(self):
		frappe.cache().delete_keys("passkey:")
		frappe.db.rollback(save_point="passkey")

	def registered(self, user=USER, auth=None):
		auth = auth or self.auth
		return passkey.verify_registration(user, auth.register(passkey.registration_options(user)))

	def test_register_and_assert_ok(self):
		name = self.registered()
		self.assertEqual(frappe.db.get_value("Omborchi Passkey", name, "user"), USER)
		options = passkey.assertion_options(USER)
		self.assertEqual([c["id"] for c in options["allowCredentials"]], [b64e(b"cred-1")])
		self.assertEqual(passkey.verify_assertion(USER, self.auth.assert_(options)), name)
		self.assertEqual(frappe.db.get_value("Omborchi Passkey", name, "sign_count"), 1)

	def test_wrong_challenge_rejected(self):
		self.registered()
		options = passkey.assertion_options(USER)
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_assertion(USER, self.auth.assert_(options, challenge=b64e(b"boshqa")))

	def test_replay_rejected(self):
		self.registered()
		cred = self.auth.assert_(passkey.assertion_options(USER))
		passkey.verify_assertion(USER, cred)
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_assertion(USER, cred)  # challenge bir martalik

	def test_other_users_credential_rejected(self):
		self.registered(OTHER)
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_assertion(USER, self.auth.assert_(passkey.assertion_options(USER)))

	def test_sign_count_regression_rejected(self):
		self.registered()
		passkey.verify_assertion(USER, self.auth.assert_(passkey.assertion_options(USER), count=5))
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_assertion(USER, self.auth.assert_(passkey.assertion_options(USER), count=3))

	def test_zero_counter_authenticator_allowed(self):  # Apple passkey'lari doim 0 beradi
		self.registered()
		for _i in range(2):
			passkey.verify_assertion(USER, self.auth.assert_(passkey.assertion_options(USER), count=0))

	def test_wrong_origin_rejected(self):
		self.registered()
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_assertion(USER, self.auth.assert_(passkey.assertion_options(USER), origin="https://evil.example"))

	def test_user_verification_flag_required(self):
		self.registered()
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_assertion(USER, self.auth.assert_(passkey.assertion_options(USER), flags=0x01))  # UP bor, UV yo'q

	def test_bad_signature_rejected(self):
		self.registered()
		cred = self.auth.assert_(passkey.assertion_options(USER))
		sig = bytearray(b64d(cred["response"]["signature"]))
		sig[-1] ^= 0xFF
		cred["response"]["signature"] = b64e(bytes(sig))
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_assertion(USER, cred)

	def test_registration_wrong_origin_rejected(self):
		options = passkey.registration_options(USER)
		with self.assertRaises(frappe.ValidationError):
			passkey.verify_registration(USER, self.auth.register(options, origin="https://evil.example"))
