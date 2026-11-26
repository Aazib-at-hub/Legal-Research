import uuid
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Text, TypeDecorator
from sqlalchemy.dialects.postgresql import ARRAY, INET, JSONB, TSVECTOR
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from uuid6 import uuid7


def new_uuid() -> uuid.UUID:
    return uuid7()


class PortableUUID(TypeDecorator):
    """UUIDv7 stored as native UUID on PostgreSQL and CHAR(36) on SQLite."""

    impl = PG_UUID(as_uuid=True)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            return dialect.type_descriptor(PG_UUID(as_uuid=True))
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Any, dialect):
        if value is None:
            return None
        if dialect.name == "postgresql":
            return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))
        return str(value)

    def process_result_value(self, value: Any, dialect):
        if value is None:
            return None
        return value if isinstance(value, uuid.UUID) else uuid.UUID(str(value))


JSONType = JSON().with_variant(JSONB(), "postgresql")
StringArrayType = JSON().with_variant(ARRAY(Text()), "postgresql")
IntArrayType = JSON().with_variant(ARRAY(Text()), "postgresql")
UUIDArrayType = JSON().with_variant(ARRAY(PG_UUID(as_uuid=True)), "postgresql")
EmbeddingType = JSON().with_variant(Vector(1024), "postgresql")
TSVectorType = Text().with_variant(TSVECTOR(), "postgresql")
InetType = Text().with_variant(INET(), "postgresql")
