from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import today

from logistika.erp_for_logistics import tracking
from logistika.erp_for_logistics.doctype.order_detail.order_detail import send_dispatched
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail
from logistika.erp_for_logistics.tests.utils import make_order, setup_logistika_settings

PLATE = "粤B12345"
CHAT_IDS = "logistika.erp_for_logistics.tracking.get_order_chat_ids"
SEND = "logistika.erp_for_logistics.tracking.send_message"
SEND_FILE = "logistika.erp_for_logistics.doctype.order_detail.order_detail.send_file"
NAKLADNOY = "/private/files/nakladnoy.pdf"


def with_nakladnoy(doc):
	for row in doc.furalar:
		frappe.db.set_value("Order Detail Fura", row.name, "nakladnoy", NAKLADNOY)
	return doc


class TestChinaTracking(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("tracking_test")
		setup_logistika_settings()
		self.order_a = make_order(kliyent="_T Track A", mahsulot_nomi="Profil")
		self.order_b = make_order(kliyent="_T Track B")
		self.od_a = make_order_detail(self.order_a.name, xitoy_mashina_nomeri=PLATE)
		self.od_b = make_order_detail(self.order_b.name, xitoy_mashina_nomeri=PLATE)

	def tearDown(self):
		frappe.db.rollback(save_point="tracking_test")

	def _row_for_plate(self):
		rows = [r for r in tracking.get_china_tracking_rows() if r["fura"] == PLATE]
		self.assertEqual(len(rows), 1)
		return rows[0]

	def test_grouped_by_plate(self):
		row = self._row_for_plate()
		self.assertEqual(set(row["order_details"]), {self.od_a.name, self.od_b.name})
		self.assertEqual(set(row["kliyentlar"]), {"_T Track A", "_T Track B"})

	def test_warehouse_order_detail_excluded(self):
		frappe.db.set_value("Order Detail Fura", self.od_a.furalar[0].name, "fakt_kelish_sanasi", today())
		self.assertEqual(self._row_for_plate()["order_details"], [self.od_b.name])

	def test_warehouse_visibility_tick(self):
		"""2026-12-09: oynaning boshidagi ptichka — fura omborchiga ko'rinadi (shu furadagi hamma mijozlarda)."""
		for od in (self.od_a, self.od_b):
			frappe.db.set_value("Order Detail Fura", od.furalar[0].name, "omborga_korinsin", 0)
		self.assertFalse(self._row_for_plate()["omborga"])
		self.assertEqual(tracking.set_warehouse_visible(PLATE, 1), 2)
		self.assertTrue(self._row_for_plate()["omborga"])
		for od in (self.od_a, self.od_b):
			self.assertEqual(frappe.db.get_value("Order Detail Fura", od.furalar[0].name, "omborga_korinsin"), 1)
		tracking.set_warehouse_visible(PLATE, 0)
		self.assertFalse(self._row_for_plate()["omborga"])
		js = open(frappe.get_app_path("logistika", "public", "js", "bugungi_joylashuv.js")).read()
		self.assertIn("set_warehouse_visible", js)

	def test_dialog_table_scrolls_inside_screen(self):
		# 2026-12-10: kichik ekranda gorizontal skroll oyna pastida doim ko'rinsin (jadval ichida skroll).
		js = open(frappe.get_app_path("logistika", "public", "js", "bugungi_joylashuv.js")).read()
		self.assertIn('class="tracking-scroll"', js)
		self.assertIn("max-height: calc(100vh - 260px)", js)
		self.assertIn("min-width: 980px", js)
		self.assertIn("position: sticky", js)

	def test_bulk_saves_and_sends_each_client(self):
		with patch(CHAT_IDS, side_effect=lambda order: [f"chat-{order}"]), patch(SEND, return_value=True) as send:
			result = tracking.save_and_send_china_now([{"fura": PLATE, "qayerdaligi": "Urumchi", "vaqt": "10:00:00"}])
		self.assertEqual(result, {"saved": 2, "sent": 2})
		self.assertEqual(send.call_count, 2)
		for od in (self.od_a, self.od_b):
			od.reload()
			self.assertEqual(len(od.kunlik_kuzatuv), 1)
			self.assertEqual(od.kunlik_kuzatuv[0].qayerdaligi, "Urumchi")
			self.assertEqual(od.kunlik_kuzatuv[0].yuborilgan, 1)
		self.assertEqual(self._row_for_plate()["oxirgi_joy"], "Urumchi")

	def test_bulk_updates_today_row(self):
		with patch(CHAT_IDS, return_value=["1"]), patch(SEND, return_value=True):
			tracking.save_and_send_china_now([{"fura": PLATE, "qayerdaligi": "Urumchi"}])
			tracking.save_and_send_china_now([{"fura": PLATE, "qayerdaligi": "Xorgos"}])
		self.od_a.reload()
		self.assertEqual(len(self.od_a.kunlik_kuzatuv), 1)
		self.assertEqual(self.od_a.kunlik_kuzatuv[0].qayerdaligi, "Xorgos")
		self.assertEqual(str(self.od_a.kunlik_kuzatuv[0].sana), today())

	def test_bulk_no_contact(self):
		with patch(CHAT_IDS, return_value=[]), patch(SEND) as send:
			result = tracking.save_and_send_china_now([{"fura": PLATE, "qayerdaligi": "Urumchi"}])
		send.assert_not_called()
		self.assertEqual(result, {"saved": 2, "sent": 0})
		self.od_a.reload()
		self.assertEqual(self.od_a.kunlik_kuzatuv[0].yuborilgan, 0)

	def test_empty_location_skipped(self):
		with patch(CHAT_IDS, return_value=["1"]), patch(SEND, return_value=True):
			result = tracking.save_and_send_china_now([{"fura": PLATE, "qayerdaligi": "  "}])
		self.assertEqual(result, {"saved": 0, "sent": 0})

	def test_send_dispatched_once(self):
		with_nakladnoy(self.od_a)
		with patch(CHAT_IDS, return_value=["1"]), patch(SEND_FILE, return_value=True) as send:
			self.assertEqual(send_dispatched(self.od_a.name), {"queued": 1})  # testda fon vazifasi darhol bajariladi
			self.assertEqual(send_dispatched(self.od_a.name), {"queued": 0})
		self.assertEqual(send.call_count, 1)
		row = frappe.get_doc("Order Detail Fura", self.od_a.furalar[0].name)
		self.assertEqual(row.jonatish_xabari_yuborildi, 1)
		self.assertEqual(str(row.fakt_chiqish_sanasi), today())

	def test_send_dispatched_needs_truck_choice_when_several(self):
		doc = with_nakladnoy(
			make_order_detail(self.order_a.name, furalar=[{"xitoy_mashina_nomeri": "_T X1"}, {"xitoy_mashina_nomeri": "_T X2"}])
		)
		with patch(CHAT_IDS, return_value=["1"]), patch(SEND_FILE, return_value=True) as send:
			with self.assertRaises(frappe.ValidationError):
				send_dispatched(doc.name)
			self.assertEqual(send_dispatched(doc.name, doc.furalar[1].name), {"queued": 1})
		self.assertIn("_T X2", send.call_args.kwargs["caption"])
		self.assertEqual(frappe.db.get_value("Order Detail Fura", doc.furalar[0].name, "jonatish_xabari_yuborildi"), 0)

	def test_bulk_update_tags_truck_row(self):
		with patch(CHAT_IDS, return_value=[]):
			tracking.save_and_send_china_now([{"fura": PLATE, "qayerdaligi": "Turpan"}])
		self.od_a.reload()
		self.assertEqual(self.od_a.kunlik_kuzatuv[0].fura, PLATE)

	def test_dispatched_message_identifies_cargo(self):
		with_nakladnoy(self.od_a)
		with patch(CHAT_IDS, return_value=["1"]), patch(SEND_FILE, return_value=True) as send, patch(
			"logistika.erp_for_logistics.tracking.chat_language", return_value="ru"
		):
			send_dispatched(self.od_a.name)
		text = send.call_args.kwargs["caption"]
		# Qisqa xabar (2026-11-19): qaysi yuk va qaysi fura — tafsilotlar kabinetda.
		self.assertEqual(text, f"🚚 <b>{self.od_a.name}</b> выехал с завода · 🚛 {PLATE}")


class TestKzTracking(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("kz_tracking_test")
		setup_logistika_settings()
		self.order = make_order(kliyent="_T KZ Track")
		self.kzt = frappe.get_doc(
			{"doctype": "KZ Transit", "sana": today(), "order": self.order.name, "kz_truck": "01A123BC"}
		).insert(ignore_permissions=True)
		# Kuzatuv "Yo'lga chiqdi"dan keyin boshlanadi (yangi transit — "Jo'nashga tayyor").
		frappe.db.set_value("KZ Transit", self.kzt.name, "holati", "Yo'lda")
		self.kzt.reload()

	def tearDown(self):
		frappe.db.rollback(save_point="kz_tracking_test")

	def test_rows_only_on_the_road(self):
		names = [r["kz_transit"] for r in tracking.get_kz_tracking_rows()]
		self.assertIn(self.kzt.name, names)
		frappe.db.set_value("KZ Transit", self.kzt.name, "fakt_yetib_borgan", today())
		names = [r["kz_transit"] for r in tracking.get_kz_tracking_rows()]
		self.assertNotIn(self.kzt.name, names)

	# ---------- "Yetib bordi" (2026-12-10): oynada har fura uchun tugma → izoh → tasdiq ----------
	def arrive(self, *args, **kwargs):
		with patch("frappe.db.commit"), patch(
			"logistika.erp_for_logistics.kz_gps_tracking._send_row_to_client", return_value=1
		) as send:
			result = tracking.mark_kz_arrived(self.kzt.name, *args, **kwargs)
		return result, send

	def test_arrived_sets_date_note_and_tells_client(self):
		result, send = self.arrive("Toshkent, mijoz ombori")
		send.assert_called_once()
		self.assertEqual(result["holati"], "Yakunlangan")
		self.kzt.reload()
		self.assertEqual((str(self.kzt.fakt_yetib_borgan), self.kzt.holati), (today(), "Yakunlangan"))
		row = self.kzt.slijeniya[-1]
		self.assertEqual(str(row.sana), today())
		self.assertIn("Toshkent, mijoz ombori", row.joylashuv)
		self.assertIn("Yetib bordi", row.joylashuv)
		self.assertNotIn(self.kzt.name, [r["kz_transit"] for r in tracking.get_kz_tracking_rows()])

	def test_arrived_without_message_to_client(self):
		_result, send = self.arrive("", yuborish=0)
		send.assert_not_called()
		self.kzt.reload()
		self.assertEqual(self.kzt.slijeniya[-1].joylashuv, "Yetib bordi")

	def test_arrived_only_once_and_only_on_the_road(self):
		self.arrive("Toshkent")
		with self.assertRaises(frappe.ValidationError):
			self.arrive("yana")

	def test_arrived_needs_write_permission(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				tracking.mark_kz_arrived(self.kzt.name, "x")
		finally:
			frappe.set_user("Administrator")

	def test_dialog_has_arrived_button(self):
		js = open(frappe.get_app_path("logistika", "public", "js", "bugungi_joylashuv.js")).read()
		self.assertIn("tr-arrived", js)
		self.assertIn("tracking.mark_kz_arrived", js)

	# ---------- Adashib "Yetib bordi" bosilsa — qaytarish (2026-12-10) ----------
	def undo(self):
		with patch("frappe.db.commit"):
			return tracking.undo_kz_arrived(self.kzt.name)

	def test_undo_puts_truck_back_on_the_road(self):
		self.arrive("adashib", yuborish=0)
		result = self.undo()
		self.assertEqual(result["holati"], "Yo'lda")
		self.kzt.reload()
		self.assertEqual((self.kzt.fakt_yetib_borgan, self.kzt.holati), (None, "Yo'lda"))
		self.assertFalse([r for r in self.kzt.slijeniya if (r.joylashuv or "").startswith("Yetib bordi")])
		self.assertIn(self.kzt.name, [r["kz_transit"] for r in tracking.get_kz_tracking_rows()])

	def test_undo_returns_order_details_to_on_the_way(self):
		from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail

		od = make_order_detail(self.order.name)
		frappe.db.set_value("Order Detail", od.name, "status", "В пути к доставке")
		with patch("logistika.erp_for_logistics.doctype.kz_transit.kz_transit.resolve_order_details_for_kz_truck", return_value=[od.name]):
			self.arrive("", yuborish=0)
			self.assertEqual(frappe.db.get_value("Order Detail", od.name, "status"), "Клиент получил")
			self.undo()
		self.assertEqual(frappe.db.get_value("Order Detail", od.name, "status"), "В пути к доставке")

	def test_clearing_date_in_form_also_reopens(self):
		self.arrive("", yuborish=0)
		self.kzt.reload()
		self.kzt.fakt_yetib_borgan = None
		self.kzt.save()
		self.assertEqual(frappe.db.get_value("KZ Transit", self.kzt.name, "holati"), "Yo'lda")

	def test_undo_only_for_arrived(self):
		with self.assertRaises(frappe.ValidationError):
			self.undo()

	def test_form_has_undo_button(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "doctype", "kz_transit", "kz_transit.js")).read()
		self.assertIn("tracking.undo_kz_arrived", js)

	def test_manual_location_saved_and_sent(self):
		with patch("frappe.db.commit"), patch(
			"logistika.erp_for_logistics.kz_gps_tracking._send_row_to_client", return_value=1
		) as send:
			result = tracking.save_and_send_kz_now([{"kz_transit": self.kzt.name, "joylashuv": "Almaty"}])
		self.assertEqual(result, {"saved": 1, "sent": 1})
		send.assert_called_once()
		self.kzt.reload()
		self.assertEqual(self.kzt.slijeniya[0].joylashuv, "Almaty")
		self.assertEqual(str(self.kzt.slijeniya[0].sana), today())
