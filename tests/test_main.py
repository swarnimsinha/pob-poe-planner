"""Tests for main.py CLI argument parsing."""

from main import _build_argument_parser


class TestArgDefaults:
    def test_filter_top_n_default_is_zero(self):
        parser = _build_argument_parser()
        args = parser.parse_args(["https://pobb.in/abc"])
        assert args.filter_top_n == 0

    def test_verbose_defaults_false(self):
        parser = _build_argument_parser()
        args = parser.parse_args(["https://pobb.in/abc"])
        assert args.verbose is False

    def test_verbose_flag_sets_true(self):
        parser = _build_argument_parser()
        args = parser.parse_args(["https://pobb.in/abc", "--verbose"])
        assert args.verbose is True

    def test_filter_top_n_can_be_set(self):
        parser = _build_argument_parser()
        args = parser.parse_args(["https://pobb.in/abc", "--filter-top-n", "3"])
        assert args.filter_top_n == 3
