import os
import pytest


def test_alpha():
    assert 1 + 1 == 2


def test_beta():
    assert 'abc'.upper() == 'ABC'


def test_gamma():
    if os.environ.get('TEN_SKIP_GAMMA') == '1':
        pytest.skip('synthetic skip')
    assert len([1, 2]) == 2


def test_delta():
    assert 3 * 3 == 9
