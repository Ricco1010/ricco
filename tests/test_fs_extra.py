import sys
import types

import pytest

from ricco.fs import oss as oss_module
from ricco.fs.oss import OssUtils
from ricco.fs.sftp import SFTP
from ricco.fs.sftp import get_sftp_client


def _fake_paramiko(monkeypatch):
  state = {
    'policy': None,
    'system_host_keys': 0,
    'host_keys': [],
    'connect': None,
    'calls': [],
  }

  class AutoAddPolicy:
    pass

  class RejectPolicy:
    pass

  class SSHClient:
    def load_system_host_keys(self):
      state['system_host_keys'] += 1
      state['calls'].append('load_system_host_keys')

    def load_host_keys(self, filename):
      state['host_keys'].append(filename)
      state['calls'].append('load_host_keys')

    def set_missing_host_key_policy(self, policy):
      state['policy'] = policy
      state['calls'].append('set_policy')

    def connect(self, **kwargs):
      state['connect'] = kwargs
      state['calls'].append('connect')

    def open_sftp(self):
      return 'sftp-client'

  module = types.ModuleType('paramiko')
  module.SSHClient = SSHClient
  module.AutoAddPolicy = AutoAddPolicy
  module.RejectPolicy = RejectPolicy
  monkeypatch.setitem(sys.modules, 'paramiko', module)
  return state, module


def _fake_oss_utils():
  utils = OssUtils.__new__(OssUtils)
  utils.bucket_name = 'bucket'
  utils.work_path = 'oss:///bucket/root/'
  return utils


def test_get_sftp_client_default_rejects_unknown_host(monkeypatch):
  state, module = _fake_paramiko(monkeypatch)
  client = get_sftp_client(hostname='h', port=22, username='u', password='p')
  assert client == 'sftp-client'
  assert state['system_host_keys'] == 1
  assert isinstance(state['policy'], module.RejectPolicy)
  assert not isinstance(state['policy'], module.AutoAddPolicy)
  assert state['host_keys'] == []
  assert state['connect'] == {
    'hostname': 'h', 'port': 22, 'username': 'u', 'password': 'p',
  }
  assert state['calls'].index('load_system_host_keys') < (
      state['calls'].index('connect'))


def test_get_sftp_client_auto_add_and_known_hosts(monkeypatch):
  state, module = _fake_paramiko(monkeypatch)
  path = '/tmp/known_hosts'
  get_sftp_client(
      hostname='h',
      port=2222,
      username='u',
      password='p',
      known_hosts=path,
      auto_add_host_key=True,
  )
  assert isinstance(state['policy'], module.AutoAddPolicy)
  assert not isinstance(state['policy'], module.RejectPolicy)
  assert state['host_keys'] == [path]
  assert state['system_host_keys'] == 1
  assert state['connect']['port'] == 2222


def test_get_sftp_client_known_hosts_keeps_reject_policy(monkeypatch):
  state, module = _fake_paramiko(monkeypatch)
  get_sftp_client(
      hostname='h',
      port=22,
      username='u',
      password='p',
      known_hosts='/tmp/known_hosts',
  )
  assert isinstance(state['policy'], module.RejectPolicy)
  assert not isinstance(state['policy'], module.AutoAddPolicy)
  assert state['host_keys'] == ['/tmp/known_hosts']


def test_sftp_threads_host_key_kwargs(monkeypatch):
  state, module = _fake_paramiko(monkeypatch)
  sftp = SFTP(
      hostname='h',
      port=22,
      username='u',
      password='p',
      known_hosts='kh',
      auto_add_host_key=True,
  )
  assert sftp._sftp == 'sftp-client'
  assert isinstance(state['policy'], module.AutoAddPolicy)
  assert not isinstance(state['policy'], module.RejectPolicy)
  assert state['host_keys'] == ['kh']
  assert state['system_host_keys'] == 1

  state2, module2 = _fake_paramiko(monkeypatch)
  sftp2 = SFTP(hostname='h', port=22, username='u', password='p')
  assert sftp2._sftp == 'sftp-client'
  assert isinstance(state2['policy'], module2.RejectPolicy)
  assert not isinstance(state2['policy'], module2.AutoAddPolicy)
  assert state2['host_keys'] == []
  assert state2['system_host_keys'] == 1


def test_object_path():
  utils = _fake_oss_utils()
  assert utils.object_path('a.txt') == 'root/a.txt'
  assert utils.object_path('a/b/c.txt') == 'root/a/b/c.txt'
  assert utils.object_path('dir/') == 'root/dir/'
  assert utils.object_path('oss:///bucket/root/a/b.txt') == 'root/a/b.txt'
  assert utils.object_path('oss://bucket/root/a/b.txt') == 'root/a/b.txt'
  with pytest.raises(AssertionError):
    utils.object_path('oss:///other/a.txt')


def test_object_path_normalizes_backslashes(monkeypatch):
  real_relpath = oss_module.os.path.relpath
  fake_path = types.SimpleNamespace(
      relpath=lambda path, start: real_relpath(path, start).replace(
          '/', '\\')
  )
  monkeypatch.setattr(oss_module, 'os', types.SimpleNamespace(path=fake_path))
  utils = _fake_oss_utils()
  assert utils.object_path('a.txt') == 'root/a.txt'
  assert utils.object_path('a/b/c.txt') == 'root/a/b/c.txt'
  assert utils.object_path('dir/') == 'root/dir/'
  assert utils.object_path('oss:///bucket/root/sub/a.txt') == 'root/sub/a.txt'
