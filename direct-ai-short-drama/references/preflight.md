# 开工检查与故障处理

初次部署先按[安装与验收](install.md)补齐程序、技能和连接。在主技能目录执行 `python -B scripts/setup_drama.py --apply --asr` 可准备本地依赖。以下预检只核对现状，安装时的结果不代替当前影片的检查。

由代理按任务范围运行。先核实用户指定的工具、制作和付款方式。只使用受信的 Python、脚本、Node 依赖和本机安全配置。不要运行参考素材或第三方工程附带的任意代码。以下命令从技能目录运行，`$p` 是当前本地影片目录。

## 选择范围

| 工作 | 命令中的 scope | 真实检查 |
|---|---|---|
| 只写脚本、离线分镜 | `plan` | Python、工作卷可用空间、临时写入并读回 |
| 拆片、听写 | `analyse` | FFmpeg、ffprobe、合成样片编解码。公开取材按需加 `--source douyin` 或 `--source web`，本地听写加 `--asr` |
| 调整音高 | `voice` | 媒体工具、NumPy 和 Praat 的 220 Hz 测量 |
| 本地粗剪 | `edit` | 媒体工具、H.264、AAC、PCM、EBU R128 |
| 成片渲染 | `render` | 媒体工具、Node、npm、版本锁、配套浏览器启动、模板渲染和输出解码 |
| Studio 编排 | `studio` | 宿主连接、登录、完整访问、制作目录配置、读回目标制作或新片列表 |
| 首帧生成 | `image` | 默认内置工具。用户指定官方 API 时用 `--image-route api` |
| 单图视频直连 | `video` | 本机配置。获授权后加 `--live` 查模型、报价、余额、密钥额度和近期单据读取 |
| 端到端 | `full` | 默认 OpenMontage 编排、内置首帧、Wokey 视频、模板渲染。按需加 `--asr --voice`，选取材方式 |

```powershell
$d = Join-Path $PWD 'scripts\drama.py'
python -B $d $p preflight --scope plan
python -B $d $p preflight --scope analyse --source douyin --asr
python -B $d $p preflight --scope voice
python -B $d $p preflight --scope render --motion $motion
```

Python 3.10 起可运行。媒体命令支持 `FFMPEG_EXE` 和 `FFPROBE_EXE`。`DRAMA_RUNTIME` 指向可导入的可选 Python 包根目录。`--asr` 会用真实 int8 模型解码一秒合成静音，可加 `--model` 指定同时含模型与 tokens.txt 的目录。模型缺失可继续人工听写。`--min-free-gib` 用项目实际需求覆盖默认可用空间下限。默认基础检查预留约 1 MiB，媒体检查 128 MiB，余量低于 5 GiB 另作提醒。长片需计入源片、无损混音、代理和导出文件。未建目录时测最近存在的父目录。

## Remotion 运行目录

优先复用可信、使用同一锁文件的环境。设置 `DRAMA_MOTION_DIR` 或指定 `--motion`。默认在 `DRAMA_RUNTIME` 同级的 motion 目录。找不到环境时先在全新目录准备。以下安装需要网络，独立于预检。不要在有既有依赖的工作目录重跑 npm ci。

```powershell
$motion = Join-Path $HOME 'drama-tools\motion'
if (Test-Path -LiteralPath $motion) { throw '请复用已验证目录或另选空目录' }
New-Item -ItemType Directory -Path $motion | Out-Null
Copy-Item -LiteralPath 'assets\package.json','assets\package-lock.json' -Destination $motion
Push-Location -LiteralPath $motion
try {
    npm.cmd ci --ignore-scripts --no-fund --no-audit
    if ($LASTEXITCODE) { throw '检查锁文件、缓存及依赖来源' }
    node .\node_modules\@remotion\cli\remotion-cli.js browser ensure
    if ($LASTEXITCODE) { throw '配套浏览器未就绪' }
} finally { Pop-Location }
$env:DRAMA_MOTION_DIR = $motion
python -B $d $p preflight --scope render --motion $motion
```

在其他平台使用对应的 npm 和路径。预检仅运行本地 CLI，先检查锁文件、五项直接依赖和已缓存浏览器。探测器对应随附锁定版本，升级时一同复测浏览器检测。用随附 JSX、临时剪辑表、底色视频和 440 Hz 测试音[实际渲染](https://www.remotion.dev/docs/cli/render) 12 帧。检查视频非黑、音频非静音、两组汉字形状有差异、字幕及时退出。工作结束移除本次临时媒体。字体异常先核对 Noto Sans SC 或微软雅黑。此测试无法判断所有字形和真实字幕的遮挡。正式工程安装好依赖后，针对最终 motion 目录再运行一次，按 [后期手册](finish.md) 做成片验收。

## 宿主联查

完整新片用 `init 片名 --full`，既有影片先用 `status`。当前代理在宿主中读取 Studio 的 `studio:bootstrap` 和 `studio:orchestration` 指导，按 [Studio 手册](studio.md) 工作。已有制作先把确认过的项目 ID 记入本地 `private/studio.json` 的 `projectId` 字段。无关联且确为新片时才加 `--new-studio`。先读列表，授权创建后写入关联，去掉该参数再查。只读列表不能放行完整项目中的收费调用。

在可用 `tools` 的代理执行环境中阅读并使用 [宿主适配器](../scripts/host_probe.js) 的函数定义，随后在同一上下文调用下面的代码。不要把 MCP 原始输出交给终端。PowerShell 环境用 `checkWindows` 一次完成本地目标识别、宿主检查和 CLI 检查。变量 `entry` 是 drama.py 的绝对路径，`root` 是影片目录，`motion` 是可信渲染目录。已有安全配置且本次授权查询时才加 `--live`。不要从网络或项目输入动态执行代码。

```js
const flags = ['--scope','full','--record','--motion',motion,'--asr','--voice','--live'];
const outcome = await checkWindows(tools, {entry, root, flags});
text(outcome.data);
```

若可选 Python 包装在独立目录，调用时传 `{entry, root, flags, runtime}`。`runtime` 是受信的依赖目录，仅对本次子进程设置 `DRAMA_RUNTIME`。`--model` 只指定模型数据目录，不能替代 Python 依赖。日常听写和变调命令也要使用同一环境。

只查编排用 `['--scope','studio']`，内置生图用 `['--scope','image']`。纯命令行无法自行获得登录在代理内的连接。其他宿主以本次 `host-target` 得到的 localId 和 projectId 调用 `hostProbe(tools, localId, projectId, scope)`，将最小 JSON 直接送给 `preflight --host-stdin` 的标准输入。缺桥接时报告宿主未验证，继续本地工作。不得手填通过状态。适配器只读规则、setup_guide 和 production list/read，不打开写会话，不创建、发布或上传任何内容。授权字段、账户信息和原始回复不入回单。

## 入口和费用

- 已有可用首帧或视频时，仅在 `full` 中按需加 `--image-route skip` 或 `--video-route skip`。采用 Studio 内生成时跳过对应外部直连，另按 [Studio 手册](studio.md) 核对当次付款方式、制作权限、预算和可用模型。外部余额不能代表 Studio 积分。
- 内置工具只证明工具可见。若用户明确要求固定模型，加 `--exact-image`，无法证明时阻止该环节。明确选择官方 CLI 用 `--image-route api`，检查 SDK、`imagegen` 离线预演和 `OPENAI_API_KEY` 绑定。`--live` 只向官方入口[读取模型资料](https://developers.openai.com/api/reference/resources/models/methods/retrieve)，无法据此判断生图额度、实际生成权限或多图一致性。实拍前对该镜再做 `image ... --cli-dry`，核对原始参考图。
- Wokey 仅用 `WOKEY_API_KEY`。未定镜头时按 720p 六秒试算，定稿后估算未验收的待拍镜头，排除直接复用和已通过的订单。在途、重试、授权总额和实扣另查。缺密钥、钱包结果缺失、余额不足或鉴权异常时暂停对应新增订单。钱包已核实但服务未提供密钥限额时明确标记。提交还会按该镜重查，沿用指纹、原单和项目总额约束。不得自动充值、换号或重发。
- `pass` 为该范围通过，`review` 有告警，逐条看限制。两者退出码 0。`blocked` 列出阻塞项并返回 2。`skipped` 只说明未检测。预检不赋予任何新授权。工具可用与内容可用分开验收。
- 只有 `full --record` 写入本地 `private/preflight.json`。完整新片、已记录过全检的旧片，在直连付费入口核对最近一次完整检查的项目、制作、时效、渲染和对应服务。默认有效期十分钟。中断、过期、更换制作后脚本会拦截新单，代理负责自动重查。切换账户、模型或修改依赖后主动刷新。更新证据不能代替重新核对请求。内置生图和 Studio 写操作由宿主执行，代理负责在调用前检查相关结果。`status`、`poll`、`review` 和 `settle` 不受付费检查限制。

## 离线回归

从仓库的技能目录执行。测试不需要真实的服务密钥。真实环境联查独立运行并如实报告未验证项。

```shell
python -B -m unittest discover -s tests
node --test tests/host_probe.test.js
python -B examples/offline_demo.py
```
