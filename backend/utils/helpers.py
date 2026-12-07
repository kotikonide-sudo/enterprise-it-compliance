import math
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Callable, Optional
from sqlalchemy import asc, desc
from sqlalchemy.orm import Query


def paginate(query: Query, page: int, page_size: int, transform: Optional[Callable[[Any], Any]] = None) -> dict:
    page = max(page, 1)
    page_size = min(max(page_size, 1), 500)
    total = query.order_by(None).count()
    rows = query.offset((page - 1) * page_size).limit(page_size).all()
    items = [transform(r) for r in rows] if transform else rows
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": math.ceil(total / page_size) if total else 0,
    }


def apply_sort(query: Query, model, sort_by: Optional[str], sort_dir: str = "asc", allowed: Optional[set] = None):
    if not sort_by or not hasattr(model, sort_by) or (allowed and sort_by not in allowed):
        return query
    col = getattr(model, sort_by)
    return query.order_by(desc(col) if sort_dir.lower() == "desc" else asc(col))


def generate_identifier(prefix: str) -> str:
    return f"{prefix}-{datetime.utcnow():%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"


def to_float(value: Any) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def model_to_dict(obj, exclude: Optional[set] = None) -> dict:
    """Shallow dict of column values; used for audit before/after snapshots."""
    exclude = exclude or set()
    result = {}
    for col in obj.__table__.columns:
        if col.name in exclude:
            continue
        val = getattr(obj, col.name)
        if isinstance(val, datetime):
            val = val.isoformat()
        elif isinstance(val, Decimal):
            val = float(val)
        elif hasattr(val, "isoformat"):
            val = val.isoformat()
        result[col.name] = val
    return result


def parse_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "y", "on")
