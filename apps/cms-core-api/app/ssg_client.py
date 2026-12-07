import logging
import uuid

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


def trigger_ssg_rebuild(trigger_source: str = "cms-core-api") -> dict:
    """Trigger ssg-page-builder non-blockingly with an idempotency key."""
    if not settings.ssg_builder_url:
        return {"triggered": False, "reason": "SSG_BUILDER_URL not configured"}

    headers = {
        "Content-Type": "application/json",
        "Idempotency-Key": str(uuid.uuid4()),
    }
    if settings.ssg_service_token:
        headers["X-Service-Token"] = settings.ssg_service_token

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                f"{settings.ssg_builder_url}/api/v1/build",
                json={"trigger_source": trigger_source},
                headers=headers,
            )
            return {"triggered": resp.is_success, "status_code": resp.status_code}
    except Exception as exc:
        logger.warning("Failed to trigger SSG rebuild: %s", exc)
        return {"triggered": False, "reason": str(exc)}
