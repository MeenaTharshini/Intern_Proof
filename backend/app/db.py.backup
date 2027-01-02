
from motor.motor_asyncio import AsyncIOMotorClient
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import OperationFailure, DuplicateKeyError

from .config import settings


# ============================================================
# DATABASE CONNECTION
# ============================================================

client = AsyncIOMotorClient(
    settings.mongodb_url,
    serverSelectionTimeoutMS=8000,
    connectTimeoutMS=8000,
    retryWrites=True,
    tz_aware=True,
)

db = client[settings.mongodb_db]


# ============================================================
# CONNECTION CHECKS
# ============================================================

async def check_database():
    """Raise if MongoDB is unavailable."""
    await client.admin.command("ping")


# ============================================================
# SAFE INDEX CREATION
# ============================================================

async def ensure_index(
    collection,
    keys,
    *,
    name,
    unique=False,
    sparse=False,
    expire_after_seconds=None,
):
    """
    Create an index only if an equivalent index does not
    already exist.

    Existing index names are preserved. Incompatible indexes
    raise an explicit error rather than being silently dropped
    or modified.
    """

    existing_indexes = await collection.index_information()

    requested_keys = list(keys)

    for existing_name, existing in existing_indexes.items():
        existing_keys = list(existing.get("key", []))

        if existing_keys != requested_keys:
            continue

        existing_unique = bool(existing.get("unique", False))
        existing_sparse = bool(existing.get("sparse", False))
        existing_ttl = existing.get("expireAfterSeconds")

        if existing_unique != unique:
            raise RuntimeError(
                f"Index conflict on {collection.name}: "
                f"{existing_name} has unique={existing_unique}, "
                f"but unique={unique} is required."
            )

        if existing_sparse != sparse:
            raise RuntimeError(
                f"Index conflict on {collection.name}: "
                f"{existing_name} has sparse={existing_sparse}, "
                f"but sparse={sparse} is required."
            )

        if existing_ttl != expire_after_seconds:
            raise RuntimeError(
                f"Index conflict on {collection.name}: "
                f"{existing_name} has expireAfterSeconds={existing_ttl}, "
                f"but {expire_after_seconds} is required."
            )

        return existing_name

    options = {
        "name": name,
        "unique": unique,
        "sparse": sparse,
    }

    if expire_after_seconds is not None:
        options["expireAfterSeconds"] = expire_after_seconds

    try:
        return await collection.create_index(
            keys,
            **options,
        )

    except OperationFailure as exc:
        # A concurrent startup may have created the index.
        if exc.code == 85:
            refreshed = await collection.index_information()

            for existing_name, existing in refreshed.items():
                if list(existing.get("key", [])) == requested_keys:
                    if (
                        bool(existing.get("unique", False)) == unique
                        and bool(existing.get("sparse", False)) == sparse
                        and existing.get("expireAfterSeconds")
                        == expire_after_seconds
                    ):
                        return existing_name

        raise

    except DuplicateKeyError as exc:
        raise RuntimeError(
            f"Cannot create unique index '{name}' on "
            f"{collection.name}: duplicate records already exist. "
            "Resolve the duplicate records before enabling this constraint."
        ) from exc


# ============================================================
# INDEX INITIALIZATION
# ============================================================

async def ensure_indexes():
    """Safely initialize all indexes required by InternProof."""

    # --------------------------------------------------
    # USERS
    # --------------------------------------------------

    await ensure_index(
        db.users,
        [("email", ASCENDING)],
        name="email_1",
        unique=True,
    )

    await ensure_index(
        db.users,
        [
            ("org_id", ASCENDING),
            ("role", ASCENDING),
            ("active", ASCENDING),
        ],
        name="users_org_role_active",
    )

    # --------------------------------------------------
    # COHORTS
    # --------------------------------------------------

    await ensure_index(
        db.cohorts,
        [("public_token", ASCENDING)],
        name="cohorts_public_token_unique",
        unique=True,
        sparse=True,
    )

    await ensure_index(
        db.cohorts,
        [
            ("org_id", ASCENDING),
            ("created_at", DESCENDING),
        ],
        name="cohorts_org_created",
    )

    # --------------------------------------------------
    # SUBMISSIONS
    # --------------------------------------------------

    await ensure_index(
        db.submissions,
        [
            ("org_id", ASCENDING),
            ("created_at", DESCENDING),
        ],
        name="submissions_org_created",
    )

    await ensure_index(
        db.submissions,
        [
            ("org_id", ASCENDING),
            ("cohort_id", ASCENDING),
        ],
        name="submissions_org_cohort",
    )

    await ensure_index(
        db.submissions,
        [
            ("org_id", ASCENDING),
            ("status", ASCENDING),
        ],
        name="submissions_org_status",
    )

    await ensure_index(
        db.submissions,
        [
            ("org_id", ASCENDING),
            ("cohort_id", ASCENDING),
            ("email", ASCENDING),
        ],
        name="submissions_cohort_email_unique",
        unique=True,
    )

    # --------------------------------------------------
    # HYBRID ASSESSMENTS
    # --------------------------------------------------

    # One company assessment and one academic assessment
    # per submission and organisation.
    #
    # Company and academic records remain independent.
    # Duplicate records for the same track are prevented.

    await ensure_index(
        db.assessments,
        [
            ("org_id", ASCENDING),
            ("submission_id", ASCENDING),
            ("track", ASCENDING),
        ],
        name="unique_submission_assessment_track",
        unique=True,
    )

    # Efficiently retrieve all assessments belonging to
    # a submission in a particular organisation.
    await ensure_index(
        db.assessments,
        [
            ("org_id", ASCENDING),
            ("submission_id", ASCENDING),
        ],
        name="assessments_org_submission",
    )

    # Efficiently retrieve assessments by status.
    await ensure_index(
        db.assessments,
        [
            ("org_id", ASCENDING),
            ("status", ASCENDING),
        ],
        name="assessments_org_status",
    )

    # --------------------------------------------------
    # INVITATIONS
    # --------------------------------------------------

    await ensure_index(
        db.invitations,
        [("token_hash", ASCENDING)],
        name="invitations_token_hash_unique",
        unique=True,
    )

    await ensure_index(
        db.invitations,
        [("expires_at", ASCENDING)],
        name="invitations_expiry_ttl",
        expire_after_seconds=0,
    )

    # --------------------------------------------------
    # AUDIT EVENTS
    # --------------------------------------------------

    await ensure_index(
        db.audit,
        [
            ("org_id", ASCENDING),
            ("created_at", DESCENDING),
        ],
        name="audit_org_created",
    )


# ============================================================
# DATABASE SHUTDOWN
# ============================================================

async def close_database():
    """Close the MongoDB connection pool."""
    client.close()
