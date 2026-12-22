# 怎么把 CodeVerify 分发给 Step Code 用户

研究所可以在自己的 Git 仓库提供插件市场。用户主动添加后，就能从这个来源找到 CodeVerify。默认的「Step Code 市场」由官方管理，能否收录第三方插件、通过什么渠道提交，仍需官方确认。

![研究所市场、直接导入、申请官方收录三条路径](diagrams/distribution.png)

[查看分发路径矢量原图](diagrams/distribution.svg)

## 研究所维护者要放哪些文件

仓库根目录的 `.step-plugin/marketplace.json` 是目录索引。`source` 从仓库根目录算起，指向包含 `step.plugin.json` 的插件目录。索引使用的插件名要和插件清单里的 `id` 一致。显示名称可以用中文。

~~~text
stepx-neo-lab/
├── .step-plugin/
│   └── marketplace.json
└── guides/step-code-codeverify/codeverify-stepcode/
    ├── step.plugin.json
    ├── skills/codeverify-lab/SKILL.md
    ├── start.sh
    ├── prepare.py
    └── portable.py  …
~~~

`marketplace.json` 的内容如下。

~~~json
{
  "name": "stepx-neo-lab",
  "description": "StepX Neo 研究所 · JIAYU STUDIO 社区插件",
  "plugins": [
    {
      "name": "codeverify-lab",
      "description": "JIAYU CodeVerify · 按原始要求只读检查本地交付文件。macOS，使用前需用 Python 3.11+ 运行 prepare.py 授权项目。",
      "source": "./guides/step-code-codeverify/codeverify-stepcode"
    }
  ]
}
~~~

维护新版本时，先比对插件清单的版本、源码和导入包，运行测试，更新发布说明与校验值。将清单和源码放在同一版仓库中。`/plugin marketplace update stepx-neo-lab` 刷新来源索引，已安装版本需要再用 `/plugin list` 核对。

## 用户怎样添加研究所市场

**可用前提**　研究所主分支已包含上述清单和插件目录。以下为发布后的预定步骤，测试记录仅覆盖本地来源。远程仓库尚未完成端到端验证。请先确认仓库所属账号和代码可信。

1. 先按[安装说明](INSTALL.md)准备专用项目和 Python 环境。使用市场路径时跳过手工导入 ZIP。
2. 在支持插件命令的 Step Code 会话中，逐行输入以下指令。第一条添加的是仓库。第二条查来源，第三条浏览插件。如进入浏览菜单，退出菜单后再输入安装指令。

~~~text
/plugin marketplace add JiayuStudio/stepx-neo-lab
/plugin marketplace list
/plugin browse
/plugin install codeverify-lab@stepx-neo-lab
/plugin list
~~~

3. 核对 `JIAYU CodeVerify · 验收实验室` 及版本，重启 Step Code。打开授权的项目，用 `/mcp` 查看服务，在新会话中确认实际工具调用。检查本轮有没有文件、条件和结果三项证据。
4. 若连接失败，先检查本机是否已跑过 `prepare.py`，再检查授权的项目和当前工作目录。安装记录只能说明文件已复制。服务仍要依赖本地 Python 环境。

## 直接导入 ZIP

不添加市场也可以使用[完整套件](INSTALL.md)。解压外层，在「插件」里导入内层 ZIP。首次准备和验证步骤与上面相同。两种安装方式选一种，避免重复启用。移除插件后重启 Step Code，撤销项目权限见[授权说明](INSTALL.md)。

## 官方市场的收录渠道

截至 2026-12-22，[官方插件说明](https://platform.stepfun.com/docs/zh/step-code/customization/plugins)列出了管理、安装与更新来源的命令。[官方仓库的内置清单](https://github.com/stepfun-ai/Step-Code/blob/main/plugins/.step-plugin/marketplace.json)描述的是随客户端分发的插件。[项目贡献说明](https://github.com/stepfun-ai/Step-Code/blob/main/CONTRIBUTING.md)限制直接提交流程。在查到的公开材料中尚未找到向默认市场自助投稿的流程。

建议通过客户端反馈或官方社区询问是否接收第三方插件、材料提交位置、是否支持依赖本地 Python、Shell 和 stdio MCP 的插件。可提前准备源码、授权范围、依赖、安装与撤销说明、测试证据和许可信息。这份准备建议没有经过官方审核。

## 已验证到哪一步

| 范围 | 结果 |
| --- | --- |
| 本地目录来源 | 隔离环境下，应用随附 CLI 1.0.6 和独立 CLI 0.1.8 均完成添加来源、安装和列出版本。两份安装的 19 个文件与候选源码逐项比对一致 |
| 本地 Git 来源 | 用临时 Git 仓库验证克隆和枚举，能够列出 `codeverify-lab`。没有连接 GitHub |
| 工具调用 | 安装实验未启动插件。独立的 [Step 5 实测](TESTS.md)记录了导入包的调用和结果 |
| 仍待验证 | 从公开 GitHub 仓库添加并安装、从该安装启动服务、官方市场收录 |

[官方 MCP 文档](https://platform.stepfun.com/docs/zh/step-code/customization/mcp)　·　[插件总览](README.md)
