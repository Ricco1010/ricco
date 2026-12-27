import os
import tempfile

from ricco.etl.file import file_to_x


def test_file_to_x_same_ext_copies_exact_content():
  with tempfile.TemporaryDirectory() as tmp:
    src_dir = os.path.join(tmp, 'src')
    dst_dir = os.path.join(tmp, 'dst')
    os.makedirs(src_dir)
    os.makedirs(dst_dir)
    src = os.path.join(src_dir, 'a.csv')
    with open(src, 'w', encoding='utf-8') as f:
      f.write('"a","b"\n"1","2"\n')
    target = os.path.join(dst_dir, 'a.csv')
    file_to_x(src, '.csv', to_dir=dst_dir, log=False)
    assert os.path.exists(target)
    with open(target, 'r', encoding='utf-8') as f:
      assert f.read() == '"a","b"\n"1","2"\n'


def test_file_to_x_same_ext_delete_source():
  with tempfile.TemporaryDirectory() as tmp:
    src_dir = os.path.join(tmp, 'src')
    dst_dir = os.path.join(tmp, 'dst')
    os.makedirs(src_dir)
    os.makedirs(dst_dir)
    src = os.path.join(src_dir, 'a.csv')
    with open(src, 'w', encoding='utf-8') as f:
      f.write('a,b\n1,2\n')
    file_to_x(src, '.csv', to_dir=dst_dir, delete=True, log=False)
    assert not os.path.exists(src)
    assert os.path.exists(os.path.join(dst_dir, 'a.csv'))


def test_file_to_x_same_path_keeps_file():
  with tempfile.TemporaryDirectory() as tmp:
    src = os.path.join(tmp, 'a.csv')
    with open(src, 'w', encoding='utf-8') as f:
      f.write('a,b\n1,2\n')
    file_to_x(src, '.csv', to_dir=tmp, overwrite=True, delete=True,
              log=False)
    assert os.path.exists(src)
    with open(src, 'r', encoding='utf-8') as f:
      assert f.read() == 'a,b\n1,2\n'
