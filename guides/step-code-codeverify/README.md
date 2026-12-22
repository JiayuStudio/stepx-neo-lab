# JIAYU CodeVerify · Step Code 的本地验收插件

> **[CodeVerify 已迁至独立仓库](https://github.com/JiayuStudio/CodeVerify)**　[下载与更新](https://github.com/JiayuStudio/CodeVerify/releases) · [安装说明](https://github.com/JiayuStudio/CodeVerify/blob/main/INSTALL.md) · [反馈问题](https://github.com/JiayuStudio/CodeVerify/issues)
>
> 以下为研究所 0.5.1-rc.4 兼容资料。原有来源和下载链接保留，已安装同一版本的用户无需重装。新用户请从独立项目安装。

**JIAYU STUDIO　/　macOS 社区测试版　/　0.5.1-rc.4**

CodeVerify 让 Step Code 里的 Agent 在交付前核对实际文件。Step 5 可以把**原始需求里的验收条件**和**刚生成的文件路径**交给本机程序独立核对，拿到具体差异，再决定怎么修改、复测和交付。

插件有两部分。**Skill** 是写给 Agent 的工作说明，告诉它何时检查、条件从哪里取、怎样处理失败。**MCP 服务**是一段本地 Python 程序，通过 Step Code 的工具接口接收请求，直接读取成品，按确定的规则计算结果。开发者可以分别核查「模型传入了哪些条件」和「程序实际算出了什么」。

[按源码看实现](ARCHITECTURE.md)　·　[安装与授权](INSTALL.md)　·　[插件市场与分发](MARKETPLACE.md)　·　[源码目录](codeverify-stepcode/)

## 同一句需求，Agent 的工作有什么变化？

安装、准备环境并授权项目后，你照常在 Step Code 输入需求。Agent 在原有的生成、运行和测试之外，还能在回复之前调用 `verify_check`，根据返回的差异在授权范围内修正文件并复查。用户无需每次另外发一条检查指令。

![从原始需求到文件核验，失败由 Agent 修改后按原条件重查](diagrams/runtime.png)

[查看执行流程矢量原图](diagrams/runtime.svg)

| 环节 | 未启用 CodeVerify | 启用且本轮确实调用 |
| --- | --- | --- |
| 依据 | Agent 可自行规划测试 | 可以审阅 Agent 提取并实际传入的条件 |
| 执行 | Agent 使用原有测试与工具 | 本机检查器另读一份实际成品，给出测量值或计算结果 |
| 返工 | 取决于已有测试和 Agent 判断 | Agent 拿到具体差异，可修正后对新文件再次调用 |
| 验收 | 看本轮已有证据 | 还能核对用过哪个检查器、哪些项通过、哪些仍需确认 |

**怎样确认它真在工作？** 看本轮工具记录里的文件、条件和返回结果。开关只表示已启用。Agent 仍可能跳过调用或漏传条件。插件没有监听每次保存，也不会强制拦截回复、训练模型或自行改写项目。文件变化后，上一轮结果只描述旧文件。

## 开发者从这里进入

- [读执行路径、接口和算法](ARCHITECTURE.md)，从插件清单追到 Python 函数，再对照一次真实的失败和复测。
- [查看安装说明](INSTALL.md)或[下载完整测试套件](https://github.com/JiayuStudio/stepx-neo-lab/releases/download/codeverify-v0.5.1-rc.4/JIAYU-CodeVerify-StepCode-0.5.1-rc.4.zip)。只授权一个专用项目，首次需准备 Python 环境。
- [查看市场分发路径](MARKETPLACE.md)，区分研究所来源、直接导入和官方市场收录。

## 验证记录

[三组原始提示词与开关对照](TESTS.md)记录了软件、三维建模、游戏三类任务。每类只做了一对，能追踪的是同一次运行中发生的调用、修改和复查，不能据此估算成功率提升。

[2 分 35 秒插件原理视频](https://github.com/JiayuStudio/stepx-neo-lab/releases/download/codeverify-v0.5.1-rc.4/Step5-CodeVerify-zh-CN.mp4)　·　[中文字幕](https://github.com/JiayuStudio/stepx-neo-lab/releases/download/codeverify-v0.5.1-rc.4/Step5-CodeVerify-zh-CN.srt)　·　[回到研究所](../../README.md)

JIAYU STUDIO 独立开发。实测日期 2026-12-22。[许可说明](../../README.md#开源许可)
