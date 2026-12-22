# 第一次安装

准备好 macOS、支持插件的 Step Code，以及 Python 3.11 或以上版本。两种安装方式都要先在本机准备环境并授权。使用[研究所市场](MARKETPLACE.md)或导入内层 ZIP，任选其一。

1. **先解压外层套件。** 下载的 JIAYU-CodeVerify-StepCode-0.5.1-rc.4.zip 是整套资料。若采用本地导入，保留里面的 codeverify-lab-0.5.1-rc.4.zip 为压缩状态。
2. **准备测试项目。** 在访达中打开解压后的目录，在名为 codeverify-stepcode 的文件夹上点右键，选择在文件夹位置打开新终端。在终端执行以下命令。它会创建一个新的测试目录，目录已存在时会停下，避免覆盖原文件。

~~~sh
mkdir -m 700 "$HOME/Documents/CodeVerify-Demo" &&
python3 -IB prepare.py --project "$HOME/Documents/CodeVerify-Demo"
~~~

3. **选一种安装方式。** 看到授权目录的提示后，在 Step Code 的「插件」页面导入内层 ZIP，或按[市场说明](MARKETPLACE.md)添加研究所来源并安装。已有同类插件时先核对插件 ID 和版本，本版 ID 为 `codeverify-lab`。不同 ID 可以并存，请只启用需要的那一个，避免同一文件被重复检查。
4. **重启并验证。** 重启 Step Code，在刚才创建的「文稿 → CodeVerify-Demo」打开新会话。用 `/mcp` 确认服务已连接。让 Agent 调用 `verify_capabilities` 查看授权范围，`approved_scope` 应为 `project`。真正检查后，还要在对话中核对 `verify_check` 使用的文件和返回状态。

**可选复测**　用访达把套件根目录的 sessions.csv 复制到新建的空项目，保留已有文件。把 [TESTS.md](TESTS.md) 中第一组提示词完整发给 Step 5。查看它是否实际检查 bill.json，且 `details.check` 为 `time_billing`。每次生成的文件和触发情况都可能不同。

## 日常使用

助手会根据任务判断是否调用工具。要确认这次生效，找检查记录里的文件名和核对结果。只看到插件开关亮着，仍然不能说明这一次用过了。若你改了文件，旧结果也不再代表当前文件。

- **通过** 表示本次列出的条件符合要求。
- **发现问题** 会说明哪里有差异，改完应复查。
- **待复核** 表示还有条件没确认，例如尚未试装，或搜索关卡时达到上限。
- **未覆盖** 表示当前工具不能对这项要求下结论。

## 换项目和停用

首次准备会在个人主目录下建立 CodeVerify-Lab 独立环境，可能需要联网安装依赖。以后换项目时，回到同一个源码文件夹执行授权命令。把下方路径换成个人主目录内已存在的专用项目子目录，随后重新打开同一目录，开新会话。一次只授权一个项目，包含目录中已有的受支持文件。

~~~sh
python3 -IB prepare.py --project "$HOME/Documents/我的测试项目"
~~~

撤销项目授权时执行下方命令。旧连接会停止受理，新连接退回到 CodeVerify-Lab/inbox。要完全停用，请在 Step Code 中关闭或移除插件并重启 Step Code。

~~~sh
python3 -IB prepare.py --revoke
~~~

准备脚本最后会提示运行 pack.py。套件已含打包好的插件，常规安装可以跳过这一步。自行修改源码、重新打包或查看自动测试时，请读 [开发说明](codeverify-stepcode/README.md)。
