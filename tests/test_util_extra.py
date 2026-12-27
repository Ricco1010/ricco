import sys
import threading
import types

import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point
from shapely.geometry import Polygon

from ricco.util.building_address import BuildingAddress
from ricco.util.building_address import filter_dup_building
from ricco.util.building_address import make_building_address
from ricco.util.decorator import as_staticmethod
from ricco.util.decorator import check_null
from ricco.util.decorator import print_doc
from ricco.util.decorator import run_once
from ricco.util.decorator import timer
from ricco.util.docx import Docx
from ricco.util.id_generator import IdGenerator
from ricco.util.kdtree import filter_by_dist
from ricco.util.kdtree import filter_by_limit
from ricco.util.kdtree import kdtree_nearest
from ricco.util.kdtree import kdtree_query
from ricco.util.kdtree import kdtree_query_radius
from ricco.util.media import get_mp3_metadata
from ricco.util.phone_number import PhoneNumber
from ricco.util.postcode import get_city_from_postcode
from ricco.util.postcode import postcode_city_mapping
from ricco.util.util import check_diff
from ricco.util.util import fuzz_pair
from ricco.util.util import get_city_id_by_name
from ricco.util.util import is_unique_series


def test_id_generator_unique_threads():
  gen = IdGenerator(datacenter_id=7, worker_id=8)
  results = []
  errors = []
  lock = threading.Lock()

  def _worker():
    try:
      ids = [gen.get_id() for _ in range(100)]
      with lock:
        results.extend(ids)
    except Exception as e:  # noqa
      with lock:
        errors.append(e)

  threads = [threading.Thread(target=_worker) for _ in range(8)]
  for t in threads:
    t.start()
  for t in threads:
    t.join()
  assert not errors
  assert len(results) == 800
  assert len(set(results)) == 800
  assert all(isinstance(i, int) for i in results)


def test_id_generator_multiple_instances_same_worker():
  gen1 = IdGenerator(datacenter_id=3, worker_id=4)
  gen2 = IdGenerator(datacenter_id=3, worker_id=4)
  ids = [gen1.get_id() for _ in range(50)] + [gen2.get_id() for _ in range(50)]
  assert len(set(ids)) == 100


def test_id_generator_init_does_not_sleep(monkeypatch):
  def _fail(_):
    raise AssertionError('should not sleep')

  monkeypatch.setattr('ricco.util.id_generator.time.sleep', _fail)
  gen = IdGenerator(datacenter_id=30, worker_id=30)
  assert isinstance(gen.get_id(), int)


def test_id_generator_layout_with_fake_clock(monkeypatch):
  monkeypatch.setattr(
      IdGenerator,
      '_gen_timestamp',
      staticmethod(lambda: 2000000000000),
  )
  gen = IdGenerator(datacenter_id=5, worker_id=6)
  first = gen.get_id()
  second = gen.get_id()
  assert second == first + 1
  assert (first >> 22) == 2000000000000 - 1288834974657
  assert ((first >> 17) & 31) == 5
  assert ((first >> 12) & 31) == 6
  assert (first & 4095) == 0
  assert (second & 4095) == 1


def test_id_generator_sequence_rollover(monkeypatch):
  calls = []

  def _fake_ts():
    calls.append(1)
    return 2000000000000 if len(calls) <= 2 else 2000000000001

  monkeypatch.setattr(IdGenerator, '_gen_timestamp', staticmethod(_fake_ts))
  gen = IdGenerator(datacenter_id=21, worker_id=21)
  first = gen.get_id()
  gen.sequence = 4095
  rolled = gen.get_id()
  assert (rolled & 4095) == 0
  assert (rolled >> 22) == (first >> 22) + 1


def test_id_generator_clock_backwards_raises(monkeypatch):
  timestamps = iter([2000000000000, 1999999999999])
  monkeypatch.setattr(
      IdGenerator,
      '_gen_timestamp',
      staticmethod(lambda: next(timestamps)),
  )
  gen = IdGenerator(datacenter_id=9, worker_id=9)
  assert isinstance(gen.get_id(), int)
  with pytest.raises(Exception, match='无效的系统时钟'):
    gen.get_id()


def test_id_generator_str_and_bounds():
  gen = IdGenerator(datacenter_id=11, worker_id=12)
  value = gen.get_id_str()
  assert isinstance(value, str)
  assert value.isdigit()
  assert int(value) > 0
  with pytest.raises(AssertionError):
    IdGenerator(datacenter_id=32, worker_id=0)
  with pytest.raises(AssertionError):
    IdGenerator(datacenter_id=0, worker_id=32)


def test_get_city_from_postcode():
  assert get_city_from_postcode('246002') == '安庆'
  assert get_city_from_postcode('246002', full=True) == '安庆市'
  assert get_city_from_postcode('') is None
  assert get_city_from_postcode('123') is None
  assert get_city_from_postcode('000000') is None
  assert isinstance(postcode_city_mapping(), dict)


def test_phone_number():
  phone = PhoneNumber('13800138000')
  assert phone.value == '13800138000'
  assert phone.service_providers == '移动'
  assert PhoneNumber.is_valid(13800138000) is True
  assert PhoneNumber.is_valid('123') is False
  assert PhoneNumber.is_valid('1380013800') is False
  assert PhoneNumber.not_valid('1') is True
  randomized = PhoneNumber.random()
  assert isinstance(randomized, str)
  assert PhoneNumber.is_valid(randomized) is True
  with pytest.raises(ValueError, match='手机号格式错误'):
    PhoneNumber('123')


def test_building_address():
  assert BuildingAddress.is_valid('中山路3弄1号楼') is True
  assert BuildingAddress.is_valid('invalid') is False
  addr = BuildingAddress('中山路3弄1号楼')
  assert addr.road == '中山路'
  assert addr.lane == '3弄'
  assert addr.num == '1号楼'
  assert addr.std == '中山路3弄1号楼'
  assert addr.lu == addr.road
  assert addr.long == addr.lane
  assert addr.nong == addr.lane
  assert addr.hao == addr.num
  addr2 = BuildingAddress('中山路12号')
  assert addr2.road == '中山路'
  assert addr2.lane is None
  assert addr2.num == '12号'
  assert addr2.std == '中山路12号'


def test_make_building_address():
  df = pd.DataFrame({
    'hao': ['1号', '2号'],
    'lu': ['中山路', '中山路'],
    'nong': ['3弄', None],
  })
  result = make_building_address(df, c_hao='hao', c_lu='lu', c_nong='nong')
  assert result['楼宇地址'].tolist() == ['中山路3弄1号', '中山路2号']
  df2 = pd.DataFrame({'hao': ['1号'], 'xq': ['中山路3弄[阳光小区]']})
  result2 = make_building_address(df2, c_hao='hao', c_xiaoqu='xq')
  assert result2['楼宇地址'].tolist() == ['中山路3弄1号']
  with pytest.raises(KeyError):
    make_building_address(pd.DataFrame({'hao': ['1号']}), c_hao='hao')
  with pytest.raises(ValueError, match='不可为空'):
    make_building_address(
        pd.DataFrame({'hao': [None]}), c_hao='hao', c_lu='lu')


def _box(x1, y1, x2, y2):
  return Polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])


def test_filter_dup_building():
  xiaoqu = gpd.GeoDataFrame(
      {'小区名称': ['A', 'B']},
      geometry=[_box(0, 0, 10, 10), _box(20, 0, 30, 10)],
      crs='EPSG:4326',
  )
  bdf = gpd.GeoDataFrame(
      {'楼宇地址': ['1号', '1号', '2号']},
      geometry=[Point(1, 1), Point(2, 2), Point(21, 1)],
      crs='EPSG:4326',
  )
  result = filter_dup_building(bdf, xiaoqu)
  assert len(result) == 1
  assert result.iloc[0]['小区名称'] == 'A'
  assert result.iloc[0]['楼宇地址'] == '1号'


def test_kdtree_helpers():
  assert filter_by_dist(
      [[0, 1], [2, 3]], [[0.5, 2.0], [0.1, 0.2]], 1.0
  ) == [[0], [2, 3]]
  assert filter_by_limit([[1, 2, 3], [4]], 2) == [[1, 2], [4]]


def test_kdtree_query_radius():
  ind, dist = kdtree_query_radius([[0, 0], [1, 0], [5, 5]], [[0, 0]], 2.0)
  assert [list(map(int, i)) for i in ind] == [[0, 1]]
  assert len(dist) == 1
  ind, dist = kdtree_query_radius(
      [[0, 0], [1, 0], [5, 5]], [[0, 0]], 2.0, limit=1)
  assert [list(map(int, i)) for i in ind] == [[0]]


def test_kdtree_query_and_nearest():
  tree = [[0, 0], [1, 0], [5, 5]]
  ind, dist = kdtree_query(tree, [[0, 0]], limit=2)
  assert [list(map(int, i)) for i in ind] == [[0, 1]]
  assert dist[0][0] == 0.0
  ind_nearest, dist_nearest = kdtree_nearest(tree, [[0, 0]])
  assert [list(map(int, i)) for i in ind_nearest] == [[0]]
  assert dist_nearest[0][0] == 0.0
  ind_radius, _ = kdtree_nearest(tree, [[0, 0]], r=2.0)
  assert [list(map(int, i)) for i in ind_radius] == [[0, 1]]


def test_docx_generation(tmp_path):
  import docx
  d = Docx()
  d.set_default_style()
  d.add_title_0('标题')
  d.add_title_1('一级标题')
  d.add_title_2('二级标题')
  d.add_title_3('三级标题')
  d.add_title_4('四级标题')
  d.add_normal_p('正文')
  d.add_paragraph_color('彩色', (255, 0, 0))
  d.add_paragraph_red('红色')
  d.add_bullet_list('无序')
  d.add_order_list('有序')
  d.add_intense_quote('引用')
  d.add_table_from_df(pd.DataFrame({'a': [1, 2], 'b': ['x', 'y']}))
  fp = tmp_path / 'test.docx'
  d.save(str(fp))
  assert fp.exists()
  document = docx.Document(str(fp))
  assert len(document.paragraphs) == 11
  assert len(document.tables) == 1
  assert document.tables[0].cell(0, 0).text == 'a'
  assert document.tables[0].cell(2, 1).text == 'y'


def test_get_mp3_metadata(monkeypatch):
  class _EasyID3(dict):
    def __init__(self, file_path):
      super().__init__()
      self.file_path = file_path
      self['title'] = ['歌曲']
      self['artist'] = ['歌手A', '歌手B']
      self['album'] = '专辑名'
      self['date'] = '2020'

  fake_easyid3 = types.ModuleType('mutagen.easyid3')
  fake_easyid3.EasyID3 = _EasyID3
  fake_mutagen = types.ModuleType('mutagen')
  fake_mutagen.easyid3 = fake_easyid3
  monkeypatch.setitem(sys.modules, 'mutagen', fake_mutagen)
  monkeypatch.setitem(sys.modules, 'mutagen.easyid3', fake_easyid3)

  result = get_mp3_metadata('fake.mp3')
  assert result == {
    '标题': '歌曲',
    '艺术家': '歌手A、歌手B',
    '专辑': '专辑名',
    '发行年份': '2020',
  }


def test_get_mp3_metadata_error(monkeypatch):
  class _BadEasyID3:
    def __init__(self, file_path):
      raise RuntimeError('bad file')

  fake_easyid3 = types.ModuleType('mutagen.easyid3')
  fake_easyid3.EasyID3 = _BadEasyID3
  fake_mutagen = types.ModuleType('mutagen')
  fake_mutagen.easyid3 = fake_easyid3
  monkeypatch.setitem(sys.modules, 'mutagen', fake_mutagen)
  monkeypatch.setitem(sys.modules, 'mutagen.easyid3', fake_easyid3)

  result = get_mp3_metadata('bad.mp3')
  assert result == {
    '标题': None, '艺术家': None, '专辑': None, '发行年份': None,
  }


def test_get_city_id_by_name():
  assert get_city_id_by_name('北京') == 110100
  assert get_city_id_by_name('北京市') == 110100
  assert get_city_id_by_name('不存在的城市') is None


def test_is_unique_series():
  df = pd.DataFrame({'a': [1, 2, 3], 'b': ['x', 'y', 'z']})
  assert is_unique_series(df) is True
  assert is_unique_series(df, key_cols='a') is True
  df2 = pd.DataFrame({'a': [1, 1, 2]})
  assert is_unique_series(df2) is False
  assert is_unique_series(df2, key_cols='a', ignore_na=True) is False
  df3 = pd.DataFrame({'a': [1, float('nan')], 'b': ['x', 'y']})
  assert is_unique_series(df3, key_cols='a') is True


def test_fuzz_pair():
  result = fuzz_pair(['上海市'], ['上海', '北京市'])
  assert result == [['上海市', '上海']]
  result = fuzz_pair(['上海', '北京'], ['上海市'])
  assert result == [['上海', '上海市']]


def test_check_diff(capsys):
  check_diff(['a', 'b'], ['b', 'c'])
  out = capsys.readouterr().out
  assert '左侧特有元素' in out
  assert '右侧特有元素' in out
  assert '模糊配对结果' in out


def test_run_once():
  calls = []

  @run_once
  def _f(x):
    calls.append(x)
    return x

  assert _f(1) == 1
  assert _f(2) is None
  assert calls == [1]
  assert _f.has_run is True


def test_check_null():
  @check_null(default_rv='empty')
  def _f(x):
    return x

  assert _f(None) == 'empty'
  assert _f(float('nan')) == 'empty'
  assert _f([]) == 'empty'
  assert _f('ok') == 'ok'
  assert _f(x='ok') == 'ok'
  assert _f(x=None) == 'empty'
  with pytest.raises(ValueError, match='No args or kwargs'):
    _f()


def test_print_doc(capsys):
  @print_doc
  def _f(x):
    """文档"""
    return x * 2

  assert _f(2) == 4
  assert '文档' in capsys.readouterr().out


def test_timer(capsys):
  @timer()
  def _f(x):
    return x + 1

  assert _f(1) == 2
  out = capsys.readouterr().out
  assert 'function: _f' in out

  @timer(desc='自定义')
  def _g():
    return 0

  assert _g() == 0
  assert 'function: 自定义' in capsys.readouterr().out


def test_as_staticmethod():
  class _A:
    pass

  @as_staticmethod(_A)
  def _hello(x):
    return f'hello {x}'

  assert _A._hello('a') == 'hello a'
  assert isinstance(_A.__dict__['_hello'], staticmethod)
