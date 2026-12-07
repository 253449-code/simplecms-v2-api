import hashlib
import json
from typing import Any

from fastapi import HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import models


def validate_idempotency_key(raw_key: str | None) -> str | None:
    """Validate optional Idempotency-Key header format."""
    if raw_key is None:
        return None
    cleaned = raw_key.strip()
    if not cleaned or len(cleaned) > 128:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="La cabecera Idempotency-Key debe tener entre 1 y 128 caracteres.",
        )
    return cleaned


def compute_request_hash(method: str, path: str, payload: Any) -> str:
    canonical = json.dumps(payload, sort_keys=True, default=str, ensure_ascii=False)
    digest_input = f"{method.upper()}:{path}:{canonical}".encode("utf-8")
    return hashlib.sha256(digest_input).hexdigest()


def lookup_idempotent_response(
    db: Session,
    key: str,
    method: str,
    path: str,
    user_id: int,
    request_hash: str,
) -> Response | None:
    record = db.scalar(
        select(models.IdempotencyRecord).where(
            models.IdempotencyRecord.idempotency_key == key,
            models.IdempotencyRecord.method == method.upper(),
            models.IdempotencyRecord.path == path,
            models.IdempotencyRecord.user_id == user_id,
        )
    )
    if record is None:
        return None
    if record.request_hash != request_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Idempotency-Key reutilizada con un cuerpo de petición diferente.",
        )
    return Response(
        content=record.response_body,
        status_code=record.status_code,
        media_type="application/json",
        headers={"X-Idempotent-Replay": "true"},
    )


def store_idempotent_response(
    db: Session,
    key: str,
    method: str,
    path: str,
    user_id: int,
    request_hash: str,
    status_code: int,
    body_json: str,
) -> None:
    record = models.IdempotencyRecord(
        idempotency_key=key,
        method=method.upper(),
        path=path,
        user_id=user_id,
        request_hash=request_hash,
        status_code=status_code,
        response_body=body_json,
    )
    db.add(record)
    db.commit()
