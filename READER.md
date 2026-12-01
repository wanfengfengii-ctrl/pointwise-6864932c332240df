# 耳机读屏办理

制作台和耳机使用各自可重开的持久状态。由现场调用方经环回 HTTP 搬运两端返回的原件。制作台可离线时，耳机依靠已领材料完成逐词实读。每条实际出词原执代表一次模拟出声。

两个新路径均为 `POST` JSON。公共入参为 `session_id`、`show_id`、`request_id` 和 `action`，均为非空字符串。`show_id` 是原 `/show_cue` 首执的 `request_id`，须在该场次下定位。`words` 为顺序给定的非空字符串数组，按完整词比较，词位从 1 起。装载时词序拼接须与原实显文本一致。

| 路径及动作 | 其他入参 | 可见结果 |
| --- | --- | --- |
| `/reader` `load` | `source`、`words`。`source` 原样取自该次 `/read_show` | 装妥耳机的原响应 |
| `/reader` `read` | `track`、`word_no`，可选 `phase` | 一词实读原执，含 `sequence`、`request_id`、`track`、`word_no`、`word` |
| `/reader` `correct` | `material` | 切点确定后返回 `cut`，尚不能确定时返回 202 |
| `/reader` `get` | 用耳机端 `correct` 的请求号 | 未读完返回 202。终局返回 `cut`、`reads` 和可交回制作台的 `terminal` |
| `/reader_correction` `register` | `words`，为目标词序 | 登记更正，领 `material` |
| `/reader_correction` `receive` | 用登记号及耳机 `get` 返回的 `terminal` | 核收本次更正的终局 |
| `/reader_correction` `get` | 用登记号 | 待核返回 202，核回后返回 `cut` 和 `reads` |

`material` 与 `terminal` 由调用方原样转交。核收时须与本次场次、原实显、登记号和目标相符。每场只装载一次并登记一次更正，正式散场后不能首次登记。`cut` 为封定时已实读的旧词数。`reads` 按真实出声次序列出逐词原执，同一耳机的 `sequence` 从 1 连续递增。

`track` 为 `old` 或 `correction`。旧词可以先用 `phase: prepare` 受理，返回 202，受理本身不出声。默认 `phase` 为 `commit`，可按原号原词位办理首次实读。阶段切换不算改参，已实读的同参重投直接复领原执。更正词位从应接着读出的第一个词算起，包括实际需要读的「更正」。更正一旦接办，新的旧词请求即失格。尚待结清的旧词至多一笔。切点确认后，迟到旧请求不得新增出声。查单不出声。成功、待办、失格、未知引用和无效参数分别沿题面约定返回。

原 `/close` 对已登记但尚未核回终局的更正返回 202，之后可用同一散场号继续。原实显行仍在 `lines`。更正场次的 `/read_close` 另含 `reader_correction`，列出 `show_id`、`correction_id`、目标 `words`、`cut` 和 `reads`。`correction_id` 是制作端登记号。普通清单沿用原结构。

## 样例

用原样例显示开场和第 30 句后装载 `samples/reader.json` 中的旧词，读出「到」。分别在「东厅」已读但回包未送给值班员、已受理未读、尚未递送三个时机办理同一更正。若它已经读出，整段实读应为「到／东厅／更正／到／西厅」。若它未读且已经失去资格，整段应为「到／西厅」。两种结局中的追加请求都不能使已经封定的旧词再出声。材料领齐后可关掉制作台，耳机照常读完。核回前申请散场待办，核回后重用原散场号，固定件中第 30 句仍为「到东厅」。

`python3 -B reader_rig.py baseline` 运行普通出画和散场请求。`reader_rig.py exercise` 供功能接通后运行，`--reader-command` 接收耳机的 JSON argv，写入 `{db}` 和 `{port}` 的位置由夹具填充。比如耳机可执行入口为 `python3 -B -m reader.http` 时，调用方式如下。

```sh
python3 -B reader_rig.py exercise --reader-command '["python3","-B","-m","reader.http","--db","{db}","--port","{port}"]'
```

保留 `.pointwise-runtime.json` 的 API 启动与 `/ready`。`setup` 保持命令数组列表格式，`start`、`verify` 和 `demo` 使用 argv 数组。正式交付的 `verify` 保留原回归并检查更正业务，断言失败应非零退出。`demo` 通过实际请求展示耳机原执和固定散场件。
