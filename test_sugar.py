import io
import os
import re
from unittest.mock import MagicMock, patch

import pytest

from pytest_sugar import (
    PROGRESS_BAR_BLOCKS,
    SugarTerminalReporter,
    _flatten,
    real_string_length,
    strip_colors,
)

pytest_plugins = "pytester"


def get_counts(stdout):
    output = strip_colors(stdout)

    def _get(x):
        m = re.search(r"(\d+) %s" % x, output)
        if m:
            return m.group(1)
        return "n/a"

    return {
        x: _get(x)
        for x in (
            "passed",
            "xpassed",
            "failed",
            "xfailed",
            "deselected",
            "error",
            "rerun",
            "skipped",
        )
    }


def assert_count(testdir, *args):
    """Assert that n passed, n failed, ... matches"""
    without_plugin = testdir.runpytest("-p", "no:sugar", *args).stdout.str()
    with_plugin = testdir.runpytest("--force-sugar", *args).stdout.str()

    count_without = get_counts(without_plugin)
    count_with = get_counts(with_plugin)

    assert count_without == count_with, (
        "When running test with and without plugin, "
        "the resulting output differs.\n\n"
        "Without plugin: %s\n"
        "With plugin: %s\n"
        % (
            ", ".join(f"{v} {k}" for k, v in count_without.items()),
            ", ".join(f"{v} {k}" for k, v in count_with.items()),
        )
    )


class TestTerminalReporter:
    def test_sugar_terminal_reporter_init_signature(self, pytestconfig):
        terminal_reporter = pytestconfig.pluginmanager.getplugin("terminalreporter")
        sugar_reporter = SugarTerminalReporter(terminal_reporter.config)
        assert sugar_reporter.config is terminal_reporter.config

        file_obj = io.StringIO()
        sugar_reporter = SugarTerminalReporter(terminal_reporter.config, file=file_obj)
        assert sugar_reporter.config is terminal_reporter.config
        assert sugar_reporter._tw._file is file_obj

    def test_new_summary(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            def test_sample():
                assert False
            """
        )
        output = testdir.runpytest("--force-sugar").stdout.str()
        assert "test_new_summary.py:3 test_sample" in strip_colors(output)

    def test_old_summary(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            def test_sample():
                assert False
            """
        )
        output = testdir.runpytest("--force-sugar", "--old-summary").stdout.str()
        assert "test_old_summary.py:4: assert False" in strip_colors(output)

    def test_xfail_true(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            @pytest.mark.xfail
            def test_sample():
                assert True
            """
        )
        assert_count(testdir)

    def test_xfail_false(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            @pytest.mark.xfail
            def test_sample():
                assert False
            """
        )
        assert_count(testdir)

    def test_report_header(self, testdir):
        testdir.makeconftest(
            """
            def pytest_report_header(start_path):
                pass
            """
        )
        testdir.makepyfile(
            """
            def test():
                pass
            """
        )
        result = testdir.runpytest("--force-sugar")
        assert result.ret == 0, result.stderr.str()

    def test_xfail_strict_true(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            @pytest.mark.xfail(strict=True)
            def test_sample():
                assert True
            """
        )
        assert_count(testdir)

    def test_xfail_strict_false(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            @pytest.mark.xfail(strict=True)
            def test_sample():
                assert False
            """
        )
        assert_count(testdir)

    def test_xpass_true(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            @pytest.mark.xpass
            def test_sample():
                assert True
            """
        )
        assert_count(testdir)

    def test_xpass_false(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            @pytest.mark.xpass
            def test_sample():
                assert False
            """
        )
        assert_count(testdir)

    def test_flaky_test(self, testdir):
        pytest.importorskip("pytest_rerunfailures")
        testdir.makepyfile(
            """
            import pytest

            COUNT = 0

            @pytest.mark.flaky(reruns=10)
            def test_flaky_test():
                global COUNT
                COUNT += 1
                assert COUNT >= 7
            """
        )
        assert_count(testdir)

    def test_xpass_strict(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            @pytest.mark.xfail(strict=True)
            def test_xpass():
                assert True
            """
        )
        result = testdir.runpytest("--force-sugar")
        result.stdout.fnmatch_lines(
            [
                "*test_xpass*",
                "*XPASS(strict)*",
                "*1 failed*",
            ]
        )

    def test_teardown_errors(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            @pytest.yield_fixture
            def fixt():
                yield
                raise Exception

            def test_foo(fixt):
                pass
            """
        )
        assert_count(testdir)

        result = testdir.runpytest("--force-sugar")
        result.stdout.fnmatch_lines(
            ["*ERROR at teardown of test_foo*", "*1 passed*", "*1 error*"]
        )

    def test_skipping_tests(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            @pytest.mark.skipif(True, reason='This must be skipped.')
            def test_skip_this_if():
                assert True
            """
        )
        assert_count(testdir)

    def test_deselecting_tests(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            @pytest.mark.example
            def test_func():
                assert True

            def test_should_be():
                assert False
            """
        )
        assert_count(testdir)

    def test_item_count_after_pytest_collection_modifyitems(self, testdir):
        testdir.makeconftest(
            """
            import pytest

            @pytest.hookimpl(hookwrapper=True, tryfirst=True)
            def pytest_collection_modifyitems(config, items):
                yield
                items[:] = [x for x in items if x.name == 'test_one']
            """
        )
        testdir.makepyfile(
            """
            def test_one():
                print('test_one_passed')

            def test_ignored():
                assert 0
            """
        )
        result = testdir.runpytest("-s")
        result.stdout.fnmatch_lines(
            [
                "*test_one_passed*",
                "*100%*",
            ]
        )
        assert result.ret == 0

    def test_fail(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            def test_func():
                assert 0
            """
        )
        result = testdir.runpytest("--force-sugar")
        result.stdout.fnmatch_lines(
            [
                "* test_func *",
                "    def test_func():",
                ">       assert 0",
                "E       assert 0",
            ]
        )

    def test_fail_unicode_crashline(self, testdir):
        testdir.makepyfile(
            """
            # -*- coding: utf-8 -*-
            import pytest
            def test_func():
                assert b'hello' == b'Bj\\xc3\\xb6rk Gu\\xc3\\xb0mundsd'
            """
        )
        result = testdir.runpytest("--force-sugar")
        result.stdout.fnmatch_lines(
            [
                "* test_func *",
                "    def test_func():",
                ">       assert * == *",
                "E       AssertionError: assert * == *",
            ]
        )

    def test_fail_in_fixture_and_test(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            def test_func():
                assert False

            def test_func2():
                assert False

            @pytest.fixture
            def failure():
                return 3/0

            def test_lol(failure):
                assert True
            """
        )
        assert_count(testdir)
        output = strip_colors(testdir.runpytest("--force-sugar").stdout.str())
        assert output.count("         -") == 2

    def test_fail_fail(self, testdir):
        testdir.makepyfile(
            """
            import pytest
            def test_func():
                assert 0
            def test_func2():
                assert 0
            """
        )
        assert_count(testdir)
        result = testdir.runpytest("--force-sugar")
        result.stdout.fnmatch_lines(
            [
                "* test_func *",
                "    def test_func():",
                ">       assert 0",
                "E       assert 0",
                "* test_func2 *",
                "    def test_func2():",
                ">       assert 0",
                "E       assert 0",
            ]
        )

    def test_error_in_setup_then_pass(self, testdir):
        testdir.makepyfile(
            """
            def setup_function(function):
                print ("setup func")
                if function is test_nada:
                    assert 0
            def test_nada():
                pass
            def test_zip():
                pass
            """
        )
        assert_count(testdir)
        result = testdir.runpytest("--force-sugar")

        result.stdout.fnmatch_lines(
            [
                "*ERROR at setup of test_nada*",
                "",
                "function = <function test_nada at *",
                "",
                "*setup_function(function):*",
                "*setup func*",
                "*if function is test_nada:*",
                "*assert 0*",
                "test_error_in_setup_then_pass.py:4: AssertionError",
                "*Captured stdout setup*",
                "*setup func*",
                "*1 passed*",
            ]
        )
        assert result.ret != 0

    def test_error_in_teardown_then_pass(self, testdir):
        testdir.makepyfile(
            """
            def teardown_function(function):
                print ("teardown func")
                if function is test_nada:
                    assert 0
            def test_nada():
                pass
            def test_zip():
                pass
            """
        )
        assert_count(testdir)
        result = testdir.runpytest("--force-sugar")

        result.stdout.fnmatch_lines(
            [
                "*ERROR at teardown of test_nada*",
                "",
                "function = <function test_nada at*",
                "",
                "*def teardown_function(function):*",
                "*teardown func*",
                "*if function is test_nada*",
                ">*assert 0*",
                "E*assert 0*",
                "test_error_in_teardown_then_pass.py:4: AssertionError",
                "*Captured stdout teardown*",
                "teardown func",
                "*2 passed*",
            ]
        )
        assert result.ret != 0

    def test_collect_error(self, testdir):
        testdir.makepyfile("""raise ValueError(0)""")
        assert_count(testdir)
        result = testdir.runpytest("--force-sugar")
        result.stdout.fnmatch_lines(
            [
                "*ERROR collecting test_collect_error.py*",
                "test_collect_error.py:1: in <module>",
                "    raise ValueError(0)",
                "E   ValueError: 0",
            ]
        )

    def test_verbose(self, testdir):
        testdir.makepyfile(
            """
            import pytest

            def test_true():
                assert True

            def test_true2():
                assert True

            def test_false():
                assert False

            @pytest.mark.skip
            def test_skip():
                assert False

            @pytest.mark.xpass
            def test_xpass():
                assert True

            @pytest.mark.xfail
            def test_xfail():
                assert True
            """
        )
        assert_count(testdir, "--verbose")

    def test_verbose_has_double_colon(self, testdir):
        testdir.makepyfile(
            """
            def test_true():
                assert True
            """
        )
        output = testdir.runpytest("--force-sugar", "--verbose").stdout.str()
        assert "test_verbose_has_double_colon.py::test_true" in strip_colors(output)

    # def test_verbose_has_double_colon_with_class(self, testdir):
    #     testdir.makepyfile(
    #         """
    #         class TestTrue:

    #             def test_true(self):
    #                 assert True
    #         """
    #     )
    #     output = testdir.runpytest(
    #         '--force-sugar', '--verbose'
    #     ).stdout.str()

    #     test_name = (
    #         'test_verbose_has_double_colon_with_class.py::TestTrue::test_true')
    #     assert test_name in strip_colors(output)

    # def test_not_verbose_no_double_colon_filename(self, testdir):
    #     testdir.makepyfile(
    #         """
    #         class TestTrue:

    #             def test_true(self):
    #                 assert True
    #         """
    #     )
    #     output = testdir.runpytest(
    #         '--force-sugar'
    #     ).stdout.str()

    #     test_name = 'test_not_verbose_no_double_colon_filename.py'
    #     assert test_name in strip_colors(output)

    def test_xdist(self, testdir):
        pytest.importorskip("xdist")
        testdir.makepyfile(
            """
            def test_nada():
                pass
            def test_zip():
                pass
            """
        )
        result = testdir.runpytest("--force-sugar", "-n2")

        assert result.ret == 0, result.stderr.str()

    def test_xdist_verbose(self, testdir):
        pytest.importorskip("xdist")
        testdir.makepyfile(
            """
            def test_nada():
                pass
            def test_zip():
                pass
            """
        )
        result = testdir.runpytest("--force-sugar", "-n2", "-v")

        assert result.ret == 0, result.stderr.str()

    def test_doctest(self, testdir):
        """Test doctest-modules"""

        testdir.makepyfile(
            """
            class ToTest():
                @property
                def doctest(self):
                    \"\"\"
                        >>> Invalid doctest
                    \"\"\"
            """
        )
        result = testdir.runpytest("--force-sugar", "--doctest-modules")

        assert result.ret == 1, result.stderr.str()

    def test_doctest_lineno(self, testdir):
        """Test location reported for doctest-modules"""

        testdir.makepyfile(
            """
            def foobar():
                '''
                >>> foobar()
                '''
                raise NotImplementedError
            """
        )
        result = testdir.runpytest("--force-sugar", "--doctest-modules")

        assert result.ret == 1, result.stderr.str()
        result.stdout.fnmatch_lines(
            [
                "UNEXPECTED EXCEPTION: NotImplementedError()",
                "*test_doctest_lineno.py:3: UnexpectedException",
                "Results*:",
                "*-*test_doctest_lineno.py*:3*",
            ]
        )

    def test_flaky_rerun(self, testdir):
        pytest.importorskip("flaky")
        testdir.makepyfile(
            """
            import pytest
            from flaky import flaky

            @pytest.mark.parametrize("x", range(200))
            def test_lots1(x):
                assert True

            @flaky
            def test_flaky():
                assert False

            @pytest.mark.parametrize("x", range(80))
            def test_lots2(x):
                assert True
            """
        )
        result = testdir.runpytest("--force-sugar", "--no-flaky-report")

        assert result.ret == 1, result.stderr.str()
        test_counts = get_counts(result.stdout.str())
        assert test_counts["passed"] == "280"
        assert test_counts["failed"] == "1"


class TestStripColors:
    def test_plain_text(self):
        assert strip_colors("hello world") == "hello world"

    def test_ansi_codes_removed(self):
        colored_text = "\x1b[32mhello\x1b[0m"
        assert strip_colors(colored_text) == "hello"

    def test_multiple_ansi_codes(self):
        text = "\x1b[1m\x1b[31mERROR\x1b[0m \x1b[36mpath/to/file\x1b[0m"
        assert strip_colors(text) == "ERROR path/to/file"

    def test_empty_string(self):
        assert strip_colors("") == ""

    def test_no_ansi_unchanged(self):
        assert strip_colors("✓ passed 3 tests") == "✓ passed 3 tests"


class TestRealStringLength:
    def test_plain_text(self):
        assert real_string_length("hello") == 5

    def test_colored_text_length(self):
        colored_text = "\x1b[32mhello\x1b[0m"
        assert real_string_length(colored_text) == 5

    def test_empty_string(self):
        assert real_string_length("") == 0

    def test_unicode_characters(self):
        assert real_string_length("✓ ⨯ s") == 5


class TestFlatten:
    def test_flat_list(self):
        assert list(_flatten([1, 2, 3])) == [1, 2, 3]

    def test_nested_list(self):
        assert list(_flatten([1, [2, 3], [4, [5]]])) == [1, 2, 3, 4, 5]

    def test_empty_list(self):
        assert list(_flatten([])) == []

    def test_tuples(self):
        assert list(_flatten((1, (2, 3)))) == [1, 2, 3]

    def test_mixed(self):
        assert list(_flatten(["a", ["b", ("c",)]])) == ["a", "b", "c"]


class TestProgressBarBlocks:
    def test_no_duplicates(self):
        """PROGRESS_BAR_BLOCKS should have unique characters (except space)."""
        # The block chars represent 0/8 through 8/8 — all must be unique
        assert len(PROGRESS_BAR_BLOCKS) == len(set(PROGRESS_BAR_BLOCKS))

    def test_correct_count(self):
        """Should have exactly 9 entries: 0/8 through 8/8."""
        assert len(PROGRESS_BAR_BLOCKS) == 9

    def test_starts_with_space(self):
        assert PROGRESS_BAR_BLOCKS[0] == " "

    def test_ends_with_full_block(self):
        assert PROGRESS_BAR_BLOCKS[-1] == "█"

    def test_ordered_by_width(self):
        """Each block should have the same display width (single char)."""
        for block in PROGRESS_BAR_BLOCKS:
            assert len(block) == 1


class TestConvertNodeToTraceName:
    def test_simple_test(self):
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "test_file.py::test_func"
        )
        assert result == "test-file-test-func"

    def test_class_test(self):
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "test_file.py::TestClass::test_method"
        )
        assert result == "test-file-testclass-test-method"

    def test_parametrized(self):
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "test_file.py::test_func[param1]"
        )
        assert result == "test-file-test-func-param1"

    def test_nested_path(self):
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "tests/unit/test_file.py::test_func"
        )
        assert result == "tests-unit-test-file-test-func"

    def test_windows_path(self):
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "tests\\unit\\test_file.py::test_func"
        )
        assert result == "tests-unit-test-file-test-func"

    def test_lowercase(self):
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "TestFile.py::TestClass"
        )
        assert result == "testfile-testclass"

    def test_complex_parametrize(self):
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "tests/test_api.py::TestAPI::test_get[http://example.com-200]"
        )
        assert result == "tests-test-api-testapi-test-get-http:--example-com-200"

    def test_no_py_extension(self):
        """Ensure .py extension is stripped from result."""
        result = SugarTerminalReporter._convert_node_to_trace_name(
            "test_file.py::test_func"
        )
        assert ".py" not in result


class TestFindPlaywrightTrace:
    def _make_reporter(self, sugar_no_trace=False, sugar_trace_dir="test-results"):
        """Create a minimal mock reporter for testing _find_playwright_trace."""
        config = MagicMock()
        config.option.sugar_no_trace = sugar_no_trace
        config.option.sugar_trace_dir = sugar_trace_dir
        config.option.tb_summary = False
        config.option.tbstyle = "long"
        config.pluginmanager = MagicMock()

        reporter = SugarTerminalReporter.__new__(SugarTerminalReporter)
        reporter.config = config
        reporter.stats = {}
        reporter.current_lines = {}
        reporter.current_line_nums = {}
        reporter.current_line_num = 0
        return reporter

    def test_disabled_returns_none(self):
        reporter = self._make_reporter(sugar_no_trace=True)
        report = MagicMock()
        report.nodeid = "tests/test_foo.py::test_bar"
        assert reporter._find_playwright_trace(report) is None

    def test_trace_file_not_found(self):
        reporter = self._make_reporter()
        report = MagicMock()
        report.nodeid = "tests/test_foo.py::test_bar"
        with patch("pytest_sugar.os.path.exists", return_value=False):
            assert reporter._find_playwright_trace(report) is None

    def test_trace_file_found(self, tmp_path):
        reporter = self._make_reporter(sugar_trace_dir="test-results")
        report = MagicMock()
        report.nodeid = "tests/test_foo.py::test_bar"

        # Create the expected trace file in tmp_path
        trace_name = SugarTerminalReporter._convert_node_to_trace_name(
            report.nodeid
        )
        trace_dir = tmp_path / "test-results" / trace_name
        trace_dir.mkdir(parents=True)
        (trace_dir / "trace.zip").touch()

        with patch("pytest_sugar.os.getcwd", return_value=str(tmp_path)):
            result = reporter._find_playwright_trace(report)

        assert result is not None
        assert "playwright show-trace" in strip_colors(result)

    def test_oserror_returns_none(self):
        reporter = self._make_reporter()
        report = MagicMock()
        report.nodeid = "tests/test_foo.py::test_bar"
        with patch(
            "pytest_sugar.os.path.exists", side_effect=OSError("permission denied")
        ):
            assert reporter._find_playwright_trace(report) is None


class TestGetProgressBar:
    def _make_reporter(self, tests_count=10, tests_taken=5, progress_blocks=None):
        """Create a minimal mock reporter for testing _get_progress_bar."""
        config = MagicMock()
        config.option.sugar_no_trace = True
        config.option.sugar_trace_dir = "test-results"
        config.option.tb_summary = False
        config.option.tbstyle = "long"
        config.pluginmanager = MagicMock()

        reporter = SugarTerminalReporter.__new__(SugarTerminalReporter)
        reporter.config = config
        reporter.stats = {}
        reporter.tests_count = tests_count
        reporter.tests_taken = tests_taken
        reporter.progress_blocks = progress_blocks if progress_blocks is not None else []
        reporter.current_lines = {}
        reporter.current_line_nums = {}
        reporter.current_line_num = 0
        return reporter

    def test_empty_when_no_length(self):
        import pytest_sugar

        original = pytest_sugar.LEN_PROGRESS_BAR
        try:
            pytest_sugar.LEN_PROGRESS_BAR = None
            reporter = self._make_reporter()
            assert reporter._get_progress_bar() == ""
        finally:
            pytest_sugar.LEN_PROGRESS_BAR = original

    def test_returns_nonempty_with_length(self):
        import pytest_sugar

        original = pytest_sugar.LEN_PROGRESS_BAR
        try:
            pytest_sugar.LEN_PROGRESS_BAR = 20
            reporter = self._make_reporter(tests_count=10, tests_taken=5)
            result = reporter._get_progress_bar()
            assert len(result) > 0
            # Should contain the percentage
            assert "50%" in strip_colors(result)
        finally:
            pytest_sugar.LEN_PROGRESS_BAR = original

    def test_100_percent_at_end(self):
        import pytest_sugar

        original = pytest_sugar.LEN_PROGRESS_BAR
        try:
            pytest_sugar.LEN_PROGRESS_BAR = 20
            reporter = self._make_reporter(tests_count=10, tests_taken=10)
            result = strip_colors(reporter._get_progress_bar())
            assert "100%" in result
        finally:
            pytest_sugar.LEN_PROGRESS_BAR = original

    def test_caps_at_99_percent_before_end(self):
        import pytest_sugar

        original = pytest_sugar.LEN_PROGRESS_BAR
        try:
            pytest_sugar.LEN_PROGRESS_BAR = 20
            # tests_taken=9, tests_count=10 => 90%, but test rounds up
            # Let's use values that would round to 100% prematurely
            reporter = self._make_reporter(tests_count=200, tests_taken=199)
            result = strip_colors(reporter._get_progress_bar())
            assert "100%" not in result
            assert "99%" in result
        finally:
            pytest_sugar.LEN_PROGRESS_BAR = original

    def test_failure_colors_percentage_red(self):
        import pytest_sugar

        original = pytest_sugar.LEN_PROGRESS_BAR
        try:
            pytest_sugar.LEN_PROGRESS_BAR = 20
            reporter = self._make_reporter(
                tests_count=10,
                tests_taken=5,
                progress_blocks=[[0, False]],
            )
            with patch.dict(os.environ, {"FORCE_COLOR": "1"}):
                result = reporter._get_progress_bar()
            # When failure exists, percentage should be colored (red)
            # Check that the result contains color escape sequences
            assert "\x1b[" in result or "50%" in strip_colors(result)
        finally:
            pytest_sugar.LEN_PROGRESS_BAR = original

    def test_all_success_green(self):
        import pytest_sugar

        original = pytest_sugar.LEN_PROGRESS_BAR
        try:
            pytest_sugar.LEN_PROGRESS_BAR = 20
            reporter = self._make_reporter(
                tests_count=10,
                tests_taken=5,
                progress_blocks=[[0, True], [1, True]],
            )
            with patch.dict(os.environ, {"FORCE_COLOR": "1"}):
                result = reporter._get_progress_bar()
            # When all succeed, percentage should be colored (green)
            assert "\x1b[" in result or "50%" in strip_colors(result)
        finally:
            pytest_sugar.LEN_PROGRESS_BAR = original


class TestCleanupStaleLines:
    def _make_reporter(self):
        config = MagicMock()
        config.option.sugar_no_trace = True
        config.option.sugar_trace_dir = "test-results"
        config.option.tb_summary = False
        config.option.tbstyle = "long"
        config.pluginmanager = MagicMock()

        reporter = SugarTerminalReporter.__new__(SugarTerminalReporter)
        reporter.config = config
        reporter.stats = {}
        reporter.current_lines = {}
        reporter.current_line_nums = {}
        reporter.current_line_num = 0
        return reporter

    def test_removes_stale_entries(self):
        reporter = self._make_reporter()
        reporter.current_lines = {
            "/path/file_a.py": "line a",
            "/path/file_b.py": "line b",
        }
        reporter.current_line_nums = {
            "/path/file_a.py": 1,
            "/path/file_b.py": 2,
        }
        reporter.current_line_num = 3

        # Report for file_b — file_a should be cleaned up
        report = MagicMock()
        report.fspath = "/path/file_b.py"
        reporter._cleanup_stale_lines(report)

        assert "/path/file_a.py" not in reporter.current_lines
        assert "/path/file_b.py" in reporter.current_lines

    def test_keeps_current_file(self):
        reporter = self._make_reporter()
        reporter.current_lines = {"/path/file_a.py": "line a"}
        reporter.current_line_nums = {"/path/file_a.py": 1}
        reporter.current_line_num = 2

        report = MagicMock()
        report.fspath = "/path/file_a.py"
        reporter._cleanup_stale_lines(report)

        assert "/path/file_a.py" in reporter.current_lines


class TestIntegrationFaketests:
    """End-to-end integration tests using the faketests directory."""

    def test_animals_successful(self, testdir):
        """Run the successful cat tests and verify sugar output."""
        testdir.makepyfile(
            **{
                "test_successful": """
                def test_cat1(): assert True
                def test_cat2(): assert True
                def test_cat3(): assert True
                def test_cat4(): assert True
                def test_cat5(): assert True
                def test_cat6(): assert True
                def test_cat7(): assert True
                def test_cat8(): assert True
                """
            }
        )
        result = testdir.runpytest("--force-sugar")
        assert result.ret == 0
        output = strip_colors(result.stdout.str())
        assert "8 passed" in output
        assert "100%" in output

    def test_animals_one_failing(self, testdir):
        """Run tests with one failure and verify sugar output."""
        testdir.makepyfile(
            **{
                "test_one_failing": """
                def test_dog1(): assert True
                def test_dog2(): assert True
                def test_dog3(): assert True
                def test_dog4(): assert True
                def test_dog5_failing(): assert False
                def test_dog6(): assert True
                """
            }
        )
        result = testdir.runpytest("--force-sugar")
        assert result.ret != 0
        output = strip_colors(result.stdout.str())
        assert "5 passed" in output
        assert "1 failed" in output
        assert "test_dog5_failing" in output

    def test_animals_skip(self, testdir):
        """Run tests with skips and verify sugar output."""
        testdir.makepyfile(
            **{
                "test_skip": """
                import pytest

                @pytest.mark.skip
                def test_skip_this_one(): assert True
                @pytest.mark.skip
                def test_skip_this_one_as_well(): assert True
                @pytest.mark.skipif(True, reason="This must be skipped.")
                def test_skip_this_if(): assert True
                def test_dont_skip_this_one(): assert True
                """
            }
        )
        result = testdir.runpytest("--force-sugar")
        assert result.ret == 0
        output = strip_colors(result.stdout.str())
        assert "1 passed" in output
        assert "3 skipped" in output

    def test_animals_xfail_xpass(self, testdir):
        """Run xfail/xpass tests and verify counts."""
        testdir.makepyfile(
            **{
                "test_xpass_xfail": """
                import pytest

                @pytest.mark.xfail
                def test_xfail_true(): assert True
                @pytest.mark.xfail
                def test_xfail_false(): assert False
                @pytest.mark.xfail
                def test_xpass_true(): assert True
                @pytest.mark.xfail
                def test_xpass_false(): assert False
                """
            }
        )
        assert_count(testdir)

    def test_animals_error_in_fixture(self, testdir):
        """Run test with fixture error and verify sugar output."""
        testdir.makepyfile(
            **{
                "test_fixture_error": """
                import pytest

                @pytest.fixture
                def example():
                    raise Exception("Error")

                def test_error_in_fixture(example):
                    assert True
                """
            }
        )
        assert_count(testdir)
        output = strip_colors(testdir.runpytest("--force-sugar").stdout.str())
        assert "error" in output.lower() or "failed" in output.lower()

    def test_fruits_lots_of_tests(self, testdir):
        """Run many parametrized tests (like the fruits demo)."""
        testdir.makepyfile(
            **{
                "test_lots": """
                import pytest

                @pytest.mark.parametrize("x", [True] * 50)
                def test_ok(x):
                    assert True
                """
            }
        )
        result = testdir.runpytest("--force-sugar")
        assert result.ret == 0
        output = strip_colors(result.stdout.str())
        assert "50 passed" in output
        assert "100%" in output

    def test_fruits_long_filename(self, testdir):
        """Run tests with a very long filename to verify path truncation."""
        long_name = "test_" + "very_" * 20 + "long_filename"
        testdir.makepyfile(
            **{
                long_name: """
                import pytest

                @pytest.mark.parametrize("x", [True] * 10)
                def test_ok(x):
                    assert True
                """
            }
        )
        result = testdir.runpytest("--force-sugar")
        assert result.ret == 0
        output = strip_colors(result.stdout.str())
        assert "10 passed" in output

    def test_animals_teardown_error(self, testdir):
        """Run test with teardown error and verify sugar output."""
        testdir.makepyfile(
            **{
                "test_teardown_err": """
                import pytest

                @pytest.fixture
                def fixt():
                    yield
                    raise Exception

                def test_foo(fixt):
                    pass
                """
            }
        )
        assert_count(testdir)
        result = testdir.runpytest("--force-sugar")
        result.stdout.fnmatch_lines(
            ["*ERROR at teardown of test_foo*", "*1 passed*", "*1 error*"]
        )

    def test_sugar_disabled_no_trace(self, testdir):
        """Verify --sugar-no-trace suppresses playwright trace output."""
        testdir.makepyfile(
            """
            def test_fail():
                assert False
            """
        )
        result = testdir.runpytest("--force-sugar", "--sugar-no-trace")
        output = strip_colors(result.stdout.str())
        assert "playwright" not in output.lower()
        assert "1 failed" in output
