import logging

import geopandas as gpd
import pandas as pd
import pytest

import ricco.etl.load as load
from ricco.etl import extract
from ricco.etl.data_reporter import DataReporter
from ricco.etl.graph import get_graph_dict
from ricco.etl.graph import query_from_graph
from ricco.etl.load import to_csv_by_line
from ricco.etl.load import to_file
from ricco.etl.load import to_parts_file
from ricco.etl.load import to_sheets
from ricco.etl.stat import describe_auto
from ricco.etl.stat import describe_date
from ricco.etl.stat import describe_series
from ricco.etl.stat import suspect_series_type
from ricco.util.strings import extract_city


def test_extract_city_warns_deprecation():
  with pytest.warns(DeprecationWarning, match='extract_city'):
    res = extract_city('上海市普陀区甘泉路街道', na='缺失')
  assert res == '上海市'
  with pytest.warns(DeprecationWarning, match='extract_city'):
    res = extract_city('no city here', na='缺失')
  assert res == '缺失'


def test_read_shapefile_success_no_encoding_warning(monkeypatch, caplog):
  expected = gpd.GeoDataFrame({'a': [1]})
  seen = {}

  def fake_from_file(file_path, **kwargs):
    seen['file_path'] = file_path
    seen['kwargs'] = kwargs
    return expected

  monkeypatch.setattr(gpd.GeoDataFrame, 'from_file', fake_from_file)
  with caplog.at_level(logging.WARNING):
    res = extract.read_shapefile('fake.shp', encoding='gbk')
  assert res is expected
  assert seen['file_path'] == 'fake.shp'
  assert seen['kwargs'] == {'encoding': 'gbk', 'rows': None}
  assert '请检查输出结果' not in caplog.text


def test_read_shapefile_fallback_warns(monkeypatch, caplog):
  expected = gpd.GeoDataFrame({'a': [2]})
  calls = []

  def fail_from_file(*args, **kwargs):
    raise ValueError('bad encoding')

  def fake_driver(file_path, encoding='utf-8'):
    calls.append((file_path, encoding))
    return expected

  monkeypatch.setattr(gpd.GeoDataFrame, 'from_file', fail_from_file)
  monkeypatch.setattr(extract, 'read_shapefile_with_driver', fake_driver)
  with caplog.at_level(logging.WARNING):
    res = extract.read_shapefile('bad.shp', encoding='gbk')
  assert res is expected
  assert calls == [('bad.shp', 'gbk')]
  assert '常规读取方式读取失败' in caplog.text
  assert '请检查输出结果并指定正确的encoding' in caplog.text
  assert '当前为"gbk"' in caplog.text


def test_read_shapefile_geojson_raises_without_warning(monkeypatch, caplog):
  calls = []

  def fail_from_file(*args, **kwargs):
    raise ValueError('bad encoding')

  def fake_driver(*args, **kwargs):
    calls.append(True)
    return gpd.GeoDataFrame({'a': [3]})

  monkeypatch.setattr(gpd.GeoDataFrame, 'from_file', fail_from_file)
  monkeypatch.setattr(extract, 'read_shapefile_with_driver', fake_driver)
  with caplog.at_level(logging.WARNING):
    with pytest.raises(ValueError, match='文件读取失败'):
      extract.read_shapefile('bad.geojson', encoding='gbk')
  assert not calls
  assert '请检查输出结果' not in caplog.text


def test_describe_series_adds_extra_rows():
  df = pd.DataFrame({'x': [1.0, 2.0, None, 4.0]})
  res = describe_series(df, 'x')
  labels = res['分类'].tolist()
  assert '计数' in labels
  assert '均值' in labels
  assert '偏度系数' in labels
  assert '峰度系数' in labels
  assert '缺失数' in labels
  assert '缺失率' in labels
  assert res.loc[res['分类'] == '缺失数', '值'].iloc[0] == 1


def test_describe_date_by_month_and_year():
  df_month = pd.DataFrame(
    {'d': pd.to_datetime(['2020-01-01', '2020-06-01', '2020-06-01'])})
  res = describe_date(df_month, 'd')
  assert res.columns.tolist() == ['月份', '计数']
  assert res['月份'].tolist() == ['2020-01', '2020-06']
  assert res['计数'].tolist() == [1, 2]
  df_year = pd.DataFrame(
    {'d': pd.to_datetime(['2020-01-01', '2021-06-01', '2022-06-01'])})
  res = describe_date(df_year, 'd')
  assert res.columns.tolist() == ['年份', '计数']
  assert res['年份'].tolist() == ['2020年', '2021年', '2022年']


def test_describe_auto_numeric_and_datetime():
  df_num = pd.DataFrame({'x': [float(i) for i in range(12)]})
  res_num = describe_auto(df_num, 'x')
  assert '分类' in res_num.columns
  assert '偏度系数' in res_num['分类'].tolist()
  df_dt = pd.DataFrame(
    {'d': pd.to_datetime(['2020-01-01', '2020-06-01', '2021-01-01'])})
  res_dt = describe_auto(df_dt, 'd')
  assert res_dt.columns.tolist() == ['年份', '计数']
  assert res_dt['年份'].tolist() == ['2020年', '2021年']


def test_suspect_series_type():
  df_num = pd.DataFrame({'x': [str(i) for i in range(20)] + ['x']})
  assert '数值型' in suspect_series_type(df_num, 'x')
  df_date = pd.DataFrame({'x': ['Jan 1, 2020'] * 20 + ['xx']})
  assert '日期格式' in suspect_series_type(df_date, 'x')
  df_text = pd.DataFrame({'x': ['a', 'b', 'c']})
  assert suspect_series_type(df_text, 'x') is None


def test_get_graph_dict_and_query():
  df = pd.DataFrame({
    'id': [1, 2, 3],
    'level_type': ['village', 'town', 'city'],
    'parent_id': [2, 3, None],
  })
  graph_dict = get_graph_dict(df)
  assert set(graph_dict.keys()) == {
    'level_type', 'parent_id', 'parent_type'}
  res = query_from_graph(1, graph_dict)
  assert res == {'village': 1, 'town': 2.0, 'city': 3.0}


def test_query_from_graph_dataframe_warns():
  df = pd.DataFrame({
    'id': [1, 2, 3],
    'level_type': ['village', 'town', 'city'],
    'parent_id': [2, 3, None],
  })
  with pytest.warns(UserWarning, match='get_graph_dict'):
    res = query_from_graph(1, df)
  assert res['village'] == 1
  assert res['city'] == 3


def test_query_from_graph_missing_and_bad_type():
  graph_dict = {
    'level_type': {1: 'city'},
    'parent_id': {1: None},
    'parent_type': {1: 'city'},
  }
  assert query_from_graph(99, graph_dict) == {}
  with pytest.raises(TypeError):
    query_from_graph(1, 'bad')


def test_to_csv_by_line_list_and_dict(tmp_path):
  list_file = tmp_path / 'list.csv'
  to_csv_by_line(['a', 'b'], str(list_file))
  assert list_file.read_text(encoding='utf-8').split() == ['a,b']
  dict_file = tmp_path / 'dict.csv'
  to_csv_by_line({'a': 1, 'b': 2}, str(dict_file))
  to_csv_by_line({'a': 3, 'b': 4}, str(dict_file))
  assert dict_file.read_text(encoding='utf-8').split() == [
    'a,b', '1,2', '3,4']
  with pytest.raises(ValueError):
    to_csv_by_line('bad', str(dict_file))


def test_to_sheets(tmp_path):
  df_a = pd.DataFrame({'a': [1, 2]})
  df_b = pd.DataFrame({'b': [3]})
  xlsx = tmp_path / 'book.xlsx'
  to_sheets({'sa': df_a, 'sb': df_b}, str(xlsx))
  sheets = pd.read_excel(xlsx, sheet_name=None)
  assert list(sheets.keys()) == ['sa', 'sb']
  assert sheets['sa']['a'].tolist() == [1, 2]
  assert sheets['sb']['b'].tolist() == [3]


def test_to_file_csv_and_parquet(tmp_path):
  df = pd.DataFrame({'a': [1, 2], 'b': ['x', 'y']})
  csv_path = tmp_path / 'out.csv'
  to_file(df, str(csv_path), log=False)
  assert pd.read_csv(csv_path)['a'].tolist() == [1, 2]
  parquet_path = tmp_path / 'out.parquet'
  to_file(df, str(parquet_path), log=False)
  assert pd.read_parquet(parquet_path)['b'].tolist() == ['x', 'y']
  with pytest.raises(AssertionError):
    to_file(df, str(tmp_path / 'out.txt'), log=False)


def test_to_parts_file(tmp_path):
  df = pd.DataFrame({'a': range(5)})
  to_parts_file(df, str(tmp_path), chunksize=2, log=False)
  files = sorted(p.name for p in tmp_path.iterdir())
  assert files == [
    'part_000000.csv', 'part_000001.csv', 'part_000002.csv']
  total = sum(len(pd.read_csv(tmp_path / f)) for f in files)
  assert total == 5


def test_to_file_oss_uploads(monkeypatch):
  seen = {}

  class FakeOss:
    def __init__(self, work_path, access_key, secret_key):
      seen['init'] = (work_path, access_key, secret_key)

    def upload(self, temp_path, filepath, overwrite=False):
      seen['upload'] = (filepath, overwrite)
      with open(temp_path, encoding='utf-8') as f:
        seen['content'] = f.read()

  monkeypatch.setattr(load, 'OssUtils', FakeOss)
  df = pd.DataFrame({'a': [1, 2]})
  to_file(
    df, 'oss://bucket/dir/out.csv',
    access_key='ak', secret_key='sk', log=False)
  assert seen['init'] == ('oss://bucket/dir', 'ak', 'sk')
  assert seen['upload'] == ('oss://bucket/dir/out.csv', True)
  assert seen['content'].split() == ['a', '1', '2']


def test_data_reporter_examine_all(tmp_path):
  df = pd.DataFrame({
    'dt': pd.to_datetime(['2020-01-01', '2020-06-01', '2021-01-01']),
    'empty': [None, None, None],
  })
  report = DataReporter(df, only=['dt', 'empty'])
  assert report.only == ['dt', 'empty']
  report_file = tmp_path / 'report.docx'
  report.examine_all(str(report_file))
  assert report_file.exists()
  assert report_file.stat().st_size > 0
  assert any(
    p.text == '字段检测明细' for p in report.doc.paragraphs)
