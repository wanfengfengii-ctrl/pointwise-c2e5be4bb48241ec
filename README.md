# 桥西社区无障碍读剧馆

馆员从录音志愿者收到带修订号的声音样本，从授权登记员收到对应的独立许可窗。场务先定节目顺序，馆员为每个位置预听并签发一个冻结听件。巡演员带听件到活动室，断联时使用独立的巡演台播放。回馆时交回现场原首执，场务追齐欠件并按节目原序封册。

## 启动和运行

需要 Python 3.11，仅使用标准库。从项目根目录运行。以下两条命令用于分别启动馆台和巡演台，数据库路径应各自独立。`--init-only` 可用于只初始化指定库，重复初始化保留已登记数据。样例通过正常请求提交。

```sh
python3 -B -m programme.http --db library.sqlite --port 8765
python3 -B -m tour.http --db tour.sqlite --port 8766
```

```sh
python3 -B check_project.py
python3 -B -m tests.test_scenario
```

控制台物化时提供 `check_project.py`，执行 `tests` 包的完整回归。demo 启动两台环回 HTTP 服务，在隔离的临时目录使用 `examples/evening.json` 完成登记、取样、断联实播和核回结册，打印经断言的实际取样与下游出处。

## HTTP 契约

两台服务监听 `127.0.0.1`。POST 接受 JSON 对象，成功请求返回 200 和 JSON。业务编号使用非空字符串，可含普通 Unicode 字符，不含控制字符或孤立代理码点。GET 查询参数各出现一次。窗口用 `[start,end]` 二元数组表达源内半开区间 `[start,end)`，单位为整数样本。长度为 `end-start`，起点至少为零且终点不超过音源长度。整数样本数组有序、非空，布尔值、小数和 `null` 无效。录音修订和授权集合固定，授权按编号排序呈现。字段、数组顺序等业务内容参加重试比较，对象键顺序及 JSON 空白无影响。登记授权的输入次序无影响。

| 服务及入口 | 请求字段 | 结果 |
| --- | --- | --- |
| 馆台 POST `/open` | `show_id`, `positions`（有序、唯一的位置号数组） | 场号和原位置清单 |
| 馆台 POST `/record` | `recording_id`, `samples`, `permissions`（非空数组，每项含 `permission_id`, `window`） | 固定录音、样本与原许可集合 |
| 馆台 POST `/preview` | `recording_id`, `window` | 修订、原窗、切片 `samples` 与覆盖整窗的 `permission_ids`，无覆盖时授权数组为空 |
| 馆台 POST `/issue` | `request_id`, `show_id`, `position`, `recording_id`, `window`, `permission_id` | 完整冻结听件，原号同参复领 |
| 馆台 GET `/issue` | `request_id` | 原冻结听件 |
| 巡演台 POST `/install` | `show_id`, `ticket`（原冻结听件对象） | `show_id` 和 `ticket_id`，原件可复装 |
| 巡演台 POST `/play` | `show_id`, `ticket_id`, `request_id` | 原首执对象，含实际样本与来源 |
| 巡演台 GET `/play` | `show_id`, `request_id` | 原请求已经提交的首执 |
| 馆台 POST `/receive` | `show_id`, `receipt`（现场首执对象） | 已核 `receipt` 和当前 `missing_positions` |
| 馆台 POST `/close` | `show_id`, `close_id` | 含两号和有序 `entries` 的冻结场册 |
| 馆台 GET `/archive` | `show_id` 或 `close_id` | 同一冻结场册 |

`/issue` 返回 `ticket_id`、`show_id`、`position`、`recording_id`、`window`、`permission_id` 和 `samples`。`/play` 的首执另含 `receipt_id` 与 `request_id`。场册每项包含 `position`、`ticket_id`、`recording_id`、`window`、`permission_id` 和首执原件 `receipt`。听件号和首执号以规范化内容计算，提供内容一致性校核。两端接口用于馆方与巡演员之间的可信交接。实播在本服务中指实际样本及日志与首执的提交和交付。

输入结构或窗口无效、节目位置重复时返回 422。未知场次、录音、签件、装件或未提交的原号查询返回 404。授权号没有独立整窗覆盖、原位置已签、装件错场、同位置装件冲突、变更已成功请求的参数、另号再播、核回内容不符或欠核封册返回 409。欠核错误的 `missing_positions` 按节目原序排列。失败收场可继续补交并用原收场号续办。SQLite 写入失败返回 500，本地写事务回滚。错误响应含 `error` 业务码。

例如录音 `[9,4,0,4,8]` 的 `[1,4)` 预听、签发和首播均取得 `[4,0,4]`。两份分别覆盖 `[1,3)` 和 `[3,4)` 的许可不能为该片段签发。巡演台在馆台停止后从本地已装件取出实际声音。播放回包失答时，可按原号查询或重提。收到两张有效首执的次序即使相反，场册仍按开场时的位置序列生成。
