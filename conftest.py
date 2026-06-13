"""Pytest collection configuration.

collect_ignore excludes non-test files and demo directories from pytest's
automatic collection. See pyproject.toml [tool.pytest.ini_options] for
additional norecursedirs settings.
"""

collect_ignore = ["setup.py", "faketests"]
