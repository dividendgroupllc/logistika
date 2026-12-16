"""Yuklar kuzatuvi sahifasi (2026-11-26): har Xitoy fura yuki — bitta qator: qayerda (zavodda /
Xitoyda yo'lda — oxirgi joy / omborda), yuk, KZ fura va omborga kirishi, hujjatlar, KZ yo'l, yetib borish."""

from unittest.mock import patch

import frappe
from logistika.testing import LogistikaTestCase as FrappeTestCase
from frappe.utils import add_days, today

from logistika.erp_for_logistics import yuklar_kuzatuvi as yk
from logistika.erp_for_logistics.doctype.order_detail.test_order_detail import make_order_detail, pekin_rows
from logistika.erp_for_logistics.tests.mini_app_utils import raw_insert
from logistika.erp_for_logistics.tests.utils import ensure_ombor, make_order, setup_logistika_settings

PLATE = "粤B66001"
KZ = "01A660KZ"


class TestYuklarKuzatuvi(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("yk")
		setup_logistika_settings()
		self.ombor = ensure_ombor()
		self.order = make_order(kliyent="_T YK Mijoz")
		frappe.db.set_value("Order", self.order.name, "yetkazish_sanasi", add_days(today(), 10))
		self.od = make_order_detail(self.order.name, xitoy_mashina_nomeri=PLATE, pekin_list=pekin_rows((1000, 2), (500, 1)))
		self.fura = self.od.furalar[0]
		patch.object(yk, "_last_fixes", return_value=None).start()  # testda Traccar'ga so'rov yo'q

	def tearDown(self):
		patch.stopall()
		frappe.db.rollback(save_point="yk")

	def row(self, **kw):
		rows = [r for r in yk.rows(**kw)["rows"] if r["order_detail"] == self.od.name]
		return rows[0] if rows else None

	def set_fura(self, **values):
		frappe.db.set_value("Order Detail Fura", self.fura.name, values)

	def track(self, sana, joy):
		frappe.get_doc(
			{"doctype": "Internal Logistics Tracking", "parent": self.od.name, "parenttype": "Order Detail",
			 "parentfield": "kunlik_kuzatuv", "fura": PLATE, "sana": sana, "qayerdaligi": joy}
		).db_insert()

	def load_kz(self):
		raw_insert({"doctype": "KZ Truck Loading", "sana": today(), "order": self.order.name, "kz_truck": KZ, "ombor": self.ombor,
			"yuklar": [{"order": self.od.name, "china_truck": PLATE, "part_name": "P0", "quantity": 10, "fakt_ortilgan": 10}]})

	# ---------- Xitoy tomoni ----------
	def test_factory_row_with_cargo(self):
		r = self.row()
		self.assertEqual((r["order"], r["client"], r["plate"], r["bosqich"]), (self.order.name, "_T YK Mijoz", PLATE, "zavodda"))
		self.assertEqual(r["qayerda"]["turi"], "zavodda")
		self.assertEqual([(y["nomi"], y["soni"]) for y in r["yuk"]], [("P0", 10), ("P1", 10)])
		self.assertAlmostEqual(r["kub"], 3)
		self.assertEqual(r["ichki"], self.fura.ichki_deklaratsiya)

	def test_on_road_shows_last_location(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -3))
		self.track(add_days(today(), -2), "Urumchi")
		self.track(add_days(today(), -1), "Xorgos chegarasi")
		r = self.row()
		self.assertEqual(r["bosqich"], "xitoy_yolda")
		self.assertEqual((r["qayerda"]["turi"], r["qayerda"]["joy"]), ("yolda", "Xorgos chegarasi"))

	def test_on_road_without_pekin_list_flagged(self):  # 2026-11-28: qizil qator
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -1))
		self.assertFalse(self.row()["pekin_yoq"])  # pekin list bor
		bare = make_order_detail(self.order.name, xitoy_mashina_nomeri="粤B66002", zavoddan_chiqish_sanasi=today())
		frappe.db.set_value("Order Detail Fura", bare.furalar[0].name, "fakt_chiqish_sanasi", add_days(today(), -1))
		r = [r for r in yk.rows()["rows"] if r["order_detail"] == bare.name][0]
		self.assertEqual((r["bosqich"], r["yuk"], r["pekin_yoq"]), ("xitoy_yolda", [], True))

	def test_factory_without_pekin_list_not_flagged(self):
		bare = make_order_detail(self.order.name, xitoy_mashina_nomeri="粤B66002")
		r = [r for r in yk.rows()["rows"] if r["order_detail"] == bare.name][0]
		self.assertEqual((r["bosqich"], r["pekin_yoq"]), ("zavodda", False))

	def test_where_shows_target_warehouse_and_last_location(self):  # 2026-11-29
		self.assertEqual(self.row()["ombor"], self.ombor)  # alohida ustun: Order Detail'dagi ombor
		self.assertEqual(self.row()["qayerda"]["ombor"], self.ombor)  # zavodda — qaysi omborga
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -3))
		self.track(add_days(today(), -1), "Urumchi")
		q = self.row()["qayerda"]
		self.assertEqual((q["turi"], q["joy"], q["ombor"]), ("yolda", "Urumchi", self.ombor))
		self.set_fura(fakt_kelish_sanasi=today())
		q = self.row()["qayerda"]
		self.assertEqual((q["turi"], q["joy"], q["ombor"]), ("ombor", "Urumchi", self.ombor))

	def test_delivery_address_from_order(self):  # 2026-12-09: qayerda tushiriladi — Order'dagi yetkazish manzili
		frappe.db.set_value("Order", self.order.name, "yetkazish_manzili", None)
		self.assertIsNone(self.row()["manzil"])
		frappe.db.set_value("Order", self.order.name, "yetkazish_manzili", "Toshkent, Sergeli ombori")
		self.assertEqual(self.row()["manzil"], "Toshkent, Sergeli ombori")

	def test_telegram_flag(self):
		self.assertFalse(self.row()["telegram"])
		contact = frappe.get_doc({"doctype": "Contact", "first_name": "_T YK TG", "telegram_chat_id": "990011",
			"links": [{"link_doctype": "Customer", "link_name": "_T YK Mijoz"}]}).insert(ignore_permissions=True)
		self.assertTrue(self.row()["telegram"])
		frappe.db.set_value("Contact", contact.name, "telegram_chat_id", "")
		self.assertFalse(self.row()["telegram"])

	def test_scale_difference_shown_as_problem(self):  # 2026-11-29
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -3), fakt_kelish_sanasi=today())
		raw_insert({"doctype": "Warehouse Intake", "sana": today(), "fura": PLATE, "ombor": self.ombor, "tarozi_farq": 18,
			"tarozi_yuk_vazni": 23.6, "items": [{"order": self.od.name, "part_name": "P0", "quantity": 1, "fakt_qty": 1}]})
		r = self.row()
		self.assertEqual(r["qayerda"]["tarozi_farq"], 18)
		self.assertTrue(r["tarozi_muammo"])

	def test_intake_weights_and_photos_shown(self):  # 2026-12-16: 卸货重量及照片 — Warehouse Intake ma'lumoti
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -3), fakt_kelish_sanasi=today())
		raw_insert({"doctype": "Warehouse Intake", "sana": today(), "fura": PLATE, "ombor": self.ombor, "tarozi_farq": 37.3,
			"kirish_vazni": 33.06, "chiqish_vazni": 31.26, "tarozi_yuk_vazni": 1.8,
			"items": [{"order": self.od.name, "part_name": "P0", "quantity": 1, "fakt_qty": 1}],
			"rasmlar": [{"bosqich": "Kirish", "rasm": "/private/files/_t_kirish.jpg"},
				{"bosqich": "Tushirilgan", "rasm": "/private/files/_t_tush.jpg"},
				{"bosqich": "Chiqish tarozi", "rasm": ""}]})
		q = self.row()["qayerda"]
		self.assertEqual((q["kirish_vazni"], q["chiqish_vazni"], q["tarozi_yuk_vazni"]), (33.06, 31.26, 1.8))
		self.assertEqual(q["rasmlar"], [{"bosqich": "Kirish", "rasm": "/private/files/_t_kirish.jpg"},
			{"bosqich": "Tushirilgan", "rasm": "/private/files/_t_tush.jpg"}])

	def test_small_scale_difference_is_fine(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -3), fakt_kelish_sanasi=today())
		raw_insert({"doctype": "Warehouse Intake", "sana": today(), "fura": PLATE, "ombor": self.ombor, "tarozi_farq": -4,
			"items": [{"order": self.od.name, "part_name": "P0", "quantity": 1, "fakt_qty": 1}]})
		self.assertFalse(self.row()["tarozi_muammo"])

	def test_kz_loading_scale_difference(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": KZ}, docstatus=0)
		raw_insert({"doctype": "KZ Truck Loading", "sana": today(), "order": self.order.name, "kz_truck": KZ, "ombor": self.ombor, "tarozi_farq": -22,
			"yuklar": [{"order": self.od.name, "china_truck": PLATE, "part_name": "P0", "quantity": 10, "fakt_ortilgan": 10}]})
		r = self.row()
		self.assertEqual(r["kz"][0]["tarozi_farq"], -22)
		self.assertTrue(r["tarozi_muammo"])

	def test_in_warehouse_with_planned_kz_truck(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -3), fakt_kelish_sanasi=add_days(today(), -1))
		raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": KZ, "omborga_kirish_sanasi": today()}, docstatus=0)
		r = self.row()
		self.assertEqual(r["bosqich"], "omborda")
		self.assertEqual((r["qayerda"]["turi"], r["qayerda"]["ombor"]), ("ombor", self.ombor))
		self.assertEqual([(k["truck"], str(k["kirish"]), k["reja"]) for k in r["kz"]], [(KZ, today(), True)])

	# ---------- KZ tomoni ----------
	def test_kz_on_road_with_documents_and_location(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": KZ, "omborga_kirish_sanasi": add_days(today(), -2)}, docstatus=0)
		self.load_kz()
		raw_insert({"doctype": "Logistic Documentation", "order": self.order.name, "kz_truck": KZ, "status": "Tranzitniy oformleniya qilinyapti", "ed_cmr_tayyor": 1}, docstatus=0)
		raw_insert({"doctype": "Xitoy Eksport Hujjati", "order": self.order.name, "status": "Yakunlandi", "furalar": [{"fura": KZ, "order_detail": self.od.name}]}, docstatus=0)
		raw_insert({"doctype": "KZ Transit", "order": self.order.name, "kz_truck": KZ, "holati": "Yo'lda", "yolga_chiqqan_vaqt": add_days(today(), -1),
			"slijeniya": [{"sana": add_days(today(), -1), "joylashuv": "Almaty"}, {"sana": today(), "joylashuv": "Shymkent"}]}, docstatus=0)
		r = self.row()
		self.assertEqual(r["bosqich"], "kz_yolda")
		k = r["kz"][0]
		self.assertEqual((k["truck"], k["reja"], k["xeh"], k["ld"], k["ed"], k["joy"]), (KZ, False, "Yakunlandi", "Tranzitniy oformleniya qilinyapti", 1, "Shymkent"))
		self.assertEqual(str(k["chiqdi"]), add_days(today(), -1))
		self.assertEqual((str(r["eta"]["sana"]), r["eta"]["fakt"]), (add_days(today(), 10), False))

	def test_delivered_listed_last(self):
		# 2026-12-04: yetkazilganlar ham ro'yxatda — eng oxirida.
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -9), fakt_kelish_sanasi=add_days(today(), -7))
		self.load_kz()
		raw_insert({"doctype": "KZ Transit", "order": self.order.name, "kz_truck": KZ, "holati": "Yakunlangan",
			"yolga_chiqqan_vaqt": add_days(today(), -5), "fakt_yetib_borgan": add_days(today(), -1)}, docstatus=0)
		all_rows = yk.rows()["rows"]
		stages = [r["bosqich"] == "yetkazildi" for r in all_rows]
		self.assertIn(True, stages)
		self.assertEqual(stages, sorted(stages))  # avval yo'ldagilar, keyin yetkazilganlar
		r = self.row()
		self.assertEqual(r["bosqich"], "yetkazildi")
		self.assertEqual((str(r["eta"]["sana"]), r["eta"]["fakt"]), (add_days(today(), -1), True))

	def test_late_plan_flagged(self):
		frappe.db.set_value("Order", self.order.name, "yetkazish_sanasi", add_days(today(), -1))
		self.assertTrue(self.row()["eta"]["kech"])

	# ---------- 2026-12-11: zavod, qayerdan yuklanadi, belgilar, necha kun kech ----------
	def test_days_late(self):
		frappe.db.set_value("Order", self.order.name, "yetkazish_sanasi", add_days(today(), -3))
		eta = self.row()["eta"]
		self.assertEqual((eta["kech"], eta["kech_kun"]), (True, 3))

	def test_on_time_has_no_delay(self):
		eta = self.row()["eta"]  # reja: 10 kundan keyin
		self.assertEqual((eta["kech"], eta["kech_kun"]), (False, 0))

	def test_delivered_late_shows_days(self):
		frappe.db.set_value("Order", self.order.name, "yetkazish_sanasi", add_days(today(), -4))
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -9), fakt_kelish_sanasi=add_days(today(), -7))
		self.load_kz()
		raw_insert({"doctype": "KZ Transit", "order": self.order.name, "kz_truck": KZ, "holati": "Yakunlangan",
			"yolga_chiqqan_vaqt": add_days(today(), -5), "fakt_yetib_borgan": add_days(today(), -1)}, docstatus=0)
		eta = self.row()["eta"]
		self.assertEqual((eta["fakt"], eta["kech"], eta["kech_kun"]), (True, True, 3))

	def test_factory_of_truck_from_pekin_list(self):
		r = self.row()
		self.assertEqual(r["zavodlar"], [self.order.xitoy_postavshik])

	def test_factory_without_pekin_list_from_order(self):
		bare = make_order_detail(self.order.name, xitoy_mashina_nomeri="粤B66002")
		r = [r for r in yk.rows()["rows"] if r["order_detail"] == bare.name][0]
		self.assertEqual(r["zavodlar"], [self.order.xitoy_postavshik])

	def test_loading_place_from_order(self):
		frappe.db.set_value("Order", self.order.name, "yuklash_joyi", "Foshan, Nanzhuang")
		self.assertEqual(self.row()["yuklash_joyi"], "Foshan, Nanzhuang")

	def test_order_flags_shown(self):
		self.assertEqual(self.row()["belgilar"], [])
		frappe.db.set_value("Order", self.order.name, {"xavfli_yuk": 1, "zavod_yetkazadi": 1})
		self.assertEqual(self.row()["belgilar"], ["xavfli_yuk", "zavod_yetkazadi"])
		frappe.db.set_value("Order", self.order.name, {"xavfli_yuk": 0, "zavod_yetkazadi": 0, "sborniy_zakaz": 1})
		self.assertEqual(self.row()["belgilar"], ["sborniy_zakaz"])

	def test_page_shows_factory_place_flags_and_delay(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		for key in ("kech_kun", "belgilar", "yuklash_joyi", "zavodlar"):
			self.assertIn(key, js)

	def test_same_order_rows_adjacent(self):
		# Sahifada har Order o'z rangida — uning qatorlari yonma-yon turishi kerak.
		other = make_order(kliyent="_T YK Mijoz 2")
		make_order_detail(other.name, xitoy_mashina_nomeri="粤B66002")
		make_order_detail(self.order.name, xitoy_mashina_nomeri="粤B66003")
		real = frappe.get_all

		def shuffled(doctype, **kw):  # fura qatorlari aralash tartibda kelsa ham
			rows = real(doctype, **kw)
			if doctype != "Order Detail Fura":
				return rows
			created = {r.parent: frappe.db.get_value("Order Detail", r.parent, "creation") for r in rows}
			return sorted(rows, key=lambda r: created[r.parent])  # 1-Order, 2-Order, yana 1-Order

		with patch.object(yk.frappe, "get_all", side_effect=shuffled):
			orders = [r["order"] for r in yk.rows()["rows"] if r["order"] in (self.order.name, other.name)]
		seen = []
		for o in orders:
			if not seen or seen[-1] != o:
				self.assertNotIn(o, seen, orders)
				seen.append(o)

	# ---------- xarita (2026-11-28) ----------
	def on_road(self, **kw):
		data = {"doctype": "KZ Transit", "order": self.order.name, "kz_truck": KZ, "holati": "Yo'lda", "yolga_chiqqan_vaqt": add_days(today(), -2)}
		data.update(kw)
		return raw_insert(data, docstatus=0)

	def gps(self):
		points = [
			{"lat": 44.2, "lng": 80.4, "time": f"{add_days(today(), -2)} 08:00:00", "speed": 0, "course": 0},
			{"lat": 43.6, "lng": 77.0, "time": f"{add_days(today(), -1)} 12:00:00", "speed": 40, "course": 90},
			{"lat": 42.3, "lng": 69.6, "time": f"{today()} 09:30:00", "speed": 52, "course": 180},
		]
		return patch.object(yk.xarita, "_positions", return_value=points).start()

	# ---------- GPS offline — qizil miltillash (2026-11-28) ----------
	def kz_on_road(self, device=None):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": KZ, "gps_device_id": device}, docstatus=0)
		self.load_kz()
		self.on_road()

	def test_kz_gps_offline_flagged(self):
		self.kz_on_road("DEV-YK1")
		patch.object(yk, "_last_fixes", return_value={"DEV-YK1": "2026-01-01T00:00:00Z"}).start()
		r = self.row()
		self.assertEqual((r["bosqich"], r["gps_offline"], r["kz"][0]["gps"]), ("kz_yolda", True, "offline"))
		self.assertEqual(r["kz"][0]["gps_vaqt"], "2026-01-01T00:00:00Z")

	def test_kz_gps_online_not_flagged(self):
		from datetime import datetime, timezone

		self.kz_on_road("DEV-YK1")
		now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
		patch.object(yk, "_last_fixes", return_value={"DEV-YK1": now}).start()
		r = self.row()
		self.assertEqual((r["gps_offline"], r["kz"][0]["gps"]), (False, "online"))

	def test_kz_without_gps_device_flagged(self):
		self.kz_on_road(None)
		patch.object(yk, "_last_fixes", return_value={}).start()
		r = self.row()
		self.assertEqual((r["gps_offline"], r["kz"][0]["gps"]), (True, "yoq"))

	def test_traccar_unreachable_not_flagged(self):
		self.kz_on_road("DEV-YK1")
		patch.object(yk, "_last_fixes", return_value=None).start()
		self.assertFalse(self.row()["gps_offline"])

	def test_map_shows_trucks_on_road(self):
		self.on_road()
		self.gps()
		trucks = [t for t in yk.map_data()["trucks"] if t["order"] == self.order.name]
		self.assertEqual(len(trucks), 1)
		t = trucks[0]
		self.assertEqual((t["kz_truck"], t["client"]), (KZ, "_T YK Mijoz"))
		self.assertEqual(len(t["path"]), 3)
		self.assertEqual((t["live"]["lat"], t["live"]["speed"]), (42.3, 52))
		self.assertGreater(t["km_done"], 500)
		self.assertTrue(t["transit"])
		self.assertIn("tiles", yk.map_data()["map"])

	def test_delivered_truck_not_on_map(self):
		self.on_road(holati="Yakunlangan", fakt_yetib_borgan=today())
		self.gps()
		self.assertFalse([t for t in yk.map_data()["trucks"] if t["order"] == self.order.name])

	def test_route_has_timed_points_for_replay(self):
		name = self.on_road(fakt_yetib_borgan=today(), holati="Yakunlangan")
		gps = self.gps()
		route = yk.truck_route(name.name)
		self.assertEqual([p[3] for p in route["points"]], [0, 40, 52])
		self.assertTrue(route["points"][0][2].startswith(add_days(today(), -2)))
		self.assertEqual(route["delivered"], today())
		self.assertIn(f"{today()} 23:59:59", gps.call_args.args)  # yetib borgan kungacha

	def test_route_without_gps(self):
		name = self.on_road()
		patch.object(yk.xarita, "_positions", return_value=[]).start()
		route = yk.truck_route(name.name)
		self.assertEqual((route["points"], route["live"]), ([], None))

	# ---------- ruxsat ----------
	def test_only_logistics_roles(self):
		with patch.object(yk.frappe, "get_roles", return_value=["Broker"]):
			for fn, args in ((yk.rows, ()), (yk.map_data, ()), (yk.truck_route, ("KZT-X",))):
				with self.assertRaises(frappe.PermissionError):
					fn(*args)

	def test_page_roles_match(self):
		# 2026-12-11: qolgan rollar Logistika Settings'dan (Custom Role) — test_sahifa_ruxsat.
		roles = {r.role for r in frappe.get_doc("Page", "yuklar-kuzatuvi").roles}
		self.assertEqual(roles, {"System Manager"})


class TestYuklarKuzatuviHujjatlar(TestYuklarKuzatuvi):
	"""2026-12-11: sahifada Order bir marta (ichma-ich ochiladi): ichida Xitoy furalar va Order'ning hamma
	hujjati — qaysi holatda, kim qachon yaratdi, kim oxirgi o'zgartirdi. Pul ko'rinmaydi. Xitoychada ham to'liq."""

	KEYS = {"doctype", "doctype_label", "name", "holat", "holat_asl", "tasdiq", "malumot", "yaratdi", "yaratilgan", "ozgartirdi", "ozgargan", "ochish"}

	def docs(self):
		return {(d["doctype"], d["name"]): d for d in yk.hujjatlar(self.order.name)}

	def test_documents_with_status_who_and_when(self):
		docs = self.docs()
		self.assertEqual(docs[("Order", self.order.name)]["tasdiq"], "Tasdiqlangan")
		od = docs[("Order Detail", self.od.name)]
		self.assertEqual(od["holat_asl"], frappe.db.get_value("Order Detail", self.od.name, "status"))
		self.assertEqual(od["yaratdi"], frappe.utils.get_fullname("Administrator"))
		self.assertTrue(od["yaratilgan"] and od["ozgargan"] and od["ozgartirdi"])
		self.assertTrue(od["ochish"])
		decl = docs[("Ichki Deklaratsiya", self.fura.ichki_deklaratsiya)]
		self.assertIn(PLATE, decl["malumot"])

	def test_documents_in_process_order(self):
		kinds = list(dict.fromkeys(d["doctype"] for d in yk.hujjatlar(self.order.name)))
		self.assertEqual(kinds[:3], ["Order", "Order Detail", "Ichki Deklaratsiya"])

	def test_no_money_in_documents(self):
		for d in yk.hujjatlar(self.order.name):
			self.assertEqual(set(d), self.KEYS)

	def test_documents_in_chinese(self):
		from frappe.translate import get_all_translations

		lang = frappe.local.lang
		frappe.local.lang = "zh"
		try:
			od = self.docs()[("Order Detail", self.od.name)]
		finally:
			frappe.local.lang = lang
		self.assertEqual(od["doctype_label"], get_all_translations("zh").get("Order Detail"))
		if od["holat_asl"]:
			self.assertNotEqual(od["holat"], od["holat_asl"])

	def test_documents_need_tracking_role(self):
		frappe.set_user("Guest")
		try:
			with self.assertRaises(frappe.PermissionError):
				yk.hujjatlar(self.order.name)
		finally:
			frappe.set_user("Administrator")

	def test_page_groups_rows_by_order(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		self.assertIn("yuklar_kuzatuvi.hujjatlar", js)
		self.assertIn("ykz-order", js)
		self.assertIn("toggle_order", js)

	def test_page_fully_translated_to_chinese(self):
		import csv
		import json
		import re

		zh = {r[0] for r in csv.reader(open(frappe.get_app_path("logistika", "translations", "zh.csv"))) if r}
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		missing = [s for s in re.findall(r'__\("((?:[^"\\]|\\.)*)"', js) if s not in zh]
		py = open(frappe.get_app_path("logistika", "erp_for_logistics", "yuklar_kuzatuvi.py")).read()
		missing += [s for s in re.findall(r'\b_\("((?:[^"\\]|\\.)*)"', py) if s not in zh]
		for doctype in yk.HUJJAT_TURLARI:
			missing += [doctype] if doctype not in zh else []
			meta = frappe.get_meta(doctype)
			for field in yk.HOLAT_MAYDONLARI:
				df = meta.get_field(field)
				if df and df.fieldtype == "Select":
					missing += [o for o in (df.options or "").split("\n") if o and o not in zh]
		self.assertEqual(missing, [])


class TestYuklarKuzatuviHavolalar(TestYuklarKuzatuvi):
	"""2026-12-11: sahifadan har bir hujjatga kirish — qatorda Truck Dispatch, KZ ortish rejasi, KZ ortish
	(yoki Peregruz), ED (XEH), tashqi hujjat (LD), KZ Transit, omborga tushirish (Warehouse Intake) raqami bor;
	sahifa ularni havola qiladi (o'qish huquqi bo'lsa)."""

	def test_kz_line_carries_document_names(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		td = raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": KZ, "ortish_rejasi": "_T KOR-1"}, docstatus=0)
		kzl = raw_insert({"doctype": "KZ Truck Loading", "sana": today(), "order": self.order.name, "kz_truck": KZ, "ombor": self.ombor,
			"yuklar": [{"order": self.od.name, "china_truck": PLATE, "part_name": "P0", "quantity": 10, "fakt_ortilgan": 10}]})
		ld = raw_insert({"doctype": "Logistic Documentation", "order": self.order.name, "kz_truck": KZ, "status": "Yakunlandi"}, docstatus=0)
		xeh = raw_insert({"doctype": "Xitoy Eksport Hujjati", "order": self.order.name, "status": "Yakunlandi",
			"furalar": [{"fura": KZ, "order_detail": self.od.name}]}, docstatus=0)
		tr = raw_insert({"doctype": "KZ Transit", "order": self.order.name, "kz_truck": KZ, "holati": "Yo'lda",
			"yolga_chiqqan_vaqt": add_days(today(), -1)}, docstatus=0)
		h = self.row()["kz"][0]["hujjat"]
		self.assertEqual((h["td"], h["reja"], h["ld"], h["xeh"], h["transit"]), (td.name, "_T KOR-1", ld.name, xeh.name, tr.name))
		self.assertEqual(h["ortish"], [{"doctype": "KZ Truck Loading", "name": kzl.name}])

	def test_kz_line_shows_export_package(self):
		"""2026-12-12: Xitoy eksport — ish paketda (Order + KZ fura) yuradi: qatorda paket raqami va holati
		(zavod hujjati emas); paket bo'lmagan eski yozuvda — XEH."""
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -5), fakt_kelish_sanasi=add_days(today(), -3))
		raw_insert({"doctype": "Xitoy Eksport Hujjati", "order": self.order.name, "status": "Yakunlandi",
			"furalar": [{"fura": KZ, "order_detail": self.od.name}]}, docstatus=0)
		raw_insert({"doctype": "KZ Truck Loading", "sana": today(), "order": self.order.name, "kz_truck": KZ, "ombor": self.ombor,
			"yuklar": [{"order": self.od.name, "china_truck": PLATE, "part_name": "P0", "quantity": 10, "fakt_ortilgan": 10}]})
		xep = raw_insert({"doctype": "Xitoy Eksport Paketi", "order": self.order.name, "kz_truck": KZ, "holat": "Brokerda"}, docstatus=0)
		k = self.row()["kz"][0]
		self.assertEqual((k["xeh"], k["hujjat"]["xep"]), ("Brokerda", xep.name))
		self.assertTrue(yk.rows()["ochish"]["Xitoy Eksport Paketi"])
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		self.assertIn('"Xitoy Eksport Paketi", h.xep', js)

	def test_planned_line_links_dispatch_only(self):
		td = raw_insert({"doctype": "Truck Dispatch", "order": self.order.name, "mashina_raqami": KZ}, docstatus=0)
		h = self.row()["kz"][0]["hujjat"]
		self.assertEqual(h["td"], td.name)
		self.assertEqual((h["ortish"], h["ld"], h["transit"]), ([], None, None))

	def test_row_links_warehouse_intake(self):
		self.set_fura(fakt_chiqish_sanasi=add_days(today(), -3), fakt_kelish_sanasi=add_days(today(), -1))
		wi = raw_insert({"doctype": "Warehouse Intake", "sana": today(), "ombor": self.ombor, "fura": PLATE,
			"items": [{"order": self.od.name}]})
		self.assertEqual(self.row()["qayerda"]["wi"], wi.name)

	def test_read_rights_sent_once(self):
		ochish = yk.rows()["ochish"]
		for dt in ("Order", "Order Detail", "Truck Dispatch", "KZ Ortish Rejasi", "KZ Truck Loading", "Peregruz",
				"Xitoy Eksport Hujjati", "Logistic Documentation", "KZ Transit", "Warehouse Intake", "Ichki Deklaratsiya"):
			self.assertTrue(ochish[dt], dt)  # Administrator

	def test_row_lists_loading_plans(self):
		"""2026-12-12: Order qatorida "Ortish plani" ustuni — shu Xitoy fura yuki bor KZ ortish rejalari."""
		plan = raw_insert({"doctype": "KZ Ortish Rejasi", "sana": today(), "holat": "Reja",
			"yuklar": [{"order": self.od.name, "china_truck": PLATE, "part_name": "P0", "reja_miqdor": 1}]}, docstatus=0)
		self.assertEqual(self.row()["rejalar"], [{"name": plan.name, "holat": "Reja"}])

	def test_order_row_has_stage_columns(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		self.assertIn("function head_cells(", js)
		for label in ("Hali yo'lga chiqmadi", "Omborda qabul", "Ortish plani", "Mashina kirish", "Ortildi", "Oxirgi joyi", "Qayerga", "Qachon"):
			self.assertIn(f'__("{label}")', js)

	def test_page_links_every_document(self):
		js = open(frappe.get_app_path("logistika", "erp_for_logistics", "page", "yuklar_kuzatuvi", "yuklar_kuzatuvi.js")).read()
		self.assertIn("function doc_link(", js)
		for key in ("h.td", "h.reja", "h.ld", "h.xeh", "h.transit", "h.ortish", "q.wi"):
			self.assertIn(key, js)


# TestYuklarKuzatuvi testlari shu yerda qayta ishlamasin.
for _name in [n for n in dir(TestYuklarKuzatuvi) if n.startswith("test_")]:
	if _name not in vars(TestYuklarKuzatuviHujjatlar):
		setattr(TestYuklarKuzatuviHujjatlar, _name, None)
for _name in [n for n in dir(TestYuklarKuzatuvi) if n.startswith("test_")]:
	if _name not in vars(TestYuklarKuzatuviHavolalar):
		setattr(TestYuklarKuzatuviHavolalar, _name, None)
