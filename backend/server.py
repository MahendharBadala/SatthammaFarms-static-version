from dotenv import load_dotenv
load_dotenv()
from pathlib import Path

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from fastapi import FastAPI, APIRouter, HTTPException, Depends, Request, Response, UploadFile, File
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorGridFSBucket
from bson import ObjectId
from pydantic import BaseModel, Field, EmailStr, BeforeValidator
from typing import List, Optional, Annotated, Any
from datetime import datetime, timezone, timedelta

import hashlib
import secrets
import random
import math
import os
import logging
import cloudinary
import cloudinary.uploader
from services.cloudinary_service import upload_media
import bcrypt
import jwt as pyjwt
import uuid
import requests

# Sales Invoice PDF generation
from io import BytesIO
from pymongo import ReturnDocument

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

# ---------------- Mongo ----------------
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

# MongoDB GridFS bucket for Sales Invoice PDFs
invoice_fs = AsyncIOMotorGridFSBucket(
    db,
    bucket_name="invoices"
)


# Generate unique sequential Sales Invoice numbers
async def generate_invoice_number():
    year = datetime.now(timezone.utc).year

    counter = await db.counters.find_one_and_update(
        {"_id": f"sales_invoice_{year}"},
        {"$inc": {"sequence": 1}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )

    sequence = counter["sequence"]

    return f"SF-{year}-{sequence:04d}"

# Build a professional SATTHAMMA FARMS Sales Invoice PDF
def build_sales_invoice_pdf(order: dict, invoice_number: str) -> bytes:
    from xml.sax.saxutils import escape

    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=15 * mm,
        leftMargin=15 * mm,
        topMargin=15 * mm,
        bottomMargin=15 * mm,
    )

    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="FarmTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        textColor=colors.HexColor("#2C4C3B"),
        spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="SmallText",
        parent=styles["Normal"],
        fontSize=9,
        leading=13,
    ))

    story = []

    story.append(Paragraph("SATTHAMMA FARMS", styles["FarmTitle"]))
    story.append(Paragraph("SALES INVOICE", styles["Heading2"]))
    story.append(Spacer(1, 8))

    order_id = str(order.get("_id", ""))
    order_date = str(order.get("created_at", ""))
    
    payment_status = (order.get("payment_status") or "").strip().lower()
    payment_method = (order.get("payment_method") or "").strip().lower()

    if payment_status == "paid":
        payment_label = "Paid"

    elif payment_status in ("verification_pending", "pending_verification"):
        payment_label = "Verification Pending"

    elif payment_method in ("cod", "cash_on_delivery"):
        payment_label = "Cash on Delivery"

    else:
        payment_label = "Payment Pending"

    invoice_details = [
        ["Invoice Number:", escape(invoice_number)],
        ["Order ID:", escape(order_id[-8:].upper())],
        ["Order Date:", escape(order_date)],
        ["Payment Status:", payment_label],
    ]

    details_table = Table(invoice_details, colWidths=[45 * mm, 130 * mm])
    details_table.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#2C4C3B")),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))

    story.append(details_table)
    story.append(Spacer(1, 14))

    story.append(Paragraph("BILL TO", styles["Heading3"]))

    customer_details = [
        escape(str(order.get("customer_name") or "Customer")),
        escape(str(order.get("phone") or "")),
        escape(str(order.get("address") or "")),
        escape(str(order.get("pincode") or "")),
    ]

    for detail in customer_details:
        if detail:
            story.append(Paragraph(detail, styles["SmallText"]))

    story.append(Spacer(1, 14))

    table_data = [[
        "Product",
        "Weight",
        "Qty",
        "Unit Price",
        "Amount",
    ]]

    for item in order.get("items", []):
        table_data.append([
            Paragraph(
                escape(str(item.get("name", "Product"))),
                styles["SmallText"],
            ),
            escape(str(item.get("weight_label") or "-")),
            str(item.get("quantity", 0)),
            f"Rs. {float(item.get('price', 0)):.2f}",
            f"Rs. {float(item.get('line_total', 0)):.2f}",
        ])

    products_table = Table(
        table_data,
        colWidths=[65 * mm, 30 * mm, 15 * mm, 35 * mm, 30 * mm],
        repeatRows=1,
    )

    products_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2C4C3B")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D8D8D0")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))

    story.append(products_table)
    story.append(Spacer(1, 14))

    subtotal = float(order.get("subtotal", 0))
    discount = float(order.get("discount_amount", 0))
    total = float(order.get("total", 0))

    totals_data = [
        ["Subtotal:", f"Rs. {subtotal:.2f}"],
        ["Discount:", f"- Rs. {discount:.2f}"],
        ["Grand Total:", f"Rs. {total:.2f}"],
    ]

    totals_table = Table(
        totals_data,
        colWidths=[45 * mm, 45 * mm],
        hAlign="RIGHT",
    )

    totals_table.setStyle(TableStyle([
        ("ALIGN", (1, 0), (1, -1), "RIGHT"),
        ("FONTNAME", (0, 0), (-1, -2), "Helvetica"),
        ("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 10),
        ("TEXTCOLOR", (0, -1), (-1, -1), colors.HexColor("#2C4C3B")),
        ("LINEABOVE", (0, -1), (-1, -1), 1, colors.HexColor("#2C4C3B")),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))

    story.append(totals_table)
    story.append(Spacer(1, 25))

    story.append(Paragraph(
        "Thank you for choosing SATTHAMMA FARMS!",
        styles["Heading3"],
    ))
    story.append(Paragraph(
        "Quality produce, delivered with care.",
        styles["SmallText"],
    ))

    doc.build(story)

    pdf_bytes = buffer.getvalue()
    buffer.close()

    return pdf_bytes


# Generate and save one Sales Invoice per confirmed order
async def create_and_store_sales_invoice(order_id: ObjectId):
    order = await db.orders.find_one({"_id": order_id})
    # Keep the previous invoice ID for cleanup after successful replacement.
    previous_file_id = order.get("invoice_file_id")

    if not order:
        raise HTTPException(status_code=404, detail="Order not found.")

    now = datetime.now(timezone.utc)
    stale_before = (
        now - timedelta(minutes=15)
    ).isoformat()

    # Claim invoice generation, including orders with existing invoices.
    claim = await db.orders.update_one(
        {
            "_id": order_id,
            "$or": [
                {"invoice_generating": {"$ne": True}},
                {"invoice_generating_at": {"$lt": stale_before}},
            ],
        },
        {
            "$set": {
                "invoice_generating": True,
                "invoice_generating_at": now.isoformat(),
            }
        },
    )

    if claim.modified_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Invoice generation is already in progress. Please retry shortly.",
        )

    uploaded_file_id = None

    try:
        order = await db.orders.find_one({"_id": order_id})

        # Preserve the original invoice number.
        invoice_number = order.get("invoice_number")

        if not invoice_number:
            invoice_number = await generate_invoice_number()

            await db.orders.update_one(
                {
                    "_id": order_id,
                    "invoice_generating": True,
                    "invoice_number": {"$exists": False},
                },
                {
                    "$set": {
                        "invoice_number": invoice_number,
                    }
                },
            )

            order = await db.orders.find_one({"_id": order_id})
            invoice_number = order["invoice_number"]

        # Generate PDF using the latest order/payment information.
        pdf_bytes = build_sales_invoice_pdf(order, invoice_number)

        filename = f"{invoice_number}.pdf"

        uploaded_file_id = await invoice_fs.upload_from_stream(
            filename,
            pdf_bytes,
            metadata={
                "order_id": str(order_id),
                "invoice_number": invoice_number,
                "document_type": "sales_invoice",
                "regenerated_at": now.isoformat(),
            },
        )

        result = await db.orders.update_one(
            {
                "_id": order_id,
                "invoice_generating": True,
            },
            {
                "$set": {
                    "invoice_file_id": str(uploaded_file_id),
                    "invoice_generated_at": datetime.now(timezone.utc).isoformat(),
                },
                "$unset": {
                    "invoice_generating": "",
                    "invoice_generating_at": "",
                },
            },
        )

        if result.modified_count != 1:
            raise Exception("Could not update invoice reference in order.")

        # Delete the outdated PDF only after the new invoice is safely saved.
        if previous_file_id and str(previous_file_id) != str(uploaded_file_id):
            try:
                await invoice_fs.delete(
                    ObjectId(str(previous_file_id))
                )

                logging.getLogger(__name__).info(
                    "Deleted outdated invoice PDF %s for order %s",
                    str(previous_file_id),
                    str(order_id),
                )

            except Exception:
                logging.getLogger(__name__).exception(
                    "Could not delete outdated invoice PDF %s for order %s",
                    str(previous_file_id),
                    str(order_id),
                )

        return {
            "invoice_number": invoice_number,
            "invoice_file_id": str(uploaded_file_id),
        }

    except Exception:
        if uploaded_file_id:
            try:
                await invoice_fs.delete(uploaded_file_id)
            except Exception:
                logging.getLogger(__name__).exception(
                    "Could not clean up incomplete invoice file."
                )

        await db.orders.update_one(
            {"_id": order_id, "invoice_generating": True},
            {
                "$unset": {
                    "invoice_generating": "",
                    "invoice_generating_at": "",
                }
            },
        )
        raise



# ---------------- Auth helpers ----------------
JWT_ALGORITHM = "HS256"

def get_jwt_secret() -> str:
    return os.environ["JWT_SECRET"]

def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

def verify_password(plain: str, hashed: str) -> bool:
    return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))

def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id, "email": email, "role": role,
        "exp": datetime.now(timezone.utc) + timedelta(days=7),
        "type": "access",
    }
    return pyjwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def _oid(v: Any) -> str:
    if isinstance(v, ObjectId):
        return str(v)
    return str(v)

PyObjectId = Annotated[str, BeforeValidator(_oid)]

# ---------------- Models ----------------
class UserPublic(BaseModel):
    id: str
    email: EmailStr
    name: str
    role: str
    created_at: Optional[str] = None

class RegisterInput(BaseModel):
    name: str
    email: EmailStr
    password: str
    phone: Optional[str] = None

class LoginInput(BaseModel):
    email: EmailStr
    password: str

class ProductVariantIn(BaseModel):
    weight_label: str
    weight_grams: int
    price: float
    mrp: Optional[float] = None
    enabled: bool = True
    sort_order: int = 0
    
class ProductIn(BaseModel):
    name: str
    category: str
    price: float
    unit: str = "kg"
    description: str = ""
    image_url: str = ""
    video_url: Optional[str] = None
    gallery: List[str] = Field(default_factory=list)

    # Existing stock field retained for backward compatibility
    stock: int = 100

    # New shared inventory, stored in grams
    stock_grams: Optional[int] = None

    # Custom weight and price options
    variants: List[ProductVariantIn] = Field(default_factory=list)

    featured: bool = False
    related_product_ids: List[str] = Field(default_factory=list)
    frequently_bought_together_ids: List[str] = Field(default_factory=list)

class ProductOut(ProductIn):
    id: str
    created_at: str

class CartItemIn(BaseModel):
    product_id: str
    quantity: int = 1

    # Selected product variant weight, stored in grams
    variant_weight_grams: Optional[int] = None

class OrderIn(BaseModel):
    items: List[CartItemIn]
    address: str
    phone: str
    customer_name: str = ""
    pincode: str = ""
    notes: Optional[str] = ""
    coupon_code: Optional[str] = ""

class PaymentSettingsIn(BaseModel):
    provider: str = "upi_manual"      # upi_manual | razorpay | disabled
    upi_vpa: str = "7981282044@ybl"
    payee_name: str = "SATTHAMMA FARMS"
    razorpay_key_id: Optional[str] = ""
    razorpay_key_secret: Optional[str] = ""
    instructions: str = "Pay via any UPI app, then click 'I have paid' and share the UTR reference."

class OrderConfirmIn(BaseModel):
    utr: str = ""
    method: str = "upi"

class OrderStatusIn(BaseModel):
    status: str  # pending | payment_pending_verification | paid | packed | shipped | delivered | cancelled

class PaymentConfirmIn(BaseModel):
    payment_method: str  # upi | cod | other
# ---------------- Reviews ----------------

class ReviewCreateIn(BaseModel):
    product_id: str
    customer_name: str = Field(default="Customer", max_length=100)
    rating: int = Field(default=5, ge=1, le=5)
    review_text: str = Field(default="", max_length=2000)
    photo_urls: List[str] = Field(default_factory=list)


class AdminReviewCreateIn(BaseModel):
    product_id: str
    customer_name: str = Field(..., min_length=1, max_length=100)
    rating: int = Field(..., ge=1, le=5)
    review_text: str = Field(default="", max_length=2000)
    photo_urls: List[str] = Field(default_factory=list)
    status: str = "approved"
    admin_response: str = Field(default="", max_length=2000)


class AdminReviewUpdateIn(BaseModel):
    status: Optional[str] = None
    admin_response: Optional[str] = None
    
# ---------------- Coupons ----------------
class CouponIn(BaseModel):
    code: str
    type: str = "percent"  # percent | flat
    value: float = 0
    min_order: float = 0
    max_uses: Optional[int] = None  # None or 0 = unlimited
    expires_at: Optional[str] = None  # ISO date string; None = no expiry
    active: bool = True

class CouponValidateIn(BaseModel):
    code: str
    cart_total: float = 0

class GamePlayIn(BaseModel):
    game: str

class GameSettingsIn(BaseModel):
    spin_enabled: bool = True
    scratch_enabled: bool = True

    rewards: list[dict] = [
        {
            "label": "5% OFF",
            "type": "percent",
            "value": 5,
            "weight": 35,
        },
        {
            "label": "10% OFF",
            "type": "percent",
            "value": 10,
            "weight": 15,
        },
        {
            "label": "₹50 OFF",
            "type": "flat",
            "value": 50,
            "weight": 10,
        },
        {
            "label": "Better luck next time",
            "type": "none",
            "value": 0,
            "weight": 40,
        },
    ]

    coupon_expiry_days: int = 7
    minimum_order: float = 0
    coupon_max_uses: int = 1
    
def _get_game_guest_id(request: Request) -> str:
    guest_id = request.cookies.get("satthamma_game_guest")

    if not guest_id or len(guest_id) > 100:
        guest_id = secrets.token_urlsafe(32)

    return guest_id


def _hash_game_guest_id(guest_id: str) -> str:
    return hashlib.sha256(guest_id.encode("utf-8")).hexdigest()


def _select_game_reward(settings: dict | None = None) -> dict:
    if settings is None:
        settings = DEFAULT_GAME_SETTINGS

    rewards = settings.get("rewards") or DEFAULT_GAME_SETTINGS["rewards"]

    selected = random.choices(
        rewards,
        weights=[float(reward["weight"]) for reward in rewards],
        k=1,
    )[0]

    return selected.copy()
    
# ---------------- Banners ----------------
class BannerIn(BaseModel):
    kind: str = "slider"  # slider | promo
    title: str = ""
    subtitle: str = ""
    image_url: str = ""
    cta_label: str = ""
    cta_link: str = ""
    active: bool = True
    sort_order: int = 0

# ---------------- Site settings ----------------
class SiteSettingsIn(BaseModel):
    # Contact / brand
    whatsapp_number: str = "918500812044"  # E.164 without + (wa.me format)
    contact_phone: str = "+91 85008 12044"
    contact_email: str = "satthammafarms@gmail.com"
    contact_address: str = "505453, Medipally, Medipally Mandal, Jagityal Dist, Telangana"
    instagram_url: str = "https://www.instagram.com/satthammamucchatlu"
    youtube_url: str = "https://youtube.com/@sathammamucchatlu"
    # Hero
    hero_badge: str = "Organic · Chemical-free · Since generations"
    hero_title_line1: str = "From our soil,"
    hero_title_line2: str = "to your table."
    hero_tagline: str = "prathiokkari intaa, nanyamaina panta"
    hero_paragraph: str = ("Satthamma Farms grows grains, pulses, spices and pickles the way our grandparents did — "
                          "with sunlight, patience and zero harmful chemicals. Every pack you receive is a small piece "
                          "of Medipally in your kitchen.")
    # Live from farm — admin-editable photo/video shown beside the hero.
    # live_media_kind is "image" or "video"; when live_media_url is empty the
    # site falls back to the decorative animation instead.
    live_media_url: str = ""
    live_media_kind: str = "image"
    live_caption: str = "Today's harvest: fresh turmeric roots being sun-dried."
    # Story strip
    story_title: str = "Farming the way it was meant to be."
    story_text: str = ("At Satthamma Farms, we practice mostly organic farming — no harmful chemicals, no artificial "
                       "fertilizers, no shortcuts to force the earth. We believe patient soil grows honest food. "
                       "Follow our day-to-day life on Instagram and YouTube — every harvest, every rain, every meal.")
    # Checkout notice
    checkout_whatsapp_note: str = ("On clicking Order, you'll be redirected to WhatsApp to confirm your order "
                                   "with our team. Your cart + delivery details are prefilled for you.")

# ---------------- App ----------------
app = FastAPI(title="Satthamma Farms API")
api = APIRouter(prefix="/api")

_frontend_origin = os.environ.get("FRONTEND_URL", "")
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origin_regex=".*" if not _frontend_origin else None,
    allow_origins=[_frontend_origin] if _frontend_origin else [],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- Auth deps ----------------
async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    try:
        payload = pyjwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
    except pyjwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token expired")
    except pyjwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token")
    try:
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid user id")
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    user["id"] = str(user["_id"])
    user.pop("_id", None)
    user.pop("password_hash", None)
    return user

async def get_admin_user(user: dict = Depends(get_current_user)) -> dict:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Admin access required")
    return user

def user_to_public(u: dict) -> dict:
    return {
        "id": str(u.get("_id") or u.get("id")),
        "email": u["email"],
        "name": u.get("name", ""),
        "role": u.get("role", "customer"),
        "created_at": u.get("created_at", ""),
        "phone": u.get("phone", ""),
    }

def set_auth_cookie(response: Response, token: str):
    # httpOnly cookie protects token from XSS; SameSite=Lax works for same-origin ingress routing.
    response.set_cookie(
        key="access_token", value=token, httponly=True,
        secure=True, samesite="lax", max_age=7*24*3600, path="/",
    )

# ---------------- Routes ----------------
@api.get("/")
async def root():
    return {"message": "Satthamma Farms API", "status": "ok"}

# --- Auth ---
@api.post("/auth/register")
async def register(payload: RegisterInput, response: Response):
    email = payload.email.lower().strip()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="Email already registered")
    doc = {
        "email": email,
        "name": payload.name.strip(),
        "phone": payload.phone or "",
        "password_hash": hash_password(payload.password),
        "role": "customer",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    res = await db.users.insert_one(doc)
    doc["_id"] = res.inserted_id
    token = create_access_token(str(res.inserted_id), email, "customer")
    set_auth_cookie(response, token)
    # Welcome email (mock or real depending on SENDGRID_API_KEY)
    _send_email(email, "Welcome to Satthamma Farms 🌾",
                f"<div style='font-family:Manrope,sans-serif;max-width:520px;margin:0 auto;padding:24px;background:#F9F6F0;border-radius:12px'>"
                f"<div style='font-size:12px;letter-spacing:.2em;color:#C5684B'>SATTHAMMA FARMS</div>"
                f"<h1 style='font-family:Georgia,serif;color:#2C4C3B'>Welcome, {doc['name']}!</h1>"
                f"<p>Thank you for joining our family. Every grain we grow is chemical-free, hand-harvested, and packed with pride from Medipally, Telangana.</p>"
                f"<p style='font-family:Georgia,serif;font-style:italic;color:#C5684B'>\"prathiokkari intaa, nanyamaina panta\"</p></div>",
                plain=f"Welcome to Satthamma Farms, {doc['name']}!")
    return {"user": user_to_public(doc), "token": token}

@api.post("/auth/login")
async def login(payload: LoginInput, response: Response):
    email = payload.email.lower().strip()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    token = create_access_token(str(user["_id"]), email, user.get("role", "customer"))
    set_auth_cookie(response, token)
    return {"user": user_to_public(user), "token": token}

@api.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}

# --- Phone OTP (mock mode: OTP printed to server console) ---
import random
import re

class OtpRequestIn(BaseModel):
    phone: str  # E.164 like "+918500812044"

class OtpVerifyIn(BaseModel):
    phone: str
    code: str
    name: Optional[str] = None

_PHONE_RE = re.compile(r"^\+[1-9]\d{6,14}$")

def _normalize_phone(raw: str) -> str:
    p = (raw or "").strip().replace(" ", "").replace("-", "")
    if not _PHONE_RE.match(p):
        raise HTTPException(status_code=400, detail="Invalid phone. Use E.164 like +919999999999")
    return p

@api.post("/auth/otp/request")
async def otp_request(payload: OtpRequestIn):
    phone = _normalize_phone(payload.phone)
    # rate-limit: 30s between requests
    last = await db.otp_codes.find_one({"phone": phone}, sort=[("created_at", -1)])
    now = datetime.now(timezone.utc)
    if last:
        last_at = datetime.fromisoformat(last["created_at"])
        if (now - last_at).total_seconds() < 30:
            raise HTTPException(status_code=429, detail="Please wait a few seconds before requesting another OTP")
    code = f"{random.randint(0, 999999):06d}"
    await db.otp_codes.insert_one({
        "phone": phone,
        "code": code,
        "attempts": 0,
        "used": False,
        "created_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=10)).isoformat(),
    })
    # MOCK: log to server console. Replace with Twilio/MSG91 later.
    logger.info(f"[SATTHAMMA OTP][MOCK] phone={phone} code={code} (valid 10 min)")
    print(f"\n===== SATTHAMMA OTP =====\nphone: {phone}\ncode : {code}\n=========================\n", flush=True)
    return {"ok": True, "message": "OTP sent (mock mode — check server console)"}

@api.post("/auth/otp/verify")
async def otp_verify(payload: OtpVerifyIn, response: Response):
    phone = _normalize_phone(payload.phone)
    code = (payload.code or "").strip()
    rec = await db.otp_codes.find_one({"phone": phone, "used": False}, sort=[("created_at", -1)])
    if not rec:
        raise HTTPException(status_code=400, detail="No OTP found. Please request a new one.")
    if datetime.fromisoformat(rec["expires_at"]) < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="OTP expired. Please request a new one.")
    if rec.get("attempts", 0) >= 5:
        raise HTTPException(status_code=429, detail="Too many wrong attempts. Request a new OTP.")
    if rec["code"] != code:
        await db.otp_codes.update_one({"_id": rec["_id"]}, {"$inc": {"attempts": 1}})
        raise HTTPException(status_code=400, detail="Incorrect OTP")
    await db.otp_codes.update_one({"_id": rec["_id"]}, {"$set": {"used": True}})

    user = await db.users.find_one({"phone": phone})
    if not user:
        # No auto-register: require name on first-time signup
        if not payload.name or not payload.name.strip():
            return {"needs_name": True}
        doc = {
            "email": "",
            "name": payload.name.strip(),
            "phone": phone,
            "password_hash": "",
            "role": "customer",
            "created_at": datetime.now(timezone.utc).isoformat(),
        }
        res = await db.users.insert_one(doc)
        doc["_id"] = res.inserted_id
        user = doc

    token = create_access_token(str(user["_id"]), user.get("email", "") or phone, user.get("role", "customer"))
    set_auth_cookie(response, token)
    return {"user": user_to_public(user), "needs_name": False}

@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user_to_public({**user, "_id": user["id"]})

# --- Products ---
def product_to_out(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "name": doc.get("name", ""),
        "category": doc.get("category", ""),
        "price": float(doc.get("price", 0)),
        "unit": doc.get("unit", "kg"),
        "description": doc.get("description", ""),
        "image_url": doc.get("image_url", ""),
        "video_url": doc.get("video_url", ""),
        "gallery": list(doc.get("gallery", []) or []),
        
        "stock_available": int(
            doc.get("stock_grams")
            if doc.get("stock_grams") is not None
            else doc.get("stock", 0)
        ) > 0,
        
        "variants": [
            variant
            for variant in (doc.get("variants", []) or [])
            if variant.get("enabled", True)
        ],
        "featured": bool(doc.get("featured", False)),
        "created_at": doc.get("created_at", ""),
        
        "related_product_ids": list(doc.get("related_product_ids", []) or []),
        "frequently_bought_together_ids": list(doc.get("frequently_bought_together_ids", []) or []),
    }

@api.get("/products")
async def list_products(
    category: Optional[str] = None,
    q: Optional[str] = None,
):
    query: dict = {}

    if category and category != "all":
        query["category"] = category

    if q:
        query["name"] = {"$regex": q, "$options": "i"}

    docs = await db.products.find(
        query,
        {
            "_id": 1,
            "name": 1,
            "category": 1,
            "price": 1,
            "unit": 1,
            "description": 1,
            "image_url": 1,
            "stock": 1,
            "stock_grams": 1,
            "variants": 1,
            "featured": 1,
            "created_at": 1,
        },
    ).sort("created_at", -1).to_list(100)

    return [
        {
            "id": str(doc["_id"]),
            "name": doc.get("name", ""),
            "category": doc.get("category", ""),
            "price": float(doc.get("price", 0)),
            "unit": doc.get("unit", "kg"),
            "description": doc.get("description", ""),
            "image_url": doc.get("image_url", ""), 
            
            "stock_available": int(
                doc.get("stock_grams")
                if doc.get("stock_grams") is not None
                else doc.get("stock", 0)
            ) > 0,
            
            "variants": [
                variant
                for variant in (doc.get("variants", []) or [])
                if variant.get("enabled", True)
            ],
            
            "featured": bool(doc.get("featured", False)),
            "created_at": doc.get("created_at", ""),
        }
        for doc in docs
    ]

# Admin-only product listing with complete inventory details
@api.get("/admin/products")
async def admin_list_products(
    _admin: dict = Depends(get_admin_user),
):
    docs = await db.products.find({}).sort(
        "created_at", -1
    ).to_list(500)

    return [
        {
            "id": str(doc["_id"]),
            "name": doc.get("name", ""),
            "category": doc.get("category", ""),
            "price": float(doc.get("price", 0)),
            "unit": doc.get("unit", "kg"),
            "description": doc.get("description", ""),
            "image_url": doc.get("image_url", ""),
            "video_url": doc.get("video_url", ""),
            "gallery": list(doc.get("gallery", []) or []),
            "stock": int(doc.get("stock", 0)),
            "stock_grams": doc.get("stock_grams"),
            "variants": list(doc.get("variants", []) or []),
            "featured": bool(doc.get("featured", False)),
            "created_at": doc.get("created_at", ""),
            "related_product_ids": list(
                doc.get("related_product_ids", []) or []
            ),
            "frequently_bought_together_ids": list(
                doc.get("frequently_bought_together_ids", []) or []
            ),
        }
        for doc in docs
    ]


@api.get("/products/{pid}")
async def get_product(pid: str):
    try:
        doc = await db.products.find_one({"_id": ObjectId(pid)})
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid id")
    if not doc:
        raise HTTPException(status_code=404, detail="Product not found")
    return product_to_out(doc)

@api.get("/products/{pid}/recommendations")
async def get_product_recommendations(pid: str):
    try:
        product = await db.products.find_one({"_id": ObjectId(pid)})
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid product id"
        ) from exc

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    recommended_ids = product.get(
        "related_product_ids",
        []
    )

    # If admin has selected recommendations,
    # return those products.
    if recommended_ids:
        object_ids = []

        for rid in recommended_ids:
            try:
                object_ids.append(ObjectId(rid))
            except Exception:
                continue

        if object_ids:
            docs = await db.products.find(
                {
                    "_id": {"$in": object_ids},
                    "stock": {"$gt": 0},
                }
            ).to_list(len(object_ids))

            # Keep the same order as selected by admin
            docs_by_id = {
                str(doc["_id"]): doc
                for doc in docs
            }

            ordered_docs = [
                docs_by_id[rid]
                for rid in recommended_ids
                if rid in docs_by_id
            ]

            return [
                product_to_out(doc)
                for doc in ordered_docs
            ]

    # No admin recommendations yet:
    # fall back to same-category products.
    category = product.get("category", "")

    docs = await db.products.find(
        {
            "_id": {"$ne": product["_id"]},
            "category": category,
            "stock": {"$gt": 0},
        }
    ).sort("featured", -1).limit(6).to_list(6)

    return [
        product_to_out(doc)
        for doc in docs
    ]

@api.get("/products/{pid}/frequently-bought-together")
async def get_frequently_bought_together(pid: str):
    try:
        product_oid = ObjectId(pid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid product id"
        ) from exc

    # Make sure the product exists
    product = await db.products.find_one({"_id": product_oid})

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found"
        )

    # Find orders containing this product
    orders = await db.orders.find(
        {
            "items": {
                "$elemMatch": {
                    "product_id": pid
                }
            },
            "status": {
                "$nin": ["cancelled"]
            }
        },
        {
            "items": 1
        }
    ).to_list(5000)

    product_counts = {}

    # Count how often other products appear
    # together with the current product
    for order in orders:
        items = order.get("items", [])

        contains_current = any(
            item.get("product_id") == pid
            for item in items
        )

        if not contains_current:
            continue

        # Don't count the current product itself
        seen_in_order = set()

        for item in items:
            other_id = item.get("product_id")

            if not other_id or other_id == pid:
                continue

            # Count a product only once per order
            if other_id in seen_in_order:
                continue

            seen_in_order.add(other_id)

            product_counts[other_id] = (
                product_counts.get(other_id, 0) + 1
            )

    if not product_counts:
        return {
        "debug": True,
        "product_id": pid,
        "orders_found": len(orders),
        "message": "No other products found in matching orders"
    }
    # Most frequently purchased together first
    sorted_products = sorted(
        product_counts.items(),
        key=lambda x: x[1],
        reverse=True
    )

    recommended_ids = [
        product_id
        for product_id, count in sorted_products[:6]
    ]

    # Convert IDs safely
    object_ids = []

    for product_id in recommended_ids:
        try:
            object_ids.append(ObjectId(product_id))
        except Exception:
            continue

    if not object_ids:
        return []

    docs = await db.products.find(
        {
            "_id": {"$in": object_ids},
            "stock": {"$gt": 0}
        }
    ).to_list(len(object_ids))

    docs_by_id = {
        str(doc["_id"]): doc
        for doc in docs
    }

    # Preserve ranking from purchase frequency
    result = []

    for product_id in recommended_ids:
        if product_id in docs_by_id:
            result.append(
                product_to_out(
                    docs_by_id[product_id]
                )
            )

    return result






@api.get("/admin/debug/order-items")
async def debug_order_items(_admin: dict = Depends(get_admin_user)):
    docs = await db.orders.find(
        {},
        {
            "items": 1,
            "status": 1,
            "created_at": 1
        }
    ).sort("created_at", -1).to_list(20)

    return [
        {
            "id": str(doc["_id"]),
            "status": doc.get("status"),
            "items": doc.get("items", []),
            "created_at": doc.get("created_at", "")
        }
        for doc in docs
    ]


def validate_product_inventory(payload: ProductIn):
    # Shared stock cannot be negative
    if payload.stock_grams is not None and payload.stock_grams < 0:
        raise HTTPException(
            status_code=400,
            detail="Product stock cannot be negative."
        )

    seen_weights = set()

    for index, variant in enumerate(payload.variants):
        # Validate weight label
        if not variant.weight_label.strip():
            raise HTTPException(
                status_code=400,
                detail=f"Variant weight label is required for variant {index + 1}."
            )

        # Validate weight
        if variant.weight_grams <= 0:
            raise HTTPException(
                status_code=400,
                detail=f"Variant weight must be greater than zero for {variant.weight_label}."
            )

        # Validate selling price
        if not math.isfinite(variant.price) or variant.price < 0:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid selling price for {variant.weight_label}."
            )

        # Validate MRP
        if variant.mrp is not None:
            if not math.isfinite(variant.mrp) or variant.mrp < variant.price:
                raise HTTPException(
                    status_code=400,
                    detail=f"MRP must be valid and greater than or equal to selling price for {variant.weight_label}."
                )

        # Validate display order
        if variant.sort_order < 0:
            raise HTTPException(
                status_code=400,
                detail=f"Display order cannot be negative for {variant.weight_label}."
            )

        # Validate duplicate weights
        if variant.weight_grams in seen_weights:
            raise HTTPException(
                status_code=400,
                detail=f"Duplicate variant weight: {variant.weight_label}."
            )

        seen_weights.add(variant.weight_grams)

@api.post("/products")
async def create_product(payload: ProductIn, _admin: dict = Depends(get_admin_user)):
    validate_product_inventory(payload)

    doc = payload.model_dump()
    doc["created_at"] = datetime.now(timezone.utc).isoformat()
    res = await db.products.insert_one(doc)

    # Check whether the newly created product is below the low-stock threshold
    await update_low_stock_alert_state(res.inserted_id)

    doc["_id"] = res.inserted_id
    return product_to_out(doc)


@api.put("/products/{pid}")
async def update_product(pid: str, payload: ProductIn, _admin: dict = Depends(get_admin_user)):
    validate_product_inventory(payload)

    try:
        oid = ObjectId(pid)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid id") from exc

    await db.products.update_one(
        {"_id": oid},
        {"$set": payload.model_dump(exclude_unset=True)}
    )

    # Refresh alert state after every manual product update
    await update_low_stock_alert_state(oid)

    doc: Optional[dict] = await db.products.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Not found")

    return product_to_out(doc)

@api.put("/products/{pid}")
async def update_product(pid: str, payload: ProductIn, _admin: dict = Depends(get_admin_user)):
    validate_product_inventory(payload)
    
    try:
        oid = ObjectId(pid)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid id") from exc
    await db.products.update_one(
        {"_id": oid},
        {"$set": payload.model_dump(exclude_unset=True)}
    )
    doc: Optional[dict] = await db.products.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Not found")
    return product_to_out(doc)
       

@api.delete("/products/{pid}")
async def delete_product(pid: str, _admin: dict = Depends(get_admin_user)):
    try:
        await db.products.delete_one({"_id": ObjectId(pid)})
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid id")
    return {"ok": True}

# --- Categories ---
@api.get("/categories")
async def list_categories():
    return [
        {"key": "grains", "label": "Grains"},
        {"key": "pulses", "label": "Pulses"},
        {"key": "pickles", "label": "Pickles"},
        {"key": "spices", "label": "Masalas & Spices"},
        {"key": "seeds", "label": "Seeds"},
        {"key": "cotton", "label": "Cotton"},
        {"key": "other", "label": "Other"},
    ]

# ---------------- Reviews ----------------

_ALLOWED_REVIEW_STATUSES = {"pending", "approved", "rejected"}


def review_to_out(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "product_id": doc.get("product_id", ""),
        "customer_id": doc.get("customer_id"),
        "customer_name": doc.get("customer_name", "Customer"),
        "rating": int(doc.get("rating", 0)),
        "review_text": doc.get("review_text", ""),
        "photo_urls": list(doc.get("photo_urls", []) or []),
        "status": doc.get("status", "pending"),
        "admin_response": doc.get("admin_response", ""),
        "admin_response_date": doc.get("admin_response_date"),
        "created_at": doc.get("created_at", ""),
        "updated_at": doc.get("updated_at"),
    }


# ---------- Public: approved reviews ----------

@api.get("/products/{pid}/reviews")
async def get_product_reviews(pid: str):
    try:
        product = await db.products.find_one({"_id": ObjectId(pid)})
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid product id") from exc

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    reviews = await db.reviews.find(
        {
            "product_id": pid,
            "status": "approved",
        }
    ).sort("created_at", -1).to_list(200)

    total = len(reviews)

    if total:
        average = round(
            sum(int(r.get("rating", 0)) for r in reviews) / total,
            1,
        )
    else:
        average = 0

    distribution = {
        "5": 0,
        "4": 0,
        "3": 0,
        "2": 0,
        "1": 0,
    }

    for review in reviews:
        rating = str(int(review.get("rating", 0)))
        if rating in distribution:
            distribution[rating] += 1

    return {
        "reviews": [review_to_out(r) for r in reviews],
        "summary": {
            "average": average,
            "count": total,
            "distribution": distribution,
        },
    }


# ---------- Customer: submit review ----------

REVIEW_COOLDOWN_SECONDS = 120

@api.post("/reviews")
async def create_review(
    payload: ReviewCreateIn,
    request: Request,
    response: Response,
):
    product_id = (payload.product_id or "").strip()

    try:
        product = await db.products.find_one({"_id": ObjectId(product_id)})
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid product id") from exc

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    customer_name = (payload.customer_name or "Customer").strip()
    review_text = (payload.review_text or "").strip()

    if not customer_name:
        customer_name = "Customer"

    photo_urls = [
        str(url).strip()
        for url in payload.photo_urls
        if str(url).strip()
    ]

    if not review_text and not photo_urls:
        raise HTTPException(
            status_code=400,
            detail="Please write a review or upload at least one photo",
        )

    if len(photo_urls) > 4:
        raise HTTPException(
            status_code=400,
            detail="Maximum 4 photos allowed per review",
        )

    # Anonymous browser-based cooldown.
    # Customers do NOT need to log in to submit a review.
    reviewer_token = request.cookies.get("reviewer_token")

    if not reviewer_token:
        reviewer_token = str(uuid.uuid4())

    now = datetime.now(timezone.utc)

    recent_review = await db.review_cooldowns.find_one(
        {
            "reviewer_token": reviewer_token,
            "created_at": {
                "$gte": now - timedelta(seconds=REVIEW_COOLDOWN_SECONDS)
            },
        }
    )

    if recent_review:
        created_at = recent_review.get("created_at")

        if created_at:
            elapsed = (now - created_at).total_seconds()
            remaining = max(
                1,
                int(REVIEW_COOLDOWN_SECONDS - elapsed),
            )

            minutes = remaining // 60
            seconds = remaining % 60

            if minutes:
                wait_message = (
                    f"Please wait {minutes} minute"
                    f"{'s' if minutes != 1 else ''} "
                    f"and {seconds} seconds before submitting another review."
                )
            else:
                wait_message = (
                    f"Please wait {seconds} seconds before submitting another review."
                )

            raise HTTPException(
                status_code=429,
                detail={
                    "ok": False,
                    "cooldown": True,
                    "remaining_seconds": remaining,
                    "message": wait_message,
                },
            )

    created_at = now.isoformat()

    doc = {
        "product_id": product_id,
        "customer_id": None,
        "customer_name": customer_name,
        "rating": int(payload.rating),
        "review_text": review_text,
        "photo_urls": photo_urls,
        "status": "pending",
        "admin_response": "",
        "admin_response_date": None,
        "created_at": created_at,
        "updated_at": created_at,
        "created_by_admin": False,
    }

    result = await db.reviews.insert_one(doc)
    doc["_id"] = result.inserted_id

    # Start the 2-minute cooldown after successful submission.
    await db.review_cooldowns.insert_one(
        {
            "reviewer_token": reviewer_token,
            "created_at": now,
        }
    )

    # Remember this browser.
    response.set_cookie(
        key="reviewer_token",
        value=reviewer_token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="none" if request.url.scheme == "https" else "lax",
        max_age=60 * 60 * 24 * 365,
        path="/",
    )

    return {
        "ok": True,
        "message": "Thank you! Your review has been submitted for approval.",
        "review": review_to_out(doc),
    }

# ---------- Customer: upload review photo ----------

@api.post("/reviews/upload")
async def upload_review_photo(
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    ct = (file.content_type or "").lower()

    if ct not in _IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, PNG, WEBP or GIF images are allowed",
        )

    data = await file.read()

    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max {MAX_IMAGE_BYTES // (1024 * 1024)} MB",
        )

    result = upload_media(
        data,
        filename=file.filename or "review-image",
        folder="satthamma-farms/reviews",
    )

    return {
        "ok": True,
        "url": result["secure_url"],
        "kind": "image",
    }


# ---------- Admin: all reviews ----------

@api.get("/admin/reviews")
async def admin_list_reviews(
    status: Optional[str] = None,
    _admin: dict = Depends(get_admin_user),
):
    query = {}

    if status:
        if status not in _ALLOWED_REVIEW_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Invalid review status",
            )
        query["status"] = status

    docs = await db.reviews.find(query).sort(
        "created_at",
        -1,
    ).to_list(1000)

    return [review_to_out(d) for d in docs]


# ---------- Admin: create review ----------

@api.post("/admin/reviews")
async def admin_create_review(
    payload: AdminReviewCreateIn,
    _admin: dict = Depends(get_admin_user),
):
    product_id = (payload.product_id or "").strip()

    try:
        product = await db.products.find_one({"_id": ObjectId(product_id)})
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid product id") from exc

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if payload.status not in _ALLOWED_REVIEW_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="Invalid review status",
        )

    photo_urls = [
        str(url).strip()
        for url in payload.photo_urls
        if str(url).strip()
    ]

    if len(photo_urls) > 6:
        raise HTTPException(
            status_code=400,
            detail="Maximum 6 photos allowed per review",
        )

    now = datetime.now(timezone.utc).isoformat()

    doc = {
        "product_id": product_id,
        "customer_id": None,
        "customer_name": payload.customer_name.strip(),
        "rating": int(payload.rating),
        "review_text": payload.review_text.strip(),
        "photo_urls": photo_urls,
        "status": payload.status,
        "admin_response": payload.admin_response.strip(),
        "admin_response_date": now if payload.admin_response.strip() else None,
        "created_at": now,
        "updated_at": now,
        "created_by_admin": True,
    }

    result = await db.reviews.insert_one(doc)
    doc["_id"] = result.inserted_id

    return review_to_out(doc)


# ---------- Admin: approve / reject / respond ----------

@api.put("/admin/reviews/{rid}")
async def admin_update_review(
    rid: str,
    payload: AdminReviewUpdateIn,
    _admin: dict = Depends(get_admin_user),
):
    try:
        oid = ObjectId(rid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid review id",
        ) from exc

    review = await db.reviews.find_one({"_id": oid})

    if not review:
        raise HTTPException(
            status_code=404,
            detail="Review not found",
        )

    update = {
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }

    if payload.status is not None:
        if payload.status not in _ALLOWED_REVIEW_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Invalid review status",
            )

        update["status"] = payload.status

    if payload.admin_response is not None:
        response_text = payload.admin_response.strip()
        update["admin_response"] = response_text
        update["admin_response_date"] = (
            datetime.now(timezone.utc).isoformat()
            if response_text
            else None
        )

    await db.reviews.update_one(
        {"_id": oid},
        {"$set": update},
    )

    updated = await db.reviews.find_one({"_id": oid})

    return {
        "ok": True,
        "review": review_to_out(updated),
    }


# ---------- Admin: delete review ----------

@api.delete("/admin/reviews/{rid}")
async def admin_delete_review(
    rid: str,
    _admin: dict = Depends(get_admin_user),
):
    try:
        oid = ObjectId(rid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid review id",
        ) from exc

    result = await db.reviews.delete_one({"_id": oid})

    if result.deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Review not found",
        )

    return {"ok": True}

# ---------------- Customer Reviews ----------------

REVIEW_COOLDOWN_SECONDS = 120


def review_to_out(doc: dict) -> dict:
    return {
        "id": str(doc["_id"]),
        "product_id": doc.get("product_id", ""),
        "customer_name": doc.get("customer_name", "Customer"),
        "rating": int(doc.get("rating", 5)),
        "review_text": doc.get("review_text", ""),
        "photo_urls": list(doc.get("photo_urls", []) or []),
        "status": doc.get("status", "pending"),
        "admin_response": doc.get("admin_response", ""),
        "admin_response_date": doc.get("admin_response_date"),
        "created_at": doc.get("created_at", ""),
        "updated_at": doc.get("updated_at", ""),
        "created_by_admin": bool(doc.get("created_by_admin", False)),
    }


@api.post("/reviews")
async def create_review(
    payload: ReviewCreateIn,
    request: Request,
    response: Response,
):
    product_id = (payload.product_id or "").strip()

    # Check product exists
    try:
        product = await db.products.find_one(
            {"_id": ObjectId(product_id)}
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid product id",
        ) from exc

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found",
        )

    # Basic validation
    customer_name = (payload.customer_name or "Customer").strip()
    review_text = (payload.review_text or "").strip()

    if not customer_name:
        customer_name = "Customer"

    photo_urls = [
        str(url).strip()
        for url in payload.photo_urls
        if str(url).strip()
    ]

    if not review_text and not photo_urls:
        raise HTTPException(
            status_code=400,
            detail="Please write a review or upload at least one photo",
        )

    if len(photo_urls) > 6:
        raise HTTPException(
            status_code=400,
            detail="Maximum 6 photos allowed per review",
        )

    # Anonymous browser token
    reviewer_token = request.cookies.get("reviewer_token")

    if not reviewer_token:
        reviewer_token = str(uuid.uuid4())

    # 2-minute cooldown for customers
    now = datetime.now(timezone.utc)

    recent_review = await db.review_cooldowns.find_one(
        {
            "reviewer_token": reviewer_token,
            "created_at": {
                "$gte": now - timedelta(seconds=REVIEW_COOLDOWN_SECONDS)
            },
        }
    )

    if recent_review:
        created_at = recent_review.get("created_at")

        if created_at:
            elapsed = (
                now - created_at
            ).total_seconds()

            remaining = max(
                1,
                int(REVIEW_COOLDOWN_SECONDS - elapsed)
            )

            minutes = remaining // 60
            seconds = remaining % 60

            if minutes:
                wait_message = (
                    f"Please wait {minutes} minute"
                    f"{'s' if minutes != 1 else ''} "
                    f"and {seconds} seconds before submitting "
                    f"another review."
                )
            else:
                wait_message = (
                    f"Please wait {seconds} seconds before "
                    f"submitting another review."
                )

            response = {
                "ok": False,
                "cooldown": True,
                "remaining_seconds": remaining,
                "message": wait_message,
            }

            raise HTTPException(
                status_code=429,
                detail=response,
            )

    # Store review as pending
    created_at = now.isoformat()

    review_doc = {
        "product_id": product_id,
        "customer_id": None,
        "customer_name": customer_name,
        "rating": int(payload.rating),
        "review_text": review_text,
        "photo_urls": photo_urls,
        "status": "pending",
        "admin_response": "",
        "admin_response_date": None,
        "created_at": created_at,
        "updated_at": created_at,
        "created_by_admin": False,
    }

    result = await db.reviews.insert_one(review_doc)

    review_doc["_id"] = result.inserted_id

    # Record cooldown
    await db.review_cooldowns.insert_one(
        {
            "reviewer_token": reviewer_token,
            "created_at": now,
        }
    )

    response.set_cookie(
        key="reviewer_token",
        value=reviewer_token,
        httponly=True,
        secure=request.url.scheme == "https",
        samesite="lax",
        max_age=60 * 60 * 24 * 365,
        path="/",
    )

    return {
        "ok": True,
        "message": (
            "Thank you! Your review has been submitted "
            "for approval."
        ),
        "review": review_to_out(review_doc),
    }

# ---------------- Public Product Reviews ----------------


@api.get("/products/{pid}/reviews")
async def get_product_reviews(pid: str):
    try:
        product_id = str(ObjectId(pid))
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid product id",
        ) from exc

    product = await db.products.find_one(
        {"_id": ObjectId(product_id)}
    )

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found",
        )

    # Only approved reviews are visible to customers.
    reviews = await db.reviews.find(
        {
            "product_id": product_id,
            "status": "approved",
        }
    ).sort(
        "created_at",
        -1,
    ).to_list(500)

    review_list = [
        review_to_out(review)
        for review in reviews
    ]

    review_count = len(review_list)

    # Products with no approved reviews start at 5.0 stars.
    if review_count == 0:
        average_rating = 5.0
    else:
        total_rating = sum(
            review["rating"]
            for review in review_list
        )

        average_rating = round(
            total_rating / review_count,
            1,
        )

    # Rating distribution.
    distribution = {
        "5": 0,
        "4": 0,
        "3": 0,
        "2": 0,
        "1": 0,
    }

    for review in review_list:
        rating = str(review["rating"])

        if rating in distribution:
            distribution[rating] += 1

    return {
        "product_id": product_id,
        "rating": average_rating,
        "review_count": review_count,
        "distribution": distribution,
        "reviews": review_list,
    }

# --- Orders ---

@api.post("/orders")
async def create_order(payload: OrderIn, request: Request):
    # Anonymous checkout — no auth required. Order stores customer contact fields.
    total = 0.0
    items_full = []
    # Bulk-fetch all products in one query to avoid N+1
    try:
        oids = [ObjectId(it.product_id) for it in payload.items]
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid product id") from exc
    if not oids:
        raise HTTPException(status_code=400, detail="Cart is empty")
    products = await db.products.find({"_id": {"$in": oids}}).to_list(len(oids))
    p_map = {str(p["_id"]): p for p in products}
    
    for it in payload.items:
        p = p_map.get(it.product_id)

        if not p:
            raise HTTPException(
                status_code=400,
                detail="A product in your cart is no longer available."
            )

        quantity = int(it.quantity)

        if quantity < 1:
            raise HTTPException(
                status_code=400,
                detail="Product quantity must be at least 1."
            )

        enabled_variants = [
            v for v in (p.get("variants", []) or [])
            if v.get("enabled", True)
        ]

        selected_variant = None

        if it.variant_weight_grams is not None:
            selected_variant = next(
                (
                    v for v in enabled_variants
                    if int(v.get("weight_grams", 0))
                    == int(it.variant_weight_grams)
                ),
                None
            )

            if not selected_variant:
                raise HTTPException(
                    status_code=400,
                    detail=f"Selected weight option for {p['name']} is unavailable."
                )

            unit_price = float(selected_variant["price"])
            weight_grams = int(selected_variant["weight_grams"])
            weight_label = selected_variant["weight_label"]

        else:
            if enabled_variants:
                raise HTTPException(
                    status_code=400,
                    detail=f"Please select a weight option for {p['name']}."
                )

            # Backward compatibility for products without variants
            unit_price = float(p["price"])
            weight_label = str(p.get("unit", "kg")).strip()

            # Convert the product's base weight unit into grams.
            unit_to_grams = {
                "kg": 1000,
                "kilogram": 1000,
                "kilograms": 1000,
                "g": 1,
                "gram": 1,
                "grams": 1,
            }

            normalized_unit = weight_label.lower()

            if normalized_unit not in unit_to_grams:
                raise HTTPException(
                    status_code=400,
                    detail=(
                        f"Inventory weight conversion is not configured "
                        f"for {p['name']} ({weight_label})."
                    )
                )

            weight_grams = unit_to_grams[normalized_unit]
            

        line = unit_price * quantity
        total += line

        items_full.append({
            "product_id": str(p["_id"]),
            "name": p["name"],
            "price": unit_price,
            "quantity": quantity,
            "variant_weight_grams": weight_grams,
            "weight_label": weight_label,
            "line_total": line,
        })
        
    if not items_full:
        raise HTTPException(status_code=400, detail="No valid products in cart")
    # Apply coupon if provided
    subtotal = total
    discount_amount = 0.0
    coupon_applied = None
    code = (payload.coupon_code or "").strip().upper()
    if code:
        coupon = await db.coupons.find_one({"code": code})
        ok, discount_amount, reason = _evaluate_coupon(coupon, subtotal)
        if not ok:
            raise HTTPException(status_code=400, detail=reason)
        total = max(0.0, subtotal - discount_amount)
        coupon_applied = {
            "code": coupon["code"], "type": coupon["type"], "value": coupon["value"],
            "discount_amount": discount_amount,
        }
    doc = {
        "customer_name": payload.customer_name.strip(),
        "phone": payload.phone,
        "pincode": (payload.pincode or "").strip(),
        "address": payload.address,
        "items": items_full,
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "coupon": coupon_applied,
        "total": total,
        "notes": payload.notes or "",
        "status": "pending",
        "channel": "whatsapp",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    res = await db.orders.insert_one(doc)
    doc["_id"] = res.inserted_id
    # Increment coupon usage
    if coupon_applied:
        await db.coupons.update_one({"code": code}, {"$inc": {"uses": 1}})
    return {
        "id": str(res.inserted_id),
        "total": total,
        "subtotal": subtotal,
        "discount_amount": discount_amount,
        "status": "pending",
    }


# Download a Sales Invoice (admin only)
@api.get("/admin/orders/{oid}/invoice")
async def download_sales_invoice(
    oid: str,
    _admin: dict = Depends(get_admin_user)
):
    try:
        order_oid = ObjectId(oid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid order id."
        ) from exc

    order = await db.orders.find_one({"_id": order_oid})

    if not order:
        raise HTTPException(
            status_code=404,
            detail="Order not found."
        )

    invoice_file_id = order.get("invoice_file_id")

    if not invoice_file_id:
        raise HTTPException(
            status_code=404,
            detail="Sales Invoice has not been generated yet."
        )

    try:
        grid_out = await invoice_fs.open_download_stream(
            ObjectId(str(invoice_file_id))
        )
        pdf_bytes = await grid_out.read()

    except Exception as exc:
        logging.getLogger(__name__).exception(
            "Sales Invoice download failed."
        )
        raise HTTPException(
            status_code=500,
            detail="Unable to retrieve the Sales Invoice."
        ) from exc

    invoice_number = order.get("invoice_number", "sales-invoice")

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{invoice_number}.pdf"'
            )
        },
    )

@api.get("/admin/invoices/orphans")
async def find_orphan_invoices(
    _admin: dict = Depends(get_admin_user)
):
    # Collect all invoice file IDs currently referenced by orders.
    referenced_ids = set()

    async for order in db.orders.find(
        {"invoice_file_id": {"$exists": True, "$ne": None}},
        {"invoice_file_id": 1},
    ):
        file_id = order.get("invoice_file_id")

        if file_id:
            referenced_ids.add(str(file_id))

    # Scan all PDF metadata stored in the GridFS invoices bucket.
    orphan_files = []

    async for file_doc in db["invoices.files"].find({}):
        if str(file_doc["_id"]) not in referenced_ids:
            orphan_files.append({
                "file_id": str(file_doc["_id"]),
                "filename": file_doc.get("filename"),
                "upload_date": (
                    file_doc.get("uploadDate").isoformat()
                    if file_doc.get("uploadDate")
                    else None
                ),
                "length_bytes": file_doc.get("length", 0),
            })

    return {
        "total_stored_files": await db["invoices.files"].count_documents({}),
        "total_referenced_files": len(referenced_ids),
        "total_orphan_files": len(orphan_files),
        "orphan_files": orphan_files,
    }


@api.get("/admin/orders")
async def all_orders(_admin: dict = Depends(get_admin_user)):
    docs = await db.orders.find({}).sort("created_at", -1).to_list(1000)
    return [{**{k: v for k, v in d.items() if k != "_id"}, "id": str(d["_id"])} for d in docs]

@api.get("/admin/users")
async def all_users(_admin: dict = Depends(get_admin_user)):
    docs = await db.users.find({}).sort("created_at", -1).to_list(1000)
    return [user_to_public(d) for d in docs]

# --- Payment settings (public read, admin write) ---
DEFAULT_PAYMENT_SETTINGS = {
    "provider": "upi_manual",
    "upi_vpa": "7981282044@ybl",
    "payee_name": "SATTHAMMA FARMS",
    "razorpay_key_id": "",
    "razorpay_key_secret": "",
    "instructions": "Pay via any UPI app, then click 'I have paid' and share the UTR reference.",
}

async def _get_settings() -> dict:
    doc = await db.settings.find_one({"_id": "payment"})
    if not doc:
        await db.settings.insert_one({"_id": "payment", **DEFAULT_PAYMENT_SETTINGS})
        return dict(DEFAULT_PAYMENT_SETTINGS)
    return {k: doc.get(k, v) for k, v in DEFAULT_PAYMENT_SETTINGS.items()}

@api.get("/payments/settings")
async def get_public_payment_settings():
    s = await _get_settings()
    # Never expose secret to non-admin callers
    return {"provider": s["provider"], "upi_vpa": s["upi_vpa"], "payee_name": s["payee_name"], "instructions": s["instructions"], "razorpay_key_id": s.get("razorpay_key_id", "")}

@api.get("/admin/payments/settings")
async def get_full_payment_settings(_admin: dict = Depends(get_admin_user)):
    return await _get_settings()

@api.put("/admin/payments/settings")
async def update_payment_settings(payload: PaymentSettingsIn, _admin: dict = Depends(get_admin_user)):
    data = payload.model_dump()
    await db.settings.update_one({"_id": "payment"}, {"$set": data}, upsert=True)
    return {"ok": True, **data}

# --- Order confirmation + status flow ---
@api.post("/orders/{oid}/confirm-payment")
async def confirm_payment(oid: str, payload: OrderConfirmIn, user: dict = Depends(get_current_user)):
    """Record a customer's payment claim without changing the order workflow.

    WhatsApp orders remain in their existing order status. Payment verification
    is tracked separately so online payment can be enabled in the future.
    """
    try:
        oidv = ObjectId(oid)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid order id") from exc

    order = await db.orders.find_one({"_id": oidv})
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.get("user_id") != user.get("id") and user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="Not your order")
    if order.get("status") == "cancelled":
        raise HTTPException(status_code=409, detail="Payment cannot be recorded for a cancelled order")

    now = datetime.now(timezone.utc).isoformat()
    update = {
        "payment_method": (payload.method or "upi").strip().lower(),
        "payment_utr": (payload.utr or "").strip(),
        "payment_status": "verification_pending",
        "payment_claimed_at": now,
    }
    await db.orders.update_one({"_id": oidv}, {"$set": update})
    return {"ok": True, "payment_status": "verification_pending", "order_status": order.get("status", "pending")}



def get_order_inventory_requirements(order: dict) -> dict:
    requirements = {}

    for item in order.get("items", []):
        product_id = item.get("product_id")
        weight_grams = item.get("variant_weight_grams")
        quantity = int(item.get("quantity", 0))

        if not product_id or not weight_grams or quantity <= 0:
            raise HTTPException(
                status_code=400,
                detail="This order contains an invalid weight or quantity. Please review it."
            )

        required_grams = int(weight_grams) * quantity

        requirements[product_id] = (
            requirements.get(product_id, 0) + required_grams
        )

    if not requirements:
        raise HTTPException(
            status_code=400,
            detail="This order has no valid inventory items."
        )

    return requirements


async def deduct_order_inventory(
    order_id: ObjectId,
    order: dict,
    session,
):
    # Do not deduct inventory twice.
    if order.get("inventory_deducted") is True:
        return

    requirements = get_order_inventory_requirements(order)

    for product_id, required_grams in requirements.items():
        try:
            product_oid = ObjectId(product_id)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid product in order."
            ) from exc

        result = await db.products.update_one(
            {
                "_id": product_oid,
                "stock_grams": {"$gte": required_grams},
            },
            {
                "$inc": {
                    "stock_grams": -required_grams
                }
            },
            session=session,
        )

        if result.modified_count != 1:
            raise HTTPException(
                status_code=409,
                detail=(
                    "Insufficient stock for one or more products. "
                    "Order was not confirmed."
                )
            )

        await update_low_stock_alert_state(
            product_oid,
            session=session,
        )

    # Record successful deduction within the same transaction.
    result = await db.orders.update_one(
        {
            "_id": order_id,
            "inventory_deducted": {"$ne": True},
        },
        {
            "$set": {
                "inventory_deducted": True,
                "inventory_deducted_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            }
        },
        session=session,
    )

    if result.modified_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Order inventory was already processed."
        )

async def restore_order_inventory(
    order_id: ObjectId,
    order: dict,
    session,
):
    # Restore only if inventory was previously deducted.
    if order.get("inventory_deducted") is not True:
        return

    if order.get("inventory_restored") is True:
        return

    requirements = get_order_inventory_requirements(order)

    for product_id, required_grams in requirements.items():
        try:
            product_oid = ObjectId(product_id)
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="Invalid product in order."
            ) from exc

        result = await db.products.update_one(
            {
                "_id": product_oid,
                "stock_grams": {"$type": "number"},
            },
            {
                "$inc": {
                    "stock_grams": required_grams
                }
            },
            session=session,
        )

        if result.modified_count != 1:
            raise HTTPException(
                status_code=500,
                detail="Could not restore inventory for a product."
            )

        await update_low_stock_alert_state(
            product_oid,
            session=session,
        )

    # Record restoration inside the same transaction.
    result = await db.orders.update_one(
        {
            "_id": order_id,
            "inventory_deducted": True,
            "inventory_restored": {"$ne": True},
        },
        {
            "$set": {
                "inventory_restored": True,
                "inventory_restored_at": datetime.now(
                    timezone.utc
                ).isoformat(),
            }
        },
        session=session,
    )

    if result.modified_count != 1:
        raise HTTPException(
            status_code=409,
            detail="Order inventory was already restored."
        )


LOW_STOCK_THRESHOLD_GRAMS = 10000


async def update_low_stock_alert_state(
    product_id: ObjectId,
    session=None,
):
    product = await db.products.find_one(
        {"_id": product_id},
        {
            "stock_grams": 1,
            "low_stock_alert_active": 1,
            "name": 1,
        },
        session=session,
    )

    if not product or product.get("stock_grams") is None:
        return

    stock_grams = int(product.get("stock_grams", 0))

    # Activate alert when stock falls below 10kg.
    if stock_grams < LOW_STOCK_THRESHOLD_GRAMS:
        await db.products.update_one(
            {
                "_id": product_id,
                "stock_grams": {"$lt": LOW_STOCK_THRESHOLD_GRAMS},
                "low_stock_alert_active": {"$ne": True},
            },
            {
                "$set": {
                    "low_stock_alert_active": True,
                    "low_stock_alert_created_at": datetime.now(
                        timezone.utc
                    ).isoformat(),
                }
            },
            session=session,
        )

    # Reset alert when stock is replenished to 10kg or more.
    else:
        await db.products.update_one(
            {"_id": product_id},
            {
                "$set": {"low_stock_alert_active": False},
                "$unset": {"low_stock_alert_created_at": ""},
            },
            session=session,
        )
        

# Admin-only: retrieve products requiring restocking
@api.get("/admin/low-stock-alerts")
async def get_low_stock_alerts(
    _admin: dict = Depends(get_admin_user)
):
    # Synchronize alert status for existing products.
    products = await db.products.find(
        {"stock_grams": {"$exists": True}}
    ).to_list(5000)

    for product in products:
        await update_low_stock_alert_state(product["_id"])

    # Retrieve all currently active low-stock alerts.
    docs = await db.products.find(
        {
            "low_stock_alert_active": True,
            "stock_grams": {"$lt": LOW_STOCK_THRESHOLD_GRAMS}
        },
        {
            "name": 1,
            "category": 1,
            "stock_grams": 1,
            "low_stock_alert_created_at": 1,
        }
    ).sort("low_stock_alert_created_at", 1).to_list(500)

    return [
        {
            "product_id": str(doc["_id"]),
            "name": doc.get("name", ""),
            "category": doc.get("category", ""),
            "stock_kg": round(
                int(doc.get("stock_grams", 0)) / 1000,
                2
            ),
            "alert_created_at": doc.get(
                "low_stock_alert_created_at"
            ),
        }
        for doc in docs
    ]

@api.get("/admin/low-stock-alerts/{product_id}/whatsapp")
async def get_low_stock_whatsapp_message(
    product_id: str,
    phone: str,
    _admin: dict = Depends(get_admin_user)
):
    try:
        product_oid = ObjectId(product_id)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid product id."
        ) from exc

    product = await db.products.find_one({
        "_id": product_oid,
        "low_stock_alert_active": True,
    })

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Active low-stock alert not found."
        )

    # Keep only digits in the WhatsApp number
    phone = "".join(char for char in phone if char.isdigit())

    if len(phone) < 10 or len(phone) > 15:
        raise HTTPException(
            status_code=400,
            detail="Please provide a valid WhatsApp number with country code."
        )

    stock_kg = round(
        int(product.get("stock_grams", 0)) / 1000,
        2
    )

    message = (
        f"🌾 SATTHAMMA FARMS – RESTOCK ALERT\n\n"
        f"Product: {product.get('name', '')}\n"
        f"Current stock: {stock_kg} kg\n"
        f"Please arrange restocking for this product.\n\n"
        f"Thank you."
    )

    from urllib.parse import quote

    whatsapp_url = (
        f"https://wa.me/{phone}?text={quote(message)}"
    )

    return {
        "product_name": product.get("name", ""),
        "message": message,
        "whatsapp_url": whatsapp_url,
    }




_ALLOWED_STATUSES = {"pending", "confirmed", "packed", "shipped", "delivered", "cancelled"}

_STATUS_COPY = {
    "packed": ("Your order is packed 🌾", "Your order has been packed with care and is ready for dispatch."),
    "shipped": ("On its way! 🚚", "Your order has left the farm and is on its way to you."),
    "delivered": ("Delivered — thank you!", "Your order has been delivered. We hope every grain brings joy to your kitchen."),
    "cancelled": ("Order cancelled", "Your order has been cancelled. If this was unexpected, please reply to this email."),
}

@api.put("/admin/orders/{oid}/status")
async def admin_update_order_status(
    oid: str,
    payload: OrderStatusIn,
    _admin: dict = Depends(get_admin_user)
):
    if payload.status not in _ALLOWED_STATUSES:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Allowed: {sorted(_ALLOWED_STATUSES)}"
        )

    try:
        oidv = ObjectId(oid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid order id"
        ) from exc

    now = datetime.now(timezone.utc).isoformat()

    async def transaction_callback(session):
        order = await db.orders.find_one(
            {"_id": oidv},
            session=session,
        )

        if not order:
            raise HTTPException(
                status_code=404,
                detail="Order not found"
            )

        current_status = order.get("status", "pending")

        # Pending orders must use the payment confirmation workflow.
        if payload.status == "confirmed" and order.get("payment_status") != "paid":
            raise HTTPException(
                status_code=409,
                detail="Please confirm payment before confirming this order."
            )    


        

        # WhatsApp order lifecycle. Payment is tracked independently.
        allowed_next = {
            "pending": {"confirmed", "cancelled"},
            "confirmed": {"packed", "cancelled"},
            "packed": {"shipped", "cancelled"},
            "shipped": {"delivered"},
            "delivered": set(),
            "cancelled": set(),
        }

        if payload.status == current_status:
            return False

        if payload.status not in allowed_next.get(current_status, set()):
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Cannot change order status from {current_status} "
                    f"to {payload.status}. Orders can only be cancelled before shipping."
                )
            )

        if (
            payload.status == "confirmed"
            and order.get("inventory_restored") is True
        ):
            raise HTTPException(
                status_code=409,
                detail="This order's inventory has already been restored. Create a new order."
            )

        if payload.status == "confirmed":
            await deduct_order_inventory(
                oidv,
                order,
                session=session,
            )

        elif payload.status == "cancelled":
            if order.get("inventory_deducted") is True:
                await restore_order_inventory(
                    oidv,
                    order,
                    session=session,
                )

        result = await db.orders.update_one(
            {
                "_id": oidv,
                "status": current_status,
            },
            {
                "$set": {
                    "status": payload.status,
                    f"status_{payload.status}_at": now,
                }
            },
            session=session,
        )

        if result.modified_count != 1:
            raise HTTPException(
                status_code=409,
                detail="Order status changed. Please refresh and try again."
            )

        return True

    # with_transaction handles eligible transient transaction retries.
    async with await client.start_session() as session:
        status_changed = await session.with_transaction(
            transaction_callback
        )
    # Generate Sales Invoice after successful order confirmation.
    if status_changed and payload.status == "confirmed":
        try:
            await create_and_store_sales_invoice(oidv)
        except Exception:
            logging.getLogger(__name__).exception(
                "Sales Invoice generation failed for order %s",
                str(oidv),
            )


    # Send email only after a successful, committed status change.
    if status_changed and payload.status in _STATUS_COPY:
        order = await db.orders.find_one({"_id": oidv})
        buyer_email = (order or {}).get("user_email", "")

        if buyer_email:
            subj, msg = _STATUS_COPY[payload.status]

            html = (
                f"<div style='font-family:Manrope,sans-serif;max-width:520px;margin:0 auto;padding:24px;background:#F9F6F0;border-radius:12px'>"
                f"<div style='font-size:12px;letter-spacing:.2em;color:#C5684B'>SATTHAMMA FARMS</div>"
                f"<h1 style='font-family:Georgia,serif;color:#2C4C3B'>{subj}</h1>"
                f"<p>Order <b>{str(oidv)[-8:].upper()}</b> · Total <b style='color:#2C4C3B'>₹{order.get('total',0)}</b></p>"
                f"<p>{msg}</p>"
                f"<p style='font-family:Georgia,serif;font-style:italic;color:#C5684B'>\"prathiokkari intaa, nanyamaina panta\"</p></div>"
            )

            _send_email(buyer_email, subj, html, plain=msg)

    return {
        "ok": True,
        "status": payload.status
    }
    
@api.put("/admin/orders/{oid}/confirm-payment")
async def admin_confirm_order_payment(
    oid: str,
    payload: PaymentConfirmIn,
    _admin: dict = Depends(get_admin_user)
):
    payment_method = (payload.payment_method or "").strip().lower()

    allowed_methods = {"upi", "cod", "other"}

    if payment_method not in allowed_methods:
        raise HTTPException(
            status_code=400,
            detail="Invalid payment method. Choose upi, cod or other."
        )

    try:
        oidv = ObjectId(oid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid order id"
        ) from exc

    now = datetime.now(timezone.utc).isoformat()

    async def transaction_callback(session):
        order = await db.orders.find_one(
            {"_id": oidv},
            session=session,
        )

        if not order:
            raise HTTPException(
                status_code=404,
                detail="Order not found"
            )

        current_status = order.get("status", "pending")

        if current_status != "pending":
            raise HTTPException(
                status_code=409,
                detail=f"Cannot confirm payment for an order with status: {current_status}"
            )

        if order.get("payment_status") == "paid":
            raise HTTPException(
                status_code=409,
                detail="Payment has already been confirmed."
            )

        if order.get("inventory_restored") is True:
            raise HTTPException(
                status_code=409,
                detail="This order's inventory has already been restored."
            )

        # Deduct inventory using the existing inventory logic.
        await deduct_order_inventory(
            oidv,
            order,
            session=session,
        )

        result = await db.orders.update_one(
            {
                "_id": oidv,
                "status": "pending",
            },
            {
                "$set": {
                    "payment_method": payment_method,
                    "payment_status": "paid",
                    "payment_paid_at": now,
                    "status": "confirmed",
                    "status_confirmed_at": now,
                }
            },
            session=session,
        )

        if result.modified_count != 1:
            raise HTTPException(
                status_code=409,
                detail="Order changed. Please refresh and try again."
            )

        return True

    async with await client.start_session() as session:
        payment_confirmed = await session.with_transaction(
            transaction_callback
        )

    invoice_generated = False

    if payment_confirmed:
        try:
            await create_and_store_sales_invoice(oidv)
            invoice_generated = True
        except Exception:
            logging.getLogger(__name__).exception(
                "Invoice generation failed after payment confirmation for order %s",
                str(oidv),
            )
            
    # Send the existing order-confirmation email after successful payment.
    if payment_confirmed and "confirmed" in _STATUS_COPY:
        order = await db.orders.find_one({"_id": oidv})
        buyer_email = (order or {}).get("user_email", "")

        if buyer_email:
            subj, msg = _STATUS_COPY["confirmed"]

            html = (
                f"<div style='font-family:Manrope,sans-serif;max-width:520px;margin:0 auto;padding:24px;background:#F9F6F0;border-radius:12px'>"
                f"<div style='font-size:12px;letter-spacing:.2em;color:#C5684B'>SATTHAMMA FARMS</div>"
                f"<h1 style='font-family:Georgia,serif;color:#2C4C3B'>{subj}</h1>"
                f"<p>Order <b>{str(oidv)[-8:].upper()}</b> · Total <b style='color:#2C4C3B'>₹{order.get('total',0)}</b></p>"
                f"<p>{msg}</p>"
                f"<p style='font-family:Georgia,serif;font-style:italic;color:#C5684B'>\"prathiokkari intaa, nanyamaina panta\"</p></div>"
            )

            _send_email(buyer_email, subj, html, plain=msg)


    return {
        "ok": True,
        "payment_status": "paid",
        "payment_method": payment_method,
        "status": "confirmed",
        "invoice_generated": invoice_generated,
    }



# --- Coupons ---
def _coupon_to_out(c: dict) -> dict:
    return {
        "id": str(c["_id"]),
        "code": c.get("code", ""),
        "type": c.get("type", "percent"),
        "value": float(c.get("value", 0)),
        "min_order": float(c.get("min_order", 0)),
        "max_uses": c.get("max_uses"),
        "expires_at": c.get("expires_at"),
        "active": bool(c.get("active", True)),
        "uses": int(c.get("uses", 0)),
        "created_at": c.get("created_at", ""),
    }

def _evaluate_coupon(coupon: Optional[dict], cart_total: float) -> tuple[bool, float, str]:
    if not coupon:
        return False, 0.0, "Invalid coupon code"
    if not coupon.get("active", True):
        return False, 0.0, "Coupon is not active"
    exp = coupon.get("expires_at")
    if exp:
        try:
            if datetime.fromisoformat(exp) < datetime.now(timezone.utc):
                return False, 0.0, "Coupon has expired"
        except Exception:
            pass
    max_uses = coupon.get("max_uses")
    if max_uses and int(coupon.get("uses", 0)) >= int(max_uses):
        return False, 0.0, "Coupon usage limit reached"
    min_order = float(coupon.get("min_order", 0) or 0)
    if cart_total < min_order:
        return False, 0.0, f"Minimum order ₹{min_order:g} required for this coupon"
    ctype = coupon.get("type", "percent")
    val = float(coupon.get("value", 0) or 0)
    if ctype == "percent":
        discount = round(cart_total * val / 100.0, 2)
    else:
        discount = min(val, cart_total)
    return True, float(discount), "ok"

@api.post("/coupons/validate")
async def validate_coupon(payload: CouponValidateIn):
    code = (payload.code or "").strip().upper()
    if not code:
        raise HTTPException(status_code=400, detail="Enter a coupon code")
    coupon = await db.coupons.find_one({"code": code})
    ok, discount, reason = _evaluate_coupon(coupon, float(payload.cart_total or 0))
    if not ok:
        raise HTTPException(status_code=400, detail=reason)
    return {
        "code": coupon["code"],
        "type": coupon["type"],
        "value": float(coupon["value"]),
        "discount_amount": discount,
        "new_total": max(0.0, float(payload.cart_total) - discount),
    }

@api.get("/admin/coupons")
async def admin_list_coupons(_admin: dict = Depends(get_admin_user)):
    docs = await db.coupons.find({}).sort("created_at", -1).to_list(500)
    return [_coupon_to_out(d) for d in docs]

@api.post("/admin/coupons")
async def admin_create_coupon(payload: CouponIn, _admin: dict = Depends(get_admin_user)):
    code = payload.code.strip().upper()
    if not code:
        raise HTTPException(status_code=400, detail="Code is required")
    if await db.coupons.find_one({"code": code}):
        raise HTTPException(status_code=400, detail="A coupon with this code already exists")
    doc = payload.model_dump()
    doc["code"] = code
    doc["uses"] = 0
    doc["created_at"] = datetime.now(timezone.utc).isoformat()
    res = await db.coupons.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _coupon_to_out(doc)

@api.put("/admin/coupons/{cid}")
async def admin_update_coupon(cid: str, payload: CouponIn, _admin: dict = Depends(get_admin_user)):
    try:
        oid = ObjectId(cid)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid id") from exc
    data = payload.model_dump()
    data["code"] = data["code"].strip().upper()
    await db.coupons.update_one({"_id": oid}, {"$set": data})
    doc = await db.coupons.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Coupon not found")
    return _coupon_to_out(doc)

DEFAULT_GAME_SETTINGS = {
    "spin_enabled": True,
    "scratch_enabled": True,
    "rewards": [
        {
            "label": "5% OFF",
            "type": "percent",
            "value": 5,
            "weight": 35,
        },
        {
            "label": "10% OFF",
            "type": "percent",
            "value": 10,
            "weight": 15,
        },
        {
            "label": "₹50 OFF",
            "type": "flat",
            "value": 50,
            "weight": 10,
        },
        {
            "label": "Better luck next time",
            "type": "none",
            "value": 0,
            "weight": 40,
        },
    ],
    "coupon_expiry_days": 7,
    "minimum_order": 0,
    "coupon_max_uses": 1,
}


@api.get("/admin/game-settings")
async def admin_get_game_settings(
    _admin: dict = Depends(get_admin_user),
):
    settings = await db.game_settings.find_one(
        {"_id": "reward_games"}
    )

    if not settings:
        return DEFAULT_GAME_SETTINGS.copy()

    settings.pop("_id", None)

    return settings


@api.put("/admin/game-settings")
async def admin_update_game_settings(
    payload: GameSettingsIn,
    _admin: dict = Depends(get_admin_user),
):
    settings = payload.model_dump()

    if settings["coupon_expiry_days"] < 1:
        raise HTTPException(
            status_code=400,
            detail="Coupon expiry must be at least 1 day.",
        )

    if settings["coupon_max_uses"] < 1:
        raise HTTPException(
            status_code=400,
            detail="Coupon maximum uses must be at least 1.",
        )

    if settings["minimum_order"] < 0:
        raise HTTPException(
            status_code=400,
            detail="Minimum order cannot be negative.",
        )

    if not settings["rewards"]:
        raise HTTPException(
            status_code=400,
            detail="At least one reward is required.",
        )

    for reward in settings["rewards"]:
        if reward.get("type") not in {"percent", "flat", "none"}:
            raise HTTPException(
                status_code=400,
                detail="Reward type must be percent, flat, or none.",
            )

        if not isinstance(reward.get("label"), str) or not reward["label"].strip():
            raise HTTPException(
                status_code=400,
                detail="Every reward must have a label.",
            )

        if reward.get("value", -1) < 0:
            raise HTTPException(
                status_code=400,
                detail="Reward values cannot be negative.",
            )

        if reward.get("weight", 0) < 0:
            raise HTTPException(
                status_code=400,
                detail="Reward weights cannot be negative.",
            )

        if reward["type"] == "percent" and reward["value"] > 100:
            raise HTTPException(
                status_code=400,
                detail="Percentage discounts cannot exceed 100.",
            )

    if sum(reward["weight"] for reward in settings["rewards"]) <= 0:
        raise HTTPException(
            status_code=400,
            detail="The total reward weight must be greater than zero.",
        )

    await db.game_settings.update_one(
        {"_id": "reward_games"},
        {"$set": settings},
        upsert=True,
    )

    return {
        "message": "Reward game settings saved successfully.",
        "settings": settings,
    }


@api.delete("/admin/coupons/{cid}")
async def admin_delete_coupon(cid: str, _admin: dict = Depends(get_admin_user)):
    try:
        await db.coupons.delete_one({"_id": ObjectId(cid)})
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid id") from exc
    return {"ok": True}


@api.get("/games/settings")
async def get_public_game_settings():
    settings = await db.game_settings.find_one(
        {"_id": "reward_games"}
    )

    if not settings:
        settings = DEFAULT_GAME_SETTINGS.copy()

    return {
        "spin_enabled": settings.get("spin_enabled", True),
        "scratch_enabled": settings.get("scratch_enabled", True),
        "rewards": settings.get(
            "rewards",
            DEFAULT_GAME_SETTINGS["rewards"]
        ),
    }

@api.get("/games/result/{game}")
async def get_previous_game_result(
    game: str,
    request: Request,
    response: Response,
):
    game = (game or "").strip().lower()

    if game not in {"spin", "scratch"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid game.",
        )

    guest_id = _get_game_guest_id(request)
    guest_hash = _hash_game_guest_id(guest_id)

    now = datetime.now(timezone.utc)
    day_key = now.strftime("%Y-%m-%d")

    claim = await db.game_claims.find_one({
        "guest_hash": guest_hash,
        "game": game,
        "day_key": day_key,
    })

    response.set_cookie(
        key="satthamma_game_guest",
        value=guest_id,
        max_age=60 * 60 * 24 * 365,
        httponly=True,
        secure=True,
        samesite="none",
        path="/",
    )

    if not claim:
        return {
            "played": False,
            "result": None,
        }

    coupon_code = claim.get("coupon_code")
    coupon = None

    if coupon_code:
        coupon = await db.coupons.find_one({
            "code": coupon_code,
            "source": "reward_game",
            "guest_hash": guest_hash,
        })

    return {
        "played": True,
        "result": {
            "game": game,
            "reward": claim.get("reward_label", ""),
            "won": bool(coupon_code),
            "coupon_code": coupon_code if coupon else None,
            "expires_at": coupon.get("expires_at") if coupon else None,
            "message": (
                "Congratulations! Your coupon is ready."
                if coupon_code and coupon
                else (
                    "Your reward was already claimed."
                    if coupon_code
                    else "Better luck next time!"
                )
            ),
        },
    }


@api.post("/games/play")
async def play_reward_game(
    payload: GamePlayIn,
    request: Request,
    response: Response,
):
    game = (payload.game or "").strip().lower()

    if game not in {"spin", "scratch"}:
        raise HTTPException(
            status_code=400,
            detail="Invalid game. Use 'spin' or 'scratch'.",
        )

    # Load the latest administrator-configured settings.
    settings = await db.game_settings.find_one(
        {"_id": "reward_games"}
    )

    if not settings:
        settings = DEFAULT_GAME_SETTINGS.copy()

    # Check whether this particular game is enabled.
    enabled_key = (
        "spin_enabled" if game == "spin" else "scratch_enabled"
    )

    if not settings.get(enabled_key, True):
        raise HTTPException(
            status_code=403,
            detail="This reward game is currently disabled.",
        )

    # Validate configured rewards.
    rewards = settings.get("rewards")

    if not isinstance(rewards, list) or not rewards:
        raise HTTPException(
            status_code=500,
            detail="Reward game settings are invalid.",
        )

    valid_rewards = []

    for item in rewards:
        if not isinstance(item, dict):
            raise HTTPException(
                status_code=500,
                detail="Reward game settings are invalid.",
            )

        reward_type = item.get("type")
        label = item.get("label")
        value = item.get("value")
        weight = item.get("weight")

        if reward_type not in {"percent", "flat", "none"}:
            raise HTTPException(
                status_code=500,
                detail="Reward game settings are invalid.",
            )

        if not isinstance(label, str) or not label.strip():
            raise HTTPException(
                status_code=500,
                detail="Reward game settings are invalid.",
            )

        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or value < 0
            or (reward_type == "percent" and value > 100)
        ):
            raise HTTPException(
                status_code=500,
                detail="Reward game settings are invalid.",
            )

        if (
            isinstance(weight, bool)
            or not isinstance(weight, (int, float))
            or weight < 0
        ):
            raise HTTPException(
                status_code=500,
                detail="Reward game settings are invalid.",
            )

        valid_rewards.append(item)

    # Validate total reward probability.
    total_weight = sum(
        float(item["weight"]) for item in valid_rewards
    )

    if total_weight <= 0:
        raise HTTPException(
            status_code=500,
            detail="Reward game settings are invalid.",
        )

    # Validate coupon settings.
    expiry_days = settings.get("coupon_expiry_days", 7)
    minimum_order = settings.get("minimum_order", 0)
    max_uses = settings.get("coupon_max_uses", 1)

    if (
        isinstance(expiry_days, bool)
        or not isinstance(expiry_days, int)
        or expiry_days < 1
        or isinstance(minimum_order, bool)
        or not isinstance(minimum_order, (int, float))
        or minimum_order < 0
        or isinstance(max_uses, bool)
        or not isinstance(max_uses, int)
        or max_uses < 1
    ):
        raise HTTPException(
            status_code=500,
            detail="Coupon settings are invalid.",
        )

    # Get or create the guest browser identifier.
    guest_id = _get_game_guest_id(request)
    guest_hash = _hash_game_guest_id(guest_id)

    now = datetime.now(timezone.utc)
    day_key = now.strftime("%Y-%m-%d")

    # Check whether this browser has already played today.
    existing = await db.game_claims.find_one(
        {
            "guest_hash": guest_hash,
            "game": game,
            "day_key": day_key,
        }
    )

    if existing:
        raise HTTPException(
            status_code=429,
            detail="You've already played this game today. Please try again tomorrow.",
        )

    # Select a reward using administrator-configured probabilities.
    reward = _select_game_reward(
        {**settings, "rewards": valid_rewards}
    )

    coupon_code = None
    expires_at = None

    # Create a coupon only when the player wins a discount.
    if reward["type"] in {"percent", "flat"}:
        for _ in range(5):
            candidate = "SF" + secrets.token_hex(5).upper()

            existing_coupon = await db.coupons.find_one(
                {"code": candidate}
            )

            if not existing_coupon:
                coupon_code = candidate
                break

        if not coupon_code:
            raise HTTPException(
                status_code=500,
                detail="Could not generate a coupon. Please try again.",
            )

        expires_at = (
            now + timedelta(days=expiry_days)
        ).isoformat()

        coupon_doc = {
            "code": coupon_code,
            "type": reward["type"],
            "value": reward["value"],
            "min_order": minimum_order,
            "max_uses": max_uses,
            "expires_at": expires_at,
            "active": True,
            "uses": 0,
            "created_at": now.isoformat(),
            "source": "reward_game",
            "game": game,
            "guest_hash": guest_hash,
        }

        await db.coupons.insert_one(coupon_doc)

    # Record both winning and losing attempts.
    claim_doc = {
        "guest_hash": guest_hash,
        "game": game,
        "day_key": day_key,
        "reward_label": reward["label"],
        "coupon_code": coupon_code,
        "created_at": now.isoformat(),
    }

    try:
        await db.game_claims.insert_one(claim_doc)

    except Exception as exc:
        # Remove the generated coupon if saving the claim fails.
        if coupon_code:
            await db.coupons.delete_one(
                {
                    "code": coupon_code,
                    "source": "reward_game",
                    "guest_hash": guest_hash,
                }
            )

        # The unique database index prevents duplicate daily claims.
        if getattr(exc, "code", None) == 11000:
            raise HTTPException(
                status_code=429,
                detail="You've already played this game today. Please try again tomorrow.",
            ) from exc

        raise HTTPException(
            status_code=500,
            detail="We couldn't save your game result. Please try again.",
        ) from exc

    # Save the guest identifier in the browser cookie.
    response.set_cookie(
        key="satthamma_game_guest",
        value=guest_id,
        max_age=60 * 60 * 24 * 365,
        httponly=True,
        secure=True,
        samesite="none",
        path="/",
    )

    # Return the result to the frontend.
    return {
        "game": game,
        "reward": reward["label"],
        "won": coupon_code is not None,
        "coupon_code": coupon_code,
        "expires_at": expires_at,
        "message": (
            "Congratulations! Your coupon is ready."
            if coupon_code
            else "Better luck next time!"
        ),
    }

# --- Banners ---
def _banner_to_out(b: dict) -> dict:
    return {
        "id": str(b["_id"]),
        "kind": b.get("kind", "slider"),
        "title": b.get("title", ""),
        "subtitle": b.get("subtitle", ""),
        "image_url": b.get("image_url", ""),
        "cta_label": b.get("cta_label", ""),
        "cta_link": b.get("cta_link", ""),
        "active": bool(b.get("active", True)),
        "sort_order": int(b.get("sort_order", 0)),
        "created_at": b.get("created_at", ""),
    }

@api.get("/banners")
async def public_list_banners(kind: Optional[str] = None):
    q: dict = {"active": True}
    if kind:
        q["kind"] = kind
    docs = await db.banners.find(q).sort([("sort_order", 1), ("created_at", -1)]).to_list(100)
    return [_banner_to_out(d) for d in docs]

@api.get("/admin/banners")
async def admin_list_banners(_admin: dict = Depends(get_admin_user)):
    docs = await db.banners.find({}).sort([("sort_order", 1), ("created_at", -1)]).to_list(500)
    return [_banner_to_out(d) for d in docs]

@api.post("/admin/banners")
async def admin_create_banner(payload: BannerIn, _admin: dict = Depends(get_admin_user)):
    doc = payload.model_dump()
    doc["created_at"] = datetime.now(timezone.utc).isoformat()
    res = await db.banners.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _banner_to_out(doc)

@api.put("/admin/banners/{bid}")
async def admin_update_banner(bid: str, payload: BannerIn, _admin: dict = Depends(get_admin_user)):
    try:
        oid = ObjectId(bid)
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid id") from exc
    await db.banners.update_one({"_id": oid}, {"$set": payload.model_dump()})
    doc = await db.banners.find_one({"_id": oid})
    if not doc:
        raise HTTPException(status_code=404, detail="Banner not found")
    return _banner_to_out(doc)

@api.delete("/admin/banners/{bid}")
async def admin_delete_banner(bid: str, _admin: dict = Depends(get_admin_user)):
    try:
        await db.banners.delete_one({"_id": ObjectId(bid)})
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid id") from exc
    return {"ok": True}

# --- Site settings ---
DEFAULT_SITE_SETTINGS = SiteSettingsIn().model_dump()

async def _get_site_settings() -> dict:
    doc = await db.site.find_one({"_id": "site"})
    if not doc:
        await db.site.insert_one({"_id": "site", **DEFAULT_SITE_SETTINGS})
        return dict(DEFAULT_SITE_SETTINGS)
    return {k: doc.get(k, v) for k, v in DEFAULT_SITE_SETTINGS.items()}

@api.get("/site")
async def public_site_settings():
    return await _get_site_settings()

@api.put("/admin/site")
async def admin_update_site_settings(payload: SiteSettingsIn, _admin: dict = Depends(get_admin_user)):
    data = payload.model_dump()
    await db.site.update_one({"_id": "site"}, {"$set": data}, upsert=True)
    return {"ok": True, **data}

# --- Email (SendGrid — auto mock mode until SENDGRID_API_KEY is set) ---
def _send_email(to_email: str, subject: str, html: str, plain: Optional[str] = None) -> dict:
    api_key = os.environ.get("SENDGRID_API_KEY", "").strip()
    from_email = os.environ.get("SENDGRID_FROM_EMAIL", "satthammafarms@gmail.com")
    from_name = os.environ.get("SENDGRID_FROM_NAME", "Satthamma Farms")
    if not to_email:
        return {"sent": False, "reason": "no_recipient"}
    if not api_key:
        # Mock mode — print full email to console
        print(f"\n===== SATTHAMMA EMAIL (MOCK) =====\nTo: {to_email}\nFrom: {from_name} <{from_email}>\nSubject: {subject}\n---\n{plain or html[:400]}\n=================================\n", flush=True)
        logger.info(f"[EMAIL MOCK] to={to_email} subject={subject!r}")
        return {"sent": True, "mock": True}
    payload = {
        "personalizations": [{"to": [{"email": to_email}]}],
        "from": {"email": from_email, "name": from_name},
        "subject": subject,
        "content": [
            {"type": "text/plain", "value": plain or html},
            {"type": "text/html", "value": html},
        ],
    }
    try:
        r = requests.post("https://api.sendgrid.com/v3/mail/send",
                          json=payload,
                          headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                          timeout=15)
        if r.status_code >= 400:
            logger.error(f"[EMAIL FAIL] {r.status_code}: {r.text[:200]}")
            return {"sent": False, "status": r.status_code}
        return {"sent": True}
    except Exception as e:
        logger.error(f"[EMAIL EXC] {e}")
        return {"sent": False, "error": str(e)}

def _order_html(order: dict, kind: str = "buyer") -> str:
    lines = "".join(
        f"<tr><td style='padding:6px 12px;border-bottom:1px solid #eee'>{i['name']} × {i['quantity']}</td>"
        f"<td style='padding:6px 12px;border-bottom:1px solid #eee;text-align:right'>₹{i['line_total']}</td></tr>"
        for i in order.get("items", [])
    )
    who = "New order received!" if kind == "admin" else "Thank you for your order!"
    return f"""<div style='font-family:Manrope,sans-serif;max-width:560px;margin:0 auto;color:#2C2C2C'>
<div style='background:#2C4C3B;color:#F9F6F0;padding:24px;border-radius:12px 12px 0 0'>
<div style='font-size:12px;letter-spacing:.2em;color:#D4A373'>SATTHAMMA FARMS</div>
<h1 style='font-family:Georgia,serif;margin:8px 0 0'>{who}</h1></div>
<div style='background:#F9F6F0;padding:24px;border:1px solid #E5E0D8;border-top:0;border-radius:0 0 12px 12px'>
<p>Order <b>{order['id'][-8:].upper()}</b> · Total <b style='color:#2C4C3B'>₹{order['total']}</b></p>
<table style='width:100%;border-collapse:collapse;margin-top:12px'>{lines}</table>
<p style='margin-top:16px;font-size:13px;color:#6B6A66'>Deliver to: {order.get('address','')}<br/>Phone: {order.get('phone','')}</p>
<p style='margin-top:16px;font-size:13px;color:#6B6A66'>Track status any time in <a href='#'>My Orders</a>.</p>
<p style='margin-top:24px;font-family:Georgia,serif;font-style:italic;color:#C5684B'>"prathiokkari intaa, nanyamaina panta"</p>
</div></div>"""
STORAGE_URL = "https://integrations.emergentagent.com/objstore/api/v1/storage"
EMERGENT_KEY = os.environ.get("EMERGENT_LLM_KEY")
APP_NAME = "satthamma-farms"

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET"),
    secure=True,
)

_storage_key: Optional[str] = None

def _init_storage() -> Optional[str]:
    global _storage_key
    if _storage_key:
        return _storage_key
    if not EMERGENT_KEY:
        return None
    try:
        r = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": EMERGENT_KEY}, timeout=30)
        r.raise_for_status()
        _storage_key = r.json()["storage_key"]
        return _storage_key
    except Exception as exc:
        logging.getLogger(__name__).error(f"Storage init failed: {exc}")
        return None

def _put_object(path: str, data: bytes, content_type: str) -> dict:
    key = _init_storage()
    if not key:
        raise HTTPException(status_code=503, detail="Storage not configured")
    r = requests.put(f"{STORAGE_URL}/objects/{path}",
                     headers={"X-Storage-Key": key, "Content-Type": content_type},
                     data=data, timeout=120)
    if r.status_code == 403:
        # key expired: refresh once
        globals()["_storage_key"] = None
        key = _init_storage()
        r = requests.put(f"{STORAGE_URL}/objects/{path}",
                         headers={"X-Storage-Key": key, "Content-Type": content_type},
                         data=data, timeout=120)
    r.raise_for_status()
    return r.json()

def _get_object(path: str) -> tuple[bytes, str]:
    key = _init_storage()
    if not key:
        raise HTTPException(status_code=503, detail="Storage not configured")
    r = requests.get(f"{STORAGE_URL}/objects/{path}",
                     headers={"X-Storage-Key": key}, timeout=60)
    r.raise_for_status()
    return r.content, r.headers.get("Content-Type", "application/octet-stream")

_IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp", "image/gif"}
_VIDEO_TYPES = {"video/mp4", "video/webm", "video/quicktime", "video/x-matroska"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_VIDEO_BYTES = 60 * 1024 * 1024

@api.post("/uploads")
async def upload_file(
    file: UploadFile = File(...),
    admin: dict = Depends(get_admin_user),
):
    ct = (file.content_type or "").lower()

    is_image = ct in _IMAGE_TYPES
    is_video = ct in _VIDEO_TYPES

    if not (is_image or is_video):
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {ct}"
        )

    data = await file.read()

    limit = MAX_IMAGE_BYTES if is_image else MAX_VIDEO_BYTES

    if len(data) > limit:
        raise HTTPException(
            status_code=413,
            detail=f"File too large. Max {limit//(1024*1024)} MB"
        )

    result = upload_media(
        data,
        filename=file.filename
    )

    file_id = str(uuid.uuid4())

    doc = {

        "file_id": file_id,

        "url": result["url"],

        "public_id": result["public_id"],

        "resource_type": result["resource_type"],

        "content_type": ct,

        "kind": "image" if is_image else "video",

        "uploaded_by": admin["id"],

        "created_at": datetime.now(timezone.utc).isoformat(),

    }

    await db.files.insert_one(doc)

    return {

        "file_id": file_id,

        "url": result["url"],

        "kind": doc["kind"],

        "content_type": ct

    }


@api.get("/files/{file_id}")
async def serve_file(file_id: str):
    rec = await db.files.find_one({"file_id": file_id, "is_deleted": False})
    if not rec:
        raise HTTPException(status_code=404, detail="File not found")
    data, ct = _get_object(rec["storage_path"])
    return Response(content=data, media_type=rec.get("content_type") or ct, headers={"Cache-Control": "public, max-age=86400"})

# ---------------- Customer Review Photo Upload ----------------

MAX_REVIEW_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB

REVIEW_IMAGE_TYPES = {
    "image/jpeg",
    "image/jpg",
    "image/png",
    "image/webp",
}


@api.post("/reviews/upload")
async def upload_review_photo(
    file: UploadFile = File(...),
):
    content_type = (file.content_type or "").lower()

    if content_type not in REVIEW_IMAGE_TYPES:
        raise HTTPException(
            status_code=400,
            detail="Only JPG, PNG, and WebP images are allowed.",
        )

    data = await file.read()

    if not data:
        raise HTTPException(
            status_code=400,
            detail="The uploaded image is empty.",
        )

    if len(data) > MAX_REVIEW_IMAGE_BYTES:
        raise HTTPException(
            status_code=400,
            detail="Review images must be 10 MB or smaller.",
        )

    try:
        result = upload_media(
            data,
            filename=file.filename or "review-image",
            folder="satthamma-farms/reviews/customer",
        )
    except Exception as exc:
        logging.exception("Customer review image upload failed")
        raise HTTPException(
            status_code=500,
            detail="Failed to upload review image.",
        ) from exc

    url = result.get("secure_url") or result.get("url")

    if not url:
        raise HTTPException(
            status_code=502,
            detail="Cloudinary did not return an image URL.",
        )

    return {
        "ok": True,
        "url": url,
        "kind": "image",
    }

# ---------------- Admin Review Management ----------------

_ALLOWED_REVIEW_STATUSES = {
    "pending",
    "approved",
    "rejected",
}


async def _validate_review_product(product_id: str):
    try:
        product = await db.products.find_one(
            {"_id": ObjectId(product_id)}
        )
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid product id",
        ) from exc

    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found",
        )

    return product


@api.get("/admin/reviews")
async def admin_list_reviews(
    status: Optional[str] = None,
    _admin: dict = Depends(get_admin_user),
):
    query = {}

    if status:
        status = status.strip().lower()

        if status not in _ALLOWED_REVIEW_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Invalid review status",
            )

        query["status"] = status

    docs = await db.reviews.find(query).sort(
        "created_at",
        -1,
    ).to_list(1000)

    return [review_to_out(doc) for doc in docs]


@api.post("/admin/reviews")
async def admin_create_review(
    payload: AdminReviewCreateIn,
    _admin: dict = Depends(get_admin_user),
):
    product_id = (payload.product_id or "").strip()

    await _validate_review_product(product_id)

    customer_name = (payload.customer_name or "").strip()
    review_text = (payload.review_text or "").strip()

    if not customer_name:
        raise HTTPException(
            status_code=400,
            detail="Customer name is required",
        )

    status = (payload.status or "approved").strip().lower()

    if status not in _ALLOWED_REVIEW_STATUSES:
        raise HTTPException(
            status_code=400,
            detail="Invalid review status",
        )

    photo_urls = [
        str(url).strip()
        for url in payload.photo_urls
        if str(url).strip()
    ]

    if len(photo_urls) > 6:
        raise HTTPException(
            status_code=400,
            detail="Maximum 6 photos allowed per review",
        )

    if not review_text and not photo_urls:
        raise HTTPException(
            status_code=400,
            detail="Please provide review text or at least one photo",
        )

    now = datetime.now(timezone.utc).isoformat()

    admin_response = (
        (payload.admin_response or "").strip()
    )

    review_doc = {
        "product_id": product_id,
        "customer_id": None,
        "customer_name": customer_name,
        "rating": int(payload.rating),
        "review_text": review_text,
        "photo_urls": photo_urls,
        "status": status,
        "admin_response": admin_response,
        "admin_response_date": (
            now if admin_response else None
        ),
        "created_at": now,
        "updated_at": now,
        "created_by_admin": True,
    }

    result = await db.reviews.insert_one(review_doc)

    review_doc["_id"] = result.inserted_id

    return {
        "ok": True,
        "review": review_to_out(review_doc),
    }


@api.put("/admin/reviews/{rid}")
async def admin_update_review(
    rid: str,
    payload: AdminReviewUpdateIn,
    _admin: dict = Depends(get_admin_user),
):
    try:
        review_id = ObjectId(rid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid review id",
        ) from exc

    review = await db.reviews.find_one(
        {"_id": review_id}
    )

    if not review:
        raise HTTPException(
            status_code=404,
            detail="Review not found",
        )

    update_data = {}

    if payload.status is not None:
        status = payload.status.strip().lower()

        if status not in _ALLOWED_REVIEW_STATUSES:
            raise HTTPException(
                status_code=400,
                detail="Invalid review status",
            )

        update_data["status"] = status

    if payload.admin_response is not None:
        admin_response = payload.admin_response.strip()

        update_data["admin_response"] = admin_response

        if admin_response:
            update_data["admin_response_date"] = (
                datetime.now(timezone.utc).isoformat()
            )
        else:
            update_data["admin_response_date"] = None

    if not update_data:
        raise HTTPException(
            status_code=400,
            detail="No changes provided",
        )

    update_data["updated_at"] = (
        datetime.now(timezone.utc).isoformat()
    )

    await db.reviews.update_one(
        {"_id": review_id},
        {"$set": update_data},
    )

    updated_review = await db.reviews.find_one(
        {"_id": review_id}
    )

    return {
        "ok": True,
        "review": review_to_out(updated_review),
    }


@api.delete("/admin/reviews/{rid}")
async def admin_delete_review(
    rid: str,
    _admin: dict = Depends(get_admin_user),
):
    try:
        review_id = ObjectId(rid)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="Invalid review id",
        ) from exc

    result = await db.reviews.delete_one(
        {"_id": review_id}
    )

    if result.deleted_count == 0:
        raise HTTPException(
            status_code=404,
            detail="Review not found",
        )

    return {
        "ok": True,
        "message": "Review deleted",
    }

# ---------------- Startup ----------------
@app.on_event("startup")
async def on_startup():
    _init_storage()
    await db.users.create_index("email", unique=True, partialFilterExpression={"email": {"$type": "string", "$gt": ""}})
    await db.users.create_index("phone")
    
    # OTP TTL cleanup: docs auto-purged 15 min after creation
    await db.otp_codes.create_index("created_at")

    # Reviews indexes
    await db.reviews.create_index(
        [("product_id", 1), ("status", 1), ("created_at", -1)]
    )

    await db.review_cooldowns.create_index(
        [("reviewer_token", 1), ("created_at", -1)]
    )

    # One review per customer per product
    await db.reviews.create_index(
        [("product_id", 1), ("customer_id", 1)],
        unique=True,
        partialFilterExpression={
            "customer_id": {"$type": "string"}
        },
    )
    # Seed admin
    admin_email = os.environ.get("ADMIN_EMAIL", "Satthammafarms@gmail.com").lower()
    admin_password = os.environ.get("ADMIN_PASSWORD", "Mahi@1234")
    existing = await db.users.find_one({"email": admin_email})
    if not existing:
        await db.users.insert_one({
            "email": admin_email,
            "name": "Satthamma",
            "phone": "8500812044",
            "password_hash": hash_password(admin_password),
            "role": "admin",
            "created_at": datetime.now(timezone.utc).isoformat(),
        })
    elif not verify_password(admin_password, existing["password_hash"]):
        await db.users.update_one({"email": admin_email}, {"$set": {"password_hash": hash_password(admin_password), "role": "admin"}})
    else:
        await db.users.update_one({"email": admin_email}, {"$set": {"role": "admin"}})

    # Seed default products if none
    count = await db.products.count_documents({})
    if count == 0:
        seed = [
            {"name": "Organic Corn", "category": "grains", "price": 60, "unit": "kg", "description": "Sun-dried, chemical-free corn kernels from our fields.", "image_url": "https://images.unsplash.com/photo-1601543527048-2379e2e6dfe4?auto=format&fit=crop&w=1200&q=80", "stock": 120, "featured": True},
            {"name": "Golden Maize", "category": "grains", "price": 55, "unit": "kg", "description": "Freshly harvested maize, hand-selected for quality.", "image_url": "https://images.unsplash.com/photo-1560493676-04071c5f467b?auto=format&fit=crop&w=1200&q=80", "stock": 150, "featured": True},
            {"name": "Sona Masuri Paddy", "category": "grains", "price": 45, "unit": "kg", "description": "Premium paddy grown without synthetic fertilizers.", "image_url": "https://images.unsplash.com/photo-1586201375761-83865001e31c?auto=format&fit=crop&w=1200&q=80", "stock": 200, "featured": True},
            {"name": "Mango Avakaya Pickle", "category": "pickles", "price": 320, "unit": "500g", "description": "Traditional Telangana style mango pickle, hand-pounded masalas.", "image_url": "https://images.unsplash.com/photo-1613271596363-4fb96ef16eac?auto=format&fit=crop&w=1200&q=80", "stock": 80, "featured": True},
            {"name": "Gongura Pickle", "category": "pickles", "price": 280, "unit": "500g", "description": "Tangy sorrel leaves pickle, a Telugu household favorite.", "image_url": "https://images.pexels.com/photos/11584813/pexels-photo-11584813.jpeg?auto=compress&cs=tinysrgb&w=1200", "stock": 60},
            {"name": "White Sesame Seeds", "category": "seeds", "price": 240, "unit": "kg", "description": "Cold-cleaned sesame seeds, rich in flavour and nutrition.", "image_url": "https://images.unsplash.com/photo-1610725663727-08695a1ac3ff?auto=format&fit=crop&w=1200&q=80", "stock": 90},
            {"name": "Toor Dal (Kandi Pappu)", "category": "pulses", "price": 180, "unit": "kg", "description": "Home-grown toor dal, no polish, no additives.", "image_url": "https://images.unsplash.com/photo-1596797038530-2c107229654b?auto=format&fit=crop&w=1200&q=80", "stock": 140, "featured": True},
            {"name": "Green Moong Dal", "category": "pulses", "price": 160, "unit": "kg", "description": "Whole green gram, protein rich and pesticide-free.", "image_url": "https://images.unsplash.com/photo-1515543237350-b3eea1ec8082?auto=format&fit=crop&w=1200&q=80", "stock": 110},
            {"name": "Organic Cotton (Raw)", "category": "cotton", "price": 90, "unit": "kg", "description": "Rainfed cotton grown without harmful pesticides.", "image_url": "https://images.unsplash.com/photo-1594736797933-d0501ba2fe65?auto=format&fit=crop&w=1200&q=80", "stock": 300},
            {"name": "Chilli Powder (Guntur)", "category": "spices", "price": 380, "unit": "kg", "description": "Sun-dried Guntur chillies, stone-ground in small batches.", "image_url": "https://images.unsplash.com/photo-1716816211590-c15a328a5ff0?auto=format&fit=crop&w=1200&q=80", "stock": 70, "featured": True},
            {"name": "Turmeric Powder", "category": "spices", "price": 300, "unit": "kg", "description": "High-curcumin turmeric from our organic patch.", "image_url": "https://images.unsplash.com/photo-1596040033229-a9821ebd058d?auto=format&fit=crop&w=1200&q=80", "stock": 85},
            {"name": "Gadka (Kodo Millet)", "category": "grains", "price": 130, "unit": "kg", "description": "Ancient millet variety, naturally gluten-free.", "image_url": "https://images.unsplash.com/photo-1586201375761-83865001e31c?auto=format&fit=crop&w=1200&q=80", "stock": 95},
        ]
        for s in seed:
            s["created_at"] = datetime.now(timezone.utc).isoformat()
        await db.products.insert_many(seed)


@app.on_event("startup")
async def ensure_game_claim_indexes():
    await db.game_claims.create_index(
        [
            ("guest_hash", 1),
            ("game", 1),
            ("day_key", 1),
        ],
        unique=True,
        name="unique_daily_game_claim",
    )

app.include_router(api)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()
