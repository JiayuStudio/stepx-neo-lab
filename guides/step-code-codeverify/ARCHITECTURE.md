# 从 Step 5 的一次工具调用到一份验收结果

CodeVerify 的核心接口是 `verify_check(paths, rules)`。**路径决定读哪一份成品，条件决定拿什么去比。** Step 5 负责把自然语言变成参数，本机检查器用已有算法读文件、独立计算、给出差异。拿到差异后，仍由 Step 5 决定怎么修改和是否再查。

设计上把两份输入分开很重要。验收条件来自用户原话，测量值来自本轮成品。如果 Agent 从成品倒推出要求，即使检查器算对了，也可能把同一个错误再确认一遍。开发者排查时，先对照原话看 `rules`，再看返回的检查类型与测量值。

## 01　Step Code 如何接入

[step.plugin.json](codeverify-stepcode/step.plugin.json) 同时注册 Skill 和 MCP 服务。以下只保留影响接入的字段。

~~~json
{
  "id": "codeverify-lab",
  "skills": ["skills"],
  "mcpServers": {
    "local": { "command": "sh", "args": ["start.sh"] }
  }
}
~~~

1. [SKILL.md](codeverify-stepcode/skills/codeverify-lab/SKILL.md) 给 Agent 一套操作说明。保留原有功能测试，从原话提取明确条件，写完文件后主动请求核验，修改后按原条件复测。它没有注册保存事件或拦截最终回复。能否触发取决于本轮 Agent。
2. [prepare.py](codeverify-stepcode/prepare.py) 由用户在首次使用时运行。它建立独立 Python 环境并记录授权目录。[start.sh](codeverify-stepcode/start.sh) 由宿主启动，调用该环境里的 `python -IB ./portable.py mcp`。
3. [serve()](codeverify-stepcode/portable.py#L793-L822) 通过 FastMCP 注册两项只读工具，进程用标准输入输出（stdio）同宿主交换消息。服务不需要监听网络端口。接入后可按需查询能力，也可以直接检查。

| 工具 | 输入 | 应该看什么 |
| --- | --- | --- |
| `verify_capabilities()` | 无 | 支持的格式、规则、`max_files` 和 `approved_scope`。`project` 表示已授权项目，`inbox` 表示仅实验收件箱，`inactive` 表示连接已失效 |
| `verify_check(paths, rules)` | 只含一个文件路径的数组，另附可选条件对象 | 先看 `status`，再读 `items`。专项 JSON 还要核对 `details.check` 是否就是需要的检查 |

## 02　一次请求怎样读到正确的文件

[project_scope.py](codeverify-stepcode/project_scope.py#L98-L145) 把授权目录的路径、文件系统身份和每次授权的随机版本写入本地记录，用 HMAC 校验记录完整性。服务启动时打开该目录，保留目录文件描述符 `anchor`。切换项目或撤销授权会改变记录，旧连接不能沿用原权限。

下面是 [authorized_run() 原码](codeverify-stepcode/portable.py#L783-L790)。两次 `current()` 分别在执行前和返回前核对授权。即使程序已经算完，若期间授权失效，也不把这份结果作为有效结论交回去。

~~~python
def authorized_run(paths, rules, root, anchor, current):
    if len(paths) != 1:
        return dict(status="unsupported", summary="每次只检查一份获准成品", items=[])
    if current():
        result = run(paths, rules, scope=(root, anchor))
        if current():
            return result
    return dict(status="unsupported", summary="目录或授权已变化，旧连接停止受理", items=[])
~~~

[run() 与 inspect()](codeverify-stepcode/portable.py#L697-L744) 负责校验请求并按格式分派。命令行批量入口和 MCP 的限制不同。MCP 每次只收一份成品，路径最长 4096 个字符，序列化后的条件最长 2048 个字符。

[local_file() 与 snapshot()](codeverify-stepcode/portable.py#L590-L645) 从固定的目录描述符逐级打开子路径，使用 `O_NOFOLLOW` 拒绝跟随符号链接。要求文件属于当前用户、为单链接的普通文件、至多 16 MiB。读取前后核对文件身份及大小、修改时间等属性，再把后缀和字节交给解析器。JSON 另限 2 MiB。

**权限边界**　检查器不会执行成品代码。它可以读取授权目录中已有的受支持文件，建议只放本次任务的材料。检查结果可能包含文件名、金额、尺寸或走法，并会返回 Step Code 会话。范围限制针对这个工具，不能约束 Agent 的其他工具，也不等同于整个会话离线。

## 03　检查器怎样得出结论

**先区分格式和业务。** [generic()](codeverify-stepcode/portable.py#L574-L588) 对 Python 文件做语法检查，运行和功能测试仍由开发流程负责。[json_check()](codeverify-stepcode/portable.py#L652-L695) 对未指定规则且未识别为关卡的 JSON 只检查能否解析。`details.check = "json"` 即使通过，也没有验证业务逻辑。专项检查按如下方式处理。

### 软件输出　按规则重算

[计费检查器](codeverify-stepcode/billing_check.py#L85-L157) 要求 `kind = "time_billing"` 和六项原始计费参数。它读取结果单中每条记录的起止时间和金额。先应用最低时长，再向上取整为计费段数。每段按开始时刻判定是否属于夜间，跨午夜用一天 1440 分钟取模。每单按十进制四舍五入到分，再汇总。

~~~python
blocks = (max(minutes, minimum)+step-1)//step
offset = start.hour*60 + start.minute - begin
nights = sum((offset + j*step) % 1440 < span for j in range(blocks))
due = (price * (blocks - nights + nights*factor)).quantize(CENT, rounding=ROUND_HALF_UP)
~~~

这里的 `step` 是每段分钟数，`begin` 和 `span` 是夜间开始时刻及持续分钟数。程序独立重算提交的记录，没有同时读取原始 CSV。缺单、重复或错误拆单仍需单独比对原始数据。

### 三维建模　拓扑与尺寸分开验

[mesh()](codeverify-stepcode/portable.py#L41-L73) 核对二进制 STL 的长度是否等于 `84 + 50 × 面数`，上限 10 万面。精确相同的顶点坐标共用一个编号，叉积为零的三角形被拒绝。每条有向边只能出现一次，且反向边必须存在，最后检查有向总体积为正。这些检查能发现部分拼接问题，仍可能漏掉自相交等缺陷。

[model()](codeverify-stepcode/portable.py#L296-L344) 另算三个坐标轴上的最大值减最小值，按 `unit` 换算为毫米，再逐轴与 `size_mm` 的三个值比较，`tolerance_mm` 为单个容差。缺少单位或公差须保留待确认项。即使技术项都符合，实际装配和打印仍待验证。

### 游戏关卡　搜索可重放的走法

[推箱子求解器](codeverify-stepcode/puzzle_check.py#L100-L150) 用玩家所在格与箱子位置位图组成状态，按移动步数广度优先搜索。每发现一个新状态就记录上一个状态与方向。箱子全部到位后沿父节点回溯，得到可重放的按键序列。

单关最多 4 万个状态、约 0.35 秒，整批最多 15 万个状态、约 1.5 秒。达到搜索预算留作 `review`。只有穷尽合法状态仍未到达目标，才能判无解。这个结论针对读入的关卡与求解器规则。游戏界面的输入、碰撞和关卡加载还要在实际游戏里核对。

## 04　读返回值，决定下一步

返回对象含 `status`、`summary` 和 `items`。每个受理项含文件名、状态、摘要、测量详情和问题列表。`issues` 里的 `expected`、`actual`、`next` 分别是预期、实测与下一步建议。请求被拒时 `items` 可以为空。

| 状态 | Agent 应怎样处理 |
| --- | --- |
| `pass` | 只报告实际执行且通过的检查，并说明适用文件 |
| `fail` | 查看差异或解析错误，在授权范围内修正，重新生成后用原条件再查。若重复尝试没有进展，报告剩余问题 |
| `review` | 保留实机、目视或计算未完成项。`technical_pass = true` 可以与 `review` 同时出现 |
| `unsupported` | 检查授权、格式和规则是否受支持，明确这项没有有效结论 |

没有调用记录就没有本轮核验结果。每次调用都重新读文件，修改后需再查。程序没有持续监控文件，也没有证明软件在所有输入下都正确。

## 05　对照一条真实调用记录

以下来自 Step Code 1.0.6 的 Step 5 实测。两次工具请求参数一致。选取记录中的参数、首条差异和汇总值，省略其余明细。

~~~json
{
  "paths": [
    "bill.json"
  ],
  "rules": {
    "kind": "time_billing",
    "block_minutes": 30,
    "block_price": 80,
    "minimum_minutes": 60,
    "night_start": "22:00",
    "night_end": "08:00",
    "night_multiplier": 1.5
  }
}
~~~

第一次 `fail` 的 `items[0].issues[0]` 如下。Agent 得到的是可以定位的差异。

~~~json
{
  "expected": "第 1 单应收 160.00 元",
  "actual": "第 1 单实收 80.00 元",
  "next": "检查最低时长、整块进位和每块开始时刻的费率。",
  "level": "fail",
  "code": "time_billing"
}
~~~

| 从任务开始 | 返回状态 | 检查类型 | 不符笔数 | 应收合计 | 文件合计 |
| --- | --- | --- | --- | --- | --- |
| 62.98 秒 | fail | time_billing | 6 | 1360.00 元 | 680.00 元 |
| 73.19 秒 | pass | time_billing | 0 | 1360.00 元 | 1360.00 元 |

中间由 Step 5 修正程序并重新运行。插件只能对两次分别读到的文件下结论。完整背景与其余两项任务见[实测记录](TESTS.md)。

### 复现一次「格式通过、业务失败」

我们在独立环境里启动同一版 MCP 服务，分别读取两份当时保存的模拟账单。文件内容的 SHA-256 与原调用记录一致。传入原条件后，修正前、后的完整结构化返回均与当次记录一致。对照组去掉 `rules`，相同的错误文件也会得到格式通过。

| 实际读取的文件 | 条件 | `details.check` | 结果 |
| --- | --- | --- | --- |
| [修正前](examples/before.json) | 省略 | `json` | `pass`，仅可解析 |
| 同一份修正前文件 | 原计费条件 | `time_billing` | `fail`，6 笔不符 |
| [修正后](examples/after.json) | 同一组计费条件 | `time_billing` | `pass`，0 笔不符 |

开发者可在含 `examples` 的目录运行下面三次检查。这里只运行本地命令行入口，复用相同的 `run()` 和计费算法，不会调用模型或更改项目授权。第二次出现失败和非零退出码是预期结果。要测试 MCP 连接和撤销授权，请另外运行 [test_project.py](codeverify-stepcode/test_project.py)。

~~~sh
rules='{"kind":"time_billing","block_minutes":30,"block_price":80,"minimum_minutes":60,"night_start":"22:00","night_end":"08:00","night_multiplier":1.5}'
python3 -IB codeverify-stepcode/portable.py check examples/before.json
python3 -IB codeverify-stepcode/portable.py check examples/before.json --rules "$rules"
python3 -IB codeverify-stepcode/portable.py check examples/after.json --rules "$rules"
~~~

[复跑自动化测试](codeverify-stepcode/README.md)　·　[插件总览](README.md)　·　[安装与授权](INSTALL.md)
