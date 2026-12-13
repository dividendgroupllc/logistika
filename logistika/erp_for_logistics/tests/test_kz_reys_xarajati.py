"""KZ Transit'dan pulni ajratish (2026-12-06): KZ Reys Xarajati, Settings'dagi KZ sug'urta summasi,
Ichki logistika uchun sug'urta hujjati yuklash."""

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase


class TestKzReysSettings(FrappeTestCase):
	def test_settings_has_kz_reys_fields(self):
		meta = frappe.get_meta("Logistika Settings")
		for field in ("kz_sugurta_summasi", "kz_sugurta_valyutasi", "kz_xarajat_xodimi"):
			self.assertTrue(meta.has_field(field), field)


ILB, TLB, OM = "Ichki logistika bo'limi", "Tashqi logistika bo'limi", "Omborchi"


from logistika.erp_for_logistics.tests.test_ld_jarayon import ensure_user  # noqa: E402


class TestKzTransitRuxsat(FrappeTestCase):
	"""KZ Transit'da pul yo'q; Ichki logistika faqat sug'urta hujjatini yuklaydi."""

	def setUp(self):
		from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

		frappe.db.savepoint("kzt_rx")
		setup_logistika_settings()
		self.ilb = ensure_user("_t_kzt_ilb@example.com", ILB)
		self.tlb = ensure_user("_t_kzt_tlb@example.com", TLB)
		self.om = ensure_user("_t_kzt_om@example.com", OM)
		order = make_order(kliyent="_T KZT RX Mijoz")
		self.kzt = frappe.get_doc({"doctype": "KZ Transit", "sana": frappe.utils.today(), "order": order.name, "kz_truck": "_T KZTRX1"})
		self.kzt.db_insert()
		self.bx = ensure_user("_t_kzt_bx@example.com", "Buxgalter yordamchisi")
		self.order = order
		self.file = self._file(self.ilb)

	def _file(self, user, **extra):
		"""Brauzer yuklagandek: fayl hujjatga biriktirilmagan, egasi — yuklagan foydalanuvchi."""
		frappe.set_user(user)
		key = frappe.generate_hash(length=6)  # kontent noyob: Frappe bir xil kontentli fayllarga bitta URL beradi
		try:
			return frappe.get_doc({"doctype": "File", "file_name": f"_t_sugurta_{key}.txt", "content": f"polis {key}".encode(), "is_private": 1, **extra}).insert(ignore_permissions=True)
		finally:
			frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback(save_point="kzt_rx")

	def _upload(self, user, file=None):
		from logistika.erp_for_logistics.doctype.kz_transit.kz_transit import sugurta_hujjat_yuklash

		frappe.set_user(user)
		try:
			return sugurta_hujjat_yuklash(self.kzt.name, (file or self.file).file_url)
		finally:
			frappe.set_user("Administrator")

	def test_ichki_uploads_insurance_doc_only(self):
		self._upload(self.ilb)
		self.assertEqual(frappe.db.get_value("KZ Transit", self.kzt.name, "sugurta_hujjat"), self.file.file_url)
		self.assertEqual(frappe.db.get_value("File", self.file.name, "attached_to_name"), self.kzt.name)
		self.assertTrue(frappe.has_permission("KZ Transit", "read", user=self.ilb))
		self.assertFalse(frappe.has_permission("KZ Transit", "write", user=self.ilb))

	def test_other_role_cannot_upload(self):
		with self.assertRaises(frappe.PermissionError):
			self._upload(self.om)

	def test_tashqi_gets_no_money(self):
		meta = frappe.get_meta("KZ Transit")
		frappe.set_user(self.tlb)
		try:
			self.assertNotIn(1, meta.get_permlevel_access("read"))
			self.assertFalse(frappe.has_permission("KZ Reys Xarajati", "read"))
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(meta.get_field("sales_invoice").permlevel, 1)

	def test_kz_xarajat_xodimi_sees_missing_driver_amounts(self):
		from logistika.erp_for_logistics import ish_stoli
		from logistika.erp_for_logistics.doctype.kz_reys_xarajati.kz_reys_xarajati import get_or_create

		frappe.db.set_single_value("Logistika Settings", "kz_xarajat_xodimi", self.ilb)
		krx = get_or_create(self.kzt.name)  # hali jo'namagan — ro'yxatda yo'q
		base = ish_stoli._kz_reys_xarajati(self.ilb)["kpis"][0]["value"]
		frappe.db.set_value("KZ Transit", self.kzt.name, {"holati": "Yo'lda", "yolga_chiqqan_vaqt": frappe.utils.now_datetime()})
		section = ish_stoli._kz_reys_xarajati(self.ilb)
		self.assertEqual(section["kpis"][0]["value"], base + 1)
		row = next(r for r in section["lists"][0]["rows"] if r["route"] == ["Form", "KZ Reys Xarajati", krx.name])
		self.assertEqual(row["cells"][:2], [krx.name, "_T KZTRX1"])
		self.assertIsNone(ish_stoli._kz_reys_xarajati(self.tlb))
		frappe.db.set_value("KZ Reys Xarajati", krx.name, "haydovchi_summasi", 500)
		self.assertEqual(ish_stoli._kz_reys_xarajati(self.ilb)["kpis"][0]["value"], base)

	def test_cannot_take_someone_elses_file(self):  # tekshiruv: boshqa hujjatdagi maxfiy faylni "o'g'irlash"
		attached = self._file(self.ilb, attached_to_doctype="Order", attached_to_name=self.order.name)
		with self.assertRaises(frappe.PermissionError):
			self._upload(self.ilb, attached)
		self.assertEqual(frappe.db.get_value("File", attached.name, "attached_to_name"), self.order.name)
		with self.assertRaises(frappe.PermissionError):
			self._upload(self.ilb, self._file("Administrator"))

	def test_krx_assigned_even_when_operator_creates_transit(self):
		from logistika.erp_for_logistics.doctype.kz_reys_xarajati.kz_reys_xarajati import get_or_create

		frappe.db.set_single_value("Logistika Settings", "kz_xarajat_xodimi", self.bx)
		frappe.set_user(self.tlb)  # KZ Transit'ni Tashqi operator ochadi — KRX'ga ruxsati yo'q
		try:
			krx = get_or_create(self.kzt.name)
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("ToDo", {"reference_type": "KZ Reys Xarajati", "reference_name": krx.name, "allocated_to": self.bx, "status": "Open"}))
