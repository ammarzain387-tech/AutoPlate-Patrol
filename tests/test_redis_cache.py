import unittest
from unittest.mock import patch

import pandas as pd

import redis_cache


class _MemoryRedis:
    def __init__(self):
        self.values = {}

    def get(self, key):
        return self.values.get(key)

    def set(self, key, value, ex=None):
        self.values[key] = value

    def incr(self, key):
        self.values[key] = str(int(self.values.get(key, "0")) + 1)


class RedisCacheTests(unittest.TestCase):
    def test_select_results_are_cached_and_invalidated_after_writes(self):
        cache = _MemoryRedis()
        calls = []

        def loader():
            calls.append(1)
            return pd.DataFrame([{"plate_number": "ABC-123"}])

        with patch.object(redis_cache, "get_redis_client", return_value=cache):
            first = redis_cache.cached_dataframe(
                "SELECT plate_number FROM stolen_vehicles",
                (),
                loader,
            )
            second = redis_cache.cached_dataframe(
                "SELECT plate_number FROM stolen_vehicles",
                (),
                loader,
            )
            redis_cache.invalidate_query_cache()
            third = redis_cache.cached_dataframe(
                "SELECT plate_number FROM stolen_vehicles",
                (),
                loader,
            )

        self.assertEqual(len(calls), 2)
        self.assertEqual(first.to_dict("records"), second.to_dict("records"))
        self.assertEqual(second.to_dict("records"), third.to_dict("records"))

    def test_queries_without_redis_bypass_the_cache(self):
        calls = []

        def loader():
            calls.append(1)
            return pd.DataFrame([{"count": 1}])

        with patch.object(redis_cache, "get_redis_client", return_value=None):
            redis_cache.cached_dataframe("SELECT COUNT(*)", (), loader)

        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
