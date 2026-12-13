from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse
from sqlalchemy import select

from app.database.models import Recipient
from app.database.session import SessionLocal

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


@app.get("/health", response_class=PlainTextResponse)
async def health() -> str:
    return "ok"


@app.get("/unsubscribe/{token}", response_class=HTMLResponse)
async def unsubscribe_page(token: str) -> HTMLResponse:
    async with SessionLocal() as session:
        recipient = await session.scalar(select(Recipient).where(Recipient.unsubscribe_token == token))
    if recipient is None:
        return HTMLResponse("<h2>این لینک معتبر نیست.</h2>", status_code=404)
    if recipient.unsubscribed:
        return HTMLResponse("<h2>لغو عضویت قبلاً ثبت شده است.</h2>")
    return HTMLResponse(
        '<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">'
        '<title>لغو عضویت</title><body style="font-family:sans-serif;max-width:560px;margin:12vh auto;padding:24px">'
        '<h2>لغو دریافت ایمیل</h2><p>برای تأیید لغو عضویت، دکمه زیر را انتخاب کنید.</p>'
        f'<form method="post" action="/unsubscribe/{token}">'
        '<button type="submit" name="confirm" value="1" style="padding:12px 22px">لغو عضویت</button>'
        '</form></body></html>'
    )


@app.post("/unsubscribe/{token}", response_class=HTMLResponse)
async def unsubscribe_action(token: str, request: Request) -> HTMLResponse:
    body = (await request.body()).decode("utf-8", errors="ignore")
    if "List-Unsubscribe=One-Click" not in body and "confirm=1" not in body:
        return HTMLResponse("<h2>درخواست نامعتبر است.</h2>", status_code=400)
    async with SessionLocal() as session:
        recipient = await session.scalar(select(Recipient).where(Recipient.unsubscribe_token == token))
        if recipient is None:
            return HTMLResponse("<h2>این لینک معتبر نیست.</h2>", status_code=404)
        recipient.unsubscribed = True
        await session.commit()
    return HTMLResponse("<h2>لغو عضویت با موفقیت ثبت شد.</h2>")
