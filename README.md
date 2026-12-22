# StepX Neo 研究所

## 当前开发项目

### [JIAYU CodeVerify · Step Code 的本地验收插件](guides/step-code-codeverify/README.md)

CodeVerify 让 Step 5 在交付前多做一次可核对的检查。你照常提需求。Agent 从原话提取验收条件，把条件和成品路径交给本机程序。程序只读文件，独立计算，把具体差异发回 Agent。Agent 可以据此修改，再用同一组条件复查。

**实现 · 0.5.1-rc.4 社区测试版**　Skill 提供调用指引，Python 通过 MCP 提供检查工具。是否触发取决于当次任务。每次检查只对本次读取的文件和已覆盖的条件有效。

[工作流程](guides/step-code-codeverify/README.md) · [源码与算法](guides/step-code-codeverify/ARCHITECTURE.md) · [安装与授权](guides/step-code-codeverify/INSTALL.md) · [插件市场](guides/step-code-codeverify/MARKETPLACE.md) · [三组实测](guides/step-code-codeverify/TESTS.md)

### [MiniToo 双箱立体声](https://github.com/JiayuStudio/MiniToo-Stereo)

把两只 STEPX MiniToo 组成一对蓝牙立体声音箱，机身小屏分别显示 L 和 R。Mac 和 StepX Neo 各自直连音箱。

[![Mac 左右两侧的 MiniToo 分别显示 L 和 R](https://raw.githubusercontent.com/JiayuStudio/MiniToo-Stereo/v0.3.0/docs/photos/pair.jpg)](https://github.com/JiayuStudio/MiniToo-Stereo)

**进度 · 2026-12-17**　0.3.0 预览版已开源，仍有已知 Bug。Mac 已实测左右分声道、自动校时和音量联动。StepX Neo 已能配对两只音箱并分别更新小屏。实测两条音轨仍走同一个蓝牙输出，暂时无法双箱播放。

**下一步**　继续研究 StepX Neo 免 root 的双路音频输出，验证左右声道能否独立播放并保持同步。

[下载 Mac 和 Android 预览版](https://github.com/JiayuStudio/MiniToo-Stereo/releases/tag/v0.3.0) · [开发历程与踩坑记录](https://github.com/JiayuStudio/MiniToo-Stereo/blob/main/docs/development.md) · [实验数据](https://github.com/JiayuStudio/MiniToo-Stereo/tree/main/data) · [MIT 许可](https://github.com/JiayuStudio/MiniToo-Stereo/blob/main/LICENSE)

### [声跃 VoxLeap](https://github.com/JiayuStudio/VoxLeap)

专为 StepX Neo 设计的实时语音操控应用。希望你能一边浏览列表，一边说“往下滑……停，往回一点，打开第二个”，由手机在本地听懂指令、找到目标并执行。

**进度 · 2026-12-16**　0.6.0 已在 StepX Neo 上学会并重放 3 个导航任务。语音打开 15 款应用，13 款识别到所测页面的具体功能。12 次合成停止口令都停稳，尾音至停稳的中位耗时为 130 毫秒。

**下一步**　补测真人轻声、背景对话和动态页面，扩大能稳定重放的跨应用任务范围。

[0.6.0 任务学习与跨应用实测](https://github.com/JiayuStudio/VoxLeap/blob/main/V060.md) · [0.5.0 十款应用与连续语音实测](https://github.com/JiayuStudio/VoxLeap/blob/main/V050.md) · [0.4.0 视觉与停止实测](https://github.com/JiayuStudio/VoxLeap/blob/main/V040.md) · [0.3.0 跨应用实测](https://github.com/JiayuStudio/VoxLeap/blob/main/V030.md) · [0.2.0 整机操控](https://github.com/JiayuStudio/VoxLeap/blob/main/V020.md) · [0.1.0 使用与实测](https://github.com/JiayuStudio/VoxLeap/blob/main/V010.md) · [3.6 语音实测](https://github.com/JiayuStudio/VoxLeap/blob/main/PHASE36.md) · [Freefall 移植实测](https://github.com/JiayuStudio/VoxLeap/blob/main/FREEFALL.md) · [第三阶段语音实测](https://github.com/JiayuStudio/VoxLeap/blob/main/PHASE3.md) · [第二阶段实测](https://github.com/JiayuStudio/VoxLeap/blob/main/PHASE2.md) · [开发进度](https://github.com/JiayuStudio/VoxLeap/blob/main/PROGRESS.md) · [可行性研究](https://github.com/JiayuStudio/VoxLeap/blob/main/FEASIBILITY.md) · [测试方法](https://github.com/JiayuStudio/VoxLeap/blob/main/BENCHMARK.md)

---

JIAYU STUDIO 的开发作品、原创教程与产品研究。按四大板块浏览，每个项目可以带多个标签。

[研究所网站](https://stepxneo.jiayustudio.dpdns.org/) · [Agent 入口](llms.txt) · [结构化目录](catalog.json)

## 开源许可

本仓库中由 JIAYU STUDIO 原创且有权授权的代码与脚本，除文件另有说明外，采用 [MIT 许可](LICENSES/MIT.txt)。复用时请保留版权及许可声明。

MIT 不覆盖教程正文、研究笔记、图文截图、品牌素材，以及未经另行授权的第三方或投稿内容。这些内容保留原有权利，另有许可的以各自声明为准。本页链接的独立项目也以各自仓库的许可为准。

## Step Studio 开发研究

把想法做成可运行的应用与游戏，记录官方平台上的开发过程。

- [应用开发路线](courses/official-step-studio/01-create.md)　`Step Studio 程序开发` `新手入门`
- [象棋泡泡堂](guides/chess-bomber/README.md)　`Step Studio 游戏开发` `开发实战`
- [背屏应用开发提示词](guides/neo-pet/studio-prompts.md)　`Step Studio 程序开发` `开发实战` `硬件开发`

## StepX Neo 开发研究

探索 Neo 的硬件与软件，让设备能力进入具体作品。

- [Neo 背屏开发](guides/neo-matrix/README.md)　`硬件开发` `软件开发` `开发实战`
- [Neo 纯边框保护框](research/neo-slim-bumper/README.md)　`硬件开发`
- [声跃 · VoxLeap](https://github.com/JiayuStudio/VoxLeap)　`软件开发` `离线语音` · [开发进度](https://github.com/JiayuStudio/VoxLeap/blob/main/PROGRESS.md)
- [MiniToo 双箱立体声](https://github.com/JiayuStudio/MiniToo-Stereo)　`软件开发` `硬件开发` · [下载预览版](https://github.com/JiayuStudio/MiniToo-Stereo/releases/tag/v0.3.0) · [开发与实测](https://github.com/JiayuStudio/MiniToo-Stereo/blob/main/docs/development.md) · Mac 支持双箱，Neo 已验证配对和写屏
- [Agent Touch](guides/neo-agent-touch/README.md)　`软件开发` `Amoo`
- [拓麻歌子](guides/neo-pet/README.md)　`软件开发` `硬件开发`
- [宝可梦荒野 · Neo 中文适配](guides/pokewilds/README.md)　`软件开发`

## 原创教程

从第一次创建应用，到连接真实服务，按步骤动手练习。

- [Step Studio 新手课程](courses/official-step-studio/README.md)　`新手入门` `Step Studio 程序开发`
- [43 项连接器课程](courses/official-step-studio/connector-index.md)　`连接器` `Step Studio 程序开发`
- [第一款应用 · 口袋计数器](guides/first-app/README.md)　`新手入门` `Step Studio 程序开发`
- [Amoo 接入 Notion](guides/amoo-notion/README.md)　`Amoo` `开发实战`
- [Neo 应用兼容教程](https://github.com/JiayuStudio/stepx-neo-gbox-guide)　`软件开发` `新手入门`
- [DeepSeek API 选修](guides/deepseek-api/README.md)　`开发实战`

## 阶跃星辰产品研究

整理 Amoo、Step Studio 与相关产品资料，保留来源和核查日期。

- [JIAYU CodeVerify · Step Code 交付前自检](guides/step-code-codeverify/README.md)　`Step Code` `软件开发` `开发实战`
- [Amoo 能力研究](guides/amoo-capabilities/README.md)　`Amoo` `产品资料`
- [Amoo 使用资料](library/amoo/README.md)　`Amoo` `产品资料`
- [Step Studio 官方知识库](official/step-studio-knowledge/README.md)　`产品资料` `Step Studio 程序开发`
- [官方产品信息](sections/official-updates.md)　`产品资料`

2026-11-17 更新连接器课程，共 43 项、40 门练习和 3 项暂缓。与旧目录相比新增 9 项、删除 0 项，课程提供开发步骤和验收方法。

社区分享与 StepX Neo Studio（Step工作台）已下架。

[全部课程与资料](sections/learning-index.md) · [历史课程](sections/archive.md) · [更新记录](CHANGELOG.md)

维护 JIAYU STUDIO
