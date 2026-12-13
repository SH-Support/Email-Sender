import asyncio
import logging
from datetime import datetime, timezone, timedelta
import json
from sqlalchemy import select, func, or_, exists
from redis.asyncio import Redis
from aiosmtplib.errors import SMTPConnectError, SMTPException, SMTPResponseException
from app.core.config import settings
from app.core.security import decrypt_secret
from app.database.models import Campaign, CampaignStatus, Delivery, EmailAccount, Recipient
from app.database.session import SessionLocal
from app.services.email_sender import SMTPSettings, send_message, send_via_apps_script
from app.services.rate_limit import reserve_send_slot, seconds_until_quota_reset
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


class RetryableDeliveryError(Exception):
    def __init__(self, message: str, *, countdown: int = 300):
        super().__init__(message)
        self.countdown = max(1, countdown)


async def _process_campaign(campaign_id: int) -> dict[str, int]:
    if not settings.public_base_url:
        raise RuntimeError("PUBLIC_BASE_URL is required before campaign delivery.")
    redis = Redis.from_url(settings.redis_url)
    counts = {"sent": 0, "failed": 0, "skipped": 0}
    try:
        async with SessionLocal() as session:
            campaign = await session.get(Campaign, campaign_id)
            if campaign is None:
                logger.warning("Campaign task skipped: campaign_id=%s reason=not_found", campaign_id)
                return counts
            if campaign.status != CampaignStatus.RUNNING:
                logger.info("Campaign task skipped: campaign_id=%s status=%s", campaign_id, campaign.status)
                return counts
            # Sender accounts are selected per delivery, allowing round-robin multi-account campaigns.
            stale_before = datetime.now(timezone.utc) - timedelta(minutes=2)
            stuck = list((await session.scalars(select(Delivery).where(
                Delivery.campaign_id == campaign_id,
                Delivery.status == "sending",
                Delivery.attempted_at < stale_before,
            ).with_for_update(skip_locked=True))).all())
            for delivery in stuck:
                delivery.status = "uncertain"
                delivery.error_code = "worker_interrupted"
            if stuck:
                await session.commit()
        while True:
            async with SessionLocal() as session:
                campaign = await session.get(Campaign, campaign_id)
                if campaign is None or campaign.status != CampaignStatus.RUNNING:
                    break
                delivery = await session.scalar(select(Delivery).where(
                    Delivery.campaign_id == campaign_id,
                    Delivery.status == "queued",
                    or_(Delivery.scheduled_for.is_(None), Delivery.scheduled_for <= datetime.now(timezone.utc)),
                ).order_by(Delivery.scheduled_for, Delivery.id).limit(1).with_for_update(skip_locked=True))
                if delivery is None:
                    status_rows = await session.execute(
                        select(Delivery.status, func.count())
                        .where(Delivery.campaign_id == campaign_id)
                        .group_by(Delivery.status)
                    )
                    status_summary = {str(status): int(total) for status, total in status_rows.all()}
                    logger.info(
                        "No due queued deliveries: campaign_id=%s delivery_statuses=%s",
                        campaign_id, status_summary,
                    )
                    break
                recipient = await session.get(Recipient, delivery.recipient_id)
                if recipient is None or not recipient.consented or recipient.unsubscribed or not recipient.consent_source:
                    delivery.status = "skipped"
                    delivery.error_code = "not_eligible"
                    await session.commit()
                    counts["skipped"] += 1
                    continue
                account = await session.get(EmailAccount, delivery.sender_account_id or campaign.account_id)
                if account is None or not account.active:
                    delivery.status = "failed"
                    delivery.error_code = "sender_account_inactive"
                    await session.commit()
                    counts["failed"] += 1
                    continue
                credentials = json.loads(decrypt_secret(account.encrypted_credentials))
                smtp = None
                if account.provider == "smtp":
                    smtp = SMTPSettings(host=account.smtp_host or "", port=account.smtp_port or 587,
                        username=credentials["username"], password=credentials["password"],
                        use_starttls=account.use_starttls, use_ssl=account.use_ssl)
                permitted = await reserve_send_slot(redis, account_id=account.id,
                    per_hour=settings.default_max_per_hour, per_day=settings.default_max_per_day)
                if not permitted:
                    wait_seconds = await seconds_until_quota_reset(
                        redis, account_id=account.id,
                        per_hour=settings.default_max_per_hour,
                        per_day=settings.default_max_per_day,
                    )
                    raise RetryableDeliveryError(
                        "Configured send quota reached; delivery remains queued.",
                        countdown=wait_seconds,
                    )
                delivery.status = "sending"
                delivery.attempts += 1
                delivery.attempted_at = datetime.now(timezone.utc)
                await session.commit()
                unsubscribe_url = f"{settings.public_base_url}/unsubscribe/{recipient.unsubscribe_token}"
                try:
                    if account.provider == "apps_script":
                        result = await send_via_apps_script(
                            script_url=credentials["script_url"], secret=credentials["secret"],
                            recipient_email=recipient.email, subject=campaign.subject,
                            text_body=campaign.text_body, unsubscribe_url=unsubscribe_url)
                    else:
                        result = await send_message(smtp, sender_email=account.sender_email,
                            sender_name=account.label, recipient_email=recipient.email,
                            subject=campaign.subject, text_body=campaign.text_body,
                            html_body=campaign.html_body, unsubscribe_url=unsubscribe_url)
                    delivery.status = "sent"
                    delivery.provider_message_id = result
                    delivery.error_code = None
                    await session.commit()
                    counts["sent"] += 1
                except SMTPResponseException as exc:
                    delivery.error_code = f"smtp_{getattr(exc, 'code', 'error')}"
                    delivery.error_detail = str(exc)[:2000]
                    if getattr(exc, "code", 500) < 500 and delivery.attempts < 3:
                        delivery.status = "queued"
                        await session.commit()
                        raise RetryableDeliveryError("Temporary SMTP response.") from exc
                    delivery.status = "failed"
                    await session.commit()
                    counts["failed"] += 1
                except SMTPConnectError as exc:
                    delivery.error_code = type(exc).__name__
                    delivery.error_detail = str(exc)[:2000]
                    if delivery.attempts < 3:
                        delivery.status = "queued"
                        await session.commit()
                        raise RetryableDeliveryError("SMTP connection could not be established.") from exc
                    delivery.status = "failed"
                    await session.commit()
                    counts["failed"] += 1
                except (SMTPException, TimeoutError, OSError) as exc:
                    delivery.status = "uncertain"
                    delivery.error_code = f"delivery_uncertain_{type(exc).__name__}"
                    delivery.error_detail = str(exc)[:2000]
                    await session.commit()
                except Exception as exc:\n                    logger.exception(\n                        "Delivery failed: campaign_id=%s delivery_id=%s provider=%s error=%s",\n                        campaign_id, delivery.id, account.provider, str(exc),\n                    )\n                    delivery.status = "failed"\n                    delivery.error_code = type(exc).__name__
                    delivery.error_detail = str(exc)[:2000]
                    await session.commit()
                    counts["failed"] += 1
        async with SessionLocal() as session:
            campaign = await session.get(Campaign, campaign_id)
            if campaign is not None and campaign.status == CampaignStatus.RUNNING:
                remaining = await session.scalar(select(func.count()).select_from(Delivery).where(
                    Delivery.campaign_id == campaign_id, Delivery.status.in_(["queued", "sending"])))
                if not remaining:
                    campaign.status = CampaignStatus.COMPLETED
                await session.commit()
        logger.info("Campaign processing finished: campaign_id=%s counts=%s", campaign_id, counts)
        return counts
    finally:
        await redis.aclose()


async def _dispatch_due_campaigns() -> int:
    now = datetime.now(timezone.utc)
    stale_before = now - timedelta(minutes=2)
    async with SessionLocal() as session:
        scheduled = list((await session.scalars(select(Campaign).where(
            Campaign.status == CampaignStatus.SCHEDULED,
            Campaign.approved_at.is_not(None),
            Campaign.scheduled_at <= now,
        ).with_for_update(skip_locked=True).limit(50))).all())
        recoverable = list((await session.scalars(select(Campaign).where(
            Campaign.status == CampaignStatus.RUNNING,
            or_(
                exists(select(Delivery.id).where(
                    Delivery.campaign_id == Campaign.id,
                    Delivery.status == "queued",
                    or_(Delivery.scheduled_for.is_(None), Delivery.scheduled_for <= now),
                )),
                exists(select(Delivery.id).where(
                    Delivery.campaign_id == Campaign.id,
                    Delivery.status == "sending",
                    Delivery.attempted_at < stale_before,
                )),
            ),
        ).with_for_update(skip_locked=True).limit(50))).all())
        ids = list(dict.fromkeys([campaign.id for campaign in scheduled + recoverable]))
        for campaign in scheduled:
            campaign.status = CampaignStatus.RUNNING
        await session.commit()
    dispatched = 0
    for campaign_id in ids:
        try:
            send_campaign.delay(campaign_id)
            dispatched += 1
        except Exception:
            pass
    return dispatched


@celery_app.task(name="mail_commander.healthcheck")
def healthcheck() -> dict[str, str]:
    return {"status": "ok", "component": "worker"}


@celery_app.task(bind=True, name="mail_commander.send_campaign", max_retries=None)
def send_campaign(self, campaign_id: int) -> dict[str, int]:
    try:
        return asyncio.run(_process_campaign(campaign_id))
    except RetryableDeliveryError as exc:
        raise self.retry(exc=exc, countdown=exc.countdown)


@celery_app.task(name="mail_commander.dispatch_due_campaigns")
def dispatch_due_campaigns() -> int:
    return asyncio.run(_dispatch_due_campaigns())
