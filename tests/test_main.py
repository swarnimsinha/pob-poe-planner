"""Tests for main.py CLI argument parsing."""

import argparse


def _build_parser():
    """Re-create the argparse parser from main.py for isolated testing."""
    parser = argparse.ArgumentParser()
    parser.add_argument("build_url")
    parser.add_argument("--league", default="Standard")
    parser.add_argument("--version", default="1", choices=["1", "2"])
    parser.add_argument("--no-api", action="store_true")
    parser.add_argument("--filter-strategy", default="top-n-and",
                        choices=["top-n-and", "none"])
    parser.add_argument("--filter-top-n", type=int, default=0)
    parser.add_argument("--verbose", action="store_true")
    return parser


class TestArgDefaults:
    def test_filter_top_n_default_is_zero(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc"])
        assert args.filter_top_n == 0

    def test_verbose_defaults_false(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc"])
        assert args.verbose is False

    def test_verbose_flag_sets_true(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc", "--verbose"])
        assert args.verbose is True

    def test_filter_top_n_can_be_set(self):
        parser = _build_parser()
        args = parser.parse_args(["https://pobb.in/abc", "--filter-top-n", "3"])
        assert args.filter_top_n == 3
