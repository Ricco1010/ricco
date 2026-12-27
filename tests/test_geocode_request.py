from unittest.mock import patch

from ricco.geocode import request


class _FakeResponse:
  def __init__(self, js):
    self._js = js

  def json(self):
    return self._js


def test_all_request_endpoints_pass_timeout():
  cases = [
    (request.request_amap_addr, {'status': '1'}),
    (request.request_amap_place, {'status': '1'}),
    (request.request_baidu_addr, {'status': 0}),
    (request.request_baidu_place, {'status': 0}),
  ]
  for func, payload in cases:
    with patch.object(
        request.requests, 'get',
        return_value=_FakeResponse(payload)) as mock_get:
      assert func('addr', 'city', 'key') == payload
    assert mock_get.call_args.kwargs['timeout'] == request.REQUEST_TIMEOUT


def test_request_mdt_passes_timeout_and_returns_response():
  sentinel = object()
  with patch.object(request.requests, 'get',
                    return_value=sentinel) as mock_get:
    assert request.request_mdt('addr', 'city', 'amap') is sentinel
  assert mock_get.call_args.kwargs['timeout'] == request.REQUEST_TIMEOUT


def test_amap_rate_limit_retries_with_backoff_and_stops():
  limited = {'status': '0', 'infocode': '10021'}
  with patch.object(request.requests, 'get',
                    return_value=_FakeResponse(limited)) as mock_get, \
      patch.object(request.time, 'sleep') as mock_sleep:
    assert request.request_amap_addr('addr', 'city', 'key') == limited
  assert mock_get.call_count == request.MAX_RETRIES + 1
  assert [c.args[0] for c in mock_sleep.call_args_list] == [1, 2, 4]


def test_baidu_rate_limit_retries_then_succeeds():
  responses = [
    _FakeResponse({'status': 401}),
    _FakeResponse({'status': 0, 'result': {'x': 1}}),
  ]
  with patch.object(request.requests, 'get', side_effect=responses) as m, \
      patch.object(request.time, 'sleep') as mock_sleep:
    js = request.request_baidu_addr('addr', 'city', 'key')
  assert js == {'status': 0, 'result': {'x': 1}}
  assert m.call_count == 2
  assert mock_sleep.call_count == 1


def test_non_rate_limit_response_not_retried():
  payload = {'status': '0', 'infocode': '10001'}
  with patch.object(request.requests, 'get',
                    return_value=_FakeResponse(payload)) as mock_get, \
      patch.object(request.time, 'sleep') as mock_sleep:
    assert request.request_amap_addr('addr', 'city', 'key') == payload
  assert mock_get.call_count == 1
  assert mock_sleep.call_count == 0
  with patch.object(request.requests, 'get',
                    return_value=_FakeResponse({'unexpected': True})) as m, \
      patch.object(request.time, 'sleep') as mock_sleep:
    assert request.request_baidu_addr('addr', 'city', 'key') == {
      'unexpected': True
    }
    assert m.call_count == 1
    assert mock_sleep.call_count == 0
