# راهنمای ساده Email Sender

این ربات برای فرستادن ایمیل از داخل تلگرام است.

**قانون مهم:** فقط به کسانی ایمیل بفرستید که خودشان قبول کرده‌اند. از ربات برای اسپم استفاده نکنید.

## ۱. راه‌اندازی ربات در Railway

1. وارد [GitHub](https://github.com/SH-Support/Email-Sender) شوید و روی **Fork** بزنید.
2. وارد [Railway](https://railway.com) شوید و با GitHub وارد شوید.
3. پروژه را از مخزن خودتان بسازید.
4. دو سرویس **PostgreSQL** و **Redis** را اضافه کنید.
5. در بخش **Variables** ربات، این موارد را وارد کنید:

| نام | چه چیزی وارد کنم؟ |
|---|---|
| `BOT_TOKEN` | توکن ربات از BotFather |
| `OWNER_TELEGRAM_ID` | آیدی عددی تلگرام خودتان |
| `DATABASE_URL` | آدرس PostgreSQL |
| `REDIS_URL` | آدرس Redis |
| `ENCRYPTION_KEY` | کلید رمزنگاری که دستور پایین می‌سازد |
| `APP_TIMEZONE` | برای ایران: `Asia/Tehran` |
| `DEFAULT_MAX_PER_HOUR` | سقف ارسال ساعتی؛ پیشنهاد: `50` |
| `DEFAULT_MAX_PER_DAY` | سقف ارسال روزانه؛ پیشنهاد: `300` |
| `MAX_RECIPIENTS_PER_CAMPAIGN` | سقف گیرنده هر کمپین؛ پیشنهاد: `500` |
| `PUBLIC_BASE_URL` | آدرس HTTPS سرویس Web که در مرحله ۷ می‌سازید |

برای ساختن `ENCRYPTION_KEY` این دستور را در ترمینال اجرا کنید و خروجی را در Railway بگذارید:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

6. برای سرویس اصلی ربات، دستور اجرا را این بگذارید:

```bash
python -m app.runner
```

7. یک سرویس دیگر از همین پروژه بسازید. دستور اجرای آن:

```bash
uvicorn app.api:app --host 0.0.0.0 --port $PORT
```

در سرویس دوم به **Settings → Networking → Generate Domain** بروید و دامنه HTTPS بسازید. آدرس آن را در `PUBLIC_BASE_URL` قرار دهید.

8. وقتی Deploy تمام شد، ربات را در تلگرام باز کنید و `/start` بزنید.

**نکته:** Railway باید به PostgreSQL و Redis وصل باشد. اگر آدرس اتصال را نمی‌دانید، از بخش Variables همان سرویس دیتابیس کپی کنید.

---

## ۲. وصل کردن Gmail به ربات

برای هر Gmail که می‌خواهید با آن ایمیل بفرستید، این کارها را انجام دهید.

### قدم اول: ساخت اسکریپت

1. با همان Gmail وارد [Google Apps Script](https://script.google.com) شوید.
2. روی **New project** بزنید.
3. کد داخل `Code.gs` را پاک کنید.
4. کد زیر را کامل جای آن بگذارید:

```javascript
const SECRET_KEY = "یک-رمز-تصادفی-طولانی-اینجا-بگذارید";

function reply(data) {
  return ContentService
    .createTextOutput(JSON.stringify(data))
    .setMimeType(ContentService.MimeType.JSON);
}

function doGet() {
  return reply({ success: true, status: "online" });
}

function doPost(e) {
  try {
    const data = JSON.parse(e.postData.contents);

    if (data.key !== SECRET_KEY) {
      return reply({ success: false, error: "Wrong secret" });
    }

    const to = String(data.to || "").trim();
    const subject = String(data.subject || "").trim();
    const body = String(data.body || "");

    if (!to || !subject || !body.trim()) {
      return reply({ success: false, error: "Missing information" });
    }

    GmailApp.sendEmail(to, subject, body);
    return reply({ success: true });
  } catch (error) {
    return reply({ success: false, error: String(error) });
  }
}
```

به‌جای متن داخل `SECRET_KEY` یک رمز تصادفی طولانی بگذارید. این رمز را نگه دارید؛ بعداً در ربات لازم می‌شود.

### قدم دوم: انتشار اسکریپت

1. روی **Deploy** بزنید.
2. **New deployment** را انتخاب کنید.
3. نوع را **Web app** بگذارید.
4. گزینه **Execute as** را روی **Me** بگذارید.
5. گزینه **Who has access** را روی **Anyone** بگذارید.
6. روی **Deploy** بزنید.
7. اجازه دسترسی Google را تأیید کنید.
8. لینک ساخته‌شده را کپی کنید؛ لینک باید به `/exec` ختم شود.

### قدم سوم: وصل کردن به ربات

1. در ربات وارد **حساب‌های ایمیل** شوید.
2. **افزودن Gmail (Apps Script)** را بزنید.
3. آدرس Gmail خودتان را بفرستید.
4. لینک اسکریپت را بفرستید.
5. رمز `SECRET_KEY` را بفرستید.
6. ربات یک ایمیل آزمایشی می‌فرستد. اگر موفق باشد، حساب اضافه می‌شود.

### اضافه کردن Gmail بعدی

برای هر Gmail جدید، همین سه قدم را با همان حساب تکرار کنید. هر Gmail اسکریپت و لینک مخصوص خودش را لازم دارد.

---

## چند نکته کوتاه

- این روش فعلاً ایمیل ساده متنی می‌فرستد، نه ایمیل HTML.
- گوگل برای تعداد ایمیل‌ها محدودیت دارد؛ تنظیمات ربات این محدودیت را بیشتر نمی‌کند.
- تضمینی نیست ایمیل حتماً وارد Inbox شود.
- رمزها و توکن‌ها را در GitHub یا جای عمومی قرار ندهید.
- برای لغو عضویت گیرندگان احترام قائل شوید.

## اجرای آزمایشی روی کامپیوتر

```bash
pip install -e '.[dev]'
pytest -q
```


---

## ۳. بخش Telegram Reporter

از منوی اصلی ربات، گزینه **Telegram Reporter** را باز کنید.

1. آیدی یا لینک عمومی هدف را وارد کنید.
2. نوع تخلف را بنویسید.
3. تعداد رخدادهای مستند را وارد کنید.
4. شرح اتفاق و مدارک را ثبت کنید.
5. پرونده در دیتابیس ذخیره می‌شود و از گزینه «پرونده‌های ثبت‌شده» قابل مشاهده است.

**توجه:** عدد واردشده تعداد رخدادهای مستند است، نه تعداد ارسال گزارش. این بخش گزارش انبوه یا خودکار ارسال نمی‌کند؛ فقط مستندات را برای بررسی و پیگیری از مسیر رسمی تلگرام نگه می‌دارد.
