import warnings

from shapely.geometry import Point

from ricco.util.decorator import check_shapely
from ricco.util.decorator import check_str


@check_str
def _to_upper(x):
  return x.upper()


@check_shapely
def _get_x(x):
  return x.x


def test_check_str_positional():
  assert _to_upper('abc') == 'ABC'
  assert _to_upper(None) is None


def test_check_str_with_kwargs():
  assert _to_upper(x='abc') == 'ABC'
  assert _to_upper(x=None) is None
  with warnings.catch_warnings(record=True) as record:
    warnings.simplefilter('always')
    assert _to_upper(x=123) is None
    assert len(record) == 1


def test_check_shapely_with_kwargs():
  assert _get_x(Point(1, 2)) == 1.0
  assert _get_x(x=Point(1, 2)) == 1.0
  assert _get_x(x=None) is None
  with warnings.catch_warnings(record=True) as record:
    warnings.simplefilter('always')
    assert _get_x(x='abc') is None
    assert len(record) == 1
