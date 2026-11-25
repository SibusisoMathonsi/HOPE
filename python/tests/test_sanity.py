"""Sanity test to verify test framework is working"""

import pytest


def test_basic_sanity():
    """Most basic test: 1 == 1"""
    assert 1 == 1


def test_string_equality():
    """Test string comparison"""
    assert "HOPE" == "HOPE"


def test_list_operations():
    """Test list operations"""
    items = [1, 2, 3, 4, 5]
    assert len(items) == 5
    assert sum(items) == 15


class TestClassicStyle:
    """Test class-based test organization"""

    def test_method_one(self):
        assert True

    def test_method_two(self):
        assert 2 + 2 == 4


@pytest.mark.parametrize(
    "a,b,expected",
    [
        (2, 2, 4),
        (5, 3, 8),
        (10, -5, 5),
    ],
)
def test_parameterized_addition(a, b, expected):
    """Parameterized test for addition"""
    assert a + b == expected
