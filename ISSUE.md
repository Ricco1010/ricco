# ricco 项目问题清单

> 审计日期：2026-08-04 · 分支 `yukang` @ 3.0.0
> 修复后请 **整行删除**对应条目，并更新「未解决」计数。

## 汇总

| 严重程度 | 数量   |
|----------|--------|
| 高       | 0      |
| 中       | 16     |
| 低       | 9      |
| **合计** | **25** |

---

## 高（影响正确性 / 发布物 / 可用性）

| #   | 位置                                                         | 问题                                                                                                                                                                                                                                          | 修复建议                                                                                                                               |
|-----|--------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------|

---

## 中（健壮性 / 安全 / 依赖约束 / 维护成本）

| #   | 位置                                                            | 问题                                                                                                                                                                                                       | 修复建议                                                       |
|-----|-----------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------|
| M1  | `src/ricco/fs/sftp.py:18`                                       | `paramiko.AutoAddPolicy()` 跳过主机密钥校验，存在 MITM 风险                                                                                                                                                | 默认 `RejectPolicy` + 加载 known_hosts；或显式参数允许跳过     |
| M2  | `src/ricco/etl/transformer.py:278-281`、`util/strings.py:15-18` | 把 `DeprecationWarning` 类当作 `logging.warning` 参数，**永远不会触发弃用警告**；`transformer.py` 还把 msg 当第二参数                                                                                      | 改为 `warnings.warn(msg, DeprecationWarning, stacklevel=2)`    |
| M3  | `pyproject.toml:46`                                             | `shapely>=1.8` 过松；代码使用 `shapely.validation.make_valid`、`GeometryTypeError` 等 **Shapely 2.0+** API                                                                                                 | 约束改为 `shapely>=2.0`                                        |
| M4  | `pyproject.toml:10` + 仓库根目录                                | `license = "MIT"`（SPDX 表达式）要求 setuptools≥77，`build-system` 仅 `setuptools>=68`；且**无 LICENSE 文件**                                                                                              | 升 `setuptools>=77` 或改用 `{text = "MIT"}`；补 `LICENSE` 文件 |
| M5  | `.github/workflows/pytest.yml:26-28`                            | ruff 步骤 `continue-on-error: true`，lint 失败不阻断 CI                                                                                                                                                    | 修完 lint 问题后去掉 `continue-on-error`                       |
| M6  | 测试覆盖                                                        | `fs/`、`geocode/`、`etl/{load,file,stat,data_reporter,graph,extract}`、`geometry/{coord_trans,df 部分}`、`util/{decorator,kdtree,docx,media,postcode,phone_number,id_generator,building_address}` 基本无测 | 按模块补测试；优先覆盖 H 级涉及函数                            |
| M7  | `src/ricco/geometry/topology.py:47,68`、`geometry/df.py:695`    | 拓扑检查/修复、`get_neighbors` 使用 `combinations` 两两比较 **O(n²)**，大数据集不可用                                                                                                                      | 用 `shapely.STRtree` / `geopandas.sjoin`                       |
| M8  | `src/ricco/util/id_generator.py:37-85`                          | `IdGenerator` 无锁、非线程安全；`time.sleep(0.001)` 只是碰运气避重不能解决并发                                                                                                                             | 加 `threading.Lock`；去掉 sleep，依赖序列号逻辑                |
| M9  | `src/ricco/util/os.py:13-24,55-58`                              | `protect_dir` 只列 Unix/macOS 系统目录，Windows 不防护；`ensure_dir` 硬编码追加 `/`，Windows 应为 `\`（或统一 `os.sep`）                                                                                   | 补 Windows 目录列表；路径拼接改用 `os.path.join`               |
| M10 | `src/ricco/fs/oss.py:81`                                        | `os.path.relpath` 在 Windows 生成 `\` 分隔符，拼进 OSS object key 会错                                                                                                                                     | 统一 `.replace('\\', '/')`                                     |
| M11 | `src/ricco/geometry/df.py:655-665`                              | `nearest_kdtree` 空 `ind_list` 时 `df_poi.loc[[]]` 聚合崩溃                                                                                                                                                | 空结果提前 return 空结构                                       |
| M12 | `src/ricco/etl/file.py:293-297`                                 | `merge_csv_files` 空列表只 `print` 不 `return`，随后 `path_list[0]` **IndexError**                                                                                                                         | 空列表 `return` 空 DataFrame 或 raise                          |
| M13 | `src/ricco/etl/file.py:266-280`                                 | 分卷中间文件写到 `dirpath`，合并却读 `to_dir`，自定义 `to_dir` 时读写路径错位                                                                                                                              | 读写同一目录                                                   |
| M14 | `src/ricco/etl/extract.py:364-365`                              | `read_shapefile` 的 `finally` 块在**成功路径也执行**告警/清理逻辑                                                                                                                                          | 移出 `finally`，仅异常时处理                                   |
| M15 | `src/ricco/util/dt.py:13`                                       | 依赖 pandas 私有 API `pandas._libs.tslibs.parsing.DateParseError`，pandas 升级易碎                                                                                                                         | 捕获公开异常或 `except ValueError`                             |
| M16 | `.github/workflows/to_pypi.yml:15,22-23`                        | `python-version: '3.x'` 未固定；用 `TWINE_USERNAME/PASSWORD` 上传                                                                                                                                          | 固定版本；改用 Trusted Publishing（OIDC）                      |

---

## 低（规范 / 体验 / 清理）

| #   | 位置                                         | 问题                                                                                                         | 修复建议                                             |
|-----|----------------------------------------------|--------------------------------------------------------------------------------------------------------------|------------------------------------------------------|
| L1  | `src/ricco/util/random.py`                   | 模块名遮蔽 stdlib `random`；函数 `ramdom_lnglat` 拼写错误                                                    | 重命名模块（如 `randutil.py`）；修 `ramdom`→`random` |
| L2  | `src/ricco/util/assertion.py:49`             | `isinstance(col, str)` 写在 `skip_column(df, col)` **之后**，类型检查形同虚设                                | 前移；或删掉无意义检查                               |
| L3  | `src/ricco/etl/file.py:179,182`              | 断言文案写错（`to_dir`/`from_ext` 混用）；存在调试 `print` 残留                                              | 改文案；删 print                                     |
| L4  | `ruff check src/ricco/`（58 处）             | 51×E501 超长行、4×W605 无效转义（`building_address.py:79,100`）、1×E741、1×F401（`geocode/util.py`）、1×I001 | `ruff --fix` 可修 6 处；其余手工折行                 |
| L5  | `src/ricco/resource/postcode.py` 资源        | `postcode.csv`≈8MB，打进 wheel 体积偏大                                                                      | 考虑压缩、外链下载或精简字段                         |
| L6  | `src/ricco/util/strings.py:16`               | 弃用提示写的是 `mdt_biz_util.util.district`，指向**外部仓库名**，对本包用户无意义                            | 改为 `ricco.util.district`                           |
| L7  | `src/ricco/geometry/topology.py:16`          | 模块 import 即 `warnings.filterwarnings('ignore', ...)` **全局**压制 Shapely 弃用警告                        | 缩小作用域到函数内，或用 `catch_warnings`            |
| L8  | `src/ricco/etl/load.py:111`、`fs/sftp.py` 等 | 用 `print` 做日志（`Saving:`、`正在下载` 等），与库内 `logging` 不统一                                       | 统一走 `logging`                                     |
| L9  | `pyproject.toml:16`                          | 版本 3.0.0 但 classifier 仍是 `Development Status :: 3 - Alpha`                                              | 按成熟度调整为 Beta/Production                       |

---

## 修复记录

| 日期 | 处理编号 | 提交 | 备注                                   |
|------|----------|------|----------------------------------------|
| 2026-12-27 | H1、L10 | `c461194` | 移除 `src/ricco/local.py` 及 `Rc` 导出；`.gitignore` 增加 `src/ricco/local.py`；刷新 `AGENTS.md` |
| 2026-12-27 | H3、H4、H5、H6、H9、H10 | 未提交（工作区） | 修复并补回归测试；`pytest -q` 115 passed。H5 采用 `MonthEnd(0)`（审计建议的 `MonthEnd(1)` 会把月末推到下月月末）；H4 同路径复制/删除加保护 |
| 2026-12-27 | H2、H7、H8 | 未提交（工作区） | H2 在 `pyproject.toml` 新增 `oss`/`sftp` 可选 extras（同步 `AGENTS.md`）；H7 `to_oss`/`read_oss` 改用 `TemporaryDirectory` 先写后读、关闭句柄；H8 `DT2` 各方法返回新实例，不再修改自身；新增 `tests/test_etl_oss.py` 与 `tests/test_dt.py` 用例，`pytest -q` 119 passed |
