# ricco

> A handy ETL & GEOM kit —— Python ETL 与地理空间工具库

[![pytest](https://github.com/Ricco1010/ricco/actions/workflows/pytest.yml/badge.svg)](https://github.com/Ricco1010/ricco/actions/workflows/pytest.yml)
[![PyPI](https://img.shields.io/pypi/v/ricco.svg)](https://pypi.org/project/ricco/)
[![Python](https://img.shields.io/pypi/pyversions/ricco.svg)](https://pypi.org/project/ricco/)
[![Docs](https://img.shields.io/badge/docs-online-blue.svg)](https://ricco1010.github.io/ricco/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

`ricco` 是一个面向数据处理与地理空间分析的 Python 工具库，主要能力包括：

- **数据 ETL**：多格式文件自动读写、目录批量读取、文件拆分/合并/格式转换、表格清洗与转换、熵权法评价、图结构查询
- **地理空间**：地理格式自动识别与转换、投影与面积计算、KDTree 近邻分析、空间连接打标签、缓冲区、空间聚合、邻居查询、拓扑检查与修复
- **坐标转换**：WGS84 / GCJ-02 / BD-09 互转（支持经纬度列与 geometry 列）
- **常用工具**：日期计算、行政区划、地址解析、邮编、身份证/手机号校验、雪花 ID、楼宇地址、字符串与断言/装饰器工具
- **地理编码**：百度/高德单点与批量地理编码
- **文件存储**：阿里云 OSS 与 SFTP（可选依赖，按需安装）

要求 Python `>=3.10,<3.14`（CI 覆盖 3.10–3.13）。

## 安装

```bash
pip install ricco
pip install ricco -U  # 升级
```

可选功能依赖：

```bash
pip install "ricco[oss]"   # 阿里云 OSS（oss2）
pip install "ricco[sftp]"  # SFTP（paramiko）
```

`oss2` 和 `paramiko` 在对应模块内部延迟导入，未安装可选依赖时 `import ricco` 仍可正常使用。

在 Linux 上安装可能还需要系统级 GDAL（geopandas / fiona 的依赖）：

```bash
sudo apt-get install -y libgdal-dev gdal-bin
```

源码开发安装：

```bash
pip install -e ".[test]"
```

## 快速开始

```python
import pandas as pd
from ricco import auto2shapely, rdf, to_file

# 根据扩展名自动选择读取方式
df = rdf('data/poi.csv')

# 根据扩展名自动保存，并自动创建父目录
to_file(df, 'output/poi.parquet')

# 自动识别 WKT / WKB / GeoJSON / 经纬度并转为 GeoDataFrame
gdf = auto2shapely(pd.DataFrame({
    'name': ['A', 'B'],
    'lng': [121.4737, 121.4740],
    'lat': [31.2304, 31.2306],
}))
```

## 数据读写与文件处理

### 读取数据：`rdf()` / `rdf_by_dir()` / `read_all_sheets()`

`rdf()` 会根据文件扩展名自动选择读取方式；传入目录时会合并读取目录下的数据，传入 `.gdb` 目录时按 FileGDB 读取。CSV 未指定 `encoding` 时会依次尝试 `utf-8`、`gbk`、`utf-8-sig`。

```python
from ricco import read_all_sheets, rdf, rdf_by_dir

# 单文件读取；Excel 支持 sheet_name / sheet_contains
df = rdf('data/orders.xlsx', sheet_name='Sheet1')
df = rdf('data/orders.xlsx', sheet_contains='明细')
df = rdf('data/orders.csv', encoding='gbk', columns=['id', 'amount'], nrows=1000)

# 读取目录下的同结构文件；exts 可指定后缀
df = rdf_by_dir('data/csvs/', exts=['.csv'])
df = rdf('data/csvs/', recursive=True)

# 合并 Excel 的全部 sheet，并新增 sheet_name 列标记来源
df = read_all_sheets('data/orders.xlsx')
```

支持的格式：

| 格式 | 扩展名 | 读取（`rdf`） | 写入（`to_file`） | 说明 |
| --- | --- | :---: | :---: | --- |
| CSV | `.csv` | 是 | 是 | 自动尝试常见编码 |
| Excel | `.xlsx` / `.xls` | 是 | 是 | 支持 `sheet_name`、`sheet_contains` |
| Parquet | `.parquet` / `.pa` | 是 | 是 | 写入前 shapely 列自动转为 WKB |
| JSON | `.json` | 是 | 是 | 写入格式为 records |
| Shapefile / GeoJSON | `.shp` / `.dbf` / `.shx` / `.geojson` | 是 | `.shp` / `.geojson` | 需要 geometry 或经纬度列 |
| Feather | `.feather` | 是 | 是 | — |
| Pickle | `.pickle` | 是 | 是 | — |
| KML / OVKML | `.kml` / `.ovkml` | 是 | 否 | 仅读取面数据（Polygon / MultiPolygon） |
| SPSS | `.sav` / `.zsav` | 是 | 是 | 需自行安装 `pyreadstat` |
| FileGDB | `.gdb`（目录） | 是 | 否 | — |
| 阿里云 OSS | `oss://...` | 是 | 是 | 需传入 `access_key` 与 `secret_key` |

### 保存数据：`to_file()` / `to_sheets()`

`to_file(df, filepath, *, index=False, log=True, encoding=None, access_key=None, secret_key=None)` 根据目标扩展名保存，并自动创建本地父目录。

```python
from ricco import to_file
from ricco.etl.load import to_sheets

to_file(df, 'output/orders.parquet')
to_file(df, 'output/orders.csv', encoding='utf-8-sig')

# 多个 DataFrame 写入同一 Excel 的不同 sheet
to_sheets({'orders': df1, 'users': df2}, 'output/report.xlsx')
```

### 文件拆分与转换

```python
from ricco import file_to_x, reshape_files, split2x
from ricco.etl.file import dir_file_to_x, split_csv_by_column

# 将单个文件按行数或份数拆分为 part_000000.csv ...，放入与文件同名的目录
split2x('/path/test.csv', chunksize=1000)
split2x('/path/test.csv', parts=3, to_ext='.parquet')

# 读取 from_dir 中的文件，经 func 处理后统一拆分到 to_dir
def process(df):
  return df

reshape_files(
    'data/in/', 'data/out/',
    from_ext='.csv', to_ext='.parquet',
    chunksize=100000, func=process,
)

# 单文件格式转换（默认输出到原目录；overwrite=False 时跳过已存在文件）
file_to_x('/path/test.csv', to_ext='.xlsx')

# 整个目录批量转换
dir_file_to_x('data/raw/', 'data/clean/', from_ext='.csv', to_ext='.parquet')

# 按某列拆分 CSV（默认合并拆分结果；to_dir 建议使用独立目录，避免与已有文件混用）
split_csv_by_column(
    '/path/test.csv', by='city',
    to_dir='/path/split_by_city', merge_file=True,
)
```

## 表格转换、评价与图结构

### 表格转换：`ricco.etl.transformer`

常用函数包括：

- 列与字典展开：`expand_dict`、`wrap_dict`、`create_columns`
- 行拆分：`split_to_rows`（按分隔符）、`split_list_to_row`（按列表）
- 更新与比较：`update_df`、`is_changed`、`change_detail`、`columns_contrast`
- 去重与筛选：`keep_best_unique`、`drop_duplicates_by_order`、`filter_by_df`、`drop_by_df`
- 类型与空值：`convert_date`、`convert_to_float`、`fix_null`、`fillna_by_adding`、`null_if_in`
- 其它：`table2dict`、`merge_dfs`、`dict2df`、`df_iter`、`expand_graph`、`rolling_by_month`、`shift_data`

```python
from ricco.etl.transformer import expand_dict, split_to_rows

# 按分隔符将一列拆成多行
df = split_to_rows(df, column='tags', delimiter='|')

# 将字典列展开为多列
df = expand_dict(df, 'extra')
```

### 熵权法：`ricco.etl.entropy`

```python
import pandas as pd
from ricco.etl.entropy import EntropyClass, entropy, rescale, standard_e, standard_e_neg

df = pd.DataFrame({
    'name': ['a', 'b', 'c'],
    'value_1': [1, 2, 3],
    'value_2': [-1, -2, -3],
})

df_s = standard_e(df, ['value_1'])          # 正向指标标准化
df_s = standard_e_neg(df_s, ['value_2'])    # 负向指标标准化
score, weight = entropy(df_s, columns=['value_1', 'value_2'])
df['score'] = rescale(df, 'value_1', score_range=(0, 100))

# 或使用 EntropyClass 一次完成
result = EntropyClass(df, ['value_1', 'value_2'], ['value_2'], '得分')
result.entropy_res       # 综合得分
result.entropy_weight    # 各指标权重
result.entropy_df        # 带得分列的数据集
```

### 图结构查询：`ricco.etl.graph`

`get_graph_dict()` 将含 `id` / `parent_id` / `level_type` / `parent_type` 等层级字段的表转为图字典，`query_from_graph()` 可按节点向上查询其路径（默认最大深度 `max_depth=10`）。

```python
from ricco.etl.graph import get_graph_dict, query_from_graph

graph_data = get_graph_dict(graph_df)
path = query_from_graph('310000', graph_data)
```

## 地理数据处理

### 地理格式识别与转换

```python
from ricco import auto2shapely, auto2x, shapely2x

# 自动识别 geometry 列中的 wkb / wkt / geojson / shapely；没有 geometry 时使用 lng/lat
gdf = auto2shapely(df)                     # -> GeoDataFrame
wkb_df = shapely2x(gdf, geometry_format='wkb')
wkt_df = auto2x(df, geometry_format='wkt')
```

`geometry_format` 可选 `wkb`、`wkt`、`shapely`、`geojson`。

### 投影与面积

```python
import geopandas as gpd
from shapely.geometry import box
from ricco import get_area
from ricco.geometry.df import projection, projection_lnglat

# 将 geometry 列投影到目标坐标系；未指定 epsg/crs/city 时根据经度中位数自动选择
gdf_p = projection(gdf, epsg=32651)
gdf_p = projection(gdf, city='上海')

# 计算面要素面积（平方米），以新列合并回原数据（index 需唯一，列名不可已存在）
gdf_poly = gpd.GeoDataFrame(
    geometry=[box(121.47, 31.23, 121.48, 31.24)],
    crs=4326,
)
df_area = get_area(gdf_poly, c_dst='area', epsg=32651)

# 仅对 lng/lat 列做投影变换
df_xy = projection_lnglat(df, epsg=32651)
```

### 近邻分析

```python
import pandas as pd
from ricco import nearest_kdtree, nearest_neighbor

df_poi = pd.DataFrame({
    'id': [1, 2, 3],
    'lng': [121.4737, 121.4800, 121.6000],
    'lat': [31.2304, 31.2350, 31.3000],
}).set_index('id')
df_shop = pd.DataFrame({
    'lng': [121.4738, 121.4740],
    'lat': [31.2305, 31.2306],
    'sales': [1.0, 3.0],
})

# 统计每个点到周边店铺的数量、最近距离及销售额聚合
res = nearest_kdtree(
    df_poi, df_shop,
    r=1000, epsg=32651,
    agg={'sales': ['sum', 'mean']},
)
# 新增列：count、min_distance、sales_sum、sales_mean（距离单位：米）
# 点位 3 超出 r=1000 米范围，count 为 0，统计值为 None

# 仅计算到目标数据集的最近距离
res2 = nearest_neighbor(df_poi, df_shop, c_dst='min_distance', epsg=32651)
```

说明：两个数据集的 index 必须唯一；支持 `lng`/`lat` 列或 `geometry` 列；`r` 为查询半径（米），`limit` 限制由近及远匹配的个数，`agg` 对匹配到的 `df_shop` 字段做聚合，未匹配到时计数为 0、聚合统计为空（`None`/`NaN`）。

### 空间连接打标签

```python
from ricco import mark_tags_v2, rdf

df_poi = rdf('data/poi.csv')       # 含 lng/lat 或 geometry
df_plate = rdf('data/plate.csv')   # 含板块名称与面 geometry

# 给 POI 打上板块标签（默认 intersects 关联；同名列会自动重命名为 *_origin）
res = mark_tags_v2(df_poi, df_plate, c_tags='板块')
```

`mark_tags_v2(df, polygon_df, c_tags=None, col_list=None, *, predicate='intersects', drop_geometry=False, geometry_format='wkb', warning=True, c_lng='lng', c_lat='lat', c_geometry='geometry', c_polygon_geometry='geometry', ensure_point=True)`

- `c_tags` 可为字符串或列表；为空时关联面数据的全部列
- `col_list` 已弃用，请使用 `c_tags`
- 输入数据 index 需唯一；空数据或 geometry 全为空时输出警告并返回

### 缓冲区与空间聚合

```python
import pandas as pd
from ricco.geometry.df import buffer, spatial_agg

# 每个点生成半径 500 米的缓冲区，默认输出 wkb 格式的 buffer_geometry 列
df_buf = buffer(df_poi, radius=500, city='上海')

# 统计每个面覆盖范围内点的指标
df_poi = pd.DataFrame({'lng': [121.4737], 'lat': [31.2304], 'value': [10]})
stats = spatial_agg(
    df_poi, df_plate,
    by='area_name',
    agg={'value': 'sum'},
)
```


### 拓扑与邻居

```python
import geopandas as gpd
from shapely.geometry import box
from ricco import fix_topology
from ricco.geometry.df import get_neighbors
from ricco.geometry.topology import is_topology_valid

# 仅支持 Polygon / MultiPolygon，检查几何有效性及要素之间是否相交（相邻接触也算相交）
gdf_overlap = gpd.GeoDataFrame(
    {'id': ['a', 'b']},
    geometry=[box(0, 0, 1, 1), box(0.5, 0, 1.5, 1)],
    crs=4326,
)
if not is_topology_valid(gdf_overlap):
    gdf_overlap = fix_topology(gdf_overlap, fill_intersects=True)

# 获取面要素之间相互接触（touches）的邻居
gdf_touch = gpd.GeoDataFrame(
    {'id': ['a', 'b']},
    geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
    crs=4326,
)
neighbors = get_neighbors(gdf_touch, key_col='id')              # dict
neighbors_df = get_neighbors(gdf_touch, key_col='id', res_type='df')
```

- `fix_topology(df, c_geometry='geometry', fill_intersects=False, keep_contains=False)`：修复自相交与相互重叠，返回 `crs=4326` 的 GeoDataFrame；`fill_intersects=True` 时重叠区域会填充给后一个要素，`keep_contains` 仅在该模式下生效。
- `is_topology_valid()` 还会把相邻接触的要素判为无效；`fix_topology()` 修复时会对相交部分做微小的缓冲避让，接触的边会留下极小间隙。
- `get_neighbors()` 的 `key_col` 必须唯一且非空，返回值为字典或长表 DataFrame。

### 坐标系转换（WGS84 / GCJ-02 / BD-09）

```python
import pandas as pd
from ricco import coord_trans_geom, coord_trans_x2y

df = pd.DataFrame({'lng': [121.4737], 'lat': [31.2304]})
gcj_df = coord_trans_x2y(df, 'wgs84', 'gcj02')
# gcj_df 约为 lng=121.478223, lat=31.228458

# 对 geometry 列转换（未指定 geometry_format 时保持原格式）
gdf_gcj = coord_trans_geom(gdf, 'wgs84', 'gcj02')
```

坐标系名称可选 `wgs84`、`gcj02`、`bd09`；境外坐标保持不变；不支持的转换组合会抛出 `NotImplementedError`。`coord_transformer()` 会自动优先使用 `geometry` 列，否则使用 `lng`/`lat` 列。

### 其他几何工具（`ricco.geometry.df`）

`ensure_geometry`、`ensure_lnglat`、`ensure_point`、`geom_empty2null`、`split_multi_to_rows`（多部件拆多行）、`get_projection_xy`（投影后中心点 x/y）、`distance_min`、`distance_gdf`（到目标几何的距离）、`split_grids`（按米划分栅格）等。

## 常用工具

### 日期与时间（`ricco.util.dt`）

```python
from ricco import auto2date, is_valid_date
from ricco.util.dt import DT2

d = DT2('2024-01-31').date_move(months=-1).first_day_of_this_month
d.get()                    # datetime.date(2023, 12, 1)
d.get(format='%Y %m %d')   # '2023 12 01'

auto2date('2024年1月2日')   # datetime.datetime(2024, 1, 2, 0, 0)
is_valid_date('2024-01-02') # True
```

- `DT2` 的日期属性（`today`、`tomorrow`、`yesterday`、`the_day_after_tomorrow`、`the_day_before_yesterday`、`one_year_ago`、`first_day_of_this_month`、`last_day_of_this_month`、`day_half_year_ago`、`monday_of_this_week`）均返回新的 `DT2` 实例，可通过 `date_move(years=..., months=..., days=...)` 偏移，`get(format=...)` 输出。
- `auto2date(string, errors='ignore'|'raise')` 尝试 dateutil、pandas 和内置格式解析；`excel2date(dates, date_type='str'|'date')` 将 Excel 日期序列号或常见日期字符串转为日期。
- `DT` 为旧版接口，请优先使用 `DT2`。

### 行政区划与地址

```python
from ricco import District, get_city_and_region
from ricco.util.district import extract_city, norm_city_name

district = District()
district.city('杨浦区')          # '上海市'
district.city('单县')            # '菏泽市'
district.province('滕州市')      # '山东省'

get_city_and_region('上海市杨浦区政立路111号')
# ('上海市', '杨浦区', ['上海市'], ['杨浦区'])

extract_city('上海杨浦区政立路111号')  # '上海'（推荐从 ricco.util.district 导入）
norm_city_name('上海', full=True)     # '上海市'
```

`ricco.util.strings.extract_city` 已弃用，会发出 `DeprecationWarning`。区划数据来自内置 `resource/bd_region.csv`。

### 身份证、手机号与雪花 ID

```python
from ricco import IDNumber, IdGenerator, PhoneNumber

id_card = IDNumber('110000200001010000')
id_card.birthday()   # '2000-01-01'
id_card.gender       # '女'
IDNumber.is_valid('110000200001010001')                 # True
IDNumber.is_valid('110000200001010001', check_code=True)  # False
IDNumber.random()

phone = PhoneNumber('13800138000')
phone.service_providers     # '移动'
PhoneNumber.is_valid(13800138000)  # True
PhoneNumber.random()

gen = IdGenerator(datacenter_id=1, worker_id=1)
order_id = gen.get_id()        # int（雪花 ID）
order_id_str = gen.get_id_str()
```

- `IdGenerator` 的 `datacenter_id`、`worker_id` 取值范围均为 0–31；内部使用类级锁与按 `(datacenter_id, worker_id)` 隔离的状态，多线程下线程安全；检测到系统时钟回拨会抛出异常。

### 邮编与楼宇地址

```python
from ricco.util.building_address import BuildingAddress, make_building_address
from ricco.util.postcode import get_city_from_postcode

get_city_from_postcode('246002')             # '安庆'
get_city_from_postcode('246002', full=True)  # '安庆市'

addr = BuildingAddress('中山路3弄1号楼')
addr.road   # '中山路'
addr.lane   # '3弄'
addr.num    # '1号楼'
addr.std    # '中山路3弄1号楼'
BuildingAddress.is_valid('中山路3弄1号楼')   # True

# 由分列字段拼接标准楼宇地址，新增列默认为 '楼宇地址'
df = make_building_address(df, c_hao='hao', c_lu='lu', c_nong='nong')
```

### 其他工具模块

- `ricco.util.strings` / `ricco.util.util`：字符串清理、文本切分、`pinyin`、`extract_num`、`segment`、`union_str_v2`、`list2dict`、`fuzz_match` 等
- `ricco.util.decorator`：`timer`、`progress`、`process_multi`、`check_null`、`check_str`、`check_shapely`、`run_once`、`print_doc`、`as_staticmethod`
- `ricco.util.assertion`：`assert_columns_exists`、`assert_not_empty_str`、`assert_not_null`、`assert_values_in`、`assert_series_unique`、`assert_series_digit` 等
- `ricco.util.random`：`random_name`、`random_date`、`random_room_number`、`random_by_prob` 等
- `ricco.util.kdtree`：KDTree 查询封装；`ricco.util.media`：MP3 元数据读取
- `ricco.util.os`：路径拆分、目录遍历、`protect_dir`、`ensure_dir` 等（`protect_dir` 会保护 Unix/macOS 与 Windows 系统目录及盘符根目录）

## 地理编码

地理编码需要有效的百度/高德 API Key，并访问网络接口（测试均通过 mock 覆盖，不访问真实服务）。

```python
from ricco import geocode, geocode_df

# 单点地理编码；source 可选 baidu / baidu_poi / amap / amap_poi
res = geocode(
    address='上海市杨浦区政立路111号',
    city='上海',
    source='amap',
    key_baidu='你的百度Key',
    key_amap='你的高德Key',
    srs='wgs84',
)
# 返回：{'rv': ..., 'score': ..., 'lng': ..., 'lat': ..., 'source': 'amap'}
# 失败时返回：{'rv': None, 'score': -1, 'lng': None, 'lat': None, 'source': None}

# 批量地理编码：为 df 新增 lng/lat（with_detail=True 时同时新增 rv/score/source）
df = geocode_df(
    df,
    by='address',
    city='上海',              # 也可传 city=['城市列名']
    address_type='address',   # 'poi' 或 'address'
    key_baidu='你的百度Key',
    key_amap='你的高德Key',
    with_detail=True,
    srs='wgs84',
    ignore_existing=True,     # 已有经纬度的行跳过
)
```

- `score` 范围为 0–100；`srs` 可选 `wgs84`、`gcj02`、`bd09`；`source` 必须与所传 Key 匹配。
- `ricco.geocode.geocode` 还提供 `geocode_best`、`geocode_best_poi`、`geocode_best_address` 进行多接口择优。
- `ricco.geocode.parallel` 提供 `geocode_parallel(df, c_address, city, key, source, qps=30, workers=4)` 并发批量编码。

## 阿里云 OSS 与 SFTP

需先安装可选依赖：`pip install "ricco[oss]"`、`pip install "ricco[sftp]"`。

### OSS：`OssUtils`

```python
from ricco import OssUtils

oss = OssUtils(
    work_path='oss:///my-bucket/data',
    access_key='<access_key>',
    secret_key='<secret_key>',
)

oss.upload('local/orders.csv', 'orders.csv', overwrite=True)
oss.download('orders.csv', 'orders_local.csv', overwrite=True)
oss.exist('orders.csv')
oss.mkdir('backup/')
list(oss.dir_iter(exts='.csv', recursive=True))
```

`work_path` 需以 `oss:///` 开头；远程相对路径基于 `work_path` 解析，Windows 路径分隔符会自动归一化为 `/`。

### SFTP：`SFTP`

```python
from ricco import SFTP

sftp = SFTP(
    hostname='sftp.example.com',
    port=22,
    username='user',
    password='***',
    known_hosts=None,         # 可额外指定 known_hosts 文件路径
    auto_add_host_key=False,  # 默认拒绝未知主机；明确信任时可设为 True
)

sftp.workdir
sftp.listdir('/data', recursive=True)
sftp.download('/data/orders.csv', 'downloads/')  # 本地目标目录需已存在
```

`SFTP` 默认加载系统 host keys 并使用 `RejectPolicy`；首次连接未知主机时需通过 `known_hosts` 指定已知主机文件，或在确认可信时显式开启 `auto_add_host_key=True`。除下载外还提供 `isfile`、`isdir`、`chdir`、`dir_iter`。

## 开发与贡献

```bash
# 安装开发依赖
pip install -e ".[test]"

# 运行全部测试（基准：222 个测试，全部离线/mock）
pytest -q

# 运行单个测试文件 / 函数
pytest tests/test_base.py -v
pytest tests/test_base.py::test_is_empty -v

# 代码检查（CI 中为阻塞项）
ruff check src/ricco/

# 自动整理导入（每个 import 独占一行）
ruff check --select I --fix src/ricco/

# 版本升级（同步 src/ricco/__init__.py 与 doc/source/conf.py）
bump2version patch   # 或 minor / major

# 构建文档（需安装 docs 依赖）
cd doc && make html
```

代码约定：

- 使用 **2 空格缩进**、单引号、中文文档字符串；ruff 行宽 80，规则集 `E/F/W/I`，忽略 `E111`/`E114`。
- import 遵循 isort 且 `force-single-line = true`（一行一个 import），顺序为 stdlib / 第三方 / 本项目。
- 使用 Python 3.10+ 类型语法（`X | Y`、`list[str]`）。
- 测试使用普通 pytest 函数和直接断言；网络相关模块（geocode、fs）仅使用 mock 测试。
- 版本号唯一来源为 `src/ricco/__init__.py` 中的 `__version__`（当前 `4.0.0`）。

CI 工作流：

- `.github/workflows/pytest.yml`：push 与 pull_request 时在 Ubuntu + Python 3.10–3.13 上运行阻塞式 `ruff check src/ricco/` 与 pytest（先安装 `libgdal-dev gdal-bin`）。
- `.github/workflows/doc_deploy.yml`：推送到 `master` 后构建 Sphinx 文档并部署至 GitHub Pages（`peaceiris/actions-gh-pages@v4`）。
- `.github/workflows/to_pypi.yml`：发布 GitHub Release 时通过 PyPI Trusted Publishing（OIDC）发布，Python 3.13。

## 文档与许可

- 在线文档：<https://ricco1010.github.io/ricco/>
- PyPI：<https://pypi.org/project/ricco/>
- 问题反馈：<https://github.com/Ricco1010/ricco/issues>
- 许可证：MIT，详见 [LICENSE](LICENSE)。
