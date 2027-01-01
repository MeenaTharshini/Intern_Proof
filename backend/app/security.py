
from datetime import datetime, timedelta, timezone
import logging

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext

from .config import settings
from .db import db

logger = logging.getLogger("internproof.security")

pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

VALID_ASSESSMENT_TRACKS = {
    "company",
    "academic",
}


# ============================================================
# PASSWORD SECURITY
# ============================================================

def hash_password(password: str) -> str:
    if not isinstance(password, str) or not password:
        raise ValueError("Password is required")

    if len(password.encode("utf-8")) > 72:
        raise ValueError(
            "Password must not exceed 72 UTF-8 bytes"
        )

    return pwd.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    if (
        not isinstance(password, str)
        or not isinstance(hashed, str)
        or not hashed
    ):
        return False

    if len(password.encode("utf-8")) > 72:
        return False

    try:
        return pwd.verify(password, hashed)

    except (ValueError, TypeError):
        logger.warning(
            "Stored password hash could not be verified"
        )
        return False


# ============================================================
# JWT TOKEN
# ============================================================

def make_token(user: dict) -> str:
    if settings.jwt_secret == "CHANGE_ME_BEFORE_DEPLOYMENT":
        raise RuntimeError(
            "JWT_SECRET must be configured before issuing tokens"
        )

    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user["_id"]),
        "org_id": str(user["org_id"]),
        "role": str(user["role"]),
        "iat": now,
        "exp": now + timedelta(
            minutes=settings.jwt_expire_minutes
        ),
        "jti": str(ObjectId()),
        "token_version": int(
            user.get("token_version", 0)
        ),
    }

    return jwt.encode(
        payload,
        settings.jwt_secret,
        algorithm="HS256",
    )


# ============================================================
# AUTHENTICATION
# ============================================================

async def current_user(token: str = Depends(oauth)):

    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired session",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        data = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            options={
                "require": [
                    "sub",
                    "org_id",
                    "role",
                    "exp",
                    "iat",
                ],
            },
        )

        subject = data.get("sub")
        org_id = data.get("org_id")

        if (
            not isinstance(subject, str)
            or not ObjectId.is_valid(subject)
            or not isinstance(org_id, str)
            or not org_id
            or not isinstance(data.get("role"), str)
        ):
            raise credentials_error

        user = await db.users.find_one({
            "_id": ObjectId(subject),
            "active": True,
            "org_id": org_id,
        })

        if not user:
            raise credentials_error

        if int(
            data.get("token_version", 0)
        ) != int(user.get("token_version", 0)):
            raise credentials_error

        # Database values are authoritative.
        # Never trust role or track permissions from the JWT alone.
        return user

    except HTTPException:
        raise

    except (
        jwt.PyJWTError,
        InvalidId,
        KeyError,
        TypeError,
        ValueError,
    ):
        raise credentials_error from None

    except Exception:
        logger.exception(
            "Authentication lookup failed"
        )

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable",
        ) from None


# ============================================================
# ROLE-BASED AUTHORIZATION
# ============================================================

def require_roles(*roles):

    async def guard(user=Depends(current_user)):

        if user.get("role") not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        return user

    return guard


# ============================================================
# ASSESSMENT TRACK AUTHORIZATION
# ============================================================


def require_assessment_track(required_track: str | None = None):
    """
    Restrict evaluator access to assigned assessment tracks.

    Admins can access both tracks.
    Evaluators can access only their assigned tracks.
    When required_track is None, the track is read from
    the endpoint's {track} path parameter.
    """

    async def guard(
        track: str | None = None,
        user=Depends(current_user),
    ):
        requested_track = required_track or track

        if requested_track not in VALID_ASSESSMENT_TRACKS:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Invalid assessment track.",
            )

        role = user.get("role")

        if role == "admin":
            return user

        if role != "evaluator":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )

        assigned_tracks = user.get("assessment_tracks", [])

        if (
            not isinstance(assigned_tracks, list)
            or not set(assigned_tracks).issubset(
                VALID_ASSESSMENT_TRACKS
            )
            or requested_track not in assigned_tracks
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"You are not authorized to access "
                    f"the {requested_track} assessment track."
                ),
            )

        return user

    return guard
