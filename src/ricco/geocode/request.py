import time

import requests

from ..util.decorator import check_null
from .util import MapUrls

REQUEST_TIMEOUT = (5, 15)
MAX_RETRIES = 3
RETRY_BACKOFF = 1


def _request_json(url, rate_limited,
                  max_retries=MAX_RETRIES,
                  timeout=REQUEST_TIMEOUT):
  """发送GET请求并解析JSON，命中限流时按指数退避有限重试"""
  for attempt in range(max_retries + 1):
    js = requests.get(url, timeout=timeout).json()
    if not rate_limited(js) or attempt == max_retries:
      return js
    time.sleep(RETRY_BACKOFF * 2 ** attempt)


def _amap_rate_limited(js):
  return (isinstance(js, dict)
          and js.get('status') == '0'
          and js.get('infocode') == '10021')


def _baidu_rate_limited(js):
  return isinstance(js, dict) and js.get('status') == 401


@check_null()
def request_amap_addr(address, city, key,
                      max_retries=MAX_RETRIES,
                      timeout=REQUEST_TIMEOUT):
  """高德地图-地理编码"""
  url = f'{MapUrls.amap}?address={address}&city={city}&key={key}'
  return _request_json(
      url, _amap_rate_limited,
      max_retries=max_retries, timeout=timeout)


@check_null()
def request_amap_place(address, city, key,
                       max_retries=MAX_RETRIES,
                       timeout=REQUEST_TIMEOUT):
  """高德地图-地点检索"""
  url = f'{MapUrls.amap_poi}?keywords={address}&city={city}&key={key}'
  return _request_json(
      url, _amap_rate_limited,
      max_retries=max_retries, timeout=timeout)


@check_null()
def request_baidu_addr(address, city, key,
                       max_retries=MAX_RETRIES,
                       timeout=REQUEST_TIMEOUT):
  """百度地图-地理编码"""
  url = (f'{MapUrls.baidu}?city={city}&address={address}'
         f'&output=json&ak={key}&ret_coordtype=gcj02ll')
  return _request_json(
      url, _baidu_rate_limited,
      max_retries=max_retries, timeout=timeout)


@check_null()
def request_baidu_place(address, city, key,
                        max_retries=MAX_RETRIES,
                        timeout=REQUEST_TIMEOUT):
  """百度地图-地点检索"""
  url = (f'{MapUrls.baidu_poi}?query={address}&region={city}'
         f'&city_limit=true&output=json&ak={key}'
         f'&ret_coordtype=gcj02ll')
  return _request_json(
      url, _baidu_rate_limited,
      max_retries=max_retries, timeout=timeout)


@check_null()
def request_mdt(
    address,
    city,
    source,
    disable_cache=False,
    with_detail=True,
    key=None,
    timeout=REQUEST_TIMEOUT):
  url = (f'{MapUrls.mdt}?address={address}&city={city}'
         f'&disable_cache={disable_cache}&with_detail={with_detail}'
         f'&source={source}')
  if key:
    url += f'&key={key}'
  return requests.get(url, timeout=timeout)


def func_call(source):
  """根据source返回对应的函数"""
  assert source in [
    'baidu', 'amap', 'baidu_poi', 'amap_poi'
  ], 'source must be baidu/amap/baidu_poi/amap_poi'
  if source == 'baidu':
    return request_baidu_addr
  if source == 'amap':
    return request_amap_addr
  if source == 'baidu_poi':
    return request_baidu_place
  if source == 'amap_poi':
    return request_amap_place
