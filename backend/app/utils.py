
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from bson.errors import InvalidId
from fastapi import HTTPException, status


def now():
    """Return an aware UTC datetime for MongoDB date fields."""
    return datetime.now(timezone.utc)


def now_iso():
    """Return an ISO-8601 UTC timestamp for API display."""
    return now().isoformat()


def oid(value: str) -> ObjectId:
    """Validate and convert a MongoDB identifier."""
    if not isinstance(value, str) or not ObjectId.is_valid(value):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid resource ID.",
        )
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid resource ID.",
        ) from None


def ensure_open(doc):
    updated = doc.get("updated_at")
    if doc.get("status") == "analysing" and updated and now() - updated < timedelta(minutes=10):
        raise HTTPException(409, "Analysis is running. Try again shortly.")
    if doc.get("assessment"):
        raise HTTPException(409, "Assessment is finalised. An admin must reopen it first.")


def safe_doc(document):
    """Return a serialisable document without internal secret fields."""
    if not document:
        return document

    result = dict(document)
    object_id = result.pop("_id", None)

    if object_id is not None:
        result["id"] = str(object_id)

    for key in (
        "password_hash",
        "token",
        "token_hash",
        "response_token_hash",
        "reset_token",
        "secret",
        "internal_notes",
    ):
        result.pop(key, None)

    return result


def safe_user(user):
    """Explicit allowlist for user responses."""
    if not user:
        return None

    return {
        "id": str(user.get("_id", "")),
        "name": user.get("name", ""),
        "email": user.get("email", ""),
        "organisation": user.get("organisation", ""),
        "org_id": user.get("org_id", ""),
        "role": user.get("role", ""),
        "active": bool(user.get("active", False)),
        "created_at": user.get("created_at"),
    }
