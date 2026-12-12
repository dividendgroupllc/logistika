// Copyright (c) 2026, sardorbek qamchibekov  and contributors
// For license information, please see license.txt

frappe.ui.form.on("KZ Truck Loading", {
	onload(frm) {
		if (frm.is_new() && !frm.doc.masul_xodim) {
			// Ortishga mas'ul — kiritayotgan foydalanuvchining Employee'si (server ham to'ldiradi).
			frappe.db.get_value("Employee", { user_id: frappe.session.user, status: "Active" }, "name").then((r) => {
				if (r.message && r.message.name && !frm.doc.masul_xodim) frm.set_value("masul_xodim", r.message.name);
			});
		}
		frm.set_query("harajat_turi", "yuklash_xarajatlari", () => {
			return { query: "logistika.erp_for_logistics.ombor_xarajatlari.get_ombor_xarajati_accounts" };
		});
	},
	refresh(frm) {
		set_kz_truck_options(frm);
		logistika.ombor_rasm.galereya(frm); // rasmlar bosilsa ochiladi (2026-12-10)
		logistika.ombor_pekin.panel(frm, "yuklar"); // pekin listlar — xarajat yozuvchiga
		set_china_truck_options(frm);
		if (frm.doc.docstatus === 0) {
			frm.add_custom_button(__("📥 Yuklarni tortish"), () => pull_loads(frm), __("Yuklar"));
			frm.add_custom_button(__("✅ Hammasini ortish"), () => load_all(frm), __("Yuklar"));
		}
		logistika.ombor_xizmat.attach(frm, "yuklash_xarajatlari", "ortish");
		if (frm.doc.docstatus === 1 && !frm.doc.dosmotr_vaqti) {
			frm.add_custom_button(__("🛃 Dosmotrga tushdi"), () =>
				frappe.confirm(__("KZ fura bojxonada dosmotrga tushdimi?"), () =>
					frappe
						.call({ method: "logistika.erp_for_logistics.omborchi.mark_dosmotr", args: { name: frm.doc.name }, freeze: true })
						.then(() => frm.reload_doc())
				)
			);
		}
		// "Yo'lga chiqdi" (2026-12-12) — KZ Transit'dagi tugma bilan bir xil; Transit ochilmagan bo'lsa ochiladi.
		const transits = (frm.doc.__onload || {}).kz_transit || [];
		if (frm.doc.docstatus === 1 && frm.doc.kz_truck) {
			const ready = !transits.length || transits.some((t) => t.holati === "Jo'nashga tayyor");
			if (ready) {
				frm.add_custom_button("🚛 " + __("Yo'lga chiqdi"), () =>
					frappe.confirm(__("{0} KZ fura yo'lga chiqdimi? Mijozga \"Yo'lda\" deb boradi.", [frm.doc.kz_truck]), () =>
						frappe
							.call({
								method: "logistika.erp_for_logistics.doctype.kz_truck_loading.kz_truck_loading.yolga_chiqdi",
								args: { name: frm.doc.name },
								freeze: true,
							})
							.then((r) => {
								const m = r.message || {};
								frappe.show_alert({ message: __("Fura yo'lga chiqdi"), indicator: "green" });
								if (!m.ld_yakunlangan)
									frappe.show_alert({ message: __("Fura yo'lga chiqdi, lekin Logistic Documentation hali yakunlanmagan"), indicator: "orange" }, 10);
								if (!m.gps) frappe.show_alert({ message: __("Fura yo'lga chiqdi, lekin GPS joylashuvi hozircha olinmadi"), indicator: "orange" }, 8);
								frm.reload_doc();
							})
					)
				).addClass("btn-primary");
			}
			transits.forEach((t) =>
				frm.add_custom_button(`${t.name} · ${__(t.holati)}`, () => frappe.set_route("Form", "KZ Transit", t.name), __("KZ Transit"))
			);
		}
		if (frm.doc.ortish_rejasi) {
			frm.set_intro(__("Ofis rejasi bo'yicha: {0} — \"Reja\" ustunida ortilishi kerak bo'lgan miqdor", [frm.doc.ortish_rejasi]), "blue");
		}
		if (!frm.is_new() && frm.doc.kz_truck) {
			frm.add_custom_button(__("Yuklash sxemasi (3D)"), () => {
				frappe.route_options = { kz_truck_loading: frm.doc.name };
				frappe.set_route("load-optimizer");
			});
		}
	},
	kz_truck(frm) {
		// 2026-12-01: KZ fura — shu furaga qo'yilgan hamma mijozlar yuki bitta hujjatda.
		frm.set_value("manba_china_truck", "");
		set_china_truck_options(frm);
		if (frm.doc.kz_truck && !(frm.doc.yuklar || []).length) pull_loads(frm);
	},
	gps_device_id(frm) {
		if (frm.doc.docstatus === 1) frm.save("Update");
	},
});

// "Hammasini ortish": har bir qatorda fakt = ombordagi qoldiq (qatorlar (Order Detail,
// mahsulot, Xitoy fura) bo'yicha — har birining qoldig'i alohida, yig'indisi umumiy qoldiqdan
// oshmaydi). Keyin kerak bo'lsa qo'lda kamaytiriladi.
function load_all(frm) {
	const rows = frm.doc.yuklar || [];
	if (!rows.length) {
		frappe.msgprint(__("Avval \"Yuklarni tortish\" bilan yuklarni tortib oling."));
		return;
	}
	// Reja bo'lsa — reja miqdori (ombordagidan oshmaydi), bo'lmasa ombordagi hammasi.
	rows.forEach((row) =>
		frappe.model.set_value(row.doctype, row.name, "fakt_ortilgan", row.reja ? Math.min(flt(row.reja), flt(row.ombor_fakt)) : flt(row.ombor_fakt))
	);
	frm.dirty();
	frappe.show_alert({ message: __("Barcha yuklar to'liq ortildi deb belgilandi"), indicator: "green" });
}

// KZ furaga (Truck Dispatch'da) qo'yilgan hamma mijozlarning omborda qoldig'i bor yuklari
// (reja bo'lsa — faqat reja yuklari). Qayta bosilsa jadval yangilanadi.
function pull_loads(frm) {
	if (!frm.doc.kz_truck) {
		frappe.msgprint(__("Avval KZ furani tanlang."));
		return;
	}
	frappe.call({
		method: "logistika.erp_for_logistics.ombor_ledger.pull_for_kz_loading",
		args: {
			kz_truck: frm.doc.kz_truck,
			kz_truck_loading: frm.is_new() ? null : frm.doc.name,
			china_truck: frm.doc.manba_china_truck || null,
		},
		freeze: true,
		freeze_message: __("Tortilmoqda..."),
		callback: (r) => {
			const items = r.message || [];
			if (!items.length) {
				frappe.msgprint(
					frm.doc.manba_china_truck
						? __("\"{0}\" Xitoy furasidan omborda yuk qolmagan.", [frm.doc.manba_china_truck])
						: __("Bu KZ furaga qo'yilgan mijozlarning omborda yuki yo'q.")
				);
				return;
			}
			// Ombor — yuk turgan (Order Detail'da belgilangan) ombor. Order yuki bir nechta omborda
			// bo'lsa — Xitoy furani tanlash kerak (bitta KZ yuklash — bitta ombor).
			const omborlar = [...new Set(items.map((item) => item.ombor))];
			if (omborlar.length > 1) {
				frappe.msgprint(
					__("Yuklar bir nechta omborda: {0}. Avval \"Xitoy fura\" ni tanlang.", [omborlar.join(", ")])
				);
				return;
			}
			frm.set_value("ombor", omborlar[0]);
			frm.clear_table("yuklar");
			items
				.filter((item) => item.ombor === frm.doc.ombor)
				.forEach((item) => {
					const row = frm.add_child("yuklar");
					Object.assign(row, {
						china_truck: item.china_truck,
						order: item.order,
						ichki_deklaratsiya: item.ichki_deklaratsiya,
						part_name: item.part_name,
						quantity: item.quantity,
						ombor_fakt: item.ombor_fakt,
						reja: item.reja || 0,
						// 2026-12-12: omborchi reja bo'yicha ortadi — reja bo'lsa fakt darhol reja miqdori (ombordagidan oshmaydi).
						fakt_ortilgan: item.reja ? Math.min(flt(item.reja), flt(item.ombor_fakt)) : 0,
						volume_cbm: item.volume_cbm,
						net_weight: item.net_weight,
					});
				});
			frm.refresh_field("yuklar");
			update_jami_joy(frm);
			frm.dirty();
			const planned = frm.doc.yuklar.some((row) => flt(row.reja));
			frappe.show_alert(
				planned
					? { message: __("{0} ta yuk qatori reja bo'yicha tortildi — ortilgan miqdor rejadan; farq bo'lsa tuzating", [frm.doc.yuklar.length]), indicator: "green" }
					: { message: __("{0} ta yuk qatori tortildi. Bu fura uchun ortish rejasi yo'q — ortilganini yozing", [frm.doc.yuklar.length]), indicator: "orange" },
				8
			);
		},
	});
}

frappe.ui.form.on("KZ Truck Loading", {
	setup(frm) {
		frm.set_query("tolov_hisobi", () => ({
			filters: { account_type: ["in", ["Cash", "Bank"]], is_group: 0 },
		}));
	},
});


// KZ fura — Truck Dispatch'da qo'yilgan, hali ortilmaganlari (yonida mijozlari).
function set_kz_truck_options(frm) {
	if (frm.doc.docstatus !== 0) return;
	frappe
		.call("logistika.erp_for_logistics.api.open_kz_trucks", { current: frm.is_new() ? null : frm.doc.name })
		.then((r) => {
			const options = [{ value: "", label: "" }].concat(
				(r.message || []).map((t) => ({ value: t.kz_truck, label: `${t.kz_truck} — ${t.orders.map((o) => o.client || o.order).join(", ")}` }))
			);
			if (frm.doc.kz_truck && !options.some((o) => o.value === frm.doc.kz_truck)) options.push({ value: frm.doc.kz_truck, label: frm.doc.kz_truck });
			frm.set_df_property("kz_truck", "options", options);
		});
}

// "Xitoy fura (ixtiyoriy)": KZ furaga qo'yilgan mijozlarning omborda yuki qolgan Xitoy furalari — tanlansa,
// "Yuklarni tortish" faqat shu furadan kelgan yuklarni oladi.
function set_china_truck_options(frm) {
	if (!frm.doc.kz_truck || frm.doc.docstatus !== 0) {
		frm.set_df_property("manba_china_truck", "options", ["", frm.doc.manba_china_truck || ""].filter((v, i) => i === 0 || v));
		return;
	}
	frappe
		.call({
			method: "logistika.erp_for_logistics.ombor_ledger.china_trucks_with_stock",
			args: { kz_truck: frm.doc.kz_truck, kz_truck_loading: frm.is_new() ? null : frm.doc.name },
		})
		.then((r) => {
			const plates = r.message || [];
			if (frm.doc.manba_china_truck && !plates.includes(frm.doc.manba_china_truck)) plates.push(frm.doc.manba_china_truck);
			frm.set_df_property("manba_china_truck", "options", [""].concat(plates));
		});
}


// Pastdagi "Jami joy" (2026-12-12): ortilgan joy (shtuk) yig'indisi — qator o'zgarganda darhol yangilanadi (saqlanganda server ham hisoblaydi).
function update_jami_joy(frm) {
	if (frm.doc.docstatus !== 0) return;
	const jami = (frm.doc.yuklar || []).reduce((s, r) => s + flt(r.fakt_ortilgan), 0);
	if (flt(frm.doc.jami_joy) !== jami) frm.set_value("jami_joy", jami);
}

frappe.ui.form.on("KZ Load Item", {
	fakt_ortilgan: (frm) => update_jami_joy(frm),
	yuklar_remove: (frm) => update_jami_joy(frm),
});
