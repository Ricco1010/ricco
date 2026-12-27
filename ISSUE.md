# ricco 项目问题清单

> 审计日期：2026-08-04 · 分支 `yukang` @ 3.0.0
> 修复后请 **整行删除**对应条目，并更新「未解决」计数。

## 汇总

| 严重程度 | 数量   |
|----------|--------|
| 高       | 0      |
| 中       | 0      |
| 低       | 7      |
| **合计** | **7**  |

---

## 高（影响正确性 / 发布物 / 可用性）

| #   | 位置                                                         | 问题                                                                                                                                                                                                                                          | 修复建议                                                                                                                               |
|-----|--------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------|

---

## 中（健壮性 / 安全 / 依赖约束 / 维护成本）

| #   | 位置                                                            | 问题                                                                                                                                                                                                       | 修复建议                                                       |
|-----|-----------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|----------------------------------------------------------------|

---

## 低（规范 / 体验 / 清理）

| #   | 位置                                         | 问题                                                                                                         | 修复建议                                             |
|-----|----------------------------------------------|--------------------------------------------------------------------------------------------------------------|------------------------------------------------------|
| L1  | `src/ricco/util/random.py`                   | 模块名遮蔽 stdlib `random`；函数 `ramdom_lnglat` 拼写错误                                                    | 重命名模块（如 `randutil.py`）；修 `ramdom`→`random` |
| L2  | `src/ricco/util/assertion.py:49`             | `isinstance(col, str)` 写在 `skip_column(df, col)` **之后**，类型检查形同虚设                                | 前移；或删掉无意义检查                               |
| L3  | `src/ricco/etl/file.py:179,182`              | 断言文案写错（`to_dir`/`from_ext` 混用）；存在调试 `print` 残留                                              | 改文案；删 print                                     |
| L5  | `src/ricco/resource/postcode.py` 资源        | `postcode.csv`≈8MB，打进 wheel 体积偏大                                                                      | 考虑压缩、外链下载或精简字段                         |
| L7  | `src/ricco/geometry/topology.py:16`          | 模块 import 即 `warnings.filterwarnings('ignore', ...)` **全局**压制 Shapely 弃用警告                        | 缩小作用域到函数内，或用 `catch_warnings`            |
| L8  | `src/ricco/etl/load.py:111`、`fs/sftp.py` 等 | 用 `print` 做日志（`Saving:`、`正在下载` 等），与库内 `logging` 不统一                                       | 统一走 `logging`                                     |
| L9  | `pyproject.toml:16`                          | 版本 3.0.0 但 classifier 仍是 `Development Status :: 3 - Alpha`                                              | 按成熟度调整为 Beta/Production                       |

---

## 修复记录

| 日期 | 处理编号 | 提交 | 备注                                   |
|------|----------|------|----------------------------------------|
| 2026-12-27 | H1、L10 | `c461194` | 移除 `src/ricco/local.py` 及 `Rc` 导出；`.gitignore` 增加 `src/ricco/local.py`；刷新 `AGENTS.md` |
| 2026-12-27 | H3、H4、H5、H6、H9、H10 | `71ae355` | 修复并补回归测试；`pytest -q` 115 passed。H5 采用 `MonthEnd(0)`（审计建议的 `MonthEnd(1)` 会把月末推到下月月末）；H4 同路径复制/删除加保护 |
| 2026-12-27 | H2、H7、H8 | `71ae355` | H2 在 `pyproject.toml` 新增 `oss`/`sftp` 可选 extras（同步 `AGENTS.md`）；H7 `to_oss`/`read_oss` 改用 `TemporaryDirectory` 先写后读、关闭句柄；H8 `DT2` 各方法返回新实例，不再修改自身；新增 `tests/test_etl_oss.py` 与 `tests/test_dt.py` 用例，`pytest -q` 119 passed |
| 2026-12-27 | M1–M16、L4、L6 | 未提交（工作区） | M1 SFTP 默认 `RejectPolicy` + `load_system_host_keys()`，新增可选 `known_hosts`/`auto_add_host_key`；M2 改用 `warnings.warn(..., DeprecationWarning, stacklevel=2)`；M3 `shapely>=2.0`；M4 `setuptools>=77` + 新增 MIT `LICENSE`；M5 移除 ruff `continue-on-error`（L4 全部 ruff 错误已清理，`ruff check src/ricco/` 通过）；M6 新增 `test_etl_extra`/`test_geometry_extra`/`test_geocode_extra`/`test_util_extra`/`test_fs_extra` 及既有测试文件补充，全部离线/mock；M7 拓扑检查/修复与 `get_neighbors` 改用 `STRtree`，`_fix_topology` 排序保持与原 `combinations` 一致的字节级输出；M8 `IdGenerator` 加锁、共享状态、去掉 sleep；M9 `protect_dir` 增加 Windows 系统目录与盘符根目录，`ensure_dir` 保留含 `/` 路径（OSS）否则用 `os.sep`；M10 OSS object key 统一 `/`；M11 空 `ind_list` 聚合返回 `None`；M12 `merge_csv_files` 空目录提前 return；M13 分卷中间目录统一用 `to_dir`；M14 `read_shapefile` 告警仅在回退分支；M15 移除私有 `DateParseError`，改捕获 `ValueError`；M16 `to_pypi.yml` 固定 Python 3.13、改用 `pypa/gh-action-pypi-publish` OIDC Trusted Publishing；L6 提示改为 `ricco.util.district.extract_city`。同步更新 `AGENTS.md`。验证：`pytest -q` 228 passed，`ruff check src/ricco/` 全部通过 |

---

## 新发现（2026-12-27 巡检记录，未修复）

> 本次修复 M1–M16 / 补测过程中发现的既有缺陷，不在本轮「不要影响原来的逻辑」范围内，未修改，留待后续处理。

| #   | 位置                            | 问题 | 修复建议 |
|-----|---------------------------------|------|----------|
| N1  | `src/ricco/etl/stat.py:65-76`   | `describe_object`：pandas 2.x 中 `value_counts().reset_index()` 返回列 `[col, 'count']`，代码按 `['index', col]` 重命名后访问 `desc[col]` 触发 `KeyError` | 按实际列名重命名（`'count'` → `'计数'`，保留原列） |
| N2  | `src/ricco/etl/data_reporter.py:34-38` | `only` 未传时 `exclude` 被忽略（`elif exclude` 走不到），与 docstring「如果 only 有值，则以 only 为准」不符 | 无 `only` 时按 `columns` 生成列表并过滤 `exclude` |
| N3  | `src/ricco/util/docx.py:102-104` | `add_hist_from_data` 导入 matplotlib（`pyproject.toml` 未声明该依赖），并使用新版 matplotlib 已移除的 `plt.style.use('seaborn')` | 声明依赖；样式改为兼容可用样式（如 `seaborn-v0_8`）或回退默认样式 |
