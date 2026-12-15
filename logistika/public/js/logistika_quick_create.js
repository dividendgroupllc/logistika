// Order / Order Detail formalaridagi Link maydonlarining "Create a new ..." tugmasi
// standart quick entry o'rniga shu oynalarni ochadi (majburiy telefon, Xitoy
// telefon va davlat raqami tekshiruvi serverda — logistika.erp_for_logistics.quick_create).

frappe.provide("logistika.quick_create");

logistika.quick_create.attach = function (frm, fieldname, kind) {
	const field = frm.fields_dict[fieldname];
	if (!field) return;
	field.__logistika_kind = kind;
	field.new_doc = function () {
		const typed = (this.get_input_value && this.get_input_value()) || "";
		logistika.quick_create.open(kind, typed, (name) => frm.set_value(fieldname, name));
	};
};

logistika.quick_create.open = function (kind, typed, on_created, opts = {}) {
	const configs = {
		customer: {
			title: __("Yangi mijoz"),
			method: "logistika.erp_for_logistics.quick_create.create_customer_with_phone",
			fields: [
				{ fieldname: "customer_name", label: __("Mijoz nomi"), fieldtype: "Data", reqd: 1 },
				{ fieldname: "phone", label: __("Telefon raqami"), fieldtype: "Data", options: "Phone", reqd: 1 },
			],
			args: (v) => ({ customer_name: v.customer_name, phone: v.phone }),
			name_field: "customer_name",
		},
		postavshik: {
			title: __("Yangi Xitoy postavshik"),
			method: "logistika.erp_for_logistics.quick_create.create_cn_postavshik",
			fields: [
				{ fieldname: "customer_name", label: __("Nomi"), fieldtype: "Data", reqd: 1 },
				{
					fieldname: "phone",
					label: __("Xitoy telefon"),
					fieldtype: "Data",
					reqd: 1,
					description: "+86 138 0013 8000",
				},
			],
			args: (v) => ({ customer_name: v.customer_name, phone: v.phone }),
			name_field: "customer_name",
		},
		haydovchi: {
			title: __("Yangi Xitoy haydovchi"),
			method: "logistika.erp_for_logistics.quick_create.create_cn_supplier",
			fields: [
				// 2026-12-03: haydovchi nomi — mashina raqami; faqat raqam va telefon.
				{ fieldname: "supplier_name", label: __("Mashina raqami"), fieldtype: "Data", reqd: 1 },
				// 2026-12-06: mavjud raqam kiritilsa o'sha mashina tanlanadi — telefon faqat yangi mashinaga shart.
				{
					fieldname: "phone",
					label: __("Xitoy fura telefon"),
					fieldtype: "Data",
					description: __("Yangi mashina uchun shart") + " · +86 138 0013 8000",
				},
			],
			args: (v) => ({
				supplier_name: v.supplier_name,
				phone: v.phone,
				plate: opts.plate || null,
				order_detail: opts.order_detail || null, // 2026-12-15: o'z qatori "yo'lda" deb rad etilmasin
				kind: "haydovchi",
			}),
			name_field: "supplier_name",
		},
		kz_haydovchi: {
			title: __("Yangi KZ haydovchi"),
			method: "logistika.erp_for_logistics.quick_create.create_kz_driver",
			fields: [
				{ fieldname: "supplier_name", label: __("Haydovchi ismi"), fieldtype: "Data", reqd: 1 },
				{ fieldname: "plate", label: __("Mashina raqami"), fieldtype: "Data", reqd: 1 },
				{ fieldname: "phone", label: __("Telefon"), fieldtype: "Data", options: "Phone" }, // 2026-12-15: majburiy emas
			],
			args: (v) => ({ supplier_name: v.supplier_name, plate: v.plate, phone: v.phone }),
			name_field: "supplier_name",
		},
	};
	const config = configs[kind];
	const dialog = new frappe.ui.Dialog({
		title: config.title,
		fields: config.fields,
		primary_action_label: __("Saqlash"),
		primary_action(values) {
			frappe.call({
				method: config.method,
				args: config.args(values),
				freeze: true,
				callback(r) {
					if (!r.exc && r.message) {
						dialog.hide();
						on_created(r.message);
					}
				},
			});
		},
	});
	if (typed) dialog.set_value(config.name_field, typed);
	dialog.show();
};


// 2026-12-11: Supplier yaratish huquqi bo'lmasa Frappe "Haydovchi" ro'yxatida "+ yangi"ni ko'rsatmaydi
// ("Tashqi logistika bo'limi" Truck Dispatch'ni yuritadi, Supplier'ni faqat o'qiydi). KZ haydovchi oynasi
// serverda Truck Dispatch huquqini tekshiradi — shu band o'zimizniki bilan qo'shiladi.
(function () {
	const WITHOUT_SUPPLIER_RIGHT = ["kz_haydovchi"];
	const previous = frappe.ui.form.ControlLink.link_options;
	frappe.ui.form.ControlLink.link_options = function (link) {
		const options = (previous && previous(link)) || [];
		const kind = link.__logistika_kind;
		if (WITHOUT_SUPPLIER_RIGHT.includes(kind) && !frappe.model.can_create(link.get_options()) && frappe.model.can_write("Truck Dispatch")) {
			const label = __("Yangi KZ haydovchi");
			options.push({
				html: `<span class="link-option"><i class="fa fa-plus" style="margin-right: 5px;"></i> ${label}</span>`,
				label,
				value: "create_new__link_option",
				action: link.new_doc,
			});
		}
		return options.length ? options : null;
	};
})();

// Order Detail "Furalar" jadvalidagi "Xitoy haydovchi" maydonining "+ Yangi yaratish" tugmasi
// Supplier'ning to'liq formasi o'rniga 2 maydonli oynani ochadi (ism, telefon); mashina raqami — qatordan.
// Saqlangach haydovchi shu qatorga tushadi — telefon va raqamni qator o'zi oladi.
(function () {
	const original = frappe.ui.form.make_quick_entry;
	frappe.ui.form.make_quick_entry = function (doctype, after_insert) {
		// v15: _from_link — maydonning o'zi; v16: {field_obj, doc, ...} (2026-12-14).
		const from = frappe._from_link;
		const link = from && (from.field_obj || from);
		if (doctype === "Supplier" && link && link.df && link.df.parent === "Order Detail Fura" && link.df.fieldname === "xitoy_haydovchi") {
			const typed = (frappe.route_options && frappe.route_options.name_field) || "";
			frappe.route_options = null;
			const plate = (link.doc && link.doc.xitoy_mashina_nomeri) || null;
			const order_detail = (link.doc && link.doc.parent) || (link.frm && link.frm.doc && link.frm.doc.name) || null;
			logistika.quick_create.open("haydovchi", typed, (name) => after_insert && after_insert({ name }), { plate, order_detail });
			return Promise.resolve();
		}
		return original.apply(this, arguments);
	};
})();
