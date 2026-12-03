from flask import Flask, request, jsonify
import os
import requests
import tempfile
from Color.main import analyze_color
import re
from collections import defaultdict
from datetime import datetime
from dateutil.relativedelta import relativedelta

from flask import Flask, request, abort, render_template, redirect, url_for, jsonify
from flask_cors import CORS
from dotenv import load_dotenv
import cloudinary
import cloudinary.uploader

from pymongo import MongoClient
from bson import ObjectId
from bson.errors import InvalidId

from linebot.v3 import WebhookHandler
from linebot.v3.exceptions import InvalidSignatureError
from linebot.v3.messaging import (
    Configuration,
    ApiClient,
    MessagingApi,
    ReplyMessageRequest,
    TextMessage,
    QuickReply,
    QuickReplyItem,
    MessageAction
)
from linebot.v3.webhooks import (
    MessageEvent,
    TextMessageContent
)


# =========================
# 基本設定
# =========================

load_dotenv()

cloudinary.config(
    cloud_name=os.environ.get("CLOUDINARY_CLOUD_NAME"),
    api_key=os.environ.get("CLOUDINARY_API_KEY"),
    api_secret=os.environ.get("CLOUDINARY_API_SECRET"),
    secure=True
)

app = Flask(__name__)
CORS(app)


# =========================
# MongoDB 設定
# =========================

MONGO_URI = os.environ.get("MONGO_URI")
MONGO_DB_NAME = os.environ.get("MONGO_DB_NAME", "mzbm")
DEFAULT_USER_ID = os.environ.get("DEFAULT_USER_ID", "demo_user")

if not MONGO_URI:
    raise RuntimeError("請先在 .env 設定 MONGO_URI")

mongo_client = MongoClient(MONGO_URI)
db = mongo_client[MONGO_DB_NAME]

products_collection = db["products"]
shopping_collection = db["shopping_list"]


def init_db():
    """
    MongoDB 不需要像 SQLite 一樣 CREATE TABLE。
    這裡先建立索引，方便之後依照 user_id 查資料。
    """
    products_collection.create_index("user_id")
    products_collection.create_index("expire_date")
    products_collection.create_index("product_type")
    shopping_collection.create_index("user_id")


# =========================
# 共用工具
# =========================

def normalize_product_type(product_type):
    """
    統一產品類型命名。

    因為前端可能傳：
    - makeup
    - cosmetics
    - comestics  錯字版，但先相容

    後端統一存成：
    - cosmetics = 化妝品
    - skincare = 保養品
    """
    if not product_type:
        return "cosmetics"

    if product_type in ["makeup", "cosmetics", "comestics"]:
        return "cosmetics"

    if product_type == "skincare":
        return "skincare"

    return None


def get_product_type_query(product_type):
    """
    給 GET 查詢使用。
    如果前端查 cosmetics / comestics / makeup，
    就把舊資料和新資料都查出來。
    """
    if not product_type:
        return None

    if product_type in ["makeup", "cosmetics", "comestics"]:
        return {"$in": ["makeup", "cosmetics", "comestics"]}

    if product_type == "skincare":
        return "skincare"

    return product_type


def calculate_expire_date(base_date, expire_months):
    base_date_obj = datetime.strptime(base_date, "%Y-%m-%d")
    expire_date_obj = base_date_obj + relativedelta(months=expire_months)
    return expire_date_obj.strftime("%Y-%m-%d")


def build_expire_fields(data):
    """
    支援兩種日期模式：

    1. date_mode = "manufacture"
       使用 manufacture_date + expire_months 計算 expire_date

    2. date_mode = "direct"
       使用者直接填 expire_date
    """
    date_mode = data.get("date_mode")

    manufacture_date = data.get("manufacture_date", "")
    expire_months = data.get("expire_months", "")
    expire_date = data.get("expire_date", "")

    if date_mode == "manufacture":
        if not manufacture_date:
            raise ValueError("manufacture_date 為必填")

        if expire_months in ["", None]:
            raise ValueError("expire_months 為必填")

        expire_months = int(expire_months)
        expire_date = calculate_expire_date(manufacture_date, expire_months)

        return {
            "date_mode": "manufacture",
            "manufacture_date": manufacture_date,
            "expire_months": expire_months,
            "expire_date": expire_date
        }

    elif date_mode == "direct":
        if not expire_date:
            raise ValueError("expire_date 為必填")

        datetime.strptime(expire_date, "%Y-%m-%d")

        return {
            "date_mode": "direct",
            "manufacture_date": "",
            "expire_months": "",
            "expire_date": expire_date
        }

    else:
        raise ValueError("date_mode 只能是 manufacture 或 direct")


def product_to_dict(product):
    """
    MongoDB 的 _id 是 ObjectId，不能直接 jsonify，
    所以轉成字串 id 給前端使用。
    """
    return {
        "id": str(product["_id"]),
        "user_id": product.get("user_id", DEFAULT_USER_ID),
        "product_type": product.get("product_type", "cosmetics"),
        "product_name": product.get("product_name", ""),
        "brand": product.get("brand", ""),
        "category": product.get("category", ""),
        "shade": product.get("shade", ""),
        "color_hex": product.get("color_hex"),
        "image_url": product.get("image_url", ""),
        "date_mode": product.get("date_mode", ""),
        "manufacture_date": product.get("manufacture_date", ""),
        "expire_months": product.get("expire_months", ""),
        "expire_date": product.get("expire_date", ""),
        "created_at": product.get("created_at", ""),
        "updated_at": product.get("updated_at", "")
    }


def shopping_to_dict(item):
    return {
        "id": str(item["_id"]),
        "user_id": item.get("user_id", DEFAULT_USER_ID),
        "item_name": item.get("item_name", ""),
        "brand": item.get("brand", ""),
        "category": item.get("category", ""),
        "source": item.get("source", ""),
        "note": item.get("note", ""),
        "is_bought": item.get("is_bought", False),
        "created_at": item.get("created_at", ""),
        "updated_at": item.get("updated_at", "")
    }


def get_user_id_from_request():
    """
    暫時先支援三種方式：
    1. query string：/api/products?user_id=xxx
    2. JSON body 裡的 user_id
    3. 預設 demo_user
    """
    user_id = request.args.get("user_id")

    if not user_id and request.is_json:
        data = request.get_json(silent=True) or {}
        user_id = data.get("user_id")

    return user_id or DEFAULT_USER_ID

def format_product_list(products):

    grouped_products = {
        "skincare": defaultdict(list),
        "cosmetics": defaultdict(list),
        "other": defaultdict(list)
    }

    type_names = {
        "skincare": "保養品",
        "cosmetics": "化妝品",
        "other": "其他商品"
    }

    # 依商品類型及品牌分組
    for product in products[:10]:

        product_type = normalize_product_type(
            product.get("product_type", "cosmetics")
        )

        if product_type not in grouped_products:
            product_type = "other"

        brand = (
            product.get("brand") or ""
        ).strip() or "未分類品牌"

        grouped_products[product_type][brand].append(product)

    type_sections = []
    index = 1

    # 整理各類型商品的顯示格式
    for product_type, brands in grouped_products.items():

        if not brands:
            continue

        sections = []

        for brand, brand_products in brands.items():

            brand_lines = [f"【{brand}】"]

            for product in brand_products:

                name = product.get("product_name", "未命名產品")
                category = product.get("category", "")
                shade = product.get("shade", "")

                product_text = f"{index}. {name}"

                if category:
                    product_text += f"\n   類別：{category}"

                if shade:
                    product_text += f"\n   色號：{shade}"

                brand_lines.append(product_text)
                index += 1

            sections.append("\n".join(brand_lines))

        type_title = f"━━━━ {type_names[product_type]} ━━━━"

        type_sections.append(
            type_title + "\n\n" + "\n\n".join(sections)
        )

    return "\n\n".join(type_sections)

# =========================
# LINE Bot 設定
# =========================

LINE_CHANNEL_ACCESS_TOKEN = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN")
LINE_CHANNEL_SECRET = os.environ.get("LINE_CHANNEL_SECRET")

configuration = Configuration(access_token=LINE_CHANNEL_ACCESS_TOKEN)
handler = WebhookHandler(LINE_CHANNEL_SECRET)


@app.route("/callback", methods=["POST"])
def callback():
    signature = request.headers.get("X-Line-Signature")
    body = request.get_data(as_text=True)

    app.logger.info("Request body: " + body)

    try:
        handler.handle(body, signature)
    except InvalidSignatureError:
        app.logger.info("Invalid signature. Please check your channel access token/channel secret.")
        abort(400)

    return "OK"


@handler.add(MessageEvent, message=TextMessageContent)
def handle_message(event):
    user_text = event.message.text.strip()
    quick_reply = None

    # 取得傳訊息者的 LINE User ID
    line_user_id = getattr(event.source, "user_id", DEFAULT_USER_ID)

    app.logger.info(f"LINE 收到訊息：{user_text}")
    app.logger.info(f"LINE User ID：{line_user_id}")

    # =========================
    # 1. 我的庫存
    # =========================
    if user_text in ["我的庫存", "查詢產品"]:

        products = list(
            products_collection.find({
                "user_id": line_user_id
            }).sort("created_at", -1)
        )

        if not products:
            reply_text = "目前還沒有產品資料喔！"

        else:
            reply_text = (
                f"💄 我的庫存\n"
                f"共 {len(products)} 筆\n\n"
                + format_product_list(products)
            )

            if len(products) > 10:
                reply_text += (
                    f"\n\n另有 {len(products) - 10} 筆產品，"
                    "可至完整系統查看。"
                )
    
    # =========================
    # 2. 通用產品搜尋
    # 格式：查 + 關鍵字
    # =========================
    elif user_text.startswith("查"):

        keyword = user_text[1:].strip()

        if not keyword:
            reply_text = (
                "請在「查」後面輸入欲搜尋之關鍵字\n"
                "例如：查唇彩"
            )
        else:
            safe_keyword = re.escape(keyword)

            products = list(
                products_collection.find({
                    "user_id": line_user_id,
                    "$or": [
                        {
                            "brand": {
                                "$regex": safe_keyword,
                                "$options": "i"
                            }
                        },
                        {
                            "product_name": {
                                "$regex": safe_keyword,
                                "$options": "i"
                            }
                        },
                        {
                            "category": {
                                "$regex": safe_keyword,
                                "$options": "i"
                            }
                        },
                        {
                            "shade": {
                                "$regex": safe_keyword,
                                "$options": "i"
                            }
                        }
                    ]
                }).sort("created_at", -1)
            )

            if not products:
                reply_text = f"🔍 找不到與「{keyword}」相關的庫存。"

            else:
                reply_text = (
                    f"🔍「{keyword}」搜尋結果\n"
                    f"共找到 {len(products)} 筆\n\n"
                    + format_product_list(products)
                )

                if len(products) > 10:
                    reply_text += f"\n\n另有 {len(products) - 10} 筆結果。"

    # =========================
    # 3. 即將過期
    # =========================
    elif user_text in ["即將過期", "即將過期的產品"]:

        today = datetime.now()
        deadline = today + relativedelta(days=30)

        products = list(
            products_collection.find({
                "user_id": line_user_id,
                "expire_date": {
                    "$gte": today.strftime("%Y-%m-%d"),
                    "$lte": deadline.strftime("%Y-%m-%d")
                }
            }).sort("expire_date", 1)
        )

        if not products:
            reply_text = "✨ 目前 30 天內沒有即將過期的產品。"
        else:
            lines = []

            for index, product in enumerate(products, start=1):
                brand = product.get("brand", "")
                name = product.get("product_name", "")
                expire_date = product.get("expire_date", "")

                lines.append(
                    f"{index}. {brand} {name}｜期限：{expire_date}".strip()
                )

            reply_text = (
                "⚠️ 30 天內即將過期\n\n"
                + "\n\n".join(lines)
            )

    # =========================
    # 4. 我的購物清單
    # =========================
    elif user_text in ["購物清單", "我的購物清單"]:

        items = list(
            shopping_collection.find({
                "user_id": line_user_id,
                "is_bought": False
            }).sort("created_at", -1)
        )

        if not items:
            reply_text = "🛒 目前購物清單是空的。"
        else:
            lines = []

            for index, item in enumerate(items[:10], start=1):
                brand = item.get("brand", "")
                name = item.get("item_name", "未命名商品")
                category = item.get("category", "")
                note = item.get("note", "")

                item_text = f"{index}. {brand} {name}".strip()

                if category:
                    item_text += f"｜{category}"

                if note:
                    item_text += f"\n備註：{note}"

                lines.append(item_text)

            reply_text = (
                "🛒 我的購物清單\n\n"
                + "\n\n".join(lines)
            )

            if len(items) > 10:
                reply_text += f"\n\n另有 {len(items) - 10} 筆，可至完整系統查看。"

    # =========================
    # 使用教學選單
    # =========================
    elif user_text in ["使用教學", "返回教學選單"]:

        reply_text = (
            "📖 GlowKeeper 使用教學\n\n"
            "歡迎使用 GlowKeeper！\n"
            "你想了解哪一部分的功能呢？\n\n"
            "🏠 系統使用教學\n"
            "了解美妝管理系統的操作方式。\n\n"
            "🔍 快速搜尋教學\n"
            "了解如何透過 LINE 快速查詢商品。\n\n"
            "請點選下方按鈕 👇"
        )

        quick_reply = QuickReply(
            items=[
                QuickReplyItem(
                    action=MessageAction(
                        label="🏠 系統使用教學",
                        text="系統使用教學"
                    )
                ),
                QuickReplyItem(
                    action=MessageAction(
                        label="🔍 快速搜尋教學",
                        text="快速搜尋教學"
                    )
                )
            ]
        )

    # =========================
    # 系統使用教學
    # =========================
    elif user_text == "系統使用教學":

        reply_text = (
            "🏠 GlowKeeper 系統使用教學\n\n"
            "❶ 進入系統\n"
            "點擊下方選單的「美妝管理」，"
            "即可進入你的個人數位化妝台。\n\n"
            "❷ 商品管理\n"
            "選擇化妝品或保養品，手動輸入商品資訊，"
            "或透過拍照辨識輔助建檔。\n\n"
            "❸ 效期管理\n"
            "輸入商品製造日期與保存期限，"
            "或直接設定有效期限，掌握商品效期。\n\n"
            "❹ 個人色卡\n"
            "上傳彩妝試色照片，自動擷取代表色，"
            "並與現有商品進行相似色比對，避免重複購買。\n\n"
            "❺ 購物清單\n"
            "記錄預計購買的商品，購物時隨時查看。\n\n"
            "💡 不想開啟網站？\n"
            "也可以直接透過 LINE 快速查詢庫存、"
            "購物清單及即將過期的商品！"
        )

        quick_reply = QuickReply(
            items=[
                QuickReplyItem(
                    action=MessageAction(
                        label="↩️ 返回教學選單",
                        text="返回教學選單"
                    )
                ),
                QuickReplyItem(
                    action=MessageAction(
                        label="🔍 快速搜尋教學",
                        text="快速搜尋教學"
                    )
                )
            ]
        )

    # =========================
    # 快速搜尋教學
    # =========================
    elif user_text == "快速搜尋教學":

        reply_text = (
            "🔍 GlowKeeper 快速搜尋教學\n\n"
            "不必開啟網站，直接在聊天室輸入關鍵字，"
            "即可查詢你的個人庫存！\n\n"
            "【查詢格式】\n"
            "查 + 關鍵字\n\n"
            "【查詢範例】\n"
            "・查MAYBELLINE（品牌）\n"
            "・查粉底液（品名）\n"
            "・查唇彩（類別）\n"
            "・查265（色號）\n"
            "・查M（部分關鍵字）\n\n"
            "搜尋結果將依保養品、化妝品及品牌分類呈現。\n\n"
            "【其他快速指令】\n"
            "・我的庫存\n"
            "・即將過期\n"
            "・我的購物清單\n\n"
            "💡 小提醒\n"
            "不必輸入完整商品名稱，英文也不區分大小寫，"
            "讓你在購物時快速確認是否已有相同商品！"
        )

        quick_reply = QuickReply(
            items=[
                QuickReplyItem(
                    action=MessageAction(
                        label="↩️ 返回教學選單",
                        text="返回教學選單"
                    )
                ),
                QuickReplyItem(
                    action=MessageAction(
                        label="🏠 系統使用教學",
                        text="系統使用教學"
                    )
                )
            ]
        )

    # =========================
    # 5. 其他訊息：使用說明
    # =========================
    else:
        reply_text = (
            "🥸💅GlowKeeper 快速查詢\n\n"
            "可以直接輸入：\n"
            "「我的庫存」\n"
            "「查 + 品牌／品名／分類／色號」\n\n"
            "也可以利用下方選單查詢\n"
            "即將過期產品與購物清單。"
        )

    # =========================
    # 回覆 LINE
    # =========================
    with ApiClient(configuration) as api_client:
        line_bot_api = MessagingApi(api_client)

        line_bot_api.reply_message_with_http_info(
            ReplyMessageRequest(
                reply_token=event.reply_token,
                messages=[
                    TextMessage(
                        text=reply_text,
                        quick_reply=quick_reply
                    )
                ]
            )
        )


# =========================
# 人看的網頁版：給你自己測試用
# =========================

@app.route("/")
def home():
    return redirect(url_for("products"))


@app.route("/products")
def products():
    user_id = request.args.get("user_id", DEFAULT_USER_ID)

    products = list(
        products_collection
        .find({"user_id": user_id})
        .sort("_id", -1)
    )

    products = [product_to_dict(product) for product in products]

    return render_template("products.html", products=products)


@app.route("/products/new", methods=["GET", "POST"])
def new_product():
    if request.method == "POST":
        user_id = request.form.get("user_id", DEFAULT_USER_ID)
        product_type = normalize_product_type(request.form.get("product_type", "cosmetics"))
        product_name = request.form.get("product_name")
        brand = request.form.get("brand", "")
        category = request.form.get("category", "")
        shade = request.form.get("shade", "")
        image_url = request.form.get("image_url", "")
        date_mode = request.form.get("date_mode")

        if product_type is None:
            return "product_type 只能是 cosmetics 或 skincare", 400

        data = {
            "date_mode": date_mode,
            "manufacture_date": request.form.get("manufacture_date", ""),
            "expire_months": request.form.get("expire_months", ""),
            "expire_date": request.form.get("expire_date", "")
        }

        if not product_name:
            return "product_name 為必填", 400

        try:
            expire_fields = build_expire_fields(data)
        except ValueError as e:
            return str(e), 400

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        product = {
            "user_id": user_id,
            "product_type": product_type,
            "product_name": product_name,
            "brand": brand,
            "category": category,
            "shade": shade,
            "image_url": image_url,
            "date_mode": expire_fields["date_mode"],
            "manufacture_date": expire_fields["manufacture_date"],
            "expire_months": expire_fields["expire_months"],
            "expire_date": expire_fields["expire_date"],
            "created_at": now,
            "updated_at": now
        }

        products_collection.insert_one(product)

        return redirect(url_for("products", user_id=user_id))

    return render_template("new_products.html")


@app.route("/products/delete/<product_id>", methods=["POST"])
def delete_product(product_id):
    try:
        object_id = ObjectId(product_id)
    except InvalidId:
        return "產品 ID 格式錯誤", 400

    products_collection.delete_one({"_id": object_id})

    return redirect(url_for("products"))


# =========================
# 給組員網站串接用的 API
# =========================

@app.route("/api/upload-image", methods=["POST"])
def upload_image_api():
    if "image" not in request.files:
        return jsonify({
            "error": "請上傳圖片，欄位名稱必須是 image"
        }), 400

    image = request.files["image"]

    if image.filename == "":
        return jsonify({
            "error": "沒有選擇圖片"
        }), 400

    try:
        result = cloudinary.uploader.upload(
            image,
            folder="mybeautystudio/products"
        )

        image_url = result.get("secure_url")

        return jsonify({
            "message": "圖片上傳成功",
            "image_url": image_url
        }), 201

    except Exception as e:
        return jsonify({
            "error": "圖片上傳失敗",
            "detail": str(e)
        }), 500

@app.route("/api/products", methods=["GET"])
def get_products_api():
    user_id = request.args.get("user_id", DEFAULT_USER_ID)
    product_type = request.args.get("product_type")

    query = {
        "user_id": user_id
    }

    product_type_query = get_product_type_query(product_type)

    if product_type_query:
        query["product_type"] = product_type_query

    products = list(products_collection.find(query).sort("created_at", -1))

    return jsonify([product_to_dict(product) for product in products])


@app.route("/api/products", methods=["POST"])
def add_product_api():
    data = request.get_json()

    if data is None:
        return jsonify({"error": "請傳送 JSON 格式資料"}), 400

    user_id = data.get("user_id", DEFAULT_USER_ID)
    product_type = normalize_product_type(data.get("product_type", "cosmetics"))
    product_name = data.get("product_name")
    brand = data.get("brand", "")
    category = data.get("category", "")
    shade = data.get("shade", "")
    color_hex = data.get("color_hex")
    image_url = data.get("image_url", "")

    if product_type is None:
        return jsonify({"error": "product_type 只能是 cosmetics 或 skincare"}), 400

    if not product_name:
        return jsonify({"error": "product_name 為必填"}), 400

    try:
        expire_fields = build_expire_fields(data)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    product = {
        "user_id": user_id,
        "product_type": product_type,
        "product_name": product_name,
        "brand": brand,
        "category": category,
        "shade": shade,
        "color_hex": color_hex,
        "image_url": image_url,
        "date_mode": expire_fields["date_mode"],
        "manufacture_date": expire_fields["manufacture_date"],
        "expire_months": expire_fields["expire_months"],
        "expire_date": expire_fields["expire_date"],
        "created_at": now,
        "updated_at": now
    }

    result = products_collection.insert_one(product)
    product["_id"] = result.inserted_id

    return jsonify({
        "message": "新增成功",
        "product": product_to_dict(product)
    }), 201


@app.route("/api/products/<product_id>", methods=["PATCH"])
def api_update_product(product_id):
    try:
        object_id = ObjectId(product_id)
    except InvalidId:
        return jsonify({"error": "產品 ID 格式錯誤"}), 400

    data = request.get_json()

    if data is None:
        return jsonify({"error": "請傳送 JSON 格式資料"}), 400

    old_product = products_collection.find_one({"_id": object_id})

    if old_product is None:
        return jsonify({"error": "找不到這筆產品"}), 404

    update_data = {}

    allowed_fields = [
        "product_type",
        "product_name",
        "brand",
        "category",
        "shade",
        "color_hex",
        "image_url",
        "date_mode",
        "manufacture_date",
        "expire_months",
        "expire_date"
    ]

    for field in allowed_fields:
        if field in data:
            update_data[field] = data.get(field)

    if "product_type" in update_data:
        normalized_type = normalize_product_type(update_data["product_type"])

        if normalized_type is None:
            return jsonify({"error": "product_type 只能是 cosmetics 或 skincare"}), 400

        update_data["product_type"] = normalized_type

    date_related_fields = {
        "date_mode",
        "manufacture_date",
        "expire_months",
        "expire_date"
    }

    if date_related_fields.intersection(data.keys()):
        merged_data = {
            "date_mode": old_product.get("date_mode", ""),
            "manufacture_date": old_product.get("manufacture_date", ""),
            "expire_months": old_product.get("expire_months", ""),
            "expire_date": old_product.get("expire_date", "")
        }

        merged_data.update(data)

        try:
            expire_fields = build_expire_fields(merged_data)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400

        update_data.update(expire_fields)

    if not update_data:
        return jsonify({"error": "沒有可更新的欄位"}), 400

    update_data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    result = products_collection.update_one(
        {"_id": object_id},
        {"$set": update_data}
    )

    if result.matched_count == 0:
        return jsonify({"error": "找不到這筆產品"}), 404

    updated_product = products_collection.find_one({"_id": object_id})

    return jsonify({
        "message": "更新成功",
        "product": product_to_dict(updated_product)
    })


@app.route("/api/products/<product_id>", methods=["DELETE"])
def api_delete_product(product_id):
    try:
        object_id = ObjectId(product_id)
    except InvalidId:
        return jsonify({"error": "產品 ID 格式錯誤"}), 400

    result = products_collection.delete_one({
        "_id": object_id
    })

    if result.deleted_count == 0:
        return jsonify({"error": "找不到這筆產品"}), 404

    return jsonify({
        "message": "刪除成功",
        "deleted_id": product_id
    })


# ============================================================
# 購物清單 API
# ============================================================

@app.route("/api/shopping-list", methods=["GET"])
def get_shopping_list_api():
    user_id = request.args.get("user_id", DEFAULT_USER_ID)

    items = list(shopping_collection.find({
        "user_id": user_id
    }).sort("created_at", -1))

    return jsonify([shopping_to_dict(item) for item in items])


@app.route("/api/shopping-list", methods=["POST"])
def add_shopping_item_api():
    data = request.get_json()

    if data is None:
        return jsonify({"error": "請傳送 JSON 格式資料"}), 400

    user_id = data.get("user_id", DEFAULT_USER_ID)
    item_name = data.get("item_name")
    brand = data.get("brand", "")
    category = data.get("category", "")
    source = data.get("source", "")
    note = data.get("note", "")

    if not item_name:
        return jsonify({"error": "item_name 為必填"}), 400

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    item = {
        "user_id": user_id,
        "item_name": item_name,
        "brand": brand,
        "category": category,
        "source": source,
        "note": note,
        "is_bought": False,
        "created_at": now,
        "updated_at": now
    }

    result = shopping_collection.insert_one(item)
    item["_id"] = result.inserted_id

    return jsonify({
        "message": "新增成功",
        "item": shopping_to_dict(item)
    }), 201


@app.route("/api/shopping-list/<item_id>", methods=["PATCH"])
def update_shopping_item_api(item_id):
    data = request.get_json()

    if data is None:
        return jsonify({"error": "請傳送 JSON 格式資料"}), 400

    try:
        object_id = ObjectId(item_id)
    except InvalidId:
        return jsonify({"error": "無效的 item id"}), 400

    allowed_fields = [
        "item_name",
        "brand",
        "category",
        "source",
        "note",
        "is_bought"
    ]

    update_data = {}

    for field in allowed_fields:
        if field in data:
            update_data[field] = data[field]

    if not update_data:
        return jsonify({"error": "沒有可更新的欄位"}), 400

    update_data["updated_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    result = shopping_collection.update_one(
        {"_id": object_id},
        {"$set": update_data}
    )

    if result.matched_count == 0:
        return jsonify({"error": "找不到此購物清單項目"}), 404

    updated_item = shopping_collection.find_one({"_id": object_id})

    return jsonify({
        "message": "更新成功",
        "item": shopping_to_dict(updated_item)
    })


@app.route("/api/shopping-list/<item_id>", methods=["DELETE"])
def delete_shopping_item_api(item_id):
    try:
        object_id = ObjectId(item_id)
    except InvalidId:
        return jsonify({"error": "無效的 item id"}), 400

    result = shopping_collection.delete_one({
        "_id": object_id
    })

    if result.deleted_count == 0:
        return jsonify({"error": "找不到此購物清單項目"}), 404

    return jsonify({
        "message": "刪除成功"
    })

@app.route("/api/analyze-color", methods=["POST"])
def api_analyze_color():
    temp_path = None

    try:
        # ====================================================
        # 1. 檢查圖片
        # ====================================================

        if "image" not in request.files:
            return jsonify({
                "success": False,
                "error": "缺少 image 圖片"
            }), 400

        image = request.files["image"]

        if image.filename == "":
            return jsonify({
                "success": False,
                "error": "未選擇圖片"
            }), 400

        # ====================================================
        # 2. 取得 category
        # ====================================================

        category = request.form.get(
            "category",
            ""
        ).strip().lower()

        if category not in [
            "lipstick",
            "blush"
        ]:
            return jsonify({
                "success": False,
                "error": "category 目前只支援 lipstick 或 blush"
            }), 400

        # ====================================================
        # 3. 取得目前使用者 user_id
        # ====================================================

        user_id = request.form.get(
            "user_id",
            ""
        ).strip()

        if not user_id:
            return jsonify({
                "success": False,
                "error": "缺少 user_id"
            }), 400

        # ====================================================
        # 4. 查詢該使用者自己的產品
        # ====================================================

        products = list(
            products_collection.find({
                "user_id": user_id,
                "color_hex": {
                    "$nin": [
                        None,
                        ""
                    ]
                }
            })
        )

        # ====================================================
        # 5. 整理成 Color 模組需要的格式
        # ====================================================

        product_data = []

        for product in products:

            product_data.append({
                "product_id": str(
                    product["_id"]
                ),
                "brand": product.get(
                    "brand",
                    ""
                ),
                "product_name": product.get(
                    "product_name",
                    ""
                ),
                "shade": product.get(
                    "shade",
                    ""
                ),
                "image_url": product.get(
                    "image_url",
                    ""
                ),
                "category": product.get(
                    "category",
                    ""
                ),
                "color_hex": product.get(
                    "color_hex",
                    ""
                )
            })

        # ====================================================
        # 6. 暫存圖片
        # ====================================================

        suffix = os.path.splitext(
            image.filename
        )[1]

        if not suffix:
            suffix = ".jpg"

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix
        ) as temp_file:

            image.save(
                temp_file.name
            )

            temp_path = (
                temp_file.name
            )

        # ====================================================
        # 7. 色彩分析 + MongoDB 相似色搜尋
        # ====================================================

        result = analyze_color(
            image_path=temp_path,
            category=category,
            product_data=product_data
        )

        return jsonify(
            result
        ), 200

    except Exception as e:

        app.logger.exception(
            "Color analysis failed"
        )

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

    finally:

        if (
            temp_path
            and os.path.exists(
                temp_path
            )
        ):
            os.remove(
                temp_path
            )

@app.route("/api/analyze-product", methods=["POST"])
def api_analyze_product():
    try:
        # ====================================================
        # 1. 取得 0050 OCR API 網址
        # ====================================================

        ocr_api_url = os.getenv("OCR_API_URL")

        if not ocr_api_url:
            return jsonify({
                "success": False,
                "error": "OCR_API_URL 尚未設定"
            }), 500

        # ====================================================
        # 2. 接收前端圖片
        # ====================================================

        front_image = request.files.get("front_image")
        label_image = request.files.get("label_image")

        # 至少要有一張圖片
        if not front_image and not label_image:
            return jsonify({
                "success": False,
                "error": "front_image 或 label_image 至少要提供一張"
            }), 400

        # ====================================================
        # 3. 準備轉送給 0050 的圖片
        # ====================================================

        files = {}

        if front_image and front_image.filename:
            files["front_image"] = (
                front_image.filename,
                front_image.stream,
                front_image.content_type
            )

        if label_image and label_image.filename:
            files["label_image"] = (
                label_image.filename,
                label_image.stream,
                label_image.content_type
            )

        # ====================================================
        # 4. Render → 0050 OCR API
        # ====================================================

        response = requests.post(
            f"{ocr_api_url}/analyze-product",
            files=files,
            timeout=120
        )

        # ====================================================
        # 5. 解析 0050 回傳結果
        # ====================================================

        try:
            result = response.json()

        except ValueError:
            return jsonify({
                "success": False,
                "error": "0050 OCR API 回傳格式不是 JSON"
            }), 502

        # ====================================================
        # 6. OCR API 本身有錯誤
        # ====================================================

        if not response.ok:
            return jsonify({
                "success": False,
                "error": "0050 OCR API 執行失敗",
                "ocr_response": result
            }), response.status_code

        # ====================================================
        # 7. 原封不動回傳給前端
        # ====================================================

        return jsonify(result), 200

    except requests.exceptions.Timeout:

        return jsonify({
            "success": False,
            "error": "OCR 辨識逾時"
        }), 504

    except requests.exceptions.ConnectionError:

        return jsonify({
            "success": False,
            "error": "目前無法連線至 0050 OCR Server"
        }), 503

    except Exception as e:

        app.logger.exception(
            "OCR API proxy failed"
        )

        return jsonify({
            "success": False,
            "error": str(e)
        }), 500

if __name__ == "__main__":
    init_db()
    app.run(debug=True)
