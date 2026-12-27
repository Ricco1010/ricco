from datetime import date

import pandas as pd
import pytest
from pandas.testing import assert_frame_equal

from ricco.etl.transformer import convert_date
from ricco.etl.transformer import drop_duplicates_by_order
from ricco.etl.transformer import expand_dict_silent
from ricco.etl.transformer import expand_graph
from ricco.etl.transformer import round_by_columns
from ricco.etl.transformer import table2dict

df = pd.DataFrame(
  {
    'a': [1, 2],
    'b': ['a', 'b'],
    'c': [1.1111, 2.2222],
    'd': [0.12344, 0.45678]
  }
)


def test_table2dict():
  assert table2dict(df) == {1: 'a', 2: 'b'}
  assert table2dict(df, 'b', 'c') == {'a': 1.1111, 'b': 2.2222}


def test_round_by_columns():
  assert_frame_equal(
    round_by_columns(df, ['c', 'd']),
    pd.DataFrame(
      {
        'a': [1, 2],
        'b': ['a', 'b'],
        'c': [1.11, 2.22],
        'd': [0.1234, 0.4568]
      }
    )
  )


def test_drop_duplicates_by_order():
  df_input = pd.DataFrame(
    {
      'a': [1, 1, 2, 2, 3],
      'b': ['Y', 'N', 'N', 'Y', 'N'],
    }
  )
  df_res = pd.DataFrame(
    {
      'a': [1, 2, 3],
      'b': ['Y', 'Y', 'N'],
    }
  )
  _df = drop_duplicates_by_order(df_input, 'a', col='b', order=['Y', 'N'])
  assert_frame_equal(_df, df_res)


def test_convert_date():
  _df = pd.DataFrame(
    {'d': ['2020-01-15', '2020-01-31', '2020-02-29', '2020-03-01']}
  )
  first = convert_date(_df.copy(), 'd', mode='first')
  assert [x.date() for x in first['d']] == [
    date(2020, 1, 1), date(2020, 1, 1), date(2020, 2, 1), date(2020, 3, 1)
  ]
  last = convert_date(_df.copy(), 'd', mode='last')
  assert [x.date() for x in last['d']] == [
    date(2020, 1, 31), date(2020, 1, 31), date(2020, 2, 29),
    date(2020, 3, 31),
  ]
  # datetime 类型输入（原实现会因 format='%Y%m' 报错）
  dt_df = pd.DataFrame(
    {'d': pd.to_datetime(['2020-01-15', '2020-03-01'])}
  )
  res = convert_date(dt_df, 'd', mode='last')
  assert [x.date() for x in res['d']] == [
    date(2020, 1, 31), date(2020, 3, 31),
  ]


def test_expand_graph_with_info():
  graph_df = pd.DataFrame(
    {
      'id': [101, 201, 301],
      'level_type': ['village', 'town', 'city'],
      'parent_id': [201, 301, None],
      'name': ['Village A', 'Town B', 'City C'],
    }
  )
  res = expand_graph(
    graph_df,
    start_level='village',
    c_key='id',
    c_level_type='level_type',
    c_parent_key='parent_id',
    c_info='name',
  )
  assert res['id'].tolist() == [101]
  assert res['village_id'].tolist() == [101]
  assert res['town_id'].tolist() == [201]
  assert res['city_id'].tolist() == [301]
  assert res['village_name'].tolist() == ['Village A']
  assert res['town_name'].tolist() == ['Town B']
  assert res['city_name'].tolist() == ['City C']


def test_expand_dict_silent_warns_deprecation():
  df_input = pd.DataFrame(
    {'a': [1, 2], 'extra': [{'x': 1}, {'x': 2}]}
  )
  with pytest.warns(DeprecationWarning, match='expand_dict_silent'):
    res = expand_dict_silent(df_input, 'extra')
  assert res['x'].tolist() == [1, 2]
  assert 'extra' not in res.columns
