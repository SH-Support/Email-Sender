from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
import httpx
import aiosmtplib


@dataclass(frozen=True)
class SMTPSettings:
    host: str
    port: int
    username: str
    password: str
    use_starttls: bool = True
    use_ssl: bool = False


async def send_message(
    config: SMTPSettings,
    *,
    sender_email: str,
    sender_name: str,
    recipient_email: str,
    subject: str,
    text_body: str,
    html_body: str | None = None,
    unsubscribe_url: str,
    timeout: float = 25.0,
) -> str:
    if not unsubscribe_url.startswith("https://"):
        raise ValueError("A public HTTPS unsubscribe URL is required before campaign delivery.")
    message = EmailMessage()
    message["From"] = formataddr((sender_name, sender_email))
    message["To"] = recipient_email
    message["Subject"] = subject
    message["Message-ID"] = make_msgid()
    message["List-Unsubscribe"] = f"<{unsubscribe_url}>"
    message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    message.set_content(f"{text_body}\n\nلغو عضویت: {unsubscribe_url}")
    if html_body:
        safe_url = unsubscribe_url.replace("&", "&amp;").replace('"', "&quot;")
        message.add_alternative(html_body + f'<hr><p><a href="{safe_url}">لغو عضویت</a></p>', subtype="html")
    await aiosmtplib.send(
        message, hostname=config.host, port=config.port, username=config.username,
        password=config.password, start_tls=config.use_starttls, use_tls=config.use_ssl,
        timeout=timeout,
    )
    return message["Message-ID"]


async def send_via_apps_script(
    *,
    script_url: str,
    secret: str,
    recipient_email: str,
    subject: str,
    text_body: str,
    unsubscribe_url: str,
    timeout: float = 35.0,
) -> str:
    if not unsubscribe_url.startswith("https://"):
        raise ValueError("A public HTTPS unsubscribe URL is required before campaign delivery.")
    body = f"{text_body}\n\nلغو عضویت: {unsubscribe_url}"
    payload = {"key": secret, "to": recipient_email, "subject": subject, "body": body}
    async with httpx.AsyncClient(follow_redirects=True, timeout=timeout) as client:
        response = await client.post(script_url, json=payload)
        response.raise_for_status()
        try:
            result = response.json()
        except ValueError as exc:
            raise RuntimeError("Google Apps Script returned a non-JSON response.") from exc
        if not result.get("success"):
            raise RuntimeError(str(result.get("error") or "Google Apps Script did not confirm delivery."))
        return f"apps-script-{make_msgid()}"
