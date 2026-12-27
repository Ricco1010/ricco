import os
import tempfile

import pandas as pd

from ricco.etl.file import file_to_x
from ricco.etl.file import merge_csv_files
from ricco.etl.file import split_csv_by_column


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


def test_merge_csv_files_empty_dir_no_crash(tmp_path, capsys):
  output_file = tmp_path / 'merged.csv'
  merge_csv_files(str(tmp_path), str(output_file))
  captured = capsys.readouterr()
  assert '没有找到csv文件，请检查目录。' in captured.out
  assert not output_file.exists()


def test_merge_csv_files_merges_csv(tmp_path):
  (tmp_path / 'part_0.csv').write_text('a,b\n1,2\n', encoding='utf-8')
  (tmp_path / 'part_1.csv').write_text('a,b\n3,4\n', encoding='utf-8')
  output_file = tmp_path / 'merged.csv'
  merge_csv_files(str(tmp_path), str(output_file))
  content = output_file.read_text(encoding='utf-8')
  assert content.split() == ['a,b', '1,2', '3,4']


def test_split_csv_by_column_custom_to_dir(tmp_path):
  src = tmp_path / 'data.csv'
  src.write_text('id,city\n1,a\n2,b\n3,a\n', encoding='utf-8')
  to_dir = tmp_path / 'custom_out'
  to_dir.mkdir()
  split_csv_by_column(str(src), 'city', to_dir=str(to_dir))
  files = sorted(p.name for p in to_dir.iterdir())
  assert files == ['a.csv', 'b.csv']
  a = pd.read_csv(to_dir / 'a.csv')
  b = pd.read_csv(to_dir / 'b.csv')
  assert sorted(a['id'].astype(str).tolist()) == ['1', '3']
  assert b['id'].astype(str).tolist() == ['2']


def test_split_csv_by_column_default_to_dir(tmp_path):
  src = tmp_path / 'data.csv'
  src.write_text('id,city\n1,a\n2,b\n', encoding='utf-8')
  split_csv_by_column(str(src), 'city')
  default_dir = tmp_path / 'data'
  assert sorted(p.name for p in default_dir.iterdir()) == ['a.csv', 'b.csv']
