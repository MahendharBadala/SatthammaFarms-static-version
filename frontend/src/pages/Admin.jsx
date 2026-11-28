import React, { useCallback, useEffect, useState } from "react";
import axios from "axios";
import { resolveMediaUrl } from "../components/MediaUploader";
import { useAuth } from "../context/AuthContext";
import { useSite } from "../context/SiteContext";
import { Navigate, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { ShoppingBag, Package, Tag, Plus, SignOut } from "@phosphor-icons/react";
import {
  ProductForm,
  ProductList,
  OrdersTable,
  PaymentSettingsPanel,
  CouponsManager,
  BannersManager,
  SiteSettingsPanel,
  ReviewsManager,
  LowStockAlerts,
} from "../components/admin/AdminSections";
import RewardGamesManager from "../components/admin/RewardGamesManager";
import {
  fetchAdminReviews,
  approveReview,
  rejectReview,
  deleteReview,
  respondToReview,
} from "../lib/adminReviewApi";

const API = `${process.env.REACT_APP_BACKEND_URL}/api`;
const empty = {
  name: "",
  category: "grains",
  price: 0,
  unit: "kg",
  description: "",
  image_url: "",
  video_url: "",
  gallery: [],
  stock: 100,
  stock_kg: 100,
  stock_grams: 100000,
  variants: [],
  featured: false,
};

export default function Admin() {
  const { user, loading, logout } = useAuth();
  const { refresh: refreshSite } = useSite();
  const nav = useNavigate();
  const [tab, setTab] = useState("products");
  const [products, setProducts] = useState([]);
  const [orders, setOrders] = useState([]);
  const [lowStockAlerts, setLowStockAlerts] = useState([]);
  const [settings, setSettings] = useState(null);
  const [siteSettings, setSiteSettings] = useState(null);
  const [coupons, setCoupons] = useState([]);
  const [banners, setBanners] = useState([]);
  const [editing, setEditing] = useState(null);
  const [showProductForm, setShowProductForm] = useState(false);
  const [productSearch, setProductSearch] = useState("");
  const [form, setForm] = useState(empty);
  const [reviews, setReviews] = useState([]);
  const [reviewsLoading, setReviewsLoading] = useState(false);
  const [reviewsError, setReviewsError] = useState("");
  const [selectedRecommendationProduct, setSelectedRecommendationProduct] = useState("");
  const [recommendationIds, setRecommendationIds] = useState([]);
  const [recommendationsSaving, setRecommendationsSaving] = useState(false);
  
  // Tracks ids currently mid-delete so a second click can't fire a duplicate
  // request against an item that's already gone (was the source of the
  // "delete sometimes does nothing" glitch).
  const [deletingIds, setDeletingIds] = useState(new Set());
  const markDeleting = (id, on) => setDeletingIds(prev => {
    const next = new Set(prev);
    on ? next.add(id) : next.delete(id);
    return next;
  });

 const load = useCallback(async () => {
  const [p, o, s, c, b, si, r, lowStock] = await Promise.all([
    axios.get(`${API}/admin/products`),
    axios.get(`${API}/admin/orders`).catch(() => ({ data: [] })),
    axios.get(`${API}/admin/payments/settings`).catch(() => ({ data: null })),
    axios.get(`${API}/admin/coupons`).catch(() => ({ data: [] })),
    axios.get(`${API}/admin/banners`).catch(() => ({ data: [] })),
    axios.get(`${API}/site`).catch(() => ({ data: null })),
    fetchAdminReviews().catch(() => []),
    axios.get(`${API}/admin/low-stock-alerts`).catch(() => ({ data: [] })),
  ]);

  setProducts(p.data);
  setOrders(o.data);
  setSettings(s.data);
  setCoupons(c.data);
  setBanners(b.data);
  setSiteSettings(si.data);
  setReviews(r);
  setLowStockAlerts(lowStock.data || []);

}, []);
  const handleApproveReview = async (reviewId) => {
  try {
    await approveReview(reviewId);
    toast.success("Review approved");
    await load();
  } catch (err) {
    toast.error(
      err?.response?.data?.detail || "Failed to approve review"
    );
  }
};

  const handleRejectReview = async (reviewId) => {
  try {
    await rejectReview(reviewId);
    toast.success("Review rejected");
    await load();
  } catch (err) {
    toast.error(
      err?.response?.data?.detail || "Failed to reject review"
    );
  }
};

  const handleDeleteReview = async (reviewId) => {
  const confirmed = window.confirm(
    "Are you sure you want to permanently delete this review?"
  );

  if (!confirmed) return;

  try {
    await deleteReview(reviewId);
    toast.success("Review deleted");
    await load();
  } catch (err) {
    toast.error(
      err?.response?.data?.detail || "Failed to delete review"
    );
  }
};

  const handleRespondToReview = async (reviewId, response) => {
  try {
    await respondToReview(reviewId, response);
    toast.success("Response saved");
    await load();
  } catch (err) {
    toast.error(
      err?.response?.data?.detail || "Failed to save response"
    );
  }
};
  
  useEffect(() => { if (user?.role === "admin") load(); }, [user, load]);

  if (loading) return <div className="container mx-auto py-20 text-center text-muted2">Loading...</div>;
  if (!user) return <Navigate to="/" replace />;
  if (user.role !== "admin") return <Navigate to="/" replace />;

  const startEdit = (p) => {
    setEditing(p.id);

    setForm({
      ...empty,
      ...p,
      stock_kg:
        p.stock_grams !== undefined && p.stock_grams !== null
          ? Number(p.stock_grams) / 1000
          : Number(p.stock ?? 0),

      stock_grams:
        p.stock_grams !== undefined && p.stock_grams !== null
          ? Number(p.stock_grams)
          : null,

      variants: Array.isArray(p.variants) ? p.variants : [],
    });

    setShowProductForm(true);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };
  const cancel = () => { setEditing(null); setForm(empty); setShowProductForm(false); };
  const openAdd = () => { setEditing(null); setForm(empty); setShowProductForm(true); };


  
  const save = async (e) => {
    e.preventDefault();

    const stockKg = Number(form.stock_kg);
    const basePrice = Number(form.price);

    if (!Number.isFinite(stockKg) || stockKg < 0 || !Number.isSafeInteger(Math.round(stockKg * 1000))) {
      toast.error("Please enter a valid stock quantity in KG.");
      return;
    }

    if (!Number.isFinite(basePrice) || basePrice < 0) {
      toast.error("Please enter a valid product base price.");
      return;
    }

    const seenWeights = new Set();
    const variants = [];

    for (let index = 0; index < (form.variants || []).length; index++) {
      const variant = form.variants[index];
      const weightLabel = String(variant.weight_label || "").trim();
      const weightGrams = Number(variant.weight_grams);
      const price = Number(variant.price);
      const mrp =
        variant.mrp === "" || variant.mrp === null
          ? null
          : Number(variant.mrp);
      const sortOrder = Number(variant.sort_order ?? index);

      if (!weightLabel) {
        toast.error(`Weight label is required for variant ${index + 1}.`);
        return;
      }

      if (!Number.isSafeInteger(weightGrams) || weightGrams <= 0) {
        toast.error(`Enter a valid weight in grams for ${weightLabel}.`);
        return;
      }

      if (seenWeights.has(weightGrams)) {
        toast.error(`Duplicate weight found: ${weightLabel}.`);
        return;
      }

      if (!Number.isFinite(price) || price < 0) {
        toast.error(`Invalid selling price for ${weightLabel}.`);
        return;
      }

      if (mrp !== null && (!Number.isFinite(mrp) || mrp < price)) {
        toast.error(`MRP must be greater than or equal to selling price for ${weightLabel}.`);
        return;
      }

      if (!Number.isSafeInteger(sortOrder) || sortOrder < 0) {
        toast.error(`Invalid display order for ${weightLabel}.`);
        return;
      }

      seenWeights.add(weightGrams);

      variants.push({
        ...variant,
        weight_label: weightLabel,
        weight_grams: weightGrams,
        price,
        mrp,
        enabled: Boolean(variant.enabled),
        sort_order: sortOrder,
      });
    }

    const payload = {
      ...form,
      price: basePrice,
      stock: Math.floor(stockKg),
      stock_kg: stockKg,
      stock_grams: Math.round(stockKg * 1000),
      variants,
    };

    delete payload.id;

    try {
      if (editing) {
        await axios.put(`${API}/products/${editing}`, payload);
        toast.success("Product updated");
      } else {
        await axios.post(`${API}/products`, payload);
        toast.success("Product added");
      }

      cancel();
      load();
    } catch (err) {
      toast.error(err?.response?.data?.detail || "Failed to save");
    }
  };

  const del = async (id) => {
    if (deletingIds.has(id)) return; // already in flight — ignore extra clicks
    if (!window.confirm("Delete this product?")) return;
    markDeleting(id, true);
    // Optimistic removal so the row disappears immediately, even if the
    // reload that follows is slow or the request fails silently.
    const prev = products;
    setProducts(products.filter(p => p.id !== id));
    try {
      await axios.delete(`${API}/products/${id}`);
      toast.success("Deleted");
      load();
    } catch (err) {
      setProducts(prev); // roll back on failure
      toast.error(err?.response?.data?.detail || "Failed to delete product");
    } finally {
      markDeleting(id, false);
    }
  };

  const stats = [
    { icon: Package, label: "Products", n: products.length },
    { icon: ShoppingBag, label: "Orders", n: orders.length },
    { icon: Tag, label: "Coupons", n: coupons.length },
  ];

  const saveCoupon = async (editingId, payload, done) => {
    try {
      if (editingId) { await axios.put(`${API}/admin/coupons/${editingId}`, payload); toast.success("Coupon updated"); }
      else { await axios.post(`${API}/admin/coupons`, payload); toast.success("Coupon created"); }
      done?.(); load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Failed to save coupon"); }
  };
  const deleteCoupon = async (id) => {
    if (deletingIds.has(id)) return;
    if (!window.confirm("Delete this coupon?")) return;
    markDeleting(id, true);
    const prev = coupons;
    setCoupons(coupons.filter(c => c.id !== id)); // optimistic
    try { await axios.delete(`${API}/admin/coupons/${id}`); toast.success("Coupon deleted"); load(); }
    catch (e) { setCoupons(prev); toast.error(e?.response?.data?.detail || "Failed to delete coupon"); }
    finally { markDeleting(id, false); }
  };
  const toggleCouponActive = async (c) => {
    try {
      await axios.put(`${API}/admin/coupons/${c.id}`, {
        code: c.code, type: c.type, value: c.value, min_order: c.min_order,
        max_uses: c.max_uses, expires_at: c.expires_at, active: !c.active,
      });
      toast.success(c.active ? "Coupon deactivated" : "Coupon activated");
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Failed"); }
  };

  const saveBanner = async (editingId, payload, done) => {
    try {
      if (editingId) { await axios.put(`${API}/admin/banners/${editingId}`, payload); toast.success("Banner updated"); }
      else { await axios.post(`${API}/admin/banners`, payload); toast.success("Banner created"); }
      done?.(); load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Failed to save banner"); }
  };
  const deleteBanner = async (id) => {
    if (deletingIds.has(id)) return;
    if (!window.confirm("Delete this banner?")) return;
    markDeleting(id, true);
    const prev = banners;
    setBanners(banners.filter(b => b.id !== id)); // optimistic
    try { await axios.delete(`${API}/admin/banners/${id}`); toast.success("Banner deleted"); load(); }
    catch (e) { setBanners(prev); toast.error(e?.response?.data?.detail || "Failed to delete banner"); }
    finally { markDeleting(id, false); }
  };
  const toggleBannerActive = async (b) => {
    try {
      await axios.put(`${API}/admin/banners/${b.id}`, { ...b, active: !b.active });
      toast.success(b.active ? "Banner deactivated" : "Banner activated");
      load();
    } catch (e) { toast.error(e?.response?.data?.detail || "Failed"); }
  };

  const saveSite = async (payload) => {
    try {
      await axios.put(`${API}/admin/site`, payload);
      toast.success("Site content updated — live for everyone.");
      load();
      refreshSite();
    } catch (e) { toast.error(e?.response?.data?.detail || "Failed to save"); }
  };

const tabs = [
    { k: "products", label: "Products" },
    { k: "orders", label: "Orders" },
    { k: "reviews", label: "Reviews" },
    { k: "coupons", label: "Coupons" },
    { k: "games", label: "Reward Games" },
    { k: "banners", label: "Banners" },
    { k: "site", label: "Site content" },
    { k: "payments", label: "Payments" },
    { k: "recommended", label: "Recommended" },
    { k: "lowstock", label: `Low Stock (${(lowStockAlerts || []).length})` },
];


  return (
    <div className="container mx-auto py-12">
      <div className="flex items-end justify-between mb-8 flex-wrap gap-4">
        <div>
          <div className="chip">Control room</div>
          <h1 className="font-serif text-5xl text-ink mt-2">Admin Dashboard</h1>
          <p className="text-muted2 mt-1">Signed in as {user.email}</p>
        </div>
        <div className="flex items-start gap-3">
          <div className="grid grid-cols-3 gap-3">
            {stats.map(s => (
              <div key={s.label} className="card-earth px-4 py-3 min-w-[110px]">
                <s.icon size={20} className="text-terracotta" weight="duotone" />
                <div className="font-serif text-2xl text-forest">{s.n}</div>
                <div className="text-[10px] uppercase tracking-widest text-muted2">{s.label}</div>
              </div>
            ))}
          </div>
          <button
            data-testid="admin-logout"
            onClick={async () => { await logout(); toast.success("Signed out"); nav("/"); }}
            className="btn-outline inline-flex items-center gap-2 !py-2 !px-4"
          >
            <SignOut size={16} weight="duotone" /> Logout
          </button>
        </div>
      </div>

      <div className="flex gap-2 border-b border-edge mb-6 flex-wrap">
        {tabs.map(t => (
          <button key={t.k} data-testid={`admin-tab-${t.k}`} onClick={() => { setTab(t.k); cancel(); }}
            className={`px-4 py-2 text-sm border-b-2 -mb-px transition-colors ${tab === t.k ? "border-forest text-forest font-semibold" : "border-transparent text-muted2 hover:text-forest"}`}>{t.label}</button>
        ))}
      </div>

      {tab === "products" && (
        <div className="space-y-6">
          <div className="flex gap-3 items-center flex-wrap">
            <input
              data-testid="admin-product-search"
              type="text"
              value={productSearch}
              onChange={e => setProductSearch(e.target.value)}
              placeholder="Search products by name or category…"
              className="flex-1 min-w-[220px] px-4 py-2.5 border border-edge rounded-full bg-white focus:outline-none focus:border-forest text-sm"
            />
            {!showProductForm && (
              <button data-testid="admin-add-product-btn" onClick={openAdd} className="btn-primary inline-flex items-center gap-2 shrink-0">
                <Plus size={18} weight="bold" /> Add product
              </button>
            )}
          </div>
          {showProductForm && (
            <ProductForm form={form} setForm={setForm} editing={editing} onSave={save} onCancel={cancel} />
          )}
          <ProductList products={products} onEdit={startEdit} onDelete={del} deletingIds={deletingIds} search={productSearch} />
        </div>
      )}

     {tab === "recommended" && (
  <div className="space-y-6">

    <div>
      <div className="chip">Admin controlled</div>

      <h2 className="font-serif text-3xl text-ink mt-2">
        Recommended Products
      </h2>

      <p className="text-muted2 mt-2 max-w-2xl">
        Select a product and choose which products should appear under
        "You May Also Like" on its product page.
      </p>
    </div>

    {/* SELECT PRODUCT TO EDIT */}
    <div className="card-earth p-6">

      <label className="block text-sm font-semibold text-ink mb-2">
        Select Product
      </label>

      <select
        value={selectedRecommendationProduct}
        onChange={(e) => {
          const productId = e.target.value;
          setSelectedRecommendationProduct(productId);

          const selectedProduct = products.find(
            (p) => p.id === productId
          );

          setRecommendationIds(
            selectedProduct?.related_product_ids || []
          );
        }}
        className="w-full px-4 py-3 rounded-xl border border-edge bg-white focus:outline-none focus:border-forest"
      >
        <option value="">
          Choose a product...
        </option>

        {products.map((p) => (
          <option key={p.id} value={p.id}>
            {p.name} — {p.category}
          </option>
        ))}
      </select>

    </div>

    {/* PRODUCT SELECTION */}
    {selectedRecommendationProduct && (
      <div className="card-earth p-6">

        <div className="flex items-center justify-between gap-4 mb-5">
          <div>
            <h3 className="font-serif text-2xl text-ink">
              Choose Recommendations
            </h3>

            <p className="text-sm text-muted2 mt-1">
              Select products from any category.
            </p>
          </div>

          <span className="chip">
            {recommendationIds.length} selected
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">

          {products
            .filter(
              (p) => p.id !== selectedRecommendationProduct
            )
            .map((p) => {

              const selected = recommendationIds.includes(p.id);

              return (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => {
                    setRecommendationIds((previous) =>
                      selected
                        ? previous.filter((id) => id !== p.id)
                        : [...previous, p.id]
                    );
                  }}
                  className={`
                    text-left
                    rounded-xl
                    border
                    p-3
                    transition-all
                    ${
                      selected
                        ? "border-forest bg-forest/10 ring-2 ring-forest/20"
                        : "border-edge bg-white hover:border-forest"
                    }
                  `}
                >

                  <div className="flex items-center gap-3">

                    <img
                      src={resolveMediaUrl(p.image_url)}
                      alt={p.name}
                      className="w-14 h-14 rounded-lg object-cover bg-cream2"
                    />

                    <div className="min-w-0 flex-1">

                      <p className="font-semibold text-ink truncate">
                        {p.name}
                      </p>

                      <p className="text-xs text-muted2 mt-1">
                        {p.category}
                      </p>

                      <p className="text-sm text-forest font-semibold mt-1">
                        ₹{p.price}
                      </p>

                    </div>

                    <div
                      className={`
                        w-6 h-6
                        rounded-full
                        border-2
                        flex
                        items-center
                        justify-center
                        shrink-0
                        ${
                          selected
                            ? "bg-forest border-forest text-white"
                            : "border-edge"
                        }
                      `}
                    >
                      {selected && "✓"}
                    </div>

                  </div>

                </button>
              );
            })}

        </div>

        {/* SAVE */}
        <div className="flex justify-end mt-6">

          <button
            type="button"
            disabled={recommendationsSaving}
            onClick={async () => {

              if (!selectedRecommendationProduct) {
                toast.error("Please select a product first");
                return;
              }

              setRecommendationsSaving(true);

              try {

                await axios.put(
                  `${API}/products/${selectedRecommendationProduct}`,
                  {
                    ...products.find(
                      (p) => p.id === selectedRecommendationProduct
                    ),
                    related_product_ids: recommendationIds,
                  }
                );

                toast.success("Recommendations saved");

                await load();

              } catch (err) {

                toast.error(
                  err?.response?.data?.detail ||
                  "Failed to save recommendations"
                );

              } finally {setRecommendationsSaving(false); }
            }}
            className="btn-primary"
          >
            {recommendationsSaving
              ? "Saving..."
              : "Save Recommendations"}
          </button>
        </div>
      </div>
    )}
  </div>
)}
      
    {tab === "orders" && (
      <OrdersTable
        orders={orders}
        onUpdateStatus={async (id, status) => {
          try {
            await axios.put(`${API}/admin/orders/${id}/status`, { status });
            toast.success(`Order marked ${status.replace(/_/g, " ")}`);
            await load();
          } catch (e) {
            toast.error(e?.response?.data?.detail || "Failed");
          }
        }}
        onConfirmPayment={async (id, paymentMethod) => {
          try {
            const response = await axios.put(
              `${API}/admin/orders/${id}/confirm-payment`,
              { payment_method: paymentMethod }
            );

            toast.success(
              response.data.invoice_generated
                ? "Payment confirmed and invoice generated!"
                : "Payment confirmed. Invoice generation needs attention."
            );

            await load();
          } catch (e) {
            toast.error(
              e?.response?.data?.detail || "Payment confirmation failed"
            );
            throw e;
          }
        }}
      />
    )}
      
    {tab === "reviews" && (
  <ReviewsManager
    reviews={reviews}
    onApprove={handleApproveReview}
    onReject={handleRejectReview}
    onDelete={handleDeleteReview}
    onRespond={handleRespondToReview}
  />
)}
      {tab === "coupons" && <CouponsManager coupons={coupons} onSave={saveCoupon} onDelete={deleteCoupon} onToggleActive={toggleCouponActive} deletingIds={deletingIds} />}
      {tab === "games" && <RewardGamesManager />}
      {tab === "lowstock" && (
        <LowStockAlerts
          alerts={lowStockAlerts}
          onRefresh={load}
          whatsappNumber={siteSettings?.whatsapp_number}
        />
      )}
      {tab === "banners" && <BannersManager banners={banners} onSave={saveBanner} onDelete={deleteBanner} onToggleActive={toggleBannerActive} deletingIds={deletingIds} />}
      {tab === "site" && <SiteSettingsPanel site={siteSettings} onSave={saveSite} />}
      {tab === "payments" && <PaymentSettingsPanel settings={settings} onSave={async (payload) => {
        try {
          await axios.put(`${API}/admin/payments/settings`, payload);
          toast.success("Payment settings updated");
          load();
        } catch (e) { toast.error(e?.response?.data?.detail || "Failed"); }
      }} />}
    </div>
  );
}
