# وكيل متجر واتساب الذكي (Autonomous WhatsApp AI Agent for E-Commerce)

وكيل ذكي بيرد على عملاء المتجر على واتساب بالعربي والإنجليزي، وبيبحث في المنتجات، ويدير سلة المشتريات، ويثبّت الطلبات ويتابعها ويلغيها، **كل ده باستدعاء أدوات الـ backend الحقيقية فقط (Zero Hallucination)**. وبيقدر ينفذ **أكتر من أداة في رسالة واحدة** (Multi-Tool Calling).

**التقنيات:** FastAPI + SQLite + Gemini 3 (`google-genai`, API `v1beta`) + Neonize.

## المعمارية

```
WhatsApp (neonize)  ->  Agent (Gemini)  ->  Tools (10 functions)  ->  Backend (FastAPI + SQLite)
     bot.py              agent.py              tools.py                 backend/main.py
```

- **عزل الجلسات:** كل رقم هاتف له جلسة Gemini خاصة به في `sessions_customer[phone]`، وسلة خاصة به. الرقم بيتفرض على أدوات السلة داخل `agent.py`، فمستحيل الموديل يتعامل مع سلة عميل تاني.
- **حماية الطلبات:** العميل مش هيقدر يتابع أو يلغي أوردر غير بتاعه.
- **Multi-Tool:** الـ automatic function calling في الـ SDK بينفذ كل الأدوات المطلوبة (بحث ← إضافة للسلة ← checkout) في دورة واحدة ويرجّع رد موحّد.

## هيكل المشروع

```
ecommerce-whatsapp-agent/
├── backend/            # FastAPI store server (main.py, models.py, schemas.py, database.py, seed_data.py)
├── tools.py            # the 10 tools (Type Hints + Docstrings)
├── agent.py            # Gemini brain + isolated sessions
├── bot.py              # live WhatsApp bot (neonize, QR code)
├── chat_simulate.py    # terminal simulator (no phone needed)
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

> **تعديل على الـ backend الأصلي:** أضفنا عمود `shipping_address` في جدول `orders` (و`CheckoutRequest`/`OrderResponse`) عشان عنوان الشحن يتخزن مع الطلب. فيه migration تلقائي: لو عندك `ecommerce.db` قديمة، العمود بيتضاف لوحده عند تشغيل السيرفر.

## التثبيت (خطوة بخطوة)

يفضل **Python 3.12** (أو 3.11). لو استخدمت 3.14 وفشل تثبيت مكتبة، استخدم 3.12.

```bash
# 1) clone and enter the project
git clone <your-repo-url>
cd ecommerce-whatsapp-agent

# 2) virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

# 3) install dependencies
pip install -r requirements.txt

# 4) environment variables
copy .env.example .env      # Windows   (Linux/macOS: cp .env.example .env)
# then open .env and put your GEMINI_API_KEY
```

مفتاح Gemini من: https://aistudio.google.com/apikey

## التشغيل

افتح **3 تيرمينالات** (كلها بعد تفعيل الـ venv):

**1) الـ backend** (لازم يفضل شغال):
```bash
cd backend
python seed_data.py            # first time only: creates ecommerce.db with categories + products
uvicorn main:app --reload --port 8000
```
تأكد إنه شغال: http://127.0.0.1:8000/docs

**2) المحاكي (للتجربة من غير موبايل، جرّب ده الأول):**
```bash
python chat_simulate.py
```
- بيعرض كل tool call بلون خافت عشان تشوف الـ pipeline.
- `/phone 2010...` بتبدّل لعميل تاني (تجربة عزل الجلسات)، `/reset` تمسح ذاكرة المحادثة، `/exit` خروج، و`--quiet` تخفي الـ tool calls.

**3) بوت واتساب الحقيقي:**
```bash
python bot.py
```
هيظهر **QR Code** في التيرمينال: من الموبايل افتح واتساب ← الأجهزة المرتبطة (Linked devices) ← ربط جهاز، وامسحه. الجلسة بتتحفظ في `neonize_session.sqlite3` فمش هتمسح تاني. ابعت رسالة من رقم تاني للرقم المربوط وجرّب. (يفضل رقم تجربة مش الرقم الأساسي.)

## الأدوات العشر

| # | الأداة | الـ Endpoint |
|---|---|---|
| 01 | `list_categories()` | `GET /categories` |
| 02 | `search_products(keyword, category_id, in_stock_only)` | `GET /products` |
| 03 | `get_product_details(product_id)` | `GET /products/{id}` |
| 04 | `get_customer_cart(customer_name)` | `GET /cart/{name}` |
| 05 | `add_item_to_cart(customer_name, product_id, quantity)` | `POST /cart/items` |
| 06 | `remove_cart_item(item_id)` | `DELETE /cart/items/{id}` |
| 07 | `clear_customer_cart(customer_name)` | `DELETE /cart/{name}` |
| 08 | `checkout_cart(customer_name, shipping_address)` | `POST /orders/checkout` |
| 09 | `track_order(order_id)` | `GET /orders/{id}` |
| 10 | `cancel_order(order_id)` | `PUT /orders/{id}/cancel` |

كل أداة بترجّع dict دايماً؛ وفي حالة الفشل فيه مفتاح `error` بدل ما يحصل exception، فالموديل يقرأ الخطأ ويتصرف.

## أمثلة للتجربة

رسالة مركبة (Multi-Tool):
> مساء الخير، شوفلي الكيبورد الميكانيكال والماوس الجيمينج متاحين ولا لأ؟ وضيفلي واحد من كل نوع للسلة، واعملي تشيك أوت لعنواني في القاهرة - المعادي.

حالات حرجة جرّبها:
- منتج مخزونه صفر: `عايز Bluetooth speaker` (المخزون 0 في بيانات الـ seed).
- كمية أكبر من المتاح: `عايز 10 Gaming Monitor` (المتاح 4).
- checkout والسلة فاضية، أو checkout من غير عنوان (الوكيل بيسأل عن العنوان).
- إلغاء أوردر والتأكد إن المخزون رجع: `/docs` ← `GET /products/1`.
- English: `Do you have noise cancelling headphones? Add one and track order 1`.

## سيناريو الفيديو (3 إلى 5 دقايق)

1. **(0:00)** اعرض الهيكل بسرعة وشغّل `uvicorn main:app` وافتح `/docs`.
2. **(0:40)** افتح `GET /products` وبيّن مخزون الكيبورد (12) والماوس (25).
3. **(1:00)** شغّل `python bot.py` وامسح الـ QR.
4. **(1:40)** ابعت الرسالة المركبة من رقم تاني، واعرض الـ tool calls في التيرمينال والرد الموحد.
5. **(3:00)** حدّث `GET /products` (المخزون نزل) و`GET /orders` (الأوردر الجديد بعنوانه).
6. **(3:40)** ابعت `الغي الطلب رقم ...` وبيّن رجوع المخزون.
7. **(4:20)** ابعت رسالة بالإنجليزي، وبعدها رقم عميل تاني يوضح إن سلته منفصلة.

## رفع المشروع على GitHub

```bash
git init
git add .
git status          # make sure .env and *.db are NOT listed
git commit -m "WhatsApp e-commerce AI agent"
git branch -M main
git remote add origin <your-repo-url>
git push -u origin main
```

## مشاكل شائعة

| المشكلة | الحل |
|---|---|
| `Backend is unreachable` | تأكد إن `uvicorn` شغال وإن `BACKEND_URL` صح في `.env`. |
| `GEMINI_API_KEY is missing` | أنشئ `.env` من `.env.example` وحط المفتاح. |
| خطأ 429 أو 503 من Gemini | الكود بيعيد المحاولة تلقائياً؛ لو استمر استنى شوية أو غيّر `GEMINI_MODEL`. |
| QR مش بيظهر أو الجلسة بايظة | امسح `neonize_session.sqlite3` وشغّل `python bot.py` من جديد. |
| فشل `pip install` على Python 3.14 | استخدم Python 3.12 في venv. |
| البوت مش بيرد | تأكد إنك بتبعت من رقم **تاني** للرقم المربوط (رسائلك لنفسك بتتجاهل)، وإنه محادثة فردية مش جروب. |
