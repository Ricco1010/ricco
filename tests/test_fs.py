from ricco.fs.util import bucket_from_path
from ricco.fs.util import ensure_osspath_valid


def test_ensure_osspath_valid():
  assert ensure_osspath_valid('oss://bucket/key') == 'oss:///bucket/key'
  assert ensure_osspath_valid('oss:///bucket/key') == 'oss:///bucket/key'
  assert ensure_osspath_valid('bucket/key') == 'bucket/key'


def test_bucket_from_path():
  assert bucket_from_path('oss://oss-bucket/path/a.txt') == 'oss-bucket'
  assert bucket_from_path('oss:///oss-bucket/path') == 'oss-bucket'
  assert bucket_from_path('oss://bucket/') == 'bucket'
  assert bucket_from_path('bucket/key') == 'bucket'
