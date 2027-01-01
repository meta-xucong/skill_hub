# 安装并验收短剧工作流

**完整制作需要安装 Remotion 技能及其渲染环境、OpenMontage Studio 及其 MCP 连接、Grok 提示词编译器和下表中的系统工具。** 复制技能目录只完成第一步。只试分镜可先用 Python 跑离线示例，其他局部任务按需检查。

## 把这一段交给接手的 AI

> 请把 https://github.com/meta-xucong/skill_hub 里 direct-ai-short-drama 的完整制作环境装到当前主机和我正在用的 AI。先读 direct-ai-short-drama/references/install.md，再按这份指南实际检查、补装、配置和复测。装好配套 Grok 编译器、Remotion 技能和运行环境、OpenMontage Studio 和连接、媒体工具与本地听写，接好我已有授权的生图和视频入口。复用已验证的版本，不覆盖我的项目和配置。遇到登录、系统授权或需要我在安全设置里填凭据时，只告诉我必须亲自做的步骤，继续其他工作。不要下单、上传素材、充值或发布。换一个干净会话核对可发现性，按能力报告实测结果、路径、缺项和恢复方法。

要生成独立角色配音，接手 AI 还需检查 NumPy、FFmpeg、ffprobe、百炼北京地域的 DASHSCOPE_API_KEY 和对应业务空间。升级时保留技能目录外的[角色档案](series.md)、本机定声回执、原图和听样，配套安装 Grok 编译器 2.6.0。用隔离工程验证 `init --series-from`、`status` 及有相应素材时的 `image` 输入和 `tts` 离线预排，检查出镜参考、音源模型和有效路径。真实项目不用为验证重新下单。按[独立配音](tts.md)检查发送前的参数和估价。鉴权与真实合成分开说明，安装和自检本身不发送台词。

## 接手 AI 的执行顺序

先在用户选定的工具目录工作。已有仓库先看本地改动，另取一份干净副本验证升级。确认受信来源、操作系统、架构、磁盘空间和执行权限。优先用现有、兼容且实际通过的依赖，缺项在授权范围内直接装。遇到只读环境或权限不足，记录具体原因，继续其余检查。不要把依赖装进影片目录。

### 1. 准备基础程序

| 组件 | AI 负责的操作与验收 |
|---|---|
| Git 或仓库压缩包 | 从上方仓库获取同一版本的两个技能目录，保留相邻结构。检查本地脚本来源。 |
| Python 3.10+ 和 pip | 推荐 64 位 Python 3.12。用同一个解释器运行 `python --version` 和 `python -m pip --version`。没有 pip 可用 `python -m ensurepip --upgrade` 或系统的 python3-pip 包。需要时在工具目录新建 venv，后续始终使用其解释器。 |
| Node.js LTS、npm、npx | 逐一查版本。Windows 可用 `npm.cmd` 和 `npx.cmd`，无需放宽 PowerShell 执行策略。 |
| FFmpeg 和 ffprobe | 安装包含两者的同版套件。分别验证 `-version`，加入 AI 能看到的 PATH 或为它配置 `FFMPEG_EXE`、`FFPROBE_EXE` 绝对路径。实测 H.264、AAC、PCM、EBU R128。 |
| 中文字体 | 检查微软雅黑或 Noto Sans SC 等简体中文字体，缺失时从可信来源补装。重启渲染进程后做字幕试渲。 |

Windows 可先用 `winget show --id 包名 --exact` 核对发布者，缺哪项就用 `winget install --id 包名 --exact` 装哪项。候选为 `Python.Python.3.12`、`OpenJS.NodeJS.LTS`、`Gyan.FFmpeg`、`Git.Git`。缺 winget 时走 [Python](https://www.python.org/downloads/)、[Node.js](https://nodejs.org/en/download)、[FFmpeg](https://ffmpeg.org/download.html)、[Git](https://git-scm.com/downloads) 官方入口。macOS 可用受信的 Homebrew 安装 `python@3.12`、`node`、`ffmpeg`、`git`。Linux 可运行本地环节，先确认有受支持的 Studio 宿主和可用连接再承诺完整制作。安装后用新进程验证工具路径。

### 2. 安装两个技能和本地运行环境

在仓库根目录执行以下命令。尚无仓库时先用 `git clone https://github.com/meta-xucong/skill_hub.git`，进入 `skill_hub`。下文的 `python` 替换为上一步验证的解释器。

```shell
python -B direct-ai-short-drama/scripts/install_codex.py --full --asr
```

- Codex 默认安装到 `$CODEX_HOME/skills` 或 `~/.codex/skills`，并将仓库元数据转成 Codex 格式。用 `--skills-dir` 可指定会被目标 AI 实际扫描的技能父目录。先检查同目录或已有可用的 Grok 编译器，缺失时从仓库相邻目录安装。复用已有技能时核对版本和本地修改。
- 本地依赖按需装入 `~/.local/share/direct-ai-short-drama/runtime` 下对应 Python 版本的私有目录。Remotion 使用同级 `motion` 目录及仓库锁文件，准备配套 [浏览器](https://www.remotion.dev/docs/cli/browser/ensure)。只在新的临时目录执行 `npm ci --ignore-scripts`。现有不兼容目录会保留，选新的独立路径再运行。
- `--asr` 补齐 sherpa-onnx 和 [SenseVoice 模型](https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-2024-07-17/tree/main)，模型约 239 MB，按大小与 SHA-256 校验。已有可信模型用 `--model 目录`，内含 int8 ONNX 和 `tokens.txt`。只需手工听写可省略 `--asr`，报告中说明未测转写。
- 必要时给 AI 启动环境保留 `DRAMA_RUNTIME`、`DRAMA_MOTION_DIR`、`DRAMA_COMPILER` 的绝对路径。它们分别指向 Python 包根目录、可信渲染目录和编译器技能根目录。`--motion`、`--compiler` 仅当次有效。默认路径可用就不另写全局设置。设置非默认解释器、模型或命令路径时，记到该宿主本地启动配置，换会话验证。
- 已通过技能管理器装好主技能的 AI，先补齐同仓库的编译器，进入已装的主技能目录执行 `python -B scripts/setup_drama.py --apply --asr`。非 Codex 宿主按自身规则注册两个技能，再运行同一脚本。请勿把仓库里能运行的脚本误当成新会话已能发现的技能。

### 3. 配置目标 AI 的技能和连接

**Remotion** 先检查目标 AI 的技能清单并实际读取 `remotion-best-practices` 或对应官方技能。若缺失，按 [Remotion 官方技能指南](https://www.remotion.dev/docs/agents/skills) 执行 `npx skills add remotion-dev/skills`，选当前宿主和用户所需范围，检查安装来源与目标。已通过官方插件提供时无需重复安装。另用第 2 步的锁定 CLI 和浏览器实渲，两个结果都要记录。

**OpenMontage** 按 [Studio 官方安装指南](https://www.openmontage.video/guides/set-up-openmontage-studio/) 检查平台，缺少桌面端就从[官网](https://www.openmontage.video/)获取适配安装包并完成安装。启动后请用户完成自己的登录和授权。外部 AI 选择 `Use my own agent` 和目标宿主，按当前应用给出的连接说明配置 MCP。保留其他连接，勿假定固定端口或复制别人的令牌。与用户核对制作目录和访问范围，由用户确认 `Allow Access`、`Finish setup`。保持 Studio 运行，重新加载宿主。需要人工操作时说明到哪个界面点什么，回来继续验收。

在能访问当前工具表的 AI 宿主里读取并运行 [host_probe.js](../scripts/host_probe.js) 的函数。调用示例为 `await installationProbe(tools)`。普通终端只装了 Node 无法代替宿主联查。其他宿主按实际工具名完成等价操作。

1. 顺序读取 `studio:bootstrap` 和 `studio:orchestration`，查 `setup_guide` 的登录、连接、权限和制作目录。
2. 只读 `production list`，核对 `workspace`、`jobs`、`production_input` 可见，读取 `skill:production.script` 和 `skill:production.scene-plan`。不为安装创建制作或发起生成。只保留检查结果，不转存账户、制作列表或连接凭据。
3. `openmontage=ready` 表示上述项目通过。`missing` 的每项都要处理后重检。`builtinImageVisible` 只表示当前宿主能看见内置生图工具。

**图像和视频** 用宿主已授权的内置生图工具或用户选定的官方 API。明确指定 GPT Image 2 时核对实际模型。若走 API，在同一 Python 环境安装 `openai` SDK，确认官方 imagegen 技能的 `scripts/image_gen.py` 可用，必要时用 `--image-tool` 指定。Grok 直连使用 Wokey 消费端。只核对安全设置中 `OPENAI_API_KEY` 或 `WOKEY_API_KEY` 的绑定状态，缺失由用户在本机填入。不要索取明文、查聊天记录或打印环境变量。其他服务按用户选择核实接口与权限。

### 4. 换会话复测和交付

重新打开目标 AI，确认两个短剧技能和 Remotion 技能都能被发现。进入已安装的主技能目录，复测本地环境并在同一宿主重跑连接检查。

```shell
python -B scripts/setup_drama.py --asr
```

不加 `--apply` 不主动安装包、下载模型或发起生成。根据结果检查编译器离线编译、媒体解码、220 Hz 音高、听写和真实中文短片渲染。`blocked` 列出失败项，退出码 2。修复具体依赖后再运行。`scope=local-installation` 的 `pass` 只涵盖本地，`host=pending` 由宿主另行验证。生成服务仍需核实账户。

**向用户交代** 两个技能路径与版本、解释器和运行目录、中文声画实测、Remotion 技能、Studio 连接、图像与视频入口各自的结果，以及还需用户处理的具体障碍。仅在全部所需项有证据时报告完整可用。安装测试不消耗生成额度。真正开拍时按[开工检查](preflight.md)对当前项目执行 `init --full` 和宿主联查，获准后再做 `--live` 只读鉴权和报价余额核查，用 `--record` 保存本次结果。只在明确授权制作时生成。

### 升级和恢复

同版文件一致时可重跑 `--full` 补装。发现同名不同版，先在技能扫描目录之外备份原版，保留本地定制。在新的临时 `--skills-dir` 验证新版后，按授权切换目标宿主实际使用的目录，重启复测。失败恢复原版和原启动配置。不要删旧项目、重写既有 node_modules 或把凭据写进技能、日志和备份包。
