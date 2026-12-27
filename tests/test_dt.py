from datetime import date
from datetime import datetime

import pytest
from dateutil.parser import ParserError

from ricco.util import dt as dt_module
from ricco.util.dt import DT2
from ricco.util.dt import auto2date
from ricco.util.dt import excel2date
from ricco.util.dt import is_valid_date


def test_auto2date():
  assert auto2date('2020-01-01') == datetime(2020, 1, 1)
  assert auto2date('2020-01') == datetime(2020, 1, 1)
  assert auto2date('2020/01/01') == datetime(2020, 1, 1)
  assert auto2date('2020/01') == datetime(2020, 1, 1)
  assert auto2date('2020年1月1日') == datetime(2020, 1, 1)
  assert auto2date('2020年1月') == datetime(2020, 1, 1)
  assert auto2date('2020.1.1') == datetime(2020, 1, 1)
  assert auto2date('2020.1') == datetime(2020, 1, 1)
  assert auto2date(None) is None
  assert auto2date(123) is None
  assert auto2date('') is None


def test_is_valid_date():
  assert is_valid_date('2020-01-01') is True
  assert is_valid_date('2020/01/01') is True
  assert is_valid_date('20200101') is True
  assert is_valid_date('not a date') is False
  assert is_valid_date('') is False
  assert is_valid_date(None) is False


def test_excel2date():
  result = excel2date('2020-01-01')
  assert isinstance(result, str)
  assert '2020' in result

  result_date = excel2date('2020-01-01', date_type='date')
  assert isinstance(result_date, (date, datetime))


def test_dt2_methods_do_not_mutate_base_instance():
  base = DT2('2024-01-31')
  assert base.date_move(months=-1).get() == date(2023, 12, 31)
  assert base.date == date(2024, 1, 31)
  assert base.first_day_of_this_month.get() == date(2024, 1, 1)
  assert base.last_day_of_this_month.get() == date(2024, 1, 31)
  assert base.monday_of_this_week.get() == date(2024, 1, 29)
  assert base.date == date(2024, 1, 31)
  moved = base.date_move(months=1)
  assert moved is not base
  assert base.date == date(2024, 1, 31)


def test_dt2_chained_calls_are_independent():
  result = DT2('2024-01-31').date_move(months=-1).first_day_of_this_month
  assert result.get() == date(2023, 12, 1)
  assert result.last_day_of_this_month.get() == date(2023, 12, 31)
  d = DT2('2024-05-15')
  assert d.monday_of_this_week.get() == date(2024, 5, 13)
  assert d.date == date(2024, 5, 15)
  assert DT2('2024-05-13').monday_of_this_week.get() == date(2024, 5, 13)
  assert DT2('2024-02-10').last_day_of_this_month.get() == date(2024, 2, 29)
  assert DT2('2024-12-31').last_day_of_this_month.get() == date(2024, 12, 31)
  assert DT2('2024-01-31').tomorrow.get() == date(2024, 2, 1)
  assert DT2('2024-01-31').yesterday.get() == date(2024, 1, 30)
  assert DT2('2024-03-01').day_half_year_ago.get() == date(2023, 9, 1)


def test_auto2date_fallback_to_pandas(monkeypatch):
  def _raise_parser(*args, **kwargs):
    raise ParserError('fallback')

  monkeypatch.setattr(dt_module, 'parse', _raise_parser)
  assert auto2date('2020-01-01') == datetime(2020, 1, 1)
  assert auto2date('2020年1月1日') == datetime(2020, 1, 1)


def test_auto2date_fallback_to_infer_format(monkeypatch):
  def _raise_parser(*args, **kwargs):
    raise ParserError('fallback')

  def _raise_value_error(*args, **kwargs):
    raise ValueError('unable to parse')

  monkeypatch.setattr(dt_module, 'parse', _raise_parser)
  monkeypatch.setattr(dt_module, 'to_datetime', _raise_value_error)
  assert auto2date('2020-01-01') == datetime(2020, 1, 1)
  assert auto2date('2020/01/01') == datetime(2020, 1, 1)
  assert auto2date('2020.1.1') == datetime(2020, 1, 1)
  assert auto2date('2020年1月1日') == datetime(2020, 1, 1)
  assert auto2date('2020年1月') == datetime(2020, 1, 1)
  assert auto2date('2020年1月1日12时') == datetime(2020, 1, 1, 12)
  assert auto2date('2020年1月1日2时') == datetime(2020, 1, 1, 2)
  assert auto2date(datetime(2020, 1, 1)) == datetime(2020, 1, 1)


def test_auto2date_invalid_input(monkeypatch):
  def _raise_parser(*args, **kwargs):
    raise ParserError('fallback')

  monkeypatch.setattr(dt_module, 'parse', _raise_parser)
  assert auto2date('not a date') is None
  assert auto2date('not a date', errors='ignore') is None
  with pytest.raises(ValueError, match='无法识别的日期格式'):
    auto2date('not a date', errors='raise')
  with pytest.raises(AssertionError):
    auto2date('2020-01-01', errors='unknown')


def test_auto2date_invalid_uses_public_value_error():
  assert auto2date('not a date') is None
  with pytest.raises(ValueError, match='无法识别的日期格式'):
    auto2date('not a date', errors='raise')
  with pytest.raises(ValueError):
    auto2date('2020-02-30')
  assert not hasattr(dt_module, 'DateParseError')
