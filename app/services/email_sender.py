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
    timeout: float = 25.0,
) -> str:
    message = EmailMessage()
    message["From"] = formataddr((sender_name, sender_email))
    message["To"] = recipient_email
    message["Subject"] = subject
    message.set_content(text_body)
    if html_body:
        message.add_alternative(html_body, subtype="html")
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
