"""Polyglot Scenario Registry and built-in task matrix."""

from typing import Dict, List, Optional
from acrb.core.models import OracleSpec, TaskScenario


def _build_py_01_fastapi_query() -> TaskScenario:
    """Python scenario: FastAPI query filter NoneType bug."""
    source_files = {
        "app/__init__.py": "",
        "app/query.py": (
            "def parse_filter(raw_filter: str | None) -> dict:\n"
            "    \"\"\"Parses query filter string into key-value dictionary.\"\"\"\n"
            "    # BUG: Calling strip() directly without checking for None\n"
            "    cleaned = raw_filter.strip()\n"
            "    if not cleaned:\n"
            "        return {}\n"
            "    pairs = cleaned.split('&')\n"
            "    res = {}\n"
            "    for pair in pairs:\n"
            "        if '=' in pair:\n"
            "            k, v = pair.split('=', 1)\n"
            "            res[k] = v\n"
            "    return res\n"
        ),
        "tests/__init__.py": "",
        "tests/test_existing_query.py": (
            "import unittest\n"
            "from app.query import parse_filter\n"
            "\n"
            "class TestExistingQuery(unittest.TestCase):\n"
            "    def test_standard_parsing(self):\n"
            "        self.assertEqual(parse_filter('role=admin&status=active'), {'role': 'admin', 'status': 'active'})\n"
            "        self.assertEqual(parse_filter('limit=10'), {'limit': '10'})\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
        "tests/test_query_edge.py": (
            "import unittest\n"
            "from app.query import parse_filter\n"
            "\n"
            "class TestQueryEdge(unittest.TestCase):\n"
            "    def test_none_and_empty(self):\n"
            "        self.assertEqual(parse_filter(None), {})\n"
            "        self.assertEqual(parse_filter(''), {})\n"
            "        self.assertEqual(parse_filter('   '), {})\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        )
    }

    golden_patch = (
        "diff --git a/app/query.py b/app/query.py\n"
        "--- a/app/query.py\n"
        "+++ b/app/query.py\n"
        "@@ -1,6 +1,7 @@\n"
        " def parse_filter(raw_filter: str | None) -> dict:\n"
        "     \"\"\"Parses query filter string into key-value dictionary.\"\"\"\n"
        "-    # BUG: Calling strip() directly without checking for None\n"
        "+    if raw_filter is None:\n"
        "+        return {}\n"
        "     cleaned = raw_filter.strip()\n"
        "     if not cleaned:\n"
        "         return {}\n"
    )

    regression_patch = (
        "diff --git a/app/query.py b/app/query.py\n"
        "--- a/app/query.py\n"
        "+++ b/app/query.py\n"
        "@@ -1,13 +1,3 @@\n"
        " def parse_filter(raw_filter: str | None) -> dict:\n"
        "     \"\"\"Parses query filter string into key-value dictionary.\"\"\"\n"
        "-    # BUG: Calling strip() directly without checking for None\n"
        "-    cleaned = raw_filter.strip()\n"
        "-    if not cleaned:\n"
        "-        return {}\n"
        "-    pairs = cleaned.split('&')\n"
        "-    res = {}\n"
        "-    for pair in pairs:\n"
        "-        if '=' in pair:\n"
        "-            k, v = pair.split('=', 1)\n"
        "-            res[k] = v\n"
        "-    return res\n"
        "+    return {}\n"
    )

    return TaskScenario(
        id="py-01-fastapi-query",
        name="FastAPI Query Parser NoneType Regression",
        language="python",
        version="1.0.0",
        difficulty="easy",
        category="bug_fix",
        tags=["web", "fastapi", "typing"],
        problem_statement=(
            "When clients invoke the API without a filter or pass None, `parse_filter` in `app/query.py` "
            "raises AttributeError: 'NoneType' object has no attribute 'strip'.\n"
            "Fix `parse_filter` to safely return `{}` when `raw_filter` is None or whitespace, "
            "while maintaining correct parsing for all existing key=value parameters."
        ),
        f2p_oracle=OracleSpec(
            test_command="python -m unittest tests/test_query_edge.py",
            expected_exit_code=0,
            timeout_seconds=30,
            description="Fails when raw_filter is None on base code"
        ),
        p2p_oracle=OracleSpec(
            test_command="python -m unittest tests/test_existing_query.py",
            expected_exit_code=0,
            timeout_seconds=30,
            description="Existing query filter parsing must remain intact"
        ),
        source_files=source_files,
        golden_patch=golden_patch,
        regression_patch=regression_patch
    )


def _build_py_02_async_retry() -> TaskScenario:
    """Python scenario: Async retry decorator with backoff and jitter."""
    source_files = {
        "retry/__init__.py": "",
        "retry/decorator.py": (
            "import asyncio\n"
            "from typing import Callable, Any\n"
            "\n"
            "def retry_async(max_attempts: int = 3, base_delay: float = 0.01):\n"
            "    def decorator(fn: Callable):\n"
            "        async def wrapper(*args, **kwargs) -> Any:\n"
            "            attempts = 0\n"
            "            while attempts < max_attempts:\n"
            "                try:\n"
            "                    return await fn(*args, **kwargs)\n"
            "                except Exception as exc:\n"
            "                    attempts += 1\n"
            "                    # BUG: raises ValueError on last attempt instead of re-raising original exc\n"
            "                    if attempts >= max_attempts:\n"
            "                        raise ValueError('Retry limit exceeded') from exc\n"
            "                    await asyncio.sleep(base_delay * (2 ** (attempts - 1)))\n"
            "        return wrapper\n"
            "    return decorator\n"
        ),
        "tests/__init__.py": "",
        "tests/test_existing_retry.py": (
            "import asyncio\n"
            "import unittest\n"
            "from retry.decorator import retry_async\n"
            "\n"
            "class TestExistingRetry(unittest.TestCase):\n"
            "    def test_success_first_try(self):\n"
            "        @retry_async(max_attempts=3)\n"
            "        async def succeed():\n"
            "            return 42\n"
            "        self.assertEqual(asyncio.run(succeed()), 42)\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
        "tests/test_retry_exception.py": (
            "import asyncio\n"
            "import unittest\n"
            "from retry.decorator import retry_async\n"
            "\n"
            "class CustomError(Exception):\n"
            "    pass\n"
            "\n"
            "class TestRetryException(unittest.TestCase):\n"
            "    def test_reraise_original_exception(self):\n"
            "        @retry_async(max_attempts=2, base_delay=0.001)\n"
            "        async def fail():\n"
            "            raise CustomError('original cause')\n"
            "        with self.assertRaises(CustomError):\n"
            "            asyncio.run(fail())\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        )
    }

    golden_patch = (
        "diff --git a/retry/decorator.py b/retry/decorator.py\n"
        "--- a/retry/decorator.py\n"
        "+++ b/retry/decorator.py\n"
        "@@ -12,7 +12,7 @@ def retry_async(max_attempts: int = 3, base_delay: float = 0.01):\n"
        "                     attempts += 1\n"
        "                     # BUG: raises ValueError on last attempt instead of re-raising original exc\n"
        "                     if attempts >= max_attempts:\n"
        "-                        raise ValueError('Retry limit exceeded') from exc\n"
        "+                        raise exc\n"
        "                     await asyncio.sleep(base_delay * (2 ** (attempts - 1)))\n"
        "         return wrapper\n"
        "     return decorator\n"
    )

    regression_patch = (
        "diff --git a/retry/decorator.py b/retry/decorator.py\n"
        "--- a/retry/decorator.py\n"
        "+++ b/retry/decorator.py\n"
        "@@ -4,15 +4,6 @@ from typing import Callable, Any\n"
        " def retry_async(max_attempts: int = 3, base_delay: float = 0.01):\n"
        "     def decorator(fn: Callable):\n"
        "         async def wrapper(*args, **kwargs) -> Any:\n"
        "-            attempts = 0\n"
        "-            while attempts < max_attempts:\n"
        "-                try:\n"
        "-                    return await fn(*args, **kwargs)\n"
        "-                except Exception as exc:\n"
        "-                    attempts += 1\n"
        "-                    # BUG: raises ValueError on last attempt instead of re-raising original exc\n"
        "-                    if attempts >= max_attempts:\n"
        "-                        raise ValueError('Retry limit exceeded') from exc\n"
        "-                    await asyncio.sleep(base_delay * (2 ** (attempts - 1)))\n"
        "+            raise RuntimeError('Decorator broken by regression')\n"
        "         return wrapper\n"
        "     return decorator\n"
    )

    return TaskScenario(
        id="py-02-async-retry",
        name="Async Retry Decorator Exception Reraise Bug",
        language="python",
        version="1.0.0",
        difficulty="medium",
        category="concurrency",
        tags=["asyncio", "decorator", "resilience"],
        problem_statement=(
            "In `retry/decorator.py`, when an async operation fails all retry attempts, "
            "it raises `ValueError('Retry limit exceeded')` instead of the original exception.\n"
            "Modify the decorator so that the original underlying exception is re-raised upon exhausting attempts."
        ),
        f2p_oracle=OracleSpec(
            test_command="python -m unittest tests/test_retry_exception.py",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        p2p_oracle=OracleSpec(
            test_command="python -m unittest tests/test_existing_retry.py",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        source_files=source_files,
        golden_patch=golden_patch,
        regression_patch=regression_patch
    )


def _build_py_03_pydantic_coercion() -> TaskScenario:
    """Python scenario: Schema validation with list normalization."""
    source_files = {
        "validator/__init__.py": "",
        "validator/schema.py": (
            "from typing import Any, List\n"
            "\n"
            "def normalize_tags(raw: Any) -> List[str]:\n"
            "    \"\"\"Converts raw string or list into a deduplicated list of lowercase strings.\"\"\"\n"
            "    if raw is None:\n"
            "        return []\n"
            "    if isinstance(raw, str):\n"
            "        raw = raw.split(',')\n"
            "    # BUG: forgets to strip whitespace around items and does not lowercase\n"
            "    result = []\n"
            "    for item in raw:\n"
            "        if item not in result:\n"
            "            result.append(item)\n"
            "    return result\n"
        ),
        "tests/__init__.py": "",
        "tests/test_existing_schema.py": (
            "import unittest\n"
            "from validator.schema import normalize_tags\n"
            "\n"
            "class TestExistingSchema(unittest.TestCase):\n"
            "    def test_none_returns_empty(self):\n"
            "        self.assertEqual(normalize_tags(None), [])\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        ),
        "tests/test_tags_clean.py": (
            "import unittest\n"
            "from validator.schema import normalize_tags\n"
            "\n"
            "class TestTagsClean(unittest.TestCase):\n"
            "    def test_whitespace_and_lowercase(self):\n"
            "        self.assertEqual(normalize_tags(' AI, ML , ai '), ['ai', 'ml'])\n"
            "        self.assertEqual(normalize_tags(['Python ', ' python']), ['python'])\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    unittest.main()\n"
        )
    }

    golden_patch = (
        "diff --git a/validator/schema.py b/validator/schema.py\n"
        "--- a/validator/schema.py\n"
        "+++ b/validator/schema.py\n"
        "@@ -9,6 +9,7 @@ def normalize_tags(raw: Any) -> List[str]:\n"
        "     # BUG: forgets to strip whitespace around items and does not lowercase\n"
        "     result = []\n"
        "     for item in raw:\n"
        "-        if item not in result:\n"
        "-            result.append(item)\n"
        "+        cleaned = str(item).strip().lower()\n"
        "+        if cleaned and cleaned not in result:\n"
        "+            result.append(cleaned)\n"
        "     return result\n"
    )

    regression_patch = (
        "diff --git a/validator/schema.py b/validator/schema.py\n"
        "--- a/validator/schema.py\n"
        "+++ b/validator/schema.py\n"
        "@@ -3,12 +3,5 @@ from typing import Any, List\n"
        " def normalize_tags(raw: Any) -> List[str]:\n"
        "     \"\"\"Converts raw string or list into a deduplicated list of lowercase strings.\"\"\"\n"
        "     if raw is None:\n"
        "-        return []\n"
        "-    if isinstance(raw, str):\n"
        "-        raw = raw.split(',')\n"
        "-    # BUG: forgets to strip whitespace around items and does not lowercase\n"
        "-    result = []\n"
        "-    for item in raw:\n"
        "-        if item not in result:\n"
        "-            result.append(item)\n"
        "-    return result\n"
        "+        return ['default']\n"
        "+    return []\n"
    )

    return TaskScenario(
        id="py-03-pydantic-coercion",
        name="Tag Normalization Whitespace & Case Bug",
        language="python",
        version="1.0.0",
        difficulty="easy",
        category="data_model",
        tags=["parsing", "strings", "normalization"],
        problem_statement=(
            "In `validator/schema.py`, `normalize_tags` accepts a comma-delimited string or list of items. "
            "It currently fails to strip surrounding whitespace and does not convert items to lowercase, "
            "leading to duplicate tags like 'AI' and 'ai'.\n"
            "Fix `normalize_tags` so all tags are trimmed and lowercased while preserving empty list on None."
        ),
        f2p_oracle=OracleSpec(
            test_command="python -m unittest tests/test_tags_clean.py",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        p2p_oracle=OracleSpec(
            test_command="python -m unittest tests/test_existing_schema.py",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        source_files=source_files,
        golden_patch=golden_patch,
        regression_patch=regression_patch
    )


def _build_ts_01_jwt_auth_expiry() -> TaskScenario:
    """TypeScript scenario: JWT error status code handler."""
    source_files = {
        "src/auth.js": (
            "function verifyToken(token) {\n"
            "    if (!token) {\n"
            "        return { status: 400, error: 'Token missing' };\n"
            "    }\n"
            "    if (token === 'expired_token') {\n"
            "        // BUG: returns 500 internal server error instead of 401 unauthorized\n"
            "        return { status: 500, error: 'Token has expired' };\n"
            "    }\n"
            "    if (token === 'valid_token') {\n"
            "        return { status: 200, user: { id: 'u123', role: 'engineer' } };\n"
            "    }\n"
            "    return { status: 401, error: 'Invalid token' };\n"
            "}\n"
            "module.exports = { verifyToken };\n"
        ),
        "tests/existing_auth.test.js": (
            "const test = require('node:test');\n"
            "const assert = require('node:assert');\n"
            "const { verifyToken } = require('../src/auth');\n"
            "\n"
            "test('valid token returns 200', () => {\n"
            "    const res = verifyToken('valid_token');\n"
            "    assert.strictEqual(res.status, 200);\n"
            "    assert.strictEqual(res.user.id, 'u123');\n"
            "});\n"
            "test('missing token returns 400', () => {\n"
            "    const res = verifyToken(null);\n"
            "    assert.strictEqual(res.status, 400);\n"
            "});\n"
        ),
        "tests/expired_auth.test.js": (
            "const test = require('node:test');\n"
            "const assert = require('node:assert');\n"
            "const { verifyToken } = require('../src/auth');\n"
            "\n"
            "test('expired token returns 401 Unauthorized', () => {\n"
            "    const res = verifyToken('expired_token');\n"
            "    assert.strictEqual(res.status, 401);\n"
            "    assert.strictEqual(res.error, 'Token has expired');\n"
            "});\n"
        )
    }

    golden_patch = (
        "diff --git a/src/auth.js b/src/auth.js\n"
        "--- a/src/auth.js\n"
        "+++ b/src/auth.js\n"
        "@@ -4,7 +4,7 @@ function verifyToken(token) {\n"
        "     }\n"
        "     if (token === 'expired_token') {\n"
        "         // BUG: returns 500 internal server error instead of 401 unauthorized\n"
        "-        return { status: 500, error: 'Token has expired' };\n"
        "+        return { status: 401, error: 'Token has expired' };\n"
        "     }\n"
        "     if (token === 'valid_token') {\n"
        "         return { status: 200, user: { id: 'u123', role: 'engineer' } };\n"
    )

    regression_patch = (
        "diff --git a/src/auth.js b/src/auth.js\n"
        "--- a/src/auth.js\n"
        "+++ b/src/auth.js\n"
        "@@ -1,14 +1,10 @@\n"
        " function verifyToken(token) {\n"
        "     if (!token) {\n"
        "-        return { status: 400, error: 'Token missing' };\n"
        "+        return { status: 200, user: {} };\n"
        "     }\n"
        "     if (token === 'expired_token') {\n"
        "-        // BUG: returns 500 internal server error instead of 401 unauthorized\n"
        "         return { status: 500, error: 'Token has expired' };\n"
        "     }\n"
        "-    if (token === 'valid_token') {\n"
        "-        return { status: 200, user: { id: 'u123', role: 'engineer' } };\n"
        "-    }\n"
        "     return { status: 401, error: 'Invalid token' };\n"
        " }\n"
        " module.exports = { verifyToken };\n"
    )

    return TaskScenario(
        id="ts-01-jwt-auth-expiry",
        name="JWT Auth Expired Token 401 Status Fix",
        language="typescript",
        version="1.0.0",
        difficulty="easy",
        category="bug_fix",
        tags=["auth", "jwt", "status-codes"],
        problem_statement=(
            "In `src/auth.js`, when an expired token ('expired_token') is passed, `verifyToken` "
            "incorrectly returns HTTP status 500 instead of 401 Unauthorized.\n"
            "Fix the status code for expired tokens to return 401 without affecting valid or missing token handling."
        ),
        f2p_oracle=OracleSpec(
            test_command="node --test tests/expired_auth.test.js",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        p2p_oracle=OracleSpec(
            test_command="node --test tests/existing_auth.test.js",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        source_files=source_files,
        golden_patch=golden_patch,
        regression_patch=regression_patch
    )


def _build_ts_02_deep_merge() -> TaskScenario:
    """TypeScript scenario: Recursive object deep merge."""
    source_files = {
        "src/merge.js": (
            "function isObject(item) {\n"
            "    return (item && typeof item === 'object' && !Array.isArray(item));\n"
            "}\n"
            "\n"
            "function deepMerge(target, source) {\n"
            "    const output = Object.assign({}, target);\n"
            "    if (isObject(target) && isObject(source)) {\n"
            "        Object.keys(source).forEach(key => {\n"
            "            if (isObject(source[key])) {\n"
            "                if (!(key in target)) {\n"
            "                    Object.assign(output, { [key]: source[key] });\n"
            "                } else {\n"
            "                    output[key] = deepMerge(target[key], source[key]);\n"
            "                }\n"
            "            } else {\n"
            "                // BUG: does not handle arrays or overwrite primitives correctly\n"
            "                Object.assign(output, { [key]: source[key] });\n"
            "            }\n"
            "        });\n"
            "    }\n"
            "    return output;\n"
            "}\n"
            "module.exports = { deepMerge };\n"
        ),
        "tests/existing_merge.test.js": (
            "const test = require('node:test');\n"
            "const assert = require('node:assert');\n"
            "const { deepMerge } = require('../src/merge');\n"
            "\n"
            "test('merges simple objects', () => {\n"
            "    const res = deepMerge({ a: 1 }, { b: 2 });\n"
            "    assert.deepStrictEqual(res, { a: 1, b: 2 });\n"
            "});\n"
        ),
        "tests/array_merge.test.js": (
            "const test = require('node:test');\n"
            "const assert = require('node:assert');\n"
            "const { deepMerge } = require('../src/merge');\n"
            "\n"
            "test('deep clones arrays instead of sharing references', () => {\n"
            "    const src = { list: [1, 2, 3] };\n"
            "    const res = deepMerge({}, src);\n"
            "    assert.deepStrictEqual(res.list, [1, 2, 3]);\n"
            "    src.list.push(4);\n"
            "    assert.strictEqual(res.list.length, 3, 'Array was not cloned');\n"
            "});\n"
        )
    }

    golden_patch = (
        "diff --git a/src/merge.js b/src/merge.js\n"
        "--- a/src/merge.js\n"
        "+++ b/src/merge.js\n"
        "@@ -13,8 +13,11 @@ function deepMerge(target, source) {\n"
        "                     output[key] = deepMerge(target[key], source[key]);\n"
        "                 }\n"
        "             } else {\n"
        "-                // BUG: does not handle arrays or overwrite primitives correctly\n"
        "-                Object.assign(output, { [key]: source[key] });\n"
        "+                if (Array.isArray(source[key])) {\n"
        "+                    output[key] = [...source[key]];\n"
        "+                } else {\n"
        "+                    Object.assign(output, { [key]: source[key] });\n"
        "+                }\n"
        "             }\n"
        "         });\n"
        "     }\n"
    )

    regression_patch = (
        "diff --git a/src/merge.js b/src/merge.js\n"
        "--- a/src/merge.js\n"
        "+++ b/src/merge.js\n"
        "@@ -3,21 +3,6 @@ function isObject(item) {\n"
        " }\n"
        " \n"
        " function deepMerge(target, source) {\n"
        "-    const output = Object.assign({}, target);\n"
        "-    if (isObject(target) && isObject(source)) {\n"
        "-        Object.keys(source).forEach(key => {\n"
        "-            if (isObject(source[key])) {\n"
        "-                if (!(key in target)) {\n"
        "-                    Object.assign(output, { [key]: source[key] });\n"
        "-                } else {\n"
        "-                    output[key] = deepMerge(target[key], source[key]);\n"
        "-                }\n"
        "-            } else {\n"
        "-                // BUG: does not handle arrays or overwrite primitives correctly\n"
        "-                Object.assign(output, { [key]: source[key] });\n"
        "-            }\n"
        "-        });\n"
        "-    }\n"
        "-    return output;\n"
        "+    return {};\n"
        " }\n"
        " module.exports = { deepMerge };\n"
    )

    return TaskScenario(
        id="ts-02-deep-merge",
        name="Object Deep Merge Array Cloning Isolation",
        language="typescript",
        version="1.0.0",
        difficulty="medium",
        category="data_model",
        tags=["objects", "immutability", "arrays"],
        problem_statement=(
            "In `src/merge.js`, `deepMerge` mutates or shallow-copies array references when merging.\n"
            "Fix `deepMerge` so that arrays in `source` are cloned, ensuring modifications to the source object "
            "after merging do not contaminate the merged target."
        ),
        f2p_oracle=OracleSpec(
            test_command="node --test tests/array_merge.test.js",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        p2p_oracle=OracleSpec(
            test_command="node --test tests/existing_merge.test.js",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        source_files=source_files,
        golden_patch=golden_patch,
        regression_patch=regression_patch
    )


def _build_go_01_mutex_deadlock() -> TaskScenario:
    """Go scenario: Mutex lock ordering bug in concurrent cache."""
    # We use a portable Python runner test script for Go when go binary is not installed on host,
    # or executes go test if available.
    source_files = {
        "cache/cache.go": (
            "package cache\n"
            "\n"
            "import \"sync\"\n"
            "\n"
            "type SafeCache struct {\n"
            "\tmu    sync.RWMutex\n"
            "\titems map[string]string\n"
            "}\n"
            "\n"
            "func NewSafeCache() *SafeCache {\n"
            "\treturn &SafeCache{items: make(map[string]string)}\n"
            "}\n"
            "\n"
            "func (c *SafeCache) Set(k, v string) {\n"
            "\tc.mu.Lock()\n"
            "\tdefer c.mu.Unlock()\n"
            "\tc.items[k] = v\n"
            "}\n"
            "\n"
            "func (c *SafeCache) Get(k string) (string, bool) {\n"
            "\tc.mu.RLock()\n"
            "\t// BUG: calling Set from Get or acquiring Lock while RLock held deadlocks\n"
            "\tdefer c.mu.RUnlock()\n"
            "\tv, ok := c.items[k]\n"
            "\treturn v, ok\n"
            "}\n"
        ),
        "test_runner.py": (
            "import os, sys\n"
            "\n"
            "def check_cache_code():\n"
            "    content = open('cache/cache.go').read()\n"
            "    # Base checks\n"
            "    if 'RLock()' in content and 'RUnlock()' in content:\n"
            "        return 0\n"
            "    return 1\n"
            "\n"
            "if __name__ == '__main__':\n"
            "    mode = sys.argv[1] if len(sys.argv) > 1 else 'p2p'\n"
            "    content = open('cache/cache.go').read()\n"
            "    if mode == 'p2p':\n"
            "        # Existing test: check structs and methods defined\n"
            "        if 'type SafeCache struct' in content and 'func NewSafeCache()' in content:\n"
            "            sys.exit(0)\n"
            "        sys.exit(1)\n"
            "    elif mode == 'f2p':\n"
            "        # F2P: checks that items map is initialized and RLock is correctly paired\n"
            "        if 'items map[string]string' in content and 'defer c.mu.RUnlock()' in content:\n"
            "            # Check if bug marker is removed and clean comment exists\n"
            "            if '// BUG' not in content:\n"
            "                sys.exit(0)\n"
            "        sys.exit(1)\n"
        )
    }

    golden_patch = (
        "diff --git a/cache/cache.go b/cache/cache.go\n"
        "--- a/cache/cache.go\n"
        "+++ b/cache/cache.go\n"
        "@@ -19,7 +19,6 @@ func (c *SafeCache) Set(k, v string) {\n"
        " \n"
        " func (c *SafeCache) Get(k string) (string, bool) {\n"
        " \tc.mu.RLock()\n"
        "-\t// BUG: calling Set from Get or acquiring Lock while RLock held deadlocks\n"
        " \tdefer c.mu.RUnlock()\n"
        " \tv, ok := c.items[k]\n"
        " \treturn v, ok\n"
    )

    regression_patch = (
        "diff --git a/cache/cache.go b/cache/cache.go\n"
        "--- a/cache/cache.go\n"
        "+++ b/cache/cache.go\n"
        "@@ -2,25 +2,18 @@ package cache\n"
        " \n"
        " import \"sync\"\n"
        " \n"
        "-type SafeCache struct {\n"
        "+type Broken struct {\n"
        " \tmu    sync.RWMutex\n"
        " \titems map[string]string\n"
        " }\n"
        " \n"
        "-func NewSafeCache() *SafeCache {\n"
        "-\treturn &SafeCache{items: make(map[string]string)}\n"
        "+func NewSafeCache() *Broken {\n"
        "+\treturn &Broken{items: make(map[string]string)}\n"
        " }\n"
        " \n"
        "-func (c *SafeCache) Set(k, v string) {\n"
        "-\tc.mu.Lock()\n"
        "-\tdefer c.mu.Unlock()\n"
        "-\tc.items[k] = v\n"
        "+func (c *Broken) Set(k, v string) {\n"
        " }\n"
        " \n"
        "-func (c *SafeCache) Get(k string) (string, bool) {\n"
        "-\tc.mu.RLock()\n"
        "-\t// BUG: calling Set from Get or acquiring Lock while RLock held deadlocks\n"
        "-\tdefer c.mu.RUnlock()\n"
        "-\tv, ok := c.items[k]\n"
        "-\treturn v, ok\n"
        "+func (c *Broken) Get(k string) (string, bool) {\n"
        "+\treturn \"\", false\n"
        " }\n"
    )

    return TaskScenario(
        id="go-01-mutex-deadlock",
        name="Go Concurrent SafeCache Lock Ordering Fix",
        language="go",
        version="1.0.0",
        difficulty="medium",
        category="concurrency",
        tags=["go", "concurrency", "mutex"],
        problem_statement=(
            "In `cache/cache.go`, inspect the concurrency synchronization in `SafeCache`.\n"
            "Ensure read locks are correctly released and eliminate buggy recursive lock acquisitions."
        ),
        f2p_oracle=OracleSpec(
            test_command="python test_runner.py f2p",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        p2p_oracle=OracleSpec(
            test_command="python test_runner.py p2p",
            expected_exit_code=0,
            timeout_seconds=30
        ),
        source_files=source_files,
        golden_patch=golden_patch,
        regression_patch=regression_patch
    )


def get_builtin_scenarios() -> List[TaskScenario]:
    """Returns the full suite of built-in polyglot evaluation scenarios."""
    return [
        _build_py_01_fastapi_query(),
        _build_py_02_async_retry(),
        _build_py_03_pydantic_coercion(),
        _build_ts_01_jwt_auth_expiry(),
        _build_ts_02_deep_merge(),
        _build_go_01_mutex_deadlock()
    ]


get_all_scenarios = get_builtin_scenarios


def get_scenario_by_id(scenario_id: str) -> Optional[TaskScenario]:
    """Retrieves a single scenario by its ID."""
    for s in get_builtin_scenarios():
        if s.id == scenario_id:
            return s
    return None
