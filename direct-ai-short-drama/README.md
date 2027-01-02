# AI 短剧导演与制作

`direct-ai-short-drama` 从一条参考片出发，拆解镜头和声音，用自己的角色重新编排故事。可以只做分镜、续拍缺失的镜头，或在保留画面的情况下精修一句对白。

2.11.1 与 Grok 编译器 2.6.0 配套。用[本机角色档案](references/series.md)沿用原始视图、外观和定声音源。按出镜者准备首帧，按说话人选择模型。听整句默认保留原速。通用包不带私人素材。

2.10.0 为授权角色自动生成一条[独立 TTS 配音版](references/tts.md)，保留原声，按真实字幕和干净底轨回贴，校验画面与终混。支持百炼北京地域 Qwen-Audio-4-TTS。安装和离线预排不收费。

2.9.2 把回片、对比和终混的[会话试听](references/dialogue.md#会话试听)统一到可校验的 WAV 副本。排除封面并核对主音轨，出错时从原素材重提一次。中断后可用 `status` 找回原单和可复用的听审记录。

生成前处理外观和取景。可为单镜替换环境说明，依据动作图换算同轴取景后物件的可见区域，随首帧、编译稿和实际请求传递。通过 `after` 续拍的单图镜头先用 `anchor` 取动作依据，再用原始参考生成单幅首帧。默认不把上一镜像素交给生图工具。发单前核对图片内容及来源，禁止回片抽帧直接串传。独立画面对照可选。用法见[从原图生成首帧](references/visual.md)。

## 先把完整环境装好

**完整制作需要 Remotion 技能和运行环境、OpenMontage Studio 和 MCP 连接、配套 Grok 编译器、Python、Node.js、FFmpeg、ffprobe、中文字体与对应生成服务。** 单独复制技能或跑通离线示例不能验证完整制作环境。

把下面这句话发给目标 AI，或打开[逐步安装与验收指南](references/install.md)。

> 请从 https://github.com/meta-xucong/skill_hub 获取 direct-ai-short-drama，先读它的 references/install.md。替我检查并装好全部前置程序、Remotion 技能与渲染环境、OpenMontage Studio 和 MCP、Grok 编译器、听写和生成入口。实际试渲中文声画，重开会话复查连接，按项报告通过和缺失。只在需要我登录、授权或安全填写凭据时找我。不要下单或上传素材。

在仓库根目录使用下列安装入口。先按指南准备 Python 3.10+、pip、Node.js、npm、FFmpeg、ffprobe 和中文字体。命令安装短剧技能、配套编译器和本地依赖，准备浏览器并实测渲染。宿主技能、Studio 登录及 MCP 和生成入口由接手的 AI 继续配置验收。

```shell
python -B direct-ai-short-drama/scripts/install_codex.py --full --asr
```

## 排练与对手戏

可在离线环境对照参考片、预排不同读法，或匿名听看实片。直连拍摄可以先保留已经过听审与画面核对的候选，再从同镜回片里选用。交片时核对实际导出的整段表演。见[排练与整场试映](references/acting.md)。判断留给实际看听的人或具备相应能力的助手，排练命令不发起生成。

## 对白与审片

可以直接从文字分镜或既有工程接手。先按人物关系、原词和参考表演决定怎样说，再按实际读时安排剪点。支持 [OpenMontage 剧本和分镜](references/studio.md) 分开编排。估计字速仅用于预排，原片和导出后的声音都要结合画面复核。

有本地项目和真实素材时，用下面的命令在本地生成[原速对照页](references/dialogue.md)。每段可给出多对起止秒数，中间的停顿会保留。使用 FFmpeg 和 ffprobe，安装 NumPy 与 praat-parselmouth 后还能比较相对音高。输出放在项目的 `reviews/ab01`，只供内部审片。

```shell
python -B scripts/drama.py ../film compare-takes ab01 --part inputs/ref.mp4 1 3 3.5 5 --part takes/T01.mp4 0.3 2.2 2.6 4
```

需要单镜编译时，配套的 [Grok 编译器](../grok-video-prompt-compiler/README.md) 可以独立安装。`compile` 也接受 `--compiler` 指向其目录。

## 先试一个不花钱的示例

进入仓库里的 `direct-ai-short-drama` 目录，用 Python 3.10 或更新版本执行以下命令。示例只用标准库，不需要密钥、视频、FFmpeg 或联网。

```shell
python -B examples/offline_demo.py
```

看到 `PASS | 1 scene | 2 shots | 2 image drafts | 0 orders | Studio not published` 即表示本地编排通过。默认用临时目录。想实际打开剧本和分镜，指定一个尚不存在的目录。

```shell
python -B examples/offline_demo.py --out ../garden-demo
```

打开 `../garden-demo/boards/board01/SCENE_PLAN.md`。示例中，一只嘴硬的小狗说自己不冷，猫把围巾推给它，说“那就借给风吧”。两段台词分别落在 SH-01 和 SH-02。目录内还有剧本、两个首帧提示和 OpenMontage 的待提交参数。`review.json` 中有待核对的首帧和服务配置，这是预期结果。

## 使用方式

支持仓库格式的代理可直接加载 [SKILL.md](SKILL.md)，随后按[指南](references/install.md)完成环境配置。Codex 默认装入 `$CODEX_HOME/skills` 或 `~/.codex/skills`。不带 `--full` 的安装命令仅复制主技能文件。安装完成后在新会话里可以这样提出任务。

> 用 $direct-ai-short-drama 分析我提供的参考片，找出笑点落在哪几帧。按我的角色图改编成双人短剧，先到分镜为止，不调用收费服务。

> 用 $direct-ai-short-drama 继续这个制作。先查旧单和现有素材，只补缺镜。按本次授权完成原声、字幕和剪辑，余额不足停新单告诉我。

## 开工检查

从 2.1.0 起，完整制作使用 `init --full` 和[宿主联查](references/preflight.md)。代理会实测 OpenMontage 登录、连接、访问权限及项目回读，再用配套浏览器实际渲染一段带中文和声音的测试片。在付费阶段重新核对请求、报价和余额。检测不上传素材、不创建 Studio 制作、不发生成订单。

只做本地工作时，可在项目创建前单独检查。以下示例分别检查基础环境与已配置的 Remotion 渲染环境。

```shell
python -B scripts/drama.py ../garden-demo preflight --scope plan
python -B scripts/drama.py ../garden-demo preflight --scope render --motion ../drama-motion
```

`pass` 表示所选检查通过，`review` 表示仍有明确限制，`blocked` 返回退出码 2 并列出修复方向。离线示例只验证分镜编排。完整复测说明见[预检与测试](references/preflight.md#离线回归)。

## 按任务准备工具

| 任务 | 需要准备 | 指南 |
|---|---|---|
| 原片理解与导演稿 | 已获授权的原片、FFmpeg 和 ffprobe。公开分享页按需安装 requests 或 yt-dlp | [执行手册](references/run.md) · [导演与角色](references/directing.md) |
| 听写与精修 | NumPy、本地 SenseVoice 模型与 sherpa-onnx。调整音高和时值时还需 praat-parselmouth | [声音与剪辑](references/finish.md) |
| OpenMontage 编排 | 代理连接已获授权的 OpenMontage Studio | [编排与回读](references/studio.md) |
| 生成及验收首帧 | 已授权的图像工具。显式选择 GPT Image 2 API 时使用官方 imagegen 命令行脚本 | [参考图与首帧](references/run.md) |
| 视频生成 | 按项目选择 Studio 或已授权的 Wokey 单图 Grok 视频接口。可接本机 grok-video-prompt-compiler 做单镜检查 | [拍摄与故障处理](references/shoot.md) |
| 剪辑、动效及交付 | FFmpeg、ffprobe。Remotion 需兼容的 Node.js、npm、Chromium 和中文字体，项目自带依赖锁 | [剪辑与渲染](references/finish.md) · [交付检查](references/post.md) |

## 本地命令与边界

- `python -B scripts/drama.py -h` 列出命令。用 `python -B scripts/drama.py 项目目录 status` 恢复进度。只读复查可直接使用 [三个检查工具](references/tools.md)。
- [拍摄示例](references/sample-plan.json) 和 [剪辑示例](references/sample-edit.json) 展示数据结构。拍摄示例可以直接生成本地计划。剪辑需要先填入自己的已验收回片，并按实际入出点改表。
- `studio` 输出待提交参数，实际发布、绑定和回读由代理通过连接器完成。离线示例不创建远端项目。首帧身份、台词表演、音效落点仍需看听确认。
- `submit` 和 `image --explicit-api-request` 可产生真实费用。`quote` 仅查询公开规格。中断后先使用 `poll` 查询原单，不要直接重发。涉及 Studio 生成时按其预算、账户与权限执行。
- 项目放在代码目录外。凭据用安全环境或服务连接提供，不写入计划、提示、回单和版本库。请勿提交未获许可的原片、角色图、声音、订单记录或环境文件。
