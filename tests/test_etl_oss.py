import os

import pandas as pd

import ricco.etl.extract as extract_mod
import ricco.etl.load as load_mod


class FakeOss:

  def __init__(self, **kwargs):
    self.kwargs = kwargs
    self.local_path = None
    self.remote_path = None
    self.content = None

  def upload(self, local_path, remote_path, overwrite=False):
    with open(local_path, encoding='utf-8') as f:
      self.content = f.read()
    self.local_path = local_path
    self.remote_path = remote_path

  def download(self, remote_path, local_path, overwrite=False):
    self.remote_path = remote_path
    self.local_path = local_path
    with open(local_path, 'w', encoding='utf-8') as f:
      f.write('a,b\n1,x\n2,y\n')


def test_to_oss_temp_file_is_readable_when_uploading(monkeypatch):
  created = {}

  def fake_oss_utils(**kwargs):
    created['oss'] = FakeOss(**kwargs)
    return created['oss']

  monkeypatch.setattr(load_mod, 'OssUtils', fake_oss_utils)
  df = pd.DataFrame({'a': [1], 'b': ['x']})
  load_mod.to_oss(
      df,
      'oss://bucket/dir/out.csv',
      access_key='ak',
      secret_key='sk',
  )
  oss = created['oss']
  assert oss.remote_path == 'oss://bucket/dir/out.csv'
  assert oss.content
  result = pd.read_csv(pd.io.common.StringIO(oss.content))
  assert result.equals(df)
  assert not os.path.exists(oss.local_path)


def test_read_oss_temp_file_is_readable_when_reading(monkeypatch):
  created = {}

  def fake_oss_utils(**kwargs):
    created['oss'] = FakeOss(**kwargs)
    return created['oss']

  monkeypatch.setattr(extract_mod, 'OssUtils', fake_oss_utils)
  df = extract_mod.read_oss(
      'oss://bucket/dir/in.csv',
      access_key='ak',
      secret_key='sk',
  )
  oss = created['oss']
  assert oss.remote_path == 'oss://bucket/dir/in.csv'
  assert oss.local_path.endswith('.csv')
  assert list(df['a']) == [1, 2]
  assert list(df['b']) == ['x', 'y']
  assert not os.path.exists(oss.local_path)
