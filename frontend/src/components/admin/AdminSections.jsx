import React from "react";
import axios from "axios";
import { PencilSimple, Trash, Plus } from "@phosphor-icons/react";
import MediaUploader, { resolveMediaUrl } from "../MediaUploader";

export function ProductForm({ form, setForm, editing, onSave, onCancel }) {
  const variants = form.variants || [];

  const updateVariant = (index, field, value) => {
    const updated = [...variants];
    updated[index] = {
      ...updated[index],
      [field]: value,
    };

    setForm({ ...form, variants: updated });
  };

  const addVariant = () => {
    setForm({
      ...form,
      variants: [
        ...variants,
        {
          weight_label: "",
          weight_grams: "",
          price: "",
          mrp: "",
          enabled: true,
          sort_order: variants.length,
        },
      ],
    });
  };

  const removeVariant = (index) => {
    setForm({
      ...form,
      variants: variants
        .filter((_, i) => i !== index)
        .map((variant, i) => ({
          ...variant,
          sort_order: i,
        })),
    });
  };

  const textFields = [
    ["name", "Product Name", "text"],
    ["price", "Base Price (₹)", "number"],
    ["unit", "Unit", "text"],
  ];

  return (
    <form
      onSubmit={onSave}
      className="card-earth p-6 space-y-5"
      data-testid="product-form"
    >
      <div className="flex items-center justify-between">
        <h3 className="font-serif text-2xl text-ink">
          {editing ? "Edit product" : "Add product"}
        </h3>

        <button
          type="button"
          onClick={onCancel}
          aria-label="Close form"
          className="rounded-full border border-edge p-2 hover:bg-cream2 text-muted2"
        >
          ✕
        </button>
      </div>

      {/* Basic product information */}
      {textFields.map(([key, label, type]) => (
        <div key={key}>
          <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">
            {label}
          </label>

          <input
            type={type}
            required
            min={type === "number" ? "0" : undefined}
            step={type === "number" ? "0.01" : undefined}
            value={form[key] ?? ""}
            onChange={(e) =>
              setForm({ ...form, [key]: e.target.value })
            }
            className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest"
          />
        </div>
      ))}

      {/* Shared inventory */}
      <div className="rounded-xl border border-edge p-4 space-y-2">
        <h4 className="font-semibold text-ink">
          Shared Inventory
        </h4>

        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">
          Total Available Stock (KG)
        </label>

        <input
          data-testid="product-form-stock-kg"
          type="number"
          min="0"
          step="0.001"
          required
          value={form.stock_kg ?? ""}
          onChange={(e) =>
            setForm({ ...form, stock_kg: e.target.value })
          }
          className="w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest"
        />

        <p className="text-xs text-muted2">
          This is the common stock shared by all weight variants.
          Inventory will be maintained internally in grams.
        </p>

        <p className="text-sm text-forest font-semibold">
          Equivalent stock:{" "}
          {Number(form.stock_kg || 0) * 1000} grams
        </p>
      </div>

      {/* Weight variants */}
      <div className="rounded-xl border border-edge p-4 space-y-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <h4 className="font-semibold text-ink">
              Product Weight Variants
            </h4>

            <p className="text-xs text-muted2 mt-1">
              Add different package weights and their individual prices.
            </p>
          </div>

          <button
            type="button"
            onClick={addVariant}
            className="btn-primary inline-flex items-center gap-2 px-3 py-2 text-sm"
          >
            <Plus size={16} />
            Add Weight
          </button>
        </div>

        {variants.length === 0 && (
          <div className="text-sm text-muted2 text-center py-6 border border-dashed border-edge rounded-lg">
            No weight variants added yet.
          </div>
        )}

        {variants.map((variant, index) => (
          <div
            key={index}
            className="border border-edge rounded-lg p-4 space-y-3"
          >
            <div className="flex justify-between items-center">
              <h5 className="font-semibold text-ink">
                Weight Option {index + 1}
              </h5>

              <button
                type="button"
                onClick={() => removeVariant(index)}
                className="text-red-600 text-sm hover:underline"
              >
                Remove
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted2">
                  Weight Label
                </label>

                <input
                  type="text"
                  required
                  placeholder="Example: 500g"
                  value={variant.weight_label ?? ""}
                  onChange={(e) =>
                    updateVariant(index, "weight_label", e.target.value)
                  }
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted2">
                  Weight (Grams)
                </label>

                <input
                  type="number"
                  required
                  min="1"
                  step="1"
                  placeholder="Example: 500"
                  value={variant.weight_grams ?? ""}
                  onChange={(e) =>
                    updateVariant(index, "weight_grams", e.target.value)
                  }
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted2">
                  Selling Price (₹)
                </label>

                <input
                  type="number"
                  required
                  min="0"
                  step="0.01"
                  value={variant.price ?? ""}
                  onChange={(e) =>
                    updateVariant(index, "price", e.target.value)
                  }
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted2">
                  MRP (₹)
                </label>

                <input
                  type="number"
                  min="0"
                  step="0.01"
                  value={variant.mrp ?? ""}
                  onChange={(e) =>
                    updateVariant(index, "mrp", e.target.value)
                  }
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white"
                />
              </div>

              <div>
                <label className="text-xs font-semibold text-muted2">
                  Display Order
                </label>

                <input
                  type="number"
                  min="0"
                  step="1"
                  value={variant.sort_order ?? index}
                  onChange={(e) =>
                    updateVariant(index, "sort_order", e.target.value)
                  }
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white"
                />
              </div>
            </div>

            <label className="inline-flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={variant.enabled !== false}
                onChange={(e) =>
                  updateVariant(index, "enabled", e.target.checked)
                }
              />

              Enable this weight option for customers
            </label>
          </div>
        ))}
      </div>

      {/* Category */}
      <div>
        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">
          Category
        </label>

        <select
          value={form.category}
          onChange={(e) =>
            setForm({ ...form, category: e.target.value })
          }
          className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white"
        >
          {["grains", "pulses", "pickles", "spices", "seeds", "cotton", "other"].map((category) => (
            <option key={category} value={category}>
              {category}
            </option>
          ))}
        </select>
      </div>

      {/* Description */}
      <div>
        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">
          Description
        </label>

        <textarea
          rows="3"
          value={form.description ?? ""}
          onChange={(e) =>
            setForm({ ...form, description: e.target.value })
          }
          className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white"
        />
      </div>

      {/* Existing media uploaders */}
      <MediaUploader
        kind="image"
        label="Main product image"
        value={form.image_url}
        onChange={(url) =>
          setForm({ ...form, image_url: url })
        }
        testId="upload-main-image"
        compact
      />

      <MediaUploader
        kind="video"
        label="Product video (optional)"
        value={form.video_url}
        onChange={(url) =>
          setForm({ ...form, video_url: url })
        }
        testId="upload-video"
        compact
      />

      <MediaUploader
        kind="image"
        label="Gallery — extra photos"
        values={form.gallery || []}
        onChangeMulti={(urls) =>
          setForm({ ...form, gallery: urls })
        }
        testId="upload-gallery"
        compact
      />

      {/* Featured product */}
      <label className="inline-flex items-center gap-2 text-sm pt-2">
        <input
          type="checkbox"
          checked={form.featured}
          onChange={(e) =>
            setForm({ ...form, featured: e.target.checked })
          }
        />
        Featured on home page
      </label>

      {/* Actions */}
      <div className="flex gap-2 pt-2">
        <button
          type="submit"
          className="btn-primary flex-1 inline-flex items-center justify-center gap-2"
        >
          <Plus size={16} />
          {editing ? "Update product" : "Add product"}
        </button>

        <button
          type="button"
          onClick={onCancel}
          className="btn-outline"
        >
          Cancel
        </button>
      </div>
    </form>
  );
}



export function ProductList({ products, onEdit, onDelete, deletingIds, search = "" }) {
  const query = search.trim().toLowerCase();
  const filtered = query
    ? products.filter(p => `${p.name} ${p.category}`.toLowerCase().includes(query))
    : products;

  return (
    <div>
      <div className="space-y-3" data-testid="admin-product-list">
        {filtered.length === 0 && (
          <div className="text-muted2 text-center py-16">
            {products.length === 0 ? "No products yet." : "No products match your search."}
          </div>
        )}
        {filtered.map(p => {
          const isDeleting = deletingIds?.has(p.id);
          return (
            <div key={p.id} className="card-earth p-4 flex gap-4 items-center">
              <img src={resolveMediaUrl(p.image_url)} alt={p.name} className="w-20 h-20 object-cover rounded-lg" />
              <div className="flex-1">
                <div className="text-[10px] uppercase tracking-widest text-terracotta">{p.category}</div>
                <h4 className="font-serif text-xl text-ink">{p.name}</h4>
               <div className="text-sm text-muted2">
                 ₹{p.price} / {p.unit}
                 {" · Shared stock: "}
                 {p.stock_grams !== undefined && p.stock_grams !== null
                   ? `${(Number(p.stock_grams) / 1000).toLocaleString("en-IN", {
                       maximumFractionDigits: 3,
                     })} kg`
                   : "Not configured"}
                 {Array.isArray(p.variants) && p.variants.length > 0
                   ? ` · ${p.variants.length} weight variant${p.variants.length !== 1 ? "s" : ""}`
                   : " · No weight variants"}
                 {p.featured && " · ★ featured"}
                 {p.gallery?.length
                   ? ` · ${p.gallery.length} extra photo${p.gallery.length > 1 ? "s" : ""}`
                  : ""}
                </div>
              </div>
              <button
                data-testid={`admin-edit-${p.id}`}
                onClick={() => onEdit(p)}
                className="rounded-full border border-edge p-2 hover:bg-cream2"
              >
                <PencilSimple size={16} />
              </button>
              <button
                data-testid={`admin-delete-${p.id}`}
                onClick={() => onDelete(p.id)}
                disabled={isDeleting}
                className="rounded-full border border-edge p-2 hover:bg-cream2 text-terracotta disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <Trash size={16} />
              </button>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export function OrdersTable({
  orders,
  onUpdateStatus,
  onConfirmPayment,
}) {
  const [q, setQ] = React.useState("");
  const [paymentOrder, setPaymentOrder] = React.useState(null);
  const [paymentMethod, setPaymentMethod] = React.useState("upi");
  const [confirmingId, setConfirmingId] = React.useState(null);
  const [downloadingInvoiceId, setDownloadingInvoiceId] = React.useState(null);

  const STATUSES = ["pending", "confirmed", "packed", "shipped", "delivered", "cancelled"];

  const waLink = (o) => {
    const num = (o.phone || "").replace(/[^0-9]/g, "");
    return num ? `https://wa.me/${num.length === 10 ? "91" + num : num}` : null;
  };

  const confirmPayment = async () => {
    if (!paymentOrder || confirmingId) return;

    setConfirmingId(paymentOrder.id);

    try {
      await onConfirmPayment(paymentOrder.id, paymentMethod);
      setPaymentOrder(null);
    } finally {
      setConfirmingId(null);
    }
  };

  const downloadInvoice = async (order) => {
    if (downloadingInvoiceId) return;

    setDownloadingInvoiceId(order.id);

    try {
      const response = await axios.get(
        `${process.env.REACT_APP_BACKEND_URL}/api/admin/orders/${order.id}/invoice`,
        { responseType: "blob" }
      );

      const url = window.URL.createObjectURL(
        new Blob([response.data], { type: "application/pdf" })
      );

      const link = document.createElement("a");
      link.href = url;
      link.download = `${order.invoice_number || "Sales-Invoice"}.pdf`;

      document.body.appendChild(link);
      link.click();
      link.remove();

      window.URL.revokeObjectURL(url);
    } catch (error) {
      console.error("Invoice download failed:", error);
      window.alert("Unable to download invoice.");
    } finally {
      setDownloadingInvoiceId(null);
    }
  };

  if (orders.length === 0) {
    return (
      <div className="text-muted2 text-center py-16" data-testid="admin-orders">
        No orders yet.
      </div>
    );
  }

  const query = q.trim().toLowerCase();

  const filtered = query
    ? orders.filter(o =>
        `${o.customer_name || ""} ${o.user_email || ""} ${o.phone || ""} ${o.id} ${o.status || ""}`
          .toLowerCase().includes(query)
      )
    : orders;

  return (
    <div>
      <input
        data-testid="admin-order-search"
        type="text"
        value={q}
        onChange={e => setQ(e.target.value)}
        placeholder="Search orders by customer, phone, order id or status…"
        className="mb-4 w-full px-4 py-2.5 border border-edge rounded-full bg-white text-sm"
      />

      <div className="space-y-3" data-testid="admin-orders">
        {filtered.map(o => (
          <div key={o.id} className="card-earth p-5">

            <div className="flex justify-between items-start flex-wrap gap-3">
              <div>
                <div className="text-xs text-muted2">
                  {new Date(o.created_at).toLocaleString()} · Order {o.id.slice(-8).toUpperCase()}
                </div>

                <div className="font-serif text-xl text-ink">
                  {o.customer_name || o.user_email || o.phone}
                </div>

                <div className="text-sm text-muted2">
                  {o.phone}
                  {waLink(o) && (
                    <>
                      {" · "}
                      <a href={waLink(o)} target="_blank" rel="noreferrer" className="text-forest hover:underline">
                        WhatsApp
                      </a>
                    </>
                  )}
                </div>

                <div className="text-sm text-muted2">
                  {o.pincode ? `${o.pincode} · ` : ""}{o.address}
                </div>

                {o.coupon && (
                  <div className="text-xs text-forest mt-1">
                    Coupon {o.coupon.code} · − ₹{o.coupon.discount_amount}
                  </div>
                )}

                {o.notes && (
                  <div className="text-xs text-muted2 mt-1">
                    Notes: {o.notes}
                  </div>
                )}
              </div>

              <div className="text-right">
                <div className="font-serif text-2xl text-forest">
                  ₹{o.total}
                </div>

                <select
                  data-testid={`admin-order-status-${o.id}`}
                  value={o.status || "pending"}
                  onChange={e => onUpdateStatus(o.id, e.target.value)}
                  className="mt-1 px-3 py-1 rounded-full border border-edge bg-white text-sm"
                >
                  {STATUSES.map(s => (
                    <option key={s} value={s}>
                      {s.replace(/_/g, " ")}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="mt-3 text-sm text-muted2">
              {o.items.map(i => `${i.name} × ${i.quantity}`).join(" · ")}
            </div>

            {o.payment_status && (
              <div className="mt-2 text-sm text-muted2">
                Payment: <strong>{o.payment_status.replace(/_/g, " ")}</strong>
                {o.payment_method && ` · ${o.payment_method.toUpperCase()}`}
              </div>
            )}

            {o.status === "pending" && o.payment_status !== "paid" && (
              <button
                type="button"
                onClick={() => {
                  setPaymentOrder(o);
                  setPaymentMethod("upi");
                }}
                className="btn-primary mt-4 px-4 py-2 text-sm"
              >
                Mark Paid
              </button>
            )}

            {o.invoice_file_id && (
              <div className="mt-4 pt-3 border-t border-edge flex items-center justify-between flex-wrap gap-2">
                <div className="text-sm text-forest font-semibold">
                  Invoice: {o.invoice_number || "Generated"}
                </div>

                <button
                  type="button"
                  onClick={() => downloadInvoice(o)}
                  disabled={downloadingInvoiceId === o.id}
                  className="btn-primary px-4 py-2 text-sm disabled:opacity-50"
                >
                  {downloadingInvoiceId === o.id
                    ? "Downloading..."
                    : "📄 Download Invoice"}
                </button>
              </div>
            )}
          </div>
        ))}
      </div>

      {paymentOrder && (
        <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl p-6 w-full max-w-md shadow-xl">

            <h3 className="font-serif text-2xl text-ink">
              Confirm Payment
            </h3>

            <p className="text-sm text-muted2 mt-2">
              Order {paymentOrder.id.slice(-8).toUpperCase()}
              {" · "}₹{paymentOrder.total}
            </p>

            <label className="block text-sm font-semibold text-ink mt-5 mb-2">
              Mode of Payment
            </label>

            <select
              value={paymentMethod}
              onChange={e => setPaymentMethod(e.target.value)}
              className="w-full px-4 py-3 border border-edge rounded-lg bg-white"
            >
              <option value="upi">UPI</option>
              <option value="cod">Cash on Delivery</option>
              <option value="other">Other</option>
            </select>

            <div className="flex gap-3 mt-6">
              <button
                type="button"
                onClick={() => setPaymentOrder(null)}
                disabled={!!confirmingId}
                className="btn-outline flex-1"
              >
                Cancel
              </button>

              <button
                type="button"
                onClick={confirmPayment}
                disabled={!!confirmingId}
                className="btn-primary flex-1"
              >
                {confirmingId ? "Processing..." : "Confirm Payment"}
              </button>
            </div>

          </div>
        </div>
      )}
    </div>
  );
}



export function PaymentSettingsPanel({ settings, onSave }) {
  const [form, setForm] = React.useState(settings || {});
  React.useEffect(() => { setForm(settings || {}); }, [settings]);
  if (!settings) return null;
  const update = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSave(form); }} className="card-earth p-6 max-w-2xl space-y-4" data-testid="payment-settings-form">
      <h3 className="font-serif text-2xl text-ink">Payment settings</h3>
      <p className="text-sm text-muted2">These control the UPI checkout customers see. Every change is live instantly.</p>

      <div>
        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Provider</label>
        <select data-testid="settings-provider" value={form.provider} onChange={update("provider")} className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest">
          <option value="upi_manual">UPI Manual (customer pays, admin verifies)</option>
          <option value="razorpay">Razorpay (auto — needs API keys below)</option>
          <option value="disabled">Disabled (Cash on delivery only)</option>
        </select>
      </div>
      <div>
        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Receiving UPI ID (VPA)</label>
        <input data-testid="settings-vpa" value={form.upi_vpa || ""} onChange={update("upi_vpa")} className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
      </div>
      <div>
        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Payee name (shown in UPI apps)</label>
        <input data-testid="settings-payee" value={form.payee_name || ""} onChange={update("payee_name")} className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
      </div>
      <div>
        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Instructions to customer</label>
        <textarea data-testid="settings-instructions" rows="2" value={form.instructions || ""} onChange={update("instructions")} className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
      </div>
      <div className="border-t border-edge pt-4">
        <div className="text-xs font-semibold text-terracotta uppercase tracking-widest mb-2">Razorpay (optional — for automated confirmation)</div>
        <div className="grid md:grid-cols-2 gap-3">
          <input data-testid="settings-rzp-key" placeholder="Key ID (rzp_live_xxx)" value={form.razorpay_key_id || ""} onChange={update("razorpay_key_id")} className="px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
          <input data-testid="settings-rzp-secret" placeholder="Key Secret" type="password" value={form.razorpay_key_secret || ""} onChange={update("razorpay_key_secret")} className="px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
        </div>
        <p className="text-xs text-muted2 mt-2">When you paste real Razorpay keys and switch provider to "Razorpay", the checkout will automatically use the Razorpay-hosted flow with webhook confirmation. No code change needed.</p>
      </div>
      <div className="flex gap-2 pt-2">
        <button data-testid="settings-save" className="btn-primary">Save settings</button>
        <button type="button" data-testid="settings-cancel" onClick={() => setForm(settings || {})} className="btn-outline">Discard changes</button>
      </div>
    </form>
  );
}

// ---------------- Site settings ----------------
const SITE_FIELDS = [
  { key: "whatsapp_number", label: "WhatsApp number (with country code, no +)", placeholder: "918500812044", type: "text" },
  { key: "contact_phone", label: "Contact phone (display)", type: "text" },
  { key: "contact_email", label: "Contact email", type: "email" },
  { key: "contact_address", label: "Contact address (multiline)", type: "textarea" },
  { key: "instagram_url", label: "Instagram URL", type: "text" },
  { key: "youtube_url", label: "YouTube URL", type: "text" },
  { key: "hero_badge", label: "Hero badge (small pill on top)", type: "text" },
  { key: "hero_title_line1", label: "Hero title — line 1", type: "text" },
  { key: "hero_title_line2", label: "Hero title — line 2", type: "text" },
  { key: "hero_tagline", label: "Hero tagline (Telugu quote)", type: "text" },
  { key: "hero_paragraph", label: "Hero paragraph", type: "textarea" },
  { key: "live_caption", label: "\"Live from farm\" caption", type: "text" },
  { key: "story_title", label: "Story section title", type: "text" },
  { key: "story_text", label: "Story section text", type: "textarea" },
  { key: "checkout_whatsapp_note", label: "Checkout WhatsApp notice (shown before Order button)", type: "textarea" },
];

export function SiteSettingsPanel({ site, onSave }) {
  const [form, setForm] = React.useState(site || {});
  React.useEffect(() => { setForm(site || {}); }, [site]);
  if (!site) return null;
  return (
    <form onSubmit={(e) => { e.preventDefault(); onSave(form); }} className="card-earth p-6 max-w-3xl space-y-4" data-testid="site-settings-form">
      <h3 className="font-serif text-2xl text-ink">Site content</h3>
      <p className="text-sm text-muted2">Everything below is live across the site the moment you save. This is the fastest way to update prices-free content, contact numbers, and homepage copy.</p>
      <div className="grid md:grid-cols-2 gap-4">
        {SITE_FIELDS.map(f => (
          <div key={f.key} className={f.type === "textarea" ? "md:col-span-2" : ""}>
            <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">{f.label}</label>
            {f.type === "textarea" ? (
              <textarea
                data-testid={`site-${f.key}`}
                rows="3"
                value={form[f.key] || ""}
                onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest"
              />
            ) : (
              <input
                data-testid={`site-${f.key}`}
                type={f.type}
                placeholder={f.placeholder || ""}
                value={form[f.key] || ""}
                onChange={(e) => setForm({ ...form, [f.key]: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest"
              />
            )}
          </div>
        ))}
      </div>
      <div className="border-t border-edge pt-4">
        <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">"Live from farm" media</label>
        <p className="text-xs text-muted2 mt-1 mb-3">
          Upload a photo or a short video from the farm — it'll appear on the homepage next to the hero text.
          Upload it in whatever shape it naturally is (portrait, landscape, square) — the site adjusts to fit it, nothing gets force-cropped.
          Leave this empty to show the default animation instead.
        </p>
        <div className="flex gap-4 mb-3">
          <label className="inline-flex items-center gap-2 text-sm">
            <input type="radio" name="live_media_kind" data-testid="live-media-kind-image"
              checked={(form.live_media_kind || "image") === "image"}
              onChange={() => setForm({ ...form, live_media_kind: "image" })} />
            Photo
          </label>
          <label className="inline-flex items-center gap-2 text-sm">
            <input type="radio" name="live_media_kind" data-testid="live-media-kind-video"
              checked={form.live_media_kind === "video"}
              onChange={() => setForm({ ...form, live_media_kind: "video" })} />
            Video
          </label>
        </div>
        <MediaUploader
          kind={form.live_media_kind === "video" ? "video" : "image"}
          value={form.live_media_url || ""}
          onChange={(url) => setForm({ ...form, live_media_url: url })}
          testId="upload-live-media"
        />
      </div>
      <div className="flex gap-2 pt-2">
        <button data-testid="site-save" className="btn-primary">Save site settings</button>
        <button type="button" data-testid="site-cancel" onClick={() => setForm(site || {})} className="btn-outline">Discard changes</button>
      </div>
    </form>
  );
}

export function UsersTable({ users }) {
  return (
    <div className="card-earth overflow-hidden" data-testid="admin-users">
      <table className="w-full text-sm">
        <thead className="bg-cream2 text-muted2 uppercase text-xs">
          <tr><th className="text-left p-3">Name</th><th className="text-left p-3">Email</th><th className="text-left p-3">Phone</th><th className="text-left p-3">Role</th><th className="text-left p-3">Joined</th></tr>
        </thead>
        <tbody>
          {users.map(u => (
            <tr key={u.id} className="border-t border-edge">
              <td className="p-3 font-serif text-ink">{u.name}</td>
              <td className="p-3">{u.email || "—"}</td>
              <td className="p-3">{u.phone || "—"}</td>
              <td className="p-3"><span className={`chip ${u.role === "admin" ? "!bg-forest/10 !text-forest" : ""}`}>{u.role}</span></td>
              <td className="p-3 text-muted2">{u.created_at ? new Date(u.created_at).toLocaleDateString() : "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------------- Coupons ----------------
const EMPTY_COUPON = { code: "", type: "percent", value: 10, min_order: 0, max_uses: "", expires_at: "", active: true };

export function CouponsManager({ coupons, onSave, onDelete, onToggleActive, deletingIds }) {
  const [form, setForm] = React.useState(EMPTY_COUPON);
  const [editing, setEditing] = React.useState(null);
  const [showForm, setShowForm] = React.useState(false);
  const [q, setQ] = React.useState("");

  const startEdit = (c) => {
    setEditing(c.id);
    setForm({
      code: c.code,
      type: c.type,
      value: c.value,
      min_order: c.min_order || 0,
      max_uses: c.max_uses ?? "",
      expires_at: c.expires_at ? c.expires_at.slice(0, 10) : "",
      active: c.active,
    });
    setShowForm(true);
  };
  const cancel = () => { setEditing(null); setForm(EMPTY_COUPON); setShowForm(false); };
  const openAdd = () => { setEditing(null); setForm(EMPTY_COUPON); setShowForm(true); };

  const submit = (e) => {
    e.preventDefault();
    const payload = {
      code: form.code.trim().toUpperCase(),
      type: form.type,
      value: Number(form.value),
      min_order: Number(form.min_order) || 0,
      max_uses: form.max_uses === "" || form.max_uses === null ? null : Number(form.max_uses),
      expires_at: form.expires_at ? new Date(form.expires_at + "T23:59:59Z").toISOString() : null,
      active: !!form.active,
    };
    onSave(editing, payload, () => { cancel(); });
  };

  const query = q.trim().toLowerCase();
  const filtered = query ? coupons.filter(c => c.code.toLowerCase().includes(query)) : coupons;

  return (
    <div data-testid="admin-coupons">
      <div className="flex gap-3 items-center flex-wrap mb-4">
        <input
          data-testid="admin-coupon-search"
          type="text"
          value={q}
          onChange={e => setQ(e.target.value)}
          placeholder="Search coupons by code…"
          className="flex-1 min-w-[220px] px-4 py-2.5 border border-edge rounded-full bg-white focus:outline-none focus:border-forest text-sm"
        />
        {!showForm && (
          <button data-testid="admin-add-coupon-btn" onClick={openAdd} className="btn-primary inline-flex items-center gap-2 shrink-0">
            <Plus size={18} weight="bold" /> Add coupon
          </button>
        )}
      </div>
      <div className={showForm ? "grid lg:grid-cols-[420px,1fr] gap-8 items-start" : ""}>
        {showForm && (
          <form onSubmit={submit} className="card-earth p-6 h-fit lg:sticky lg:top-24 space-y-3" data-testid="coupon-form">
            <h3 className="font-serif text-2xl text-ink">{editing ? "Edit coupon" : "Add coupon"}</h3>
            <div>
              <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Code</label>
              <input data-testid="coupon-code" required value={form.code} onChange={e => setForm({ ...form, code: e.target.value })}
                placeholder="HARVEST10" className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest uppercase" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Type</label>
                <select data-testid="coupon-type" value={form.type} onChange={e => setForm({ ...form, type: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest">
                  <option value="percent">Percent (%)</option>
                  <option value="flat">Flat (₹)</option>
                </select>
              </div>
              <div>
                <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">
                  Value {form.type === "percent" ? "(%)" : "(₹)"}
                </label>
                <input data-testid="coupon-value" required type="number" min="0" step="0.01" value={form.value}
                  onChange={e => setForm({ ...form, value: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
              </div>
            </div>
            <div>
              <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Min order (₹)</label>
              <input data-testid="coupon-min-order" type="number" min="0" value={form.min_order}
                onChange={e => setForm({ ...form, min_order: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Max uses</label>
                <input data-testid="coupon-max-uses" type="number" min="0" placeholder="unlimited" value={form.max_uses}
                  onChange={e => setForm({ ...form, max_uses: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
              </div>
              <div>
                <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Expires</label>
                <input data-testid="coupon-expires" type="date" value={form.expires_at}
                  onChange={e => setForm({ ...form, expires_at: e.target.value })}
                  className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
              </div>
            </div>
            <label className="inline-flex items-center gap-2 text-sm pt-2">
              <input data-testid="coupon-active" type="checkbox" checked={form.active}
                onChange={e => setForm({ ...form, active: e.target.checked })} /> Active
            </label>
            <div className="flex gap-2 pt-2">
              <button data-testid="coupon-save" className="btn-primary flex-1">{editing ? "Update" : "Add coupon"}</button>
              <button type="button" data-testid="coupon-form-cancel" onClick={cancel} className="btn-outline">Cancel</button>
            </div>
          </form>
        )}
        <div>
          <div className="space-y-3" data-testid="coupon-list">
            {filtered.length === 0 && (
              <div className="text-muted2 text-center py-16">
                {coupons.length === 0 ? "No coupons yet. Create one to run a promo." : "No coupons match your search."}
              </div>
            )}
            {filtered.map(c => {
              const isDeleting = deletingIds?.has(c.id);
              return (
                <div key={c.id} className="card-earth p-5 flex flex-wrap items-center gap-4">
                  <div className="flex-1 min-w-[220px]">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-lg text-ink" data-testid={`coupon-row-code-${c.id}`}>{c.code}</span>
                      <span className={`chip ${c.active ? "!bg-forest/10 !text-forest" : "!bg-muted2/10 !text-muted2"}`}>{c.active ? "Active" : "Inactive"}</span>
                    </div>
                    <div className="text-sm text-muted2 mt-1">
                      {c.type === "percent" ? `${c.value}% off` : `₹${c.value} off`}
                      {c.min_order > 0 && ` · min ₹${c.min_order}`}
                      {c.max_uses ? ` · ${c.uses}/${c.max_uses} used` : ` · ${c.uses} used`}
                      {c.expires_at && ` · expires ${new Date(c.expires_at).toLocaleDateString()}`}
                    </div>
                  </div>
                  <button data-testid={`coupon-toggle-${c.id}`} onClick={() => onToggleActive(c)}
                    className="text-sm rounded-full border border-edge px-3 py-1 hover:bg-cream2">
                    {c.active ? "Deactivate" : "Activate"}
                  </button>
                  <button data-testid={`coupon-edit-${c.id}`} onClick={() => startEdit(c)}
                    className="rounded-full border border-edge p-2 hover:bg-cream2"><PencilSimple size={16} /></button>
                  <button
                    data-testid={`coupon-delete-${c.id}`}
                    onClick={() => onDelete(c.id)}
                    disabled={isDeleting}
                    className="rounded-full border border-edge p-2 hover:bg-cream2 text-terracotta disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    <Trash size={16} />
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------------- Banners ----------------
const EMPTY_BANNER = { kind: "slider", title: "", subtitle: "", image_url: "", cta_label: "", cta_link: "", active: true, sort_order: 0 };

export function BannersManager({ banners, onSave, onDelete, onToggleActive, deletingIds }) {
  const [form, setForm] = React.useState(EMPTY_BANNER);
  const [editing, setEditing] = React.useState(null);
  const [showForm, setShowForm] = React.useState(false);
  const [q, setQ] = React.useState("");

  const startEdit = (b) => {
    setEditing(b.id);
    setForm({ kind: b.kind, title: b.title, subtitle: b.subtitle, image_url: b.image_url, cta_label: b.cta_label, cta_link: b.cta_link, active: b.active, sort_order: b.sort_order || 0 });
    setShowForm(true);
  };
  const cancel = () => { setEditing(null); setForm(EMPTY_BANNER); setShowForm(false); };
  const openAdd = () => { setEditing(null); setForm(EMPTY_BANNER); setShowForm(true); };

  const submit = (e) => {
    e.preventDefault();
    onSave(editing, { ...form, sort_order: Number(form.sort_order) || 0 }, () => { cancel(); });
  };

  const query = q.trim().toLowerCase();
  const filtered = query
    ? banners.filter(b => `${b.title} ${b.subtitle}`.toLowerCase().includes(query))
    : banners;

  return (
    <div data-testid="admin-banners">
      <div className="flex gap-3 items-center flex-wrap mb-4">
        <input
          data-testid="admin-banner-search"
          type="text"
          value={q}
          onChange={e => setQ(e.target.value)}
          placeholder="Search banners by title or subtitle…"
          className="flex-1 min-w-[220px] px-4 py-2.5 border border-edge rounded-full bg-white focus:outline-none focus:border-forest text-sm"
        />
        {!showForm && (
          <button data-testid="admin-add-banner-btn" onClick={openAdd} className="btn-primary inline-flex items-center gap-2 shrink-0">
            <Plus size={18} weight="bold" /> Add banner
          </button>
        )}
      </div>
      <div className={showForm ? "grid lg:grid-cols-[420px,1fr] gap-8 items-start" : ""}>
        {showForm && (
          <form onSubmit={submit} className="card-earth p-6 h-fit lg:sticky lg:top-24 space-y-3" data-testid="banner-form">
            <h3 className="font-serif text-2xl text-ink">{editing ? "Edit banner" : "Add banner"}</h3>
            <div>
              <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Placement</label>
              <select data-testid="banner-kind" value={form.kind} onChange={e => setForm({ ...form, kind: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest">
                <option value="slider">Top slider (above hero)</option>
                <option value="promo">Promo card (below hero)</option>
              </select>
            </div>
            <div>
              <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Title</label>
              <input data-testid="banner-title" required value={form.title} onChange={e => setForm({ ...form, title: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
            </div>
            <div>
              <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Subtitle</label>
              <input data-testid="banner-subtitle" value={form.subtitle} onChange={e => setForm({ ...form, subtitle: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
            </div>
            <MediaUploader
              kind="image"
              label="Banner image"
              value={form.image_url}
              onChange={(url) => setForm({ ...form, image_url: url })}
              testId="upload-banner-image"
              compact
            />
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">CTA label</label>
                <input data-testid="banner-cta-label" value={form.cta_label} onChange={e => setForm({ ...form, cta_label: e.target.value })}
                  placeholder="Shop now" className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
              </div>
              <div>
                <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">CTA link</label>
                <input data-testid="banner-cta-link" value={form.cta_link} onChange={e => setForm({ ...form, cta_link: e.target.value })}
                  placeholder="/products" className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
              </div>
            </div>
            <div>
              <label className="text-xs font-semibold text-muted2 uppercase tracking-widest">Sort order</label>
              <input data-testid="banner-sort" type="number" value={form.sort_order}
                onChange={e => setForm({ ...form, sort_order: e.target.value })}
                className="mt-1 w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest" />
            </div>
            <label className="inline-flex items-center gap-2 text-sm pt-2">
              <input data-testid="banner-active" type="checkbox" checked={form.active}
                onChange={e => setForm({ ...form, active: e.target.checked })} /> Active
            </label>
            <div className="flex gap-2 pt-2">
              <button data-testid="banner-save" className="btn-primary flex-1">{editing ? "Update" : "Add banner"}</button>
              <button type="button" data-testid="banner-form-cancel" onClick={cancel} className="btn-outline">Cancel</button>
            </div>
          </form>
        )}
        <div>
          <div className="space-y-3" data-testid="banner-list">
            {filtered.length === 0 && (
              <div className="text-muted2 text-center py-16">
                {banners.length === 0 ? "No banners yet. Create a slider or promo card for your Home page." : "No banners match your search."}
              </div>
            )}
            {filtered.map(b => {
              const isDeleting = deletingIds?.has(b.id);
              return (
                <div key={b.id} className="card-earth p-4 flex flex-wrap items-center gap-4">
                  {b.image_url ? (
                    <img src={resolveMediaUrl(b.image_url)} alt="" className="w-24 h-16 object-cover rounded-lg" />
                  ) : (
                    <div className="w-24 h-16 bg-cream2 rounded-lg" />
                  )}
                  <div className="flex-1 min-w-[220px]">
                    <div className="text-[10px] uppercase tracking-widest text-terracotta">{b.kind === "slider" ? "Top slider" : "Promo card"} · order {b.sort_order}</div>
                    <div className="font-serif text-xl text-ink" data-testid={`banner-row-title-${b.id}`}>{b.title}</div>
                    <div className="text-sm text-muted2">{b.subtitle}</div>
                    {b.cta_link && <div className="text-xs text-forest mt-1">{b.cta_label || "CTA"} → {b.cta_link}</div>}
                  </div>
                  <span className={`chip ${b.active ? "!bg-forest/10 !text-forest" : "!bg-muted2/10 !text-muted2"}`}>{b.active ? "Active" : "Inactive"}</span>
                  <button data-testid={`banner-toggle-${b.id}`} onClick={() => onToggleActive(b)}
                    className="text-sm rounded-full border border-edge px-3 py-1 hover:bg-cream2">
                    {b.active ? "Deactivate" : "Activate"}
                  </button>
                  <button data-testid={`banner-edit-${b.id}`} onClick={() => startEdit(b)}
                    className="rounded-full border border-edge p-2 hover:bg-cream2"><PencilSimple size={16} /></button>
                  <button
                    data-testid={`banner-delete-${b.id}`}
                    onClick={() => onDelete(b.id)}
                    disabled={isDeleting}
                    className="rounded-full border border-edge p-2 hover:bg-cream2 text-terracotta disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    <Trash size={16} />
                  </button>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
  // ---------------- Reviews ----------------

export function ReviewsManager({
  reviews = [],
  onApprove,
  onReject,
  onDelete,
  onRespond,
}) {
  const [filter, setFilter] = React.useState("pending");
  const [responseId, setResponseId] = React.useState(null);
  const [responseText, setResponseText] = React.useState("");

  const filteredReviews = reviews.filter((review) => {
    if (filter === "all") return true;
    return review.status === filter;
  });

  const submitResponse = (reviewId) => {
    const text = responseText.trim();

    if (!text) return;

    onRespond(reviewId, text);

    setResponseText("");
    setResponseId(null);
  };

  return (
    <div data-testid="admin-reviews">

      {/* Filters */}
      <div className="flex gap-2 flex-wrap mb-5">
        {["pending", "approved", "rejected", "all"].map((status) => (
          <button
            key={status}
            type="button"
            onClick={() => setFilter(status)}
            className={`rounded-full px-4 py-2 text-sm border ${
              filter === status
                ? "bg-forest text-white border-forest"
                : "border-edge bg-white text-muted2 hover:bg-cream2"
            }`}
          >
            {status.charAt(0).toUpperCase() + status.slice(1)}
          </button>
        ))}
      </div>

      {/* Reviews */}
      <div className="space-y-4">

        {filteredReviews.length === 0 && (
          <div className="text-muted2 text-center py-16 card-earth">
            No {filter === "all" ? "" : filter} reviews.
          </div>
        )}

        {filteredReviews.map((review) => (
          <div
            key={review.id}
            className="card-earth p-5"
          >

            {/* Header */}
            <div className="flex justify-between items-start gap-4 flex-wrap">

              <div>
                <div className="font-serif text-xl text-ink">
                  {review.customer_name || "Customer"}
                </div>

                <div className="text-sm text-muted2 mt-1">
                  {review.created_at
                    ? new Date(review.created_at).toLocaleString()
                    : ""}
                </div>
              </div>

              <span
                className={`chip ${
                  review.status === "approved"
                    ? "!bg-forest/10 !text-forest"
                    : review.status === "rejected"
                    ? "!bg-terracotta/10 !text-terracotta"
                    : "!bg-yellow-100 !text-yellow-800"
                }`}
              >
                {review.status}
              </span>

            </div>

            {/* Rating */}
            <div className="mt-3 text-lg tracking-wide">
              {"★".repeat(Number(review.rating || 0))}
              <span className="text-muted2">
                {"★".repeat(5 - Number(review.rating || 0))}
              </span>
            </div>

            {/* Review text */}
            {review.review_text && (
              <p className="mt-3 text-sm text-ink whitespace-pre-wrap">
                {review.review_text}
              </p>
            )}

            {/* Photos */}
            {review.photo_urls?.length > 0 && (
              <div className="flex flex-wrap gap-3 mt-4">
                {review.photo_urls.map((url, index) => (
                  <img
                    key={`${url}-${index}`}
                    src={url}
                    alt={`Review ${index + 1}`}
                    className="w-24 h-24 object-cover rounded-lg border border-edge"
                  />
                ))}
              </div>
            )}

            {/* Admin response */}
            {review.admin_response && (
              <div className="mt-4 rounded-lg bg-cream2 p-4">
                <div className="text-xs font-semibold uppercase tracking-widest text-forest">
                  Admin response
                </div>

                <p className="text-sm text-ink mt-1 whitespace-pre-wrap">
                  {review.admin_response}
                </p>
              </div>
            )}

            {/* Actions */}
            <div className="flex flex-wrap gap-2 mt-5">

              {review.status !== "approved" && (
                <button
                  type="button"
                  onClick={() => onApprove(review.id)}
                  className="btn-primary"
                >
                  Approve
                </button>
              )}

              {review.status !== "rejected" && (
                <button
                  type="button"
                  onClick={() => onReject(review.id)}
                  className="btn-outline"
                >
                  Reject
                </button>
              )}

              <button
                type="button"
                onClick={() => {
                  setResponseId(review.id);
                  setResponseText(review.admin_response || "");
                }}
                className="btn-outline"
              >
                Respond
              </button>

              <button
                type="button"
                onClick={() => onDelete(review.id)}
                className="rounded-full border border-edge px-4 py-2 text-sm text-terracotta hover:bg-cream2"
              >
                Delete
              </button>

            </div>

            {/* Response box */}
            {responseId === review.id && (
              <div className="mt-4 border-t border-edge pt-4">

                <textarea
                  value={responseText}
                  onChange={(e) => setResponseText(e.target.value)}
                  rows="3"
                  placeholder="Write your response to the customer..."
                  className="w-full px-3 py-2 border border-edge rounded-lg bg-white focus:outline-none focus:border-forest"
                />

                <div className="flex gap-2 mt-2">

                  <button
                    type="button"
                    onClick={() => submitResponse(review.id)}
                    className="btn-primary"
                  >
                    Save response
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setResponseId(null);
                      setResponseText("");
                    }}
                    className="btn-outline"
                  >
                    Cancel
                  </button>

                </div>

              </div>
            )}

          </div>
        ))}

      </div>
    </div>
  );
}


// ---------------- Low Stock Alerts ----------------

export function LowStockAlerts({ alerts = [], onRefresh, whatsappNumber }) {
  const [loadingId, setLoadingId] = React.useState(null);

  const openWhatsApp = async (productId) => {
    const phone = String(whatsappNumber || "").replace(/\D/g, "");

    if (!phone) {
      alert("Please add your WhatsApp number in Admin → Site content.");
      return;
    }

    try {
      setLoadingId(productId);

      const response = await axios.get(
        `${process.env.REACT_APP_BACKEND_URL}/api/admin/low-stock-alerts/${productId}/whatsapp`,
        { params: { phone } }
      );

      const whatsappUrl = response.data?.whatsapp_url;

      if (!whatsappUrl) {
        throw new Error("WhatsApp link was not returned.");
      }

      window.open(whatsappUrl, "_blank", "noopener,noreferrer");
    } catch (error) {
      alert(
        error?.response?.data?.detail ||
        error.message ||
        "Unable to create WhatsApp message."
      );
    } finally {
      setLoadingId(null);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h2 className="font-serif text-2xl text-ink">Low Stock Alerts</h2>
          <p className="text-sm text-muted2 mt-1">
            Products with stock below 10 kg.
          </p>
        </div>

        <button onClick={onRefresh} className="btn-outline">
          Refresh alerts
        </button>
      </div>

      {alerts.length === 0 ? (
        <div className="card-earth p-8 text-center">
          <p className="text-forest font-semibold">
            All products have sufficient stock.
          </p>
          <p className="text-sm text-muted2 mt-2">
            Products below 10 kg will appear here automatically.
          </p>
        </div>
      ) : (
        <div className="grid gap-4">
          {alerts.map((item) => (
            <div
              key={item.product_id}
              className="card-earth p-5 flex flex-col md:flex-row md:items-center justify-between gap-4"
            >
              <div>
                <h3 className="font-semibold text-ink text-lg">
                  {item.name}
                </h3>

                <p className="text-sm text-muted2">
                  Category: {item.category || "Uncategorized"}
                </p>

                <p className="text-sm mt-2">
                  Current stock:{" "}
                  <span className="font-bold text-red-600">
                    {Number(item.stock_kg).toFixed(2)} kg
                  </span>
                </p>

                <p className="text-xs text-muted2 mt-1">
                  Alert created:{" "}
                  {item.alert_created_at
                    ? new Date(item.alert_created_at).toLocaleString()
                    : "Recently"}
                </p>
              </div>

              <button
                onClick={() => openWhatsApp(item.product_id)}
                disabled={loadingId === item.product_id}
                className="btn-primary whitespace-nowrap"
              >
                {loadingId === item.product_id
                  ? "Preparing..."
                  : "Send WhatsApp Restock Message"}
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
