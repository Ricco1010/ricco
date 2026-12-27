import warnings
from itertools import combinations
from unittest.mock import patch

import geopandas as gpd
import pandas as pd
import pytest
import shapely
from geopandas.testing import assert_geodataframe_equal
from pandas.testing import assert_frame_equal
from shapely import STRtree
from shapely.geometry import LineString
from shapely.geometry import MultiPolygon
from shapely.geometry import Point
from shapely.geometry import Polygon
from shapely.geometry import box

import ricco.geometry.topology as topo
from ricco.etl.transformer import dict2df
from ricco.geometry.coord_trans import SRS
from ricco.geometry.coord_trans import _coord_transform
from ricco.geometry.coord_trans import _coord_transform_geometry
from ricco.geometry.coord_trans import coord_trans_geom
from ricco.geometry.coord_trans import coord_trans_x2y
from ricco.geometry.coord_trans import coord_transform_geojson
from ricco.geometry.coord_trans import coord_transformer
from ricco.geometry.coord_trans import out_of_china
from ricco.geometry.df import auto2shapely
from ricco.geometry.df import auto2x
from ricco.geometry.df import buffer
from ricco.geometry.df import distance_gdf
from ricco.geometry.df import distance_min
from ricco.geometry.df import ensure_geometry
from ricco.geometry.df import ensure_lnglat
from ricco.geometry.df import geom_empty2null
from ricco.geometry.df import get_area
from ricco.geometry.df import get_neighbors
from ricco.geometry.df import get_projection_xy
from ricco.geometry.df import lnglat2shapely
from ricco.geometry.df import lnglat2wkb
from ricco.geometry.df import lnglat2wkt
from ricco.geometry.df import nearest_kdtree
from ricco.geometry.df import norm_geometry
from ricco.geometry.df import projection
from ricco.geometry.df import projection_lnglat
from ricco.geometry.df import shapely2lnglat
from ricco.geometry.df import shapely2x
from ricco.geometry.df import spatial_agg
from ricco.geometry.df import split_multi_to_rows
from ricco.geometry.df import wkb2lnglat
from ricco.geometry.df import wkb2wkt
from ricco.geometry.df import wkt2lnglat
from ricco.geometry.df import wkt2wkb
from ricco.geometry.topology import _fix_topology
from ricco.geometry.topology import fix_topology
from ricco.geometry.topology import is_topology_valid
from ricco.geometry.util import auto_loads
from ricco.geometry.util import deg_to_decimal
from ricco.geometry.util import distance
from ricco.geometry.util import dumps2x
from ricco.geometry.util import ensure_lnglat as util_ensure_lnglat
from ricco.geometry.util import ensure_multi_geom
from ricco.geometry.util import ensure_single_geom
from ricco.geometry.util import ensure_valid_polygon
from ricco.geometry.util import filter_polygon_from_collection
from ricco.geometry.util import geojson_dumps
from ricco.geometry.util import geojson_loads
from ricco.geometry.util import get_inner_point
from ricco.geometry.util import is_valid_lnglat
from ricco.geometry.util import make_line
from ricco.geometry.util import split_multi_geoms
from ricco.geometry.util import text2lnglats
from ricco.geometry.util import text2shapely
from ricco.geometry.util import wkb_dumps
from ricco.geometry.util import wkb_loads
from ricco.geometry.util import wkt_dumps
from ricco.geometry.util import wkt_loads

_A = box(0, 0, 4, 4)
_B = box(3, 0, 7, 4)
_C = box(2, 2, 6, 6)
_D = box(1, 1, 3, 3)
_E = box(3.5, 3.5, 5, 5)
_FIX_CASES = [
  {'a': _A, 'b': _B},
  {'a': _A, 'b': _B, 'c': _C},
  {'a': _A, 'd': _D},
  {'d': _D, 'a': _A},
  {'z': _B, 'm': _A, 'q': _C, 'x': _D},
  {'p': _A, 'q': _B, 'r': _D, 's': _E, 't': _C},
]


def _naive_is_topology_valid(geoms):
  if not all(g.is_valid for g in geoms):
    return False
  for i in range(len(geoms)):
    for j in range(i + 1, len(geoms)):
      if geoms[i].intersects(geoms[j]):
        return False
  return True


def _grid(spacing, size=1.0, rows=4, cols=4):
  geoms = []
  for r in range(rows):
    for c in range(cols):
      x0, y0 = c * spacing, r * spacing
      geoms.append(box(x0, y0, x0 + size, y0 + size))
  return gpd.GeoDataFrame(geometry=geoms)


def _naive_fix_topology(series, fill_intersects=True, keep_contains=True):
  def ser_intersect(geo_ser):
    intersect_info = {
      index: {'intersect_list': [], 'is_contains': False}
      for index in geo_ser.index
    }
    for index_x, index_y in combinations(geo_ser.index, 2):
      geo_x = geo_ser.loc[index_x]
      geo_y = geo_ser.loc[index_y]
      if geo_x.intersects(geo_y):
        intersect_info[index_x]['intersect_list'].append(index_y)
        intersect_info[index_y]['intersect_list'].append(index_x)
    for index, info in intersect_info.items():
      polygon = MultiPolygon()
      for i in info['intersect_list']:
        polygon = polygon.union(series.loc[i])
      intersect_info[index]['is_contains'] = polygon.contains(
          series.loc[index])
    return intersect_info

  def fix_intersects(geo_ser):
    intersect_info = ser_intersect(geo_ser)
    res_geo, res_index = [], []
    contains_geo, contains_index = [], []
    for index, geo in geo_ser.items():
      info = intersect_info.get(index)
      intersect_list = info.get('intersect_list')
      if info.get('is_contains') and keep_contains:
        contains_geo.append(geo)
        contains_index.append(index)
      else:
        for i in intersect_list:
          if fill_intersects and i in res_index:
            continue
          geo = geo.difference(geo_ser.loc[i].buffer(1e-7))
        res_geo.append(filter_polygon_from_collection(geo))
        res_index.append(index)
    intersect_res = pd.Series(res_geo, index=res_index)
    if contains_index:
      if set(contains_index) == set(geo_ser.index):
        raise ValueError('mutual inclusion geometry')
      contains_res = fix_intersects(
          pd.Series(contains_geo, index=contains_index))
      return pd.concat([intersect_res, contains_res])
    return intersect_res

  series = series.apply(ensure_valid_polygon)
  return fix_intersects(series)


def _naive_neighbors(df, key_col):
  if not key_col:
    key_col = 'index'
    df = df.reset_index()
  df = auto2shapely(df.copy())
  res = {}
  for key in df[key_col].unique():
    v = df[df[key_col] == key].geometry.squeeze()
    neighbors = []
    for _, row in df.iterrows():
      if v.touches(row['geometry']):
        neighbors.append(row[key_col])
    if neighbors:
      res[key] = neighbors
  return res


def test_is_topology_valid_cases():
  disjoint = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1), box(2, 2, 3, 3)])
  overlap = gpd.GeoDataFrame(geometry=[box(0, 0, 2, 2), box(1, 1, 3, 3)])
  touch = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)])
  dup = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1), box(0, 0, 1, 1)])
  bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])
  invalid = gpd.GeoDataFrame(geometry=[bowtie])

  res = is_topology_valid(disjoint)
  assert res is True
  assert is_topology_valid(overlap) is False
  assert is_topology_valid(touch) is False
  assert is_topology_valid(dup) is False
  assert is_topology_valid(invalid) is False

  point_df = gpd.GeoDataFrame(geometry=[Point(0, 0)])
  with pytest.raises(AssertionError):
    is_topology_valid(point_df)
  null_df = gpd.GeoDataFrame(geometry=[box(0, 0, 1, 1), None])
  with pytest.raises(AssertionError):
    is_topology_valid(null_df)


def test_is_topology_valid_matches_pairwise_reference():
  cases = [
    (_grid(2.0), True),
    (_grid(1.0), False),
    (_grid(0.9), False),
    (_grid(0.9).iloc[[5, 0, 10, 3, 15, 1, 8, 12, 2, 7, 14, 4, 9,
                      11, 6, 13]], False),
  ]
  for gdf, expected in cases:
    res = is_topology_valid(gdf)
    assert isinstance(res, bool)
    assert res is expected
    assert res == _naive_is_topology_valid(list(gdf.geometry))


def test_fix_topology_matches_original_reference():
  for case in _FIX_CASES:
    series = pd.Series(list(case.values()), index=list(case.keys()))
    for fill_intersects, keep_contains in [
      (True, False), (True, True), (False, False), (False, True)
    ]:
      res = _fix_topology(
          series.copy(), fill_intersects, keep_contains)
      ref = _naive_fix_topology(
          series.copy(), fill_intersects, keep_contains)
      assert list(res.index) == list(ref.index)
      assert list(shapely.to_wkb(res.values)) == list(
          shapely.to_wkb(ref.values))


class _ScrambledTree:
  """将STRtree.query结果列顺序反转，模拟非确定性返回顺序"""

  def __init__(self, geoms):
    self._tree = STRtree(geoms)

  def query(self, geoms, predicate=None):
    pairs = self._tree.query(geoms, predicate=predicate)
    if len(pairs[0]) > 1:
      return pairs[:, ::-1]
    return pairs


def test_fix_topology_independent_of_strtree_order():
  series = pd.Series(
      [_A, _B, _C, _D, _E], index=['p', 'q', 'r', 's', 't'])
  for fill_intersects, keep_contains in [
    (True, False), (True, True), (False, False), (False, True)
  ]:
    normal = _fix_topology(
        series.copy(), fill_intersects, keep_contains)
    with patch.object(topo, 'STRtree', _ScrambledTree):
      scrambled = _fix_topology(
          series.copy(), fill_intersects, keep_contains)
    assert list(normal.index) == list(scrambled.index)
    assert list(shapely.to_wkb(normal.values)) == list(
        shapely.to_wkb(scrambled.values))
  disjoint = gpd.GeoDataFrame(geometry=[
    box(0, 0, 1, 1), box(2, 0, 3, 1), box(5, 5, 6, 6)])
  with patch.object(topo, 'STRtree', _ScrambledTree):
    assert is_topology_valid(disjoint) is True
  overlap = gpd.GeoDataFrame(geometry=[_A, _B, _D])
  with patch.object(topo, 'STRtree', _ScrambledTree):
    assert is_topology_valid(overlap) is False


def test_fix_topology_end_to_end():
  disjoint = gpd.GeoDataFrame(
      {'name': ['a', 'b'], 'geometry': [box(0, 0, 1, 1), box(2, 2, 3, 3)]},
      crs=4326, geometry='geometry')
  same = fix_topology(disjoint)
  assert_geodataframe_equal(same, disjoint)

  overlap = gpd.GeoDataFrame(
      {'name': ['a', 'b'], 'geometry': [box(0, 0, 4, 4), box(3, 0, 7, 4)]},
      geometry='geometry')
  fixed = fix_topology(overlap, fill_intersects=False)
  assert fixed.crs.to_epsg() == 4326
  assert is_topology_valid(fixed) is True


def test_get_neighbors_matches_naive_reference():
  geoms = [
    box(0, 0, 1, 1), box(1, 0, 2, 1), box(2, 0, 3, 1),
    box(0, 1, 1, 2), box(1, 1, 2, 2), box(2, 1, 3, 2),
  ]
  gdf = gpd.GeoDataFrame(
      {'key': list('abcdef'), 'geometry': geoms},
      index=[5, 2, 0, 3, 1, 4])
  gdf = gdf.iloc[[1, 5, 0, 4, 2, 3]]
  assert list(gdf['key']) == ['b', 'f', 'a', 'e', 'c', 'd']

  expected = _naive_neighbors(gdf, 'key')
  res = get_neighbors(gdf, 'key')
  assert res == expected
  assert list(res.keys()) == list(expected.keys())
  assert res['b'] == ['f', 'a', 'e', 'c', 'd']
  assert get_neighbors(gdf, 'key', res_type=dict) == expected
  for res_type in ('df', 'dataframe', pd.DataFrame):
    df_res = get_neighbors(gdf, 'key', res_type=res_type)
    expected_df = dict2df(expected).explode('value')
    assert_frame_equal(df_res, expected_df)
  with pytest.raises(ValueError, match='res_type:bad'):
    get_neighbors(gdf, 'key', res_type='bad')


def test_get_neighbors_edge_cases():
  gdf = gpd.GeoDataFrame({
    'key': ['x', 'y', 'z', 'iso'],
    'geometry': [
      box(0, 0, 2, 2), box(1, 0, 3, 2),
      box(2, 0, 4, 2), box(10, 10, 11, 11),
    ],
  })
  res = get_neighbors(gdf, 'key')
  assert res == {'x': ['z'], 'z': ['x']}
  assert res == _naive_neighbors(gdf, 'key')

  single = gpd.GeoDataFrame({'key': ['a'], 'geometry': [box(0, 0, 1, 1)]})
  assert get_neighbors(single, 'key') == {}

  indexed = gpd.GeoDataFrame({
    'val': [1, 2, 3],
    'geometry': [box(0, 0, 1, 1), box(1, 0, 2, 1), box(5, 5, 6, 6)],
  }, index=[10, 20, 30])
  res_none = get_neighbors(indexed, None)
  assert res_none == {10: [20], 20: [10]}
  assert res_none == _naive_neighbors(indexed, None)
  assert list(res_none.keys()) == [10, 20]

  dup = gpd.GeoDataFrame({
    'key': ['a', 'a'],
    'geometry': [box(0, 0, 1, 1), box(1, 0, 2, 1)],
  })
  with pytest.raises(AssertionError, match='重复值'):
    get_neighbors(dup, 'key')
  null_key = gpd.GeoDataFrame({
    'key': ['a', None],
    'geometry': [box(0, 0, 1, 1), box(1, 0, 2, 1)],
  })
  with pytest.raises(AssertionError, match='空值'):
    get_neighbors(null_key, 'key')


def test_nearest_kdtree_empty_agg_returns_none():
  df = pd.DataFrame({'lng': [121.4737], 'lat': [31.2304]}, index=[10])
  poi = pd.DataFrame({
    'lng': [121.6], 'lat': [31.4], 'value': [5.0],
  })
  res = nearest_kdtree(
      df, poi, agg={'value': ['sum', 'mean', 'min']}, r=100, epsg=32651)
  assert res.loc[10, 'count'] == 0
  assert res.loc[10, 'min_distance'] is None
  for col in ('value_sum', 'value_mean', 'value_min'):
    assert res.loc[10, col] is None
  assert 'ind_list' not in res.columns
  assert 'dist_list' not in res.columns


def test_nearest_kdtree_mixed_rows_and_keep_origin():
  df = pd.DataFrame({
    'lng': [121.4737, 121.6], 'lat': [31.2304, 31.4],
  }, index=[10, 20])
  poi = pd.DataFrame({
    'lng': [121.4738, 121.474], 'lat': [31.2305, 31.2306],
    'value': [1.0, 3.0],
  })
  res = nearest_kdtree(
      df, poi, agg={'value': ['sum', 'mean', 'min']}, r=1000, epsg=32651)
  assert res.loc[10, 'count'] == 2
  assert res.loc[10, 'min_distance'] == pytest.approx(14.616451, abs=0.01)
  assert res.loc[10, 'value_sum'] == 4.0
  assert res.loc[10, 'value_mean'] == 2.0
  assert res.loc[10, 'value_min'] == 1.0
  assert res.loc[20, 'count'] == 0
  for col in ('min_distance', 'value_sum', 'value_mean', 'value_min'):
    assert pd.isna(res.loc[20, col])

  kept = nearest_kdtree(
      df, poi, agg={'value': ['sum']}, r=1000, epsg=32651,
      keep_origin=True)
  assert 'ind_list' in kept.columns
  assert 'dist_list' in kept.columns
  assert list(kept.loc[10, 'ind_list']) == [0, 1]
  assert list(kept.loc[20, 'ind_list']) == []
  assert len(kept.loc[10, 'dist_list']) == 2


def test_nearest_kdtree_limit_and_validation():
  df = pd.DataFrame({
    'lng': [121.4737, 121.6], 'lat': [31.2304, 31.4],
  }, index=[10, 20])
  poi = pd.DataFrame({
    'lng': [121.4738, 121.474], 'lat': [31.2305, 31.2306],
    'value': [1.0, 3.0],
  })
  res = nearest_kdtree(
      df, poi, agg={'value': ['sum']}, epsg=32651, limit=1)
  assert res.loc[10, 'count'] == 1
  assert res.loc[10, 'value_sum'] == 1.0
  assert res.loc[20, 'count'] == 1
  assert res.loc[20, 'value_sum'] == 3.0
  assert res.loc[20, 'min_distance'] == pytest.approx(22281.421, abs=1.0)

  with pytest.raises(AssertionError, match='已存在'):
    nearest_kdtree(
        df.assign(count=1), poi, epsg=32651, r=1000)
  with pytest.raises(AssertionError, match='已存在'):
    nearest_kdtree(
        df.assign(min_distance=1), poi, epsg=32651, r=1000)
  with pytest.raises(AssertionError, match='筛选后数据集为空'):
    nearest_kdtree(df, poi.assign(lng=None), epsg=32651)


def test_coord_transform_expected_values_and_roundtrip():
  lng, lat = 121.4737, 31.2304
  gcj = _coord_transform(lng, lat, SRS.wgs84, SRS.gcj02)
  assert gcj == pytest.approx(
      (121.47822305927693, 31.22845773757727), abs=1e-6)
  bd = _coord_transform(lng, lat, SRS.wgs84, SRS.bd09)
  assert bd == pytest.approx(
      (121.484781468503, 31.234310593689997), abs=1e-6)

  back = _coord_transform(*gcj, SRS.gcj02, SRS.wgs84)
  assert back == pytest.approx((lng, lat), abs=1e-4)
  back_bd = _coord_transform(*bd, SRS.bd09, SRS.wgs84)
  assert back_bd == pytest.approx((lng, lat), abs=1e-4)
  bd_to_gcj = _coord_transform(*bd, SRS.bd09, SRS.gcj02)
  assert bd_to_gcj == pytest.approx(gcj, abs=1e-5)

  assert _coord_transform(lng, lat, 'wgs84', 'wgs84') == (lng, lat)
  assert _coord_transform(-74.0, 40.7, 'wgs84', 'gcj02') == (-74.0, 40.7)
  assert _coord_transform(None, lat, 'wgs84', 'gcj02') == (None, None)
  assert _coord_transform(lng, None, 'wgs84', 'gcj02') == (None, None)
  with pytest.raises(NotImplementedError, match='from wgs84 to bad'):
    _coord_transform(lng, lat, 'wgs84', 'bad')


def test_out_of_china_boundaries():
  assert out_of_china(31.2304, 121.4737) is False
  assert out_of_china(0.0, 121.0) is True
  assert out_of_china(60.0, 121.0) is True
  assert out_of_china(31.0, 140.0) is True
  assert out_of_china(31.0, 70.0) is True


def test_coord_transform_geometry_and_geojson():
  lng, lat = 121.4737, 31.2304
  gcj_lng, gcj_lat = 121.47822305927693, 31.22845773757727

  pt = _coord_transform_geometry(Point(lng, lat), 'wgs84', 'gcj02')
  assert isinstance(pt, Point)
  assert pt.x == pytest.approx(gcj_lng, abs=1e-6)
  assert pt.y == pytest.approx(gcj_lat, abs=1e-6)

  line = LineString([(lng, lat), (121.474, 31.231)])
  new_line = _coord_transform_geometry(line, 'wgs84', 'gcj02')
  assert new_line.geom_type == 'LineString'
  coords = list(new_line.coords)
  assert coords[0] == pytest.approx((gcj_lng, gcj_lat), abs=1e-6)
  assert coords[1] == pytest.approx(
      (121.47852213200565, 31.22905719645591), abs=1e-6)

  poly = box(lng, lat, 121.474, 31.2306)
  new_poly = _coord_transform_geometry(poly, 'wgs84', 'gcj02')
  assert new_poly.geom_type == 'Polygon'
  assert new_poly.is_valid
  assert new_poly.bounds[0] == pytest.approx(gcj_lng, abs=1e-5)
  assert _coord_transform_geometry(None, 'wgs84', 'gcj02') is None

  js = coord_transform_geojson(
      {'type': 'Point', 'coordinates': (lng, lat)}, 'wgs84', 'gcj02')
  assert isinstance(js, dict)
  assert isinstance(js['coordinates'], tuple)
  assert js['coordinates'] == pytest.approx((gcj_lng, gcj_lat), abs=1e-6)


def test_coord_trans_tables_and_transformer():
  lng, lat = 121.4737, 31.2304
  gcj = (121.47822305927693, 31.22845773757727)
  df = pd.DataFrame({'lng': [lng], 'lat': [lat], 'name': ['a']})
  res = coord_trans_x2y(df.copy(), 'wgs84', 'gcj02')
  assert res.loc[0, 'lng'] == pytest.approx(gcj[0], abs=1e-6)
  assert res.loc[0, 'lat'] == pytest.approx(gcj[1], abs=1e-6)
  assert res.loc[0, 'name'] == 'a'
  assert df.loc[0, 'lng'] == lng
  assert df.loc[0, 'lat'] == lat

  gdf = gpd.GeoDataFrame(
      {'name': ['a'], 'geometry': [Point(lng, lat)]}, crs=4326)
  res_shapely = coord_trans_geom(
      gdf, 'wgs84', 'gcj02', geometry_format='shapely')
  assert isinstance(res_shapely, gpd.GeoDataFrame)
  assert list(res_shapely.columns) == ['name', 'geometry']
  geom = res_shapely['geometry'].iloc[0]
  assert geom.x == pytest.approx(gcj[0], abs=1e-6)
  assert geom.y == pytest.approx(gcj[1], abs=1e-6)

  res_wkt = coord_trans_geom(gdf, 'wgs84', 'gcj02', geometry_format='wkt')
  assert isinstance(res_wkt['geometry'].iloc[0], str)
  geom_wkt = shapely.from_wkt(res_wkt['geometry'].iloc[0])
  assert geom_wkt.x == pytest.approx(gcj[0], abs=1e-5)
  assert geom_wkt.y == pytest.approx(gcj[1], abs=1e-5)

  via_lnglat = coord_transformer(df.copy(), 'wgs84', 'gcj02')
  assert via_lnglat.loc[0, 'lng'] == pytest.approx(gcj[0], abs=1e-6)
  assert via_lnglat.loc[0, 'lat'] == pytest.approx(gcj[1], abs=1e-6)

  mixed = gdf.copy()
  mixed['lng'] = lng
  mixed['lat'] = lat
  via_geom = coord_transformer(mixed, 'wgs84', 'gcj02')
  assert via_geom['lng'].iloc[0] == lng
  assert via_geom['geometry'].iloc[0].x == pytest.approx(
      gcj[0], abs=1e-6)

  with pytest.raises(KeyError, match='文件中必须有经纬度列'):
    coord_transformer(pd.DataFrame({'a': [1]}), 'wgs84', 'gcj02')


def test_duplicated_index_keeps_rows():
  df = pd.DataFrame({
    'name': ['a', 'b'],
    'geometry': ['POINT (121.4 31.2)', 'POINT (116.4 39.9)'],
  }, index=[0, 0])

  res = coord_transformer(df, 'wgs84', 'gcj02', geometry_format='shapely')
  assert res['name'].tolist() == ['a', 'b']
  assert res.index.tolist() == [0, 0]
  for geom, lnglat in zip(res['geometry'], [(121.4, 31.2), (116.4, 39.9)]):
    expected = _coord_transform(*lnglat, 'wgs84', 'gcj02')
    assert (geom.x, geom.y) == pytest.approx(expected)

  for fn in (wkt2lnglat, ensure_lnglat):
    res = fn(df.copy())
    assert res['name'].tolist() == ['a', 'b']
    assert res.index.tolist() == [0, 0]
    assert res['lng'].tolist() == pytest.approx([121.4, 116.4])
    assert res['lat'].tolist() == pytest.approx([31.2, 39.9])


def test_geometry_format_conversions():
  lngdf = pd.DataFrame({
    'lng': [121.4737, 121.5], 'lat': [31.2304, 31.25],
  })
  shp = lnglat2shapely(lngdf.copy())
  assert list(shp.columns) == ['geometry']
  assert shp.crs.to_epsg() == 4326
  assert shp['geometry'].iloc[0].equals(Point(121.4737, 31.2304))
  with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    back = shapely2lnglat(shp.copy())
  assert list(back.columns) == ['geometry', 'lng', 'lat']
  assert back['lng'].tolist() == pytest.approx(
      lngdf['lng'].tolist(), abs=1e-9)
  assert back['lat'].tolist() == pytest.approx(
      lngdf['lat'].tolist(), abs=1e-9)

  wkb_df = lnglat2wkb(lngdf.copy(), delete=True)
  assert list(wkb_df.columns) == ['geometry']
  assert isinstance(wkb_df['geometry'].iloc[0], str)
  with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    from_wkb = wkb2lnglat(wkb_df.copy())
  assert from_wkb['lng'].tolist() == pytest.approx(
      lngdf['lng'].tolist(), abs=1e-9)
  assert from_wkb['lat'].tolist() == pytest.approx(
      lngdf['lat'].tolist(), abs=1e-9)

  wkt_df = lnglat2wkt(lngdf.copy(), delete=True)
  assert list(wkt_df.columns) == ['geometry']
  assert wkt_df['geometry'].iloc[0].startswith('POINT')
  with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    from_wkt = wkt2lnglat(wkt_df.copy())
  assert from_wkt['lng'].tolist() == pytest.approx(
      lngdf['lng'].tolist(), abs=1e-9)
  assert from_wkt['lat'].tolist() == pytest.approx(
      lngdf['lat'].tolist(), abs=1e-9)

  pt = Point(1, 2)
  to_wkt = wkb2wkt(pd.DataFrame({'geometry': [pt.wkb_hex]}))
  assert to_wkt['geometry'].iloc[0] == 'POINT (1 2)'
  to_wkb = wkt2wkb(pd.DataFrame({'geometry': ['POINT (1 2)']}))
  assert to_wkb['geometry'].iloc[0] == pt.wkb_hex


def test_auto_geometry_detection_and_norm():
  from_wkt = auto2shapely(pd.DataFrame({'geometry': [Point(1, 2).wkt]}))
  assert isinstance(from_wkt['geometry'].iloc[0], Point)
  from_lnglat = auto2shapely(pd.DataFrame({'lng': [1.0], 'lat': [2.0]}))
  assert isinstance(from_lnglat['geometry'].iloc[0], Point)
  with pytest.raises(KeyError, match='未找到'):
    auto2shapely(pd.DataFrame({'a': [1]}))

  wkb_res = auto2x(pd.DataFrame({'geometry': [Point(1, 2)]}), 'wkb')
  assert isinstance(wkb_res['geometry'].iloc[0], str)
  same_res = auto2x(pd.DataFrame({'geometry': [Point(1, 2)]}), 'shapely')
  assert isinstance(same_res, pd.DataFrame)
  assert same_res['geometry'].iloc[0].equals(Point(1, 2))
  assert isinstance(shapely2x(
      pd.DataFrame({'geometry': [Point(1, 2)]}), 'shapely'),
      gpd.GeoDataFrame)

  norm = norm_geometry(pd.DataFrame({'lng': [121.4737], 'lat': [31.2304]}))
  assert list(norm.columns) == ['lng', 'lat', 'geometry']
  assert isinstance(norm['geometry'].iloc[0], str)
  with pytest.raises(KeyError, match='未找到lng/lat/geometry列'):
    norm_geometry(pd.DataFrame({'a': [1]}))


def test_geom_empty2null():
  gdf = gpd.GeoDataFrame(
      {'name': ['empty', 'pt'], 'geometry': [Polygon(), Point(1, 1)]},
      geometry='geometry')
  res = geom_empty2null(gdf, c_geometry='geometry')
  assert res['geometry'].isna().tolist() == [True, False]
  assert res['geometry'].iloc[1].equals(Point(1, 1))

  plain = pd.DataFrame({
    'geometry': ['GEOMETRYCOLLECTION EMPTY', 'POINT (1 1)'],
  })
  res_plain = geom_empty2null(plain.copy(), c_geometry='geometry')
  assert res_plain['geometry'].isna().tolist() == [True, False]
  assert res_plain['geometry'].iloc[1] == 'POINT (1 1)'


def test_projection_helpers():
  poly = box(121.4737, 31.2304, 121.4837, 31.2404)
  polygdf = gpd.GeoDataFrame(
      {'name': ['p'], 'geometry': [poly]}, crs=4326)
  proj = projection(polygdf, epsg=32651)
  assert proj.crs.to_epsg() == 32651
  assert proj.total_bounds == pytest.approx(
      (354633.65, 3456127.41, 355601.38, 3457249.00), abs=1.0)
  proj_city = projection(polygdf, city='上海')
  assert proj_city.crs.to_epsg() == 32651
  assert proj_city.total_bounds == pytest.approx(
      proj.total_bounds, abs=1e-6)

  lngdf = pd.DataFrame({'lng': [121.4737], 'lat': [31.2304]})
  projected = projection_lnglat(lngdf, epsg=32651)
  assert projected.loc[0, 'lng'] == pytest.approx(
      354633.64899254346, abs=0.01)
  assert projected.loc[0, 'lat'] == pytest.approx(
      3456140.5296415724, abs=0.01)

  with_geom = lngdf.assign(geometry=Point(121.4737, 31.2304))
  with pytest.warns(UserWarning, match='仅对lng, lat列进行投影变换'):
    projection_lnglat(with_geom, epsg=32651)

  xy = get_projection_xy(lngdf, epsg=32651)
  assert xy.loc[0, 'x'] == pytest.approx(
      354633.64899254346, abs=0.01)
  assert xy.loc[0, 'y'] == pytest.approx(
      3456140.5296415724, abs=0.01)

  area_res = get_area(polygdf, epsg=32651)
  assert area_res.loc[0, 'area'] == pytest.approx(1055981.27, abs=100.0)
  with pytest.raises(AssertionError, match='已存在'):
    get_area(area_res, epsg=32651)


def test_distance_helpers():
  gdf = gpd.GeoDataFrame({
    'name': ['a', 'b'],
    'geometry': [Point(0, 0), Point(3, 4)],
  })
  assert distance_min(gdf, Point(0, 0)) == 0.0
  assert distance_min(gdf.iloc[[1]].copy(), Point(0, 0)) == 5.0

  target = gpd.GeoDataFrame({'geometry': [Point(0, 0)]})
  res = distance_gdf(gdf, target)
  assert '最小距离' in res.columns
  assert res['最小距离'].tolist() == [0.0, 5.0]
  res_custom = distance_gdf(gdf, target, c_dst='dist')
  assert res_custom['dist'].tolist() == [0.0, 5.0]
  with pytest.raises(AssertionError, match='df必须为GeoDataFrame格式'):
    distance_gdf(pd.DataFrame(), target)
  with pytest.raises(AssertionError, match='df_target必须为GeoDataFrame格式'):
    distance_gdf(gdf, pd.DataFrame())


def test_spatial_agg_and_split_multi_to_rows():
  pts = pd.DataFrame({
    'lng': [0.5, 1.5, 3.0], 'lat': [1.0, 1.0, 1.0],
    'val': [2, 3, 4],
  })
  polys = gpd.GeoDataFrame({
    'area_name': ['A'], 'geometry': [box(0, 0, 2, 2)],
  })
  with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    res = spatial_agg(pts, polys, by='area_name', agg={'val': 'sum'})
  assert list(res.columns) == ['area_name', 'val']
  assert res.to_dict('records') == [{'area_name': 'A', 'val': 5}]

  multi = MultiPolygon([box(0, 0, 1, 1), box(2, 2, 3, 3)])
  mgdf = gpd.GeoDataFrame({'name': ['m'], 'geometry': [multi]})
  with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    rows = split_multi_to_rows(mgdf, geometry_format='shapely')
  assert len(rows) == 2
  assert rows['name'].tolist() == ['m', 'm']
  assert sorted(rows['geometry'].area.tolist()) == pytest.approx(
      [1.0, 1.0], abs=1e-9)
  assert all(
      g.geom_type == 'Polygon' for g in rows['geometry'])


def test_ensure_geometry_and_lnglat_helpers():
  lngdf = pd.DataFrame({'lng': [121.4737], 'lat': [31.2304]})
  geom = ensure_geometry(lngdf)
  assert list(geom.columns) == ['geometry']
  assert isinstance(geom['geometry'].iloc[0], Point)
  assert geom['geometry'].iloc[0].equals(Point(121.4737, 31.2304))

  poly = box(0, 0, 2, 2)
  poly_part = ensure_geometry(
      pd.DataFrame({'geometry': [poly]}), ensure_point=True)
  inner = poly_part['geometry'].iloc[0]
  assert inner.geom_type == 'Point'
  assert poly.contains(inner)
  with pytest.raises(KeyError, match='文件中必须有lng,lat列或geometry列'):
    ensure_geometry(pd.DataFrame({'a': [1]}))

  assert ensure_lnglat(lngdf).equals(lngdf)
  with warnings.catch_warnings():
    warnings.simplefilter('ignore')
    from_geom = ensure_lnglat(gpd.GeoDataFrame({
      'geometry': [Point(1, 2)],
    }))
  assert from_geom.loc[0, 'lng'] == 1.0
  assert from_geom.loc[0, 'lat'] == 2.0
  with pytest.raises(AssertionError, match='无可转为经纬度的列'):
    ensure_lnglat(pd.DataFrame({'a': [1]}))


def test_buffer_invalid_geo_type():
  df = pd.DataFrame({'geometry': [Point(121.4737, 31.2304)]})
  with pytest.raises(ValueError, match='geo_type必须为point'):
    buffer(df, 10, city='上海', geo_type='bad')


def test_geometry_util_format_helpers():
  pt = Point(1.5, 2.5)
  assert wkb_loads(wkb_dumps(pt)).equals(pt)
  assert wkt_loads(wkt_dumps(pt)).equals(pt)
  assert geojson_loads(geojson_dumps(pt)).equals(pt)
  assert geojson_loads(
      {'type': 'Point', 'coordinates': [1.0, 2.0]}).equals(Point(1, 2))
  assert isinstance(dumps2x(pt, 'wkb'), str)
  assert dumps2x(pt, 'wkt') == 'POINT (1.5 2.5)'
  assert isinstance(dumps2x(pt, 'geojson'), str)
  assert auto_loads(pt.wkt).equals(pt)
  with pytest.raises(AssertionError, match='未知的地理格式'):
    dumps2x(pt, 'bad')
  with pytest.raises(AssertionError, match='未知的地理格式'):
    auto_loads('not a geom')

  multi = MultiPolygon([box(0, 0, 1, 1), box(2, 2, 3, 3)])
  assert ensure_multi_geom(box(0, 0, 1, 1)).geom_type == 'MultiPolygon'
  assert ensure_single_geom(multi).geom_type == 'Polygon'


def test_geometry_util_misc_helpers():
  assert is_valid_lnglat(121, 31) is True
  assert is_valid_lnglat(200, 31) is False
  assert is_valid_lnglat(121, 100) is False
  assert get_inner_point(box(0, 0, 2, 2)).equals(Point(1, 1))
  assert get_inner_point(Point(1, 1)).equals(Point(1, 1))
  assert deg_to_decimal([121, 30, 36]) == pytest.approx(121.51)
  assert deg_to_decimal('121°30\'36"') == pytest.approx(121.51)
  assert text2lnglats('121.1,31.1;121.2,31.2', ';', ',') == [
    [121.1, 31.1], [121.2, 31.2]]
  line = text2shapely(
      '121.1,31.1;121.2,31.2;121.3,31.3', 'line')
  assert line.geom_type == 'MultiLineString'
  assert len(list(line.geoms[0].coords)) == 3
  poly = text2shapely('0,0;1,0;1,1;0,1', 'polygon')
  assert poly.geom_type == 'MultiPolygon'
  assert poly.area == 1.0

  multi = MultiPolygon([box(0, 0, 1, 1), box(2, 2, 3, 3)])
  parts = split_multi_geoms(multi)
  assert len(parts) == 2
  assert all(g.geom_type == 'Polygon' for g in parts)
  bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])
  assert bowtie.is_valid is False
  valid = ensure_valid_polygon(bowtie)
  assert valid.is_valid
  assert valid.geom_type == 'MultiPolygon'
  sq = box(0, 0, 1, 1)
  assert filter_polygon_from_collection(sq).equals(sq)
  with pytest.raises(TypeError):
    filter_polygon_from_collection(Point(0, 0))
  assert make_line(Point(0, 0), Point(3, 4)).wkt == 'LINESTRING (0 0, 3 4)'

  dist = distance((121.4737, 31.2304), (121.5, 31.25), epsg_to=32651)
  assert dist == pytest.approx(3316.104, abs=0.01)
  assert util_ensure_lnglat([121.0, 31.0]) == (121.0, 31.0)
  assert util_ensure_lnglat(Point(121.0, 31.0)) == (121.0, 31.0)
