import warnings
from unittest.mock import patch

import pandas as pd
import pytest

from ricco.geocode import parallel
from ricco.geocode import request
from ricco.geocode.amap import address_json as amap_address_json
from ricco.geocode.amap import get_address_amap
from ricco.geocode.amap import get_amap
from ricco.geocode.amap import get_place_amap
from ricco.geocode.amap import place_json as amap_place_json
from ricco.geocode.baidu import address_json as baidu_address_json
from ricco.geocode.baidu import get_address_baidu
from ricco.geocode.baidu import get_baidu
from ricco.geocode.baidu import get_place_baidu
from ricco.geocode.baidu import place_json as baidu_place_json
from ricco.geocode.geocode import geocode
from ricco.geocode.geocode import geocode_best
from ricco.geocode.geocode import geocode_best_address
from ricco.geocode.geocode import geocode_best_poi
from ricco.geocode.geocode import geocode_df
from ricco.geocode.util import DEFAULT_RES
from ricco.geocode.util import MapUrls
from ricco.geocode.util import error_amap
from ricco.geocode.util import error_baidu
from ricco.geocode.util import fix_address
from ricco.geocode.util import fix_city
from ricco.geocode.util import gcj2xx
from ricco.geocode.util import rv_score

_GCJ_LNG = 121.478223
_GCJ_LAT = 31.228458
_WGS_LNG = 121.4737
_WGS_LAT = 31.2304


class _FakeResponse:
  def __init__(self, status_code=200, payload=None):
    self.status_code = status_code
    self._payload = payload

  def json(self):
    if isinstance(self._payload, Exception):
      raise self._payload
    return self._payload


def _cand(tag, score):
  return {
    'rv': tag, 'score': score, 'lng': 121.0, 'lat': 31.0, 'source': tag,
  }


def _unexpected(*args, **kwargs):
  raise AssertionError('unexpected call')


def _fake_geocode_best(calls):
  def fake_best(**kwargs):
    calls.append(kwargs)
    n = int(kwargs['address'][-1])
    return {
      'rv': f'rv-{kwargs["address"]}',
      'lng': 121.0 + n,
      'lat': 31.0 + n,
      'score': 90,
      'source': 'amap',
    }
  return fake_best


def test_geocode_util_constants_and_gcj2xx():
  assert MapUrls.baidu == 'http://api.map.baidu.com/geocoding/v3/'
  assert MapUrls.baidu_poi == 'http://api.map.baidu.com/place/v2/search'
  assert MapUrls.amap == 'https://restapi.amap.com/v3/geocode/geo'
  assert MapUrls.amap_poi == 'https://restapi.amap.com/v3/place/text'
  assert MapUrls.mdt == 'https://geocode.idatatlas.com/geocode'
  assert DEFAULT_RES == {
    'rv': None, 'score': -1, 'lng': None, 'lat': None, 'source': None,
  }

  gcj = [str(_GCJ_LNG), str(_GCJ_LAT)]
  assert gcj2xx(gcj, 'gcj02') == (_GCJ_LAT, _GCJ_LNG)
  assert gcj2xx(gcj, 'wgs84') == pytest.approx(
      (_WGS_LAT, _WGS_LNG), abs=1e-4)
  assert gcj2xx(gcj, 'bd09') == pytest.approx(
      (31.234310593689997, 121.484781468503), abs=1e-6)
  with pytest.raises(AssertionError, match='可选参数为bd09,wgs84,gcj02'):
    gcj2xx(gcj, 'bad')


def test_fix_address_and_fix_city():
  assert fix_address('上海市&浦东新区%张江路#123号456室7层') == (
      '上海市浦东新区张江路123号')
  assert fix_address('张江路123号456室7层') == '张江路123号'
  assert fix_address('张江路123弄5号楼') == '张江路123弄5号'
  assert fix_address('科技园@A$B') == '科技园AB'
  assert fix_address(None) == ''
  assert fix_address('') == ''

  assert fix_city('上海市') == '上海'
  assert fix_city('北京') == '北京'
  assert fix_city(None) == '中国'


def test_rv_score():
  assert rv_score('上海', '张江路123号', '张江路123号') == 100
  assert rv_score('上海', '张江路123号', None) == -1
  assert rv_score('上海', '', '张江路123号') == -1
  assert rv_score('上海', None, '张江路123号') == -1


def test_error_baidu_and_error_amap():
  with warnings.catch_warnings(record=True) as record:
    warnings.simplefilter('always')
    error_baidu({'status': 0})
  assert record == []
  with pytest.warns(UserWarning, match='状态码【1】'):
    error_baidu({'status': 1})

  with warnings.catch_warnings(record=True) as record:
    warnings.simplefilter('always')
    error_amap({'status': '1'})
  assert record == []
  with pytest.warns(UserWarning, match='状态码【10001】'):
    error_amap({'status': '0', 'infocode': '10001'})


def test_amap_address_json_and_place_json():
  addr = {
    'formatted_address': '上海市浦东新区张江路123号',
    'location': f'{_GCJ_LNG},{_GCJ_LAT}',
  }
  addr_js = {'status': '1', 'count': '1', 'geocodes': [addr]}
  with patch(
      'ricco.geocode.amap.request_amap_addr',
      return_value=addr_js) as mock_req:
    assert amap_address_json('张江路123号', '上海', 'k') == addr
  mock_req.assert_called_once_with('张江路123号', '上海', 'k')

  with patch(
      'ricco.geocode.amap.request_amap_addr',
      return_value={'status': '1', 'count': '0', 'geocodes': []}):
    assert amap_address_json('张江路123号', '上海', 'k') is None
  with patch(
      'ricco.geocode.amap.request_amap_addr',
      return_value={'status': '0', 'infocode': '10001'}), \
      pytest.warns(UserWarning, match='状态码【10001】'):
    assert amap_address_json('张江路123号', '上海', 'k') is None
  with patch('ricco.geocode.amap.request_amap_addr') as mock_req:
    assert amap_address_json(None, '上海', 'k') is None
  assert not mock_req.called

  poi = {'name': '张江路123号', 'location': f'{_GCJ_LNG},{_GCJ_LAT}'}
  place_js = {'status': '1', 'count': '2', 'pois': [poi]}
  with patch(
      'ricco.geocode.amap.request_amap_place',
      return_value=place_js) as mock_req:
    assert amap_place_json('张江路123号', '上海', 'k') == poi
  mock_req.assert_called_once_with('张江路123号', '上海', 'k')
  with patch(
      'ricco.geocode.amap.request_amap_place',
      return_value={'status': '1', 'count': '0', 'pois': []}):
    assert amap_place_json('张江路123号', '上海', 'k') is None


def test_amap_get_amap_branches():
  payload = {'result': [{'extra': {'name': 'poi-extra'}}]}
  with patch(
      'ricco.geocode.amap.request_mdt',
      return_value=_FakeResponse(200, payload)) as mock_req:
    res = get_amap(address='addr', city='city', source='amap', key='k')
  assert res == {'name': 'poi-extra'}
  mock_req.assert_called_once_with(
      address='addr', city='city', source='amap',
      disable_cache=False, with_detail=True, key='k')

  with patch(
      'ricco.geocode.amap.request_mdt',
      return_value=_FakeResponse(200, {'result': []})):
    with pytest.warns(UserWarning):
      assert get_amap(
          address='addr', city='city', source='amap', key='k') is None

  with patch(
      'ricco.geocode.amap.request_mdt',
      return_value=_FakeResponse(400)), patch(
      'ricco.geocode.amap.address_json',
      return_value='addr-sentinel') as mock_addr:
    res = get_amap(address='addr', city='city', source='amap', key='k')
  assert res == 'addr-sentinel'
  mock_addr.assert_called_once_with(address='addr', city='city', key='k')

  with patch(
      'ricco.geocode.amap.request_mdt',
      return_value=_FakeResponse(403)), patch(
      'ricco.geocode.amap.place_json',
      return_value='place-sentinel') as mock_place:
    res = get_amap(
        address='addr', city='city', source='amap_poi', key='k')
  assert res == 'place-sentinel'
  mock_place.assert_called_once_with(address='addr', city='city', key='k')

  with patch(
      'ricco.geocode.amap.request_mdt',
      return_value=_FakeResponse(500)), patch(
      'ricco.geocode.amap.address_json', side_effect=_unexpected), patch(
      'ricco.geocode.amap.place_json', side_effect=_unexpected):
    with pytest.warns(UserWarning, match='Unexpected status_code：500'):
      assert get_amap(
          address='addr', city='city', source='amap', key='k') is None

  with patch('ricco.geocode.amap.request_mdt') as mock_req:
    with pytest.raises(AssertionError):
      get_amap(address='addr', city='city', source='bad', key='k')
  assert not mock_req.called


def test_amap_get_address_and_place():
  addr_fixture = {
    'formatted_address': '上海市浦东新区张江路123号',
    'location': f'{_GCJ_LNG},{_GCJ_LAT}',
  }
  with patch(
      'ricco.geocode.amap.get_amap',
      return_value=addr_fixture) as mock_get:
    res = get_address_amap(
        '上海市浦东新区张江路123号', '上海市', srs='gcj02', key='k')
  mock_get.assert_called_once_with(
      address='上海市浦东新区张江路123号', city='上海',
      source='amap', key='k')
  assert res == {
    'rv': '上海市浦东新区张江路123号',
    'score': 100,
    'lng': _GCJ_LNG,
    'lat': _GCJ_LAT,
    'source': 'amap',
  }

  with patch('ricco.geocode.amap.get_amap', return_value=addr_fixture):
    res_wgs = get_address_amap(
        '上海市浦东新区张江路123号', '上海市', srs='wgs84', key='k')
  assert res_wgs['lng'] == pytest.approx(_WGS_LNG, abs=1e-4)
  assert res_wgs['lat'] == pytest.approx(_WGS_LAT, abs=1e-4)

  with patch('ricco.geocode.amap.get_amap', return_value=None):
    res_none = get_address_amap('张江路123号', '上海', key='k')
  assert res_none == DEFAULT_RES
  assert res_none is not DEFAULT_RES

  with patch('ricco.geocode.amap.get_amap') as mock_get:
    with pytest.raises(ValueError, match='请提供高德API Key'):
      get_address_amap('张江路123号', '上海', key=None)
    assert not mock_get.called
    assert get_address_amap(None, '上海', key='k') == DEFAULT_RES
    assert not mock_get.called

  poi_fixture = {'name': '张江路123号', 'location': f'{_GCJ_LNG},{_GCJ_LAT}'}
  with patch(
      'ricco.geocode.amap.get_amap',
      return_value=poi_fixture) as mock_get:
    res_poi = get_place_amap('张江路123号', '上海市', srs='gcj02', key='k')
  mock_get.assert_called_once_with(
      address='张江路123号', city='上海', source='amap_poi', key='k')
  assert res_poi == {
    'rv': '张江路123号',
    'score': 100,
    'lng': _GCJ_LNG,
    'lat': _GCJ_LAT,
    'source': 'amap_poi',
  }
  with patch('ricco.geocode.amap.get_amap', return_value=None):
    assert get_place_amap('张江路123号', '上海', key='k') == DEFAULT_RES
  with patch('ricco.geocode.amap.get_amap') as mock_get:
    with pytest.raises(ValueError, match='请提供高德API Key'):
      get_place_amap('张江路123号', '上海', key=None)
    assert not mock_get.called


def test_baidu_address_json_and_place_json():
  result = {
    'location': {'lng': _GCJ_LNG, 'lat': _GCJ_LAT},
    'precise': 1,
    'confidence': 80,
  }
  with patch(
      'ricco.geocode.baidu.request_baidu_addr',
      return_value={'status': 0, 'result': result}) as mock_req:
    assert baidu_address_json('张江路123号', '上海', 'k') == result
  mock_req.assert_called_once_with('张江路123号', '上海', 'k')

  with patch(
      'ricco.geocode.baidu.request_baidu_addr',
      return_value={'status': 1}), pytest.warns(UserWarning):
    assert baidu_address_json('张江路123号', '上海', 'k') is None
  with patch('ricco.geocode.baidu.request_baidu_addr') as mock_req:
    assert baidu_address_json(None, '上海', 'k') is None
  assert not mock_req.called

  poi = {
    'name': '张江路123号',
    'location': {'lng': '121.478223', 'lat': '31.228458'},
  }
  with patch(
      'ricco.geocode.baidu.request_baidu_place',
      return_value={'status': 0, 'results': [poi]}) as mock_req:
    assert baidu_place_json('张江路123号', '上海', 'k') == poi
  mock_req.assert_called_once_with('张江路123号', '上海', 'k')
  with patch(
      'ricco.geocode.baidu.request_baidu_place',
      return_value={'status': 0, 'results': []}):
    assert baidu_place_json('张江路123号', '上海', 'k') is None
  with patch(
      'ricco.geocode.baidu.request_baidu_place',
      return_value={'status': 1}), pytest.warns(UserWarning):
    assert baidu_place_json('张江路123号', '上海', 'k') is None


def test_baidu_get_baidu_branches():
  payload = {'result': [{'extra': {'name': 'poi-extra'}}]}
  with patch(
      'ricco.geocode.baidu.request_mdt',
      return_value=_FakeResponse(200, payload)) as mock_req:
    res = get_baidu(address='addr', city='city', source='baidu', key='k')
  assert res == {'name': 'poi-extra'}
  mock_req.assert_called_once_with(
      address='addr', city='city', source='baidu',
      disable_cache=False, with_detail=True, key='k')

  with patch(
      'ricco.geocode.baidu.request_mdt',
      return_value=_FakeResponse(400)), patch(
      'ricco.geocode.baidu.address_json',
      return_value='addr-sentinel') as mock_addr:
    res = get_baidu(address='addr', city='city', source='baidu', key='k')
  assert res == 'addr-sentinel'
  mock_addr.assert_called_once_with(address='addr', city='city', key='k')

  with patch(
      'ricco.geocode.baidu.request_mdt',
      return_value=_FakeResponse(403)), patch(
      'ricco.geocode.baidu.place_json',
      return_value='place-sentinel') as mock_place:
    res = get_baidu(
        address='addr', city='city', source='baidu_poi', key='k')
  assert res == 'place-sentinel'
  mock_place.assert_called_once_with(address='addr', city='city', key='k')

  with patch(
      'ricco.geocode.baidu.request_mdt',
      return_value=_FakeResponse(500)), patch(
      'ricco.geocode.baidu.address_json', side_effect=_unexpected), patch(
      'ricco.geocode.baidu.place_json', side_effect=_unexpected):
    with pytest.warns(UserWarning, match='Unexpected status_code：500'):
      assert get_baidu(
          address='addr', city='city', source='baidu', key='k') is None

  with patch('ricco.geocode.baidu.request_mdt') as mock_req:
    with pytest.raises(AssertionError):
      get_baidu(address='addr', city='city', source='bad', key='k')
  assert not mock_req.called


def test_baidu_get_address_scores_and_conversion():
  loc = {'lng': str(_GCJ_LNG), 'lat': str(_GCJ_LAT)}
  with patch(
      'ricco.geocode.baidu.get_baidu',
      return_value={
        'precise': 1, 'location': loc, 'confidence': 20,
      }) as mock_get:
    res = get_address_baidu('张江路123号', '上海市', srs='gcj02', key='k')
  mock_get.assert_called_once_with(
      address='张江路123号', city='上海', source='baidu', key='k')
  assert res['rv'] is None
  assert res['score'] == 100
  assert res['lng'] == _GCJ_LNG
  assert res['lat'] == _GCJ_LAT
  assert res['source'] == 'baidu'

  with patch('ricco.geocode.baidu.get_baidu', return_value={
      'precise': 0, 'comprehension': 85, 'confidence': 20, 'location': loc,
  }):
    res = get_address_baidu('张江路123号', '上海', srs='gcj02', key='k')
  assert res['score'] == 85
  with patch('ricco.geocode.baidu.get_baidu', return_value={
      'precise': 0, 'confidence': 70, 'location': loc,
  }):
    res = get_address_baidu('张江路123号', '上海', srs='gcj02', key='k')
  assert res['score'] == 70

  with patch('ricco.geocode.baidu.get_baidu', return_value={
      'precise': 1, 'location': loc, 'confidence': 20,
  }):
    res_wgs = get_address_baidu('张江路123号', '上海', srs='wgs84', key='k')
  assert res_wgs['lng'] == pytest.approx(_WGS_LNG, abs=1e-4)
  assert res_wgs['lat'] == pytest.approx(_WGS_LAT, abs=1e-4)

  with patch('ricco.geocode.baidu.get_baidu', return_value=None):
    assert get_address_baidu('张江路123号', '上海', key='k') == DEFAULT_RES
  with patch('ricco.geocode.baidu.get_baidu') as mock_get:
    with pytest.raises(ValueError, match='请提供百度API Key'):
      get_address_baidu('张江路123号', '上海', key=None)
    assert not mock_get.called
    assert get_address_baidu(None, '上海', key='k') == DEFAULT_RES
    assert not mock_get.called


def test_baidu_get_place():
  loc = {'lng': str(_GCJ_LNG), 'lat': str(_GCJ_LAT)}
  with patch(
      'ricco.geocode.baidu.get_baidu',
      return_value={'name': '张江路123号', 'location': loc}) as mock_get:
    res = get_place_baidu('张江路123号', '上海市', srs='gcj02', key='k')
  mock_get.assert_called_once_with(
      address='张江路123号', city='上海', source='baidu_poi', key='k')
  assert res == {
    'rv': '张江路123号',
    'score': 100,
    'lng': _GCJ_LNG,
    'lat': _GCJ_LAT,
    'source': 'baidu_poi',
  }
  with patch('ricco.geocode.baidu.get_baidu', return_value=None):
    assert get_place_baidu('张江路123号', '上海', key='k') == DEFAULT_RES
  with patch('ricco.geocode.baidu.get_baidu') as mock_get:
    with pytest.raises(ValueError, match='请提供百度API Key'):
      get_place_baidu('张江路123号', '上海', key=None)
    assert not mock_get.called


def test_geocode_routing_and_validation():
  geocode.cache_clear()
  with (
    patch('ricco.geocode.geocode.get_address_baidu',
          return_value='ab') as m_ab,
    patch('ricco.geocode.geocode.get_place_baidu',
          return_value='pb') as m_pb,
    patch('ricco.geocode.geocode.get_address_amap',
          return_value='aa') as m_aa,
    patch('ricco.geocode.geocode.get_place_amap',
          return_value='pa') as m_pa,
  ):
    res = geocode(
        address='r-baidu', city='上海', source='baidu',
        key_baidu='kb', key_amap='ka', srs='gcj02')
    assert res == 'ab'
    m_ab.assert_called_once_with(
        address='r-baidu', city='上海', srs='gcj02', key='kb')
    res = geocode(
        address='r-baidu-poi', city='上海', source='baidu_poi',
        key_baidu='kb', key_amap='ka', srs='gcj02')
    assert res == 'pb'
    m_pb.assert_called_once_with(
        address='r-baidu-poi', city='上海', srs='gcj02', key='kb')
    res = geocode(
        address='r-amap', city='上海', source='amap',
        key_baidu='kb', key_amap='ka', srs='gcj02')
    assert res == 'aa'
    m_aa.assert_called_once_with(
        address='r-amap', city='上海', srs='gcj02', key='ka')
    res = geocode(
        address='r-amap-poi', city='上海', source='amap_poi',
        key_baidu='kb', key_amap='ka', srs='gcj02')
    assert res == 'pa'
    m_pa.assert_called_once_with(
        address='r-amap-poi', city='上海', srs='gcj02', key='ka')

    with pytest.raises(AssertionError):
      geocode(
          address='r-bad', city='上海', source='bad',
          key_baidu='kb', key_amap='ka')
    with pytest.raises(ValueError, match='key_baidu参数不能为空'):
      geocode(
          address='r-nokb', city='上海', source='baidu',
          key_baidu=None, key_amap='ka')
    with pytest.raises(ValueError, match='key_baidu参数不能为空'):
      geocode(
          address='r-nokb2', city='上海', source='baidu_poi',
          key_baidu='', key_amap='ka')
    with pytest.raises(ValueError, match='key_amap参数不能为空'):
      geocode(
          address='r-noka', city='上海', source='amap',
          key_baidu='kb', key_amap=None)
    with pytest.raises(ValueError, match='key_amap参数不能为空'):
      geocode(
          address='r-noka2', city='上海', source='amap_poi',
          key_baidu='kb', key_amap='')

  with patch(
      'ricco.geocode.geocode.get_address_amap',
      return_value={'x': 1}) as mock_amap:
    r1 = geocode(
        address='cache-a', city='上海', source='amap',
        key_baidu='kb', key_amap='ka')
    r2 = geocode(
        address='cache-a', city='上海', source='amap',
        key_baidu='kb', key_amap='ka')
    assert r1 == r2 == {'x': 1}
    assert mock_amap.call_count == 1
  geocode.cache_clear()


def test_geocode_best_poi_branches():
  ar_high = _cand('amap-high', 95)
  with (
    patch('ricco.geocode.geocode.get_place_amap',
          return_value=ar_high) as m_ap,
    patch('ricco.geocode.geocode.get_place_baidu',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.get_address_baidu',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    res = geocode_best_poi('addr-hi', '上海', 'kb', 'ka')
  assert res == ar_high
  m_ap.assert_called_once_with('addr-hi', '上海', srs='wgs84', key='ka')

  ar_mid = _cand('amap-mid', 70)
  br_high = _cand('baidu-high', 95)
  with (
    patch('ricco.geocode.geocode.get_place_amap', return_value=ar_mid),
    patch('ricco.geocode.geocode.get_place_baidu',
          return_value=br_high) as m_bp,
    patch('ricco.geocode.geocode.get_address_baidu',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    res = geocode_best_poi('addr-br', '上海', 'kb', 'ka')
  assert res == br_high
  m_bp.assert_called_once_with('addr-br', '上海', srs='wgs84', key='kb')

  ar_sig = _cand('amap-sig', 85)
  br_low = _cand('baidu-low', 60)
  with (
    patch('ricco.geocode.geocode.get_place_amap', return_value=ar_sig),
    patch('ricco.geocode.geocode.get_place_baidu', return_value=br_low),
    patch('ricco.geocode.geocode.get_address_baidu',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    res = geocode_best_poi('addr-sig', '上海', 'kb', 'ka')
  assert res == ar_sig

  with (
    patch('ricco.geocode.geocode.get_place_amap', return_value=ar_mid),
    patch('ricco.geocode.geocode.get_place_baidu', return_value=br_low),
    patch('ricco.geocode.geocode.get_address_baidu',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    res = geocode_best_poi('addr-low', '上海', 'kb', 'ka')
  assert res == DEFAULT_RES

  addr_high = {
    'rv': 'baidu-addr', 'score': 95, 'lng': 121.0, 'lat': 31.0,
    'source': 'baidu',
  }
  with (
    patch('ricco.geocode.geocode.get_place_amap', return_value=ar_mid),
    patch('ricco.geocode.geocode.get_place_baidu', return_value=br_low),
    patch('ricco.geocode.geocode.get_address_baidu',
          return_value=addr_high),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    res = geocode_best_poi(
        'addr-geo', '上海', 'kb', 'ka', address_geocode=True)
  assert res == addr_high

  amap_addr = {
    'rv': 'amap-addr', 'score': 50, 'lng': 121.0, 'lat': 31.0,
    'source': 'amap',
  }
  with (
    patch('ricco.geocode.geocode.get_place_amap', return_value=ar_mid),
    patch('ricco.geocode.geocode.get_place_baidu', return_value=br_low),
    patch('ricco.geocode.geocode.get_address_baidu',
          return_value={'rv': 'x', 'score': 50}),
    patch('ricco.geocode.geocode.get_address_amap',
          return_value=amap_addr) as m_aa,
  ):
    res = geocode_best_poi(
        'addr-geo2', '上海', 'kb', 'ka', address_geocode=True)
  assert res == amap_addr
  m_aa.assert_called_once_with('addr-geo2', '上海', srs='wgs84', key='ka')

  with (
    patch('ricco.geocode.geocode.get_place_amap',
          side_effect=RuntimeError('boom')),
    patch('ricco.geocode.geocode.get_place_baidu',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.get_address_baidu',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    with pytest.warns(UserWarning, match='结果获取失败'):
      res = geocode_best_poi('addr-exc', '上海', 'kb', 'ka')
  assert res == DEFAULT_RES


def test_geocode_best_address_branches():
  baidu_high = {
    'rv': 'b', 'score': 95, 'lng': 121.0, 'lat': 31.0, 'source': 'baidu',
  }
  with (
    patch('ricco.geocode.geocode.get_address_baidu',
          return_value=baidu_high),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    res = geocode_best_address('addr-a', '上海', 'kb', 'ka')
  assert res == baidu_high

  baidu_low = {
    'rv': 'b', 'score': 70, 'lng': 121.0, 'lat': 31.0, 'source': 'baidu',
  }
  amap_res = {
    'rv': 'a', 'score': 80, 'lng': 121.0, 'lat': 31.0, 'source': 'amap',
  }
  with (
    patch('ricco.geocode.geocode.get_address_baidu',
          return_value=baidu_low),
    patch('ricco.geocode.geocode.get_address_amap',
          return_value=amap_res) as m_aa,
  ):
    res = geocode_best_address('addr-b', '上海', 'kb', 'ka')
  assert res == amap_res
  m_aa.assert_called_once_with('addr-b', '上海', srs='wgs84', key='ka')

  with (
    patch('ricco.geocode.geocode.get_address_baidu',
          side_effect=RuntimeError('boom')),
    patch('ricco.geocode.geocode.get_address_amap',
          side_effect=_unexpected),
  ):
    with pytest.warns(UserWarning, match='结果获取失败'):
      res = geocode_best_address('addr-c', '上海', 'kb', 'ka')
  assert res == DEFAULT_RES


def test_geocode_best_routing_and_assert():
  geocode_best.cache_clear()
  with (
    patch('ricco.geocode.geocode.geocode_best_poi',
          return_value='poi-res') as m_poi,
    patch('ricco.geocode.geocode.geocode_best_address',
          side_effect=_unexpected),
  ):
    res = geocode_best(
        'addr-poi', '上海', 'poi', 'kb', 'ka',
        sig=90, srs='gcj02', address_geocode=True)
  assert res == 'poi-res'
  m_poi.assert_called_once_with(
      'addr-poi', '上海', sig=90, address_geocode=True, srs='gcj02',
      key_baidu='kb', key_amap='ka')

  with (
    patch('ricco.geocode.geocode.geocode_best_poi',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.geocode_best_address',
          return_value='addr-res') as m_addr,
  ):
    res = geocode_best(
        'addr-addr', '上海', 'address', 'kb', 'ka', srs='gcj02')
  assert res == 'addr-res'
  m_addr.assert_called_once_with(
      'addr-addr', '上海', srs='gcj02', key_baidu='kb', key_amap='ka')

  with (
    patch('ricco.geocode.geocode.geocode_best_poi',
          side_effect=_unexpected),
    patch('ricco.geocode.geocode.geocode_best_address',
          side_effect=_unexpected),
  ):
    with pytest.raises(
        AssertionError, match='address_type可选参数为poi或address'):
      geocode_best('addr-bad', '上海', 'bad', 'kb', 'ka')
  geocode_best.cache_clear()


def test_geocode_df_fills_missing_and_skips_existing():
  df = pd.DataFrame({
    'addr': ['addr1', 'addr2', 'addr3'],
    'lng': [None, 121.5, None],
    'lat': [None, 31.5, None],
    'other': ['x', 'y', 'z'],
  }, index=[10, 20, 30])

  calls = []
  with patch(
      'ricco.geocode.geocode.geocode_best',
      side_effect=_fake_geocode_best(calls)) as mock_best:
    res = geocode_df(
        df, by='addr', city='上海', address_type='address',
        key_baidu='kb', key_amap='ka', progress_bar=False)
  assert [c['address'] for c in calls] == ['addr1', 'addr3']
  assert mock_best.call_count == 2
  assert calls[0] == {
    'address': 'addr1', 'city': '上海', 'sig': 80,
    'address_type': 'address', 'address_geocode': False,
    'srs': 'wgs84', 'key_baidu': 'kb', 'key_amap': 'ka',
  }
  assert list(res.columns) == [
    'addr', 'lng', 'lat', 'other', 'rv', 'score', 'source']
  assert list(res.index) == [10, 20, 30]
  assert res.loc[10, 'lng'] == 122.0
  assert res.loc[10, 'lat'] == 32.0
  assert res.loc[10, 'rv'] == 'rv-addr1'
  assert res.loc[10, 'score'] == 90
  assert res.loc[10, 'source'] == 'amap'
  assert res.loc[20, 'lng'] == 121.5
  assert res.loc[20, 'lat'] == 31.5
  assert pd.isna(res.loc[20, 'rv'])
  assert res.loc[30, 'lng'] == 124.0
  assert res.loc[30, 'rv'] == 'rv-addr3'
  assert list(df.columns) == ['addr', 'lng', 'lat', 'other']
  assert pd.isna(df.loc[10, 'lng'])

  calls_all = []
  with patch(
      'ricco.geocode.geocode.geocode_best',
      side_effect=_fake_geocode_best(calls_all)):
    res_all = geocode_df(
        df, by='addr', city='上海', address_type='address',
        key_baidu='kb', key_amap='ka', ignore_existing=False,
        progress_bar=False)
  assert [c['address'] for c in calls_all] == ['addr1', 'addr2', 'addr3']
  assert res_all.loc[20, 'lng'] == 123.0
  assert res_all.loc[20, 'rv'] == 'rv-addr2'

  calls_no_detail = []
  with patch(
      'ricco.geocode.geocode.geocode_best',
      side_effect=_fake_geocode_best(calls_no_detail)):
    res_no_detail = geocode_df(
        df, by='addr', city='上海', address_type='address',
        key_baidu='kb', key_amap='ka', with_detail=False,
        progress_bar=False)
  assert list(res_no_detail.columns) == ['addr', 'lng', 'lat', 'other']
  assert res_no_detail.loc[10, 'lng'] == 122.0


def test_geocode_df_city_list_and_validation():
  dfc = pd.DataFrame({
    'addr': ['addr1', 'addr2'],
    'city': ['上海', '北京'],
    'lng': [None, None],
    'lat': [None, None],
  })
  calls = []
  with patch(
      'ricco.geocode.geocode.geocode_best',
      side_effect=_fake_geocode_best(calls)):
    res = geocode_df(
        dfc, by='addr', city=['city'], address_type='poi',
        key_baidu='kb', key_amap='ka', progress_bar=False)
  assert [c['city'] for c in calls] == ['上海', '北京']
  assert list(res.columns) == [
    'addr', 'city', 'lng', 'lat', 'rv', 'score', 'source']
  assert res['lng'].tolist() == [122.0, 123.0]
  assert res['lat'].tolist() == [32.0, 33.0]

  with patch(
      'ricco.geocode.geocode.geocode_best',
      side_effect=_unexpected):
    with pytest.raises(
        AssertionError, match='address_type可选参数为poi或address'):
      geocode_df(
          dfc, by='addr', city='上海', address_type='bad',
          key_baidu='kb', key_amap='ka', progress_bar=False)
    with pytest.raises(
        AssertionError, match='city参数类型应为 str 或 list'):
      geocode_df(
          dfc, by='addr', city=123, address_type='address',
          key_baidu='kb', key_amap='ka', progress_bar=False)
    dup = dfc.copy()
    dup.index = [1, 1]
    with pytest.raises(AssertionError, match='df的index必须唯一'):
      geocode_df(
          dup, by='addr', city='上海', address_type='address',
          key_baidu='kb', key_amap='ka', progress_bar=False)

  calls_warn = []
  with patch(
      'ricco.geocode.geocode.geocode_best',
      side_effect=_fake_geocode_best(calls_warn)):
    with pytest.warns(UserWarning, match='无效的城市名称'):
      res_warn = geocode_df(
          dfc.head(1), by='addr', city='不存在的城市XYZ',
          address_type='address', key_baidu='kb', key_amap='ka',
          progress_bar=False)
  assert res_warn.loc[0, 'lng'] == 122.0


def test_request_url_construction():
  cases = [
    (
      request.request_amap_addr,
      f'{MapUrls.amap}?address=addr&city=city&key=key',
      request._amap_rate_limited,
    ),
    (
      request.request_amap_place,
      f'{MapUrls.amap_poi}?keywords=addr&city=city&key=key',
      request._amap_rate_limited,
    ),
    (
      request.request_baidu_addr,
      f'{MapUrls.baidu}?city=city&address=addr&output=json&ak=key'
      '&ret_coordtype=gcj02ll',
      request._baidu_rate_limited,
    ),
    (
      request.request_baidu_place,
      f'{MapUrls.baidu_poi}?query=addr&region=city&city_limit=true'
      '&output=json&ak=key&ret_coordtype=gcj02ll',
      request._baidu_rate_limited,
    ),
  ]
  for func, expected_url, rate_fn in cases:
    with patch.object(
        request, '_request_json', return_value='sentinel') as mock_json:
      assert func('addr', 'city', 'key') == 'sentinel'
    mock_json.assert_called_once_with(
        expected_url, rate_fn,
        max_retries=request.MAX_RETRIES, timeout=request.REQUEST_TIMEOUT)

  with patch.object(request, '_request_json') as mock_json:
    assert request.request_amap_addr(None, 'city', 'key') is None
  assert not mock_json.called


def test_request_mdt_and_func_call():
  sentinel = object()
  with patch.object(
      request.requests, 'get', return_value=sentinel) as mock_get:
    res = request.request_mdt(
        'addr', 'city', 'amap', key='k',
        disable_cache=True, with_detail=False)
  assert res is sentinel
  expected = (
    f'{MapUrls.mdt}?address=addr&city=city&disable_cache=True'
    '&with_detail=False&source=amap&key=k'
  )
  mock_get.assert_called_once_with(
      expected, timeout=request.REQUEST_TIMEOUT)

  with patch.object(
      request.requests, 'get', return_value=sentinel) as mock_get:
    request.request_mdt('addr', 'city', 'baidu')
  expected2 = (
    f'{MapUrls.mdt}?address=addr&city=city&disable_cache=False'
    '&with_detail=True&source=baidu'
  )
  mock_get.assert_called_once_with(
      expected2, timeout=request.REQUEST_TIMEOUT)

  assert request.func_call('baidu') is request.request_baidu_addr
  assert request.func_call('amap') is request.request_amap_addr
  assert request.func_call('baidu_poi') is request.request_baidu_place
  assert request.func_call('amap_poi') is request.request_amap_place
  with pytest.raises(
      AssertionError, match='source must be baidu/amap/baidu_poi/amap_poi'):
    request.func_call('bad')


def test_make_request_and_geocode_parallel(capsys):
  recorded = []

  def fake_api(address, city, key):
    recorded.append((address, city, key))
    return {'ok': 1}

  with patch.object(
      parallel, 'func_call', return_value=fake_api) as mock_func:
    res = parallel.make_request('addr', 'city', 'key', 'amap', 2, 1000)
  assert res == str({'ok': 1})
  assert recorded == [('addr', 'city', 'key')]
  mock_func.assert_called_once_with('amap')

  def broken_api(address, city, key):
    raise RuntimeError('boom')

  with patch.object(parallel, 'func_call', return_value=broken_api):
    res = parallel.make_request('addr', 'city', 'key', 'amap', 1, 1000)
  captured = capsys.readouterr()
  assert res is None
  assert '请求失败' in captured.out
  assert 'boom' in captured.out

  df = pd.DataFrame({'addr': ['a1', 'a2']})
  calls = []

  def fake_request(**kwargs):
    calls.append(kwargs)
    return f"{kwargs['address']}|{kwargs['city']}|{kwargs['source']}"

  with patch.object(
      parallel, 'make_request', side_effect=fake_request) as mock_req:
    res_df = parallel.geocode_parallel(
        df, 'addr', '上海', 'k', 'amap', qps=1000, workers=2)
  assert res_df['source'].tolist() == ['amap', 'amap']
  assert res_df['rv'].tolist() == ['a1|上海|amap', 'a2|上海|amap']
  assert list(df.columns) == ['addr']
  assert mock_req.call_count == 2
  assert {c['address'] for c in calls} == {'a1', 'a2'}
  assert all(c['key'] == 'k' for c in calls)
  assert all(c['source'] == 'amap' for c in calls)

  df_city = pd.DataFrame({'addr': ['a1', 'a2'], 'city': ['上海', '北京']})
  with patch.object(
      parallel, 'make_request', side_effect=fake_request):
    res_city = parallel.geocode_parallel(
        df_city, 'addr', ['city'], 'k', 'amap', qps=1000, workers=1)
  assert res_city['rv'].tolist() == ['a1|上海|amap', 'a2|北京|amap']

  with patch.object(
      parallel, 'make_request', side_effect=_unexpected):
    with pytest.raises(ValueError, match='city参数类型错误'):
      parallel.geocode_parallel(df, 'addr', 123, 'k', 'amap')

  with patch.object(
      parallel, 'make_request', return_value='ok'):
    with pytest.warns(UserWarning, match='无效的城市名称'):
      res_warn = parallel.geocode_parallel(
          df, 'addr', '不存在的城市XYZ', 'k', 'amap', qps=1000, workers=1)
  assert res_warn['rv'].tolist() == ['ok', 'ok']
