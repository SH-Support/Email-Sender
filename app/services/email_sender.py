from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr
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
    message["List-Unsubscribe"] = f"<{unsubscribe_url}>"
    message["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
    message.set_content(f"{text_body}\n\nلغو عضویت: {unsubscribe_url}")
    if html_body:
        safe_url = unsubscribe_url.replace("&", "&amp;").replace('"', "&quot;")
        html = html_body + f'<hr><p><a href="{safe_url}">لغو عضویت</a></p>'
        message.add_alternative(html, subtype="html")
    await aiosmtplib.send(
        message,
        hostname=config.host,
        port=config.port,
        username=config.username,
        password=config.password,
        start_tls=config.use_starttls,
        use_tls=config.use_ssl,
        timeout=timeout,
    )
    return "accepted_by_smtp"
