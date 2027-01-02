import hashlib
import json
import logging
import os

import pandas as pd
import redis
import streamlit as st


_CACHE_PREFIX = "autoplate:query-cache:v1"
_CACHE_TTL_SECONDS = 30
_logger = logging.getLogger(__name__)


def _configured_value(name):
    try:
        value = st.secrets.get(name)
    except Exception:
        value = None
    value = str(value).strip() if value else os.getenv(name)
    return value.strip() if value and value.strip() else None


def get_redis_url():
    return _configured_value("REDIS_URL")


def is_redis_configured():
    return get_redis_url() is not None


def _database_namespace():
    database_url = _configured_value("DATABASE_URL") or "sqlite:stolen_vehicles.db"
    return hashlib.sha256(database_url.encode("utf-8")).hexdigest()[:16]


@st.cache_resource(show_spinner=False)
def _client_for_url(url):
    return redis.Redis.from_url(
        url,
        decode_responses=True,
        socket_connect_timeout=1,
        socket_timeout=1,
    )


def get_redis_client():
    url = get_redis_url()
    if not url:
        return None
    try:
        return _client_for_url(url)
    except (redis.RedisError, ValueError):
        _logger.warning("Redis cache client could not be initialized; bypassing cache.")
        return None


def cached_dataframe(query, params, loader):
    if not query.lstrip().upper().startswith("SELECT"):
        return loader()

    client = get_redis_client()
    if client is None:
        return loader()

    namespace = _database_namespace()
    version_key = f"{_CACHE_PREFIX}:{namespace}:version"
    query_hash = hashlib.sha256(
        json.dumps([query, params], sort_keys=True, default=str).encode("utf-8")
    ).hexdigest()

    try:
        version = client.get(version_key) or "0"
        cache_key = f"{_CACHE_PREFIX}:{namespace}:{version}:{query_hash}"
        cached = client.get(cache_key)
    except redis.RedisError:
        _logger.warning("Redis cache read failed; using the database.")
        return loader()

    if cached is not None:
        try:
            payload = json.loads(cached)
            return pd.DataFrame(payload["rows"], columns=payload["columns"])
        except (KeyError, TypeError, ValueError):
            _logger.warning("Invalid Redis cache entry; refreshing it from the database.")

    dataframe = loader()
    payload = json.dumps(
        {
            "columns": list(dataframe.columns),
            "rows": dataframe.astype(object)
            .where(pd.notna(dataframe), None)
            .values.tolist(),
        },
        default=str,
        separators=(",", ":"),
    )
    try:
        client.set(cache_key, payload, ex=_CACHE_TTL_SECONDS)
    except redis.RedisError:
        _logger.warning("Redis cache write failed; serving the database result.")
    return dataframe


def invalidate_query_cache():
    client = get_redis_client()
    if client is None:
        return
    version_key = f"{_CACHE_PREFIX}:{_database_namespace()}:version"
    try:
        client.incr(version_key)
    except redis.RedisError:
        _logger.warning("Redis cache invalidation failed; cached data will expire by TTL.")
