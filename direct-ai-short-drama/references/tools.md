# 本地检查命令

Python 3.10 或更新版，仅用标准库。媒体检查还需 FFmpeg、ffprobe，FFmpeg 需支持 `ebur128`。放入 PATH 或用 `FFMPEG_EXE`、`FFPROBE_EXE` 指向可执行文件。以下 PowerShell 在**项目的新版目录**执行，先将 `$skill` 指向当前技能目录。其他系统换为自己的路径。脚本不发单、查余额或渲染视频。

```powershell
$skill = Join-Path $HOME '.codex\skills\direct-ai-short-drama'
python -B "$skill\scripts\slate.py" "$skill\references\example.json"
python -B "$skill\scripts\slate.py" .\plan.json --out .\review-01
python -B "$skill\scripts\listen.py" --part .\before.mp4 1.2 3.8 --part .\after.mp4 1.2 3.8 --gap 0.42 --out .\AB.wav
python -B "$skill\scripts\filmcheck.py" .\film.mp4 --srt .\film.srt --timeline .\timeline.json --fps 24 --size 1280x720 --frames 168 --out .\qa.json
```

命令相互独立，按实际文件、时间窗、帧数与交付规格改写。输出必须用新文件或新目录。退出码 `0` 表示本次检查项通过，`1` 表示有待审事项，`2` 表示输入或执行失败。脚本不判断真实授权、表演和素材权利。按 UTF-8 读取输出。示例故意留空实际服务和首帧，首次运行应出现 `resolve`。

## 表演与试映

[表演实操](acting.md)说明如何用 `screen` 和 `screen-mark` 复盘原片、对照候选、复看交付，用 `rehearse` 和 `use-play` 选择单镜表演提示，以及如何保留候选。只有单独的下单操作会发送生成请求。

## slate.py　拍前、续拍和对账

预排和表演字段见 [对白导演](dialogue.md)。`review.json` 保留草稿 draft 和实际正文 send_prompt。编号 txt 对应实际正文，按 UTF-8 精确写入，不额外添加换行。核对 prompt_sha256。对白未解决项进 hold，预估依据和参考提示见 dialogue.timing.alerts。

1. 从 [示例计划](example.json) 在项目中新建 `plan.json`。按实际素材改写全部内容。路径相对计划文件，使用斜杠或转义反斜杠。首次可只写故事、分镜与对白。`--out` 额外生成编号提示草稿和 `review.json`。有待审项时草稿仍可读，不直接提交。
2. 加入已核对的非敏感 `route` 别名、`model`、`resolution`。`ratio` 为输出比例，如 `16:9`。`look`、`sound` 为全局提示，镜头自己的 `sound` 可覆盖。`balance` 为人工记录的 `unknown`、`sufficient` 或 `insufficient`。只有已证实按秒美元计价才填 `usd_per_second`，其余另算。
3. 给每个新图生镜头填 `image`，运行得到 `image_sha256`。打开实际图像，核对内容和比例，再将核看结果写入 `checked`，认可该版本后填 `approved_sha256`。不要自动批准。换图后重复。比例差大于 1% 会提示复核，这是本地检查阈值。
4. 依据实际回片维护 `orders`，每次尝试原地更新一条。每次接戏或补拍前重跑。`reuse` 表示哈希与已记录的视频一致，`candidate` 是待最终检查的草稿，`resolve` 需要处理列出的原因。即使有可用镜头也先看全局 `freeze` 和未知实扣。

比较不同时长的演出或剪辑时，用 [原速对照](dialogue.md) 中的 `compare-takes`。它也支持无声画面和单独录音。

### 计划字段

| 位置 | 内容 |
|---|---|
| 顶层 | `title`、`ratio`、按依赖排序的 `shots`。有角色时 `cast` 用角色名对应身份、站位与声线。镜号和本地回单号使用 1 至 48 位英文、数字、下划线、连字符，首位是字母或数字 |
| 新镜头 | `id`、`mode`、`seconds`、`camera`、`start`、`action`、`end`。`first_frame` 用一幅场景图。明确文生视频用 `text` 且不传图。复杂模式按实际服务另审 |
| 表演 | `people` 只列出镜者。无台词可略 `lines`。保留 `who`、`say`，`cue` 和 `reaction` 按需填写。未出镜的声源也要在 `cast` 登记并写 `"off": true`。`rehearsal_s` 是试读耗时。`post` 单列后期，`options` 可存影响去重的非敏感参数 |
| 直接复用 | `{"id":"S01","mode":"reuse","file":"raw/S01.mp4","sha256":"实际视频摘要"}`。填入本机视频的真实 SHA-256。另有已验收回单时选回单素材，多条用 `use_attempt` 选定 |
| 接戏 | 用 `after` 建立依赖。`anchor` 从上游取动作，生成新首帧后 `approve --frame` 写入 `from_take_sha256` 和 `handoff`。下游图另有独立摘要。旧版手填的接帧记录不可授权新订单，见[首帧生成](visual.md) |
| 历史订单 | `attempt` 本地唯一编号、`shot` 镜号、`state`、`fingerprint` 下单当时的计划指纹和已知实扣 `usd`。另存真实请求指纹与正式查询号。未结算省略金额。已验收加 `file` 和 `sha256` |

`pending` 查已受理原单。`unknown` 先确认是否受理。`retrieved` 等待验片。`accepted` 已认可。`failed`、`rejected` 分别记录服务失败与主动淘汰。`unrelated` 为返回无关内容，只有确实查清才写 `"reconciled": true`。重拍在镜头里用 `change` 解释实质改动。缺历史指纹用保存的原请求重建，无法核实则保留疑点。不能靠改编号绕过去重。

`settled_known` 累计给过金额的所有尝试。`unsettled_or_unreported`、`other_order_ids` 分列未知金额和已不在当前剪辑内的回单。`candidate_estimate` 只估候选新增镜头，未填单价则为空。它没有包含待审、待接戏和潜在重试，不能当成全片预算。

## listen.py　跨镜或前后试听

重复写 `--part 文件 起秒 止秒`，每段最多 120 秒。优先选默认主音轨，未标默认时取第一条声音轨。按活跃区间能量近似调平，首尾短淡化。输出经过完整解码校验的 24 kHz 单声道 WAV 和每段偏移、增益。会话附件走[会话试听](dialogue.md#会话试听)。判断响度、底噪和词尾时务必回听未经淡化的原声。

## filmcheck.py　成片与保画面核验

只传成片也可检查。默认主视频与主音轨，排除封面流，按需加 `--allow-silent`。`--fps` 可写 `30000/1001`。`--same-picture before.mp4` 要求不同的基准文件，比较编码参数、可用的配置摘要、每个视频包内容和时间戳。重新编码或改动时基可能不通过，不能据此断定肉眼可见差异。

`--timeline` 用恒帧率成片主轨，连续覆盖全片，零起点、出点不含。支持带 `起始帧,出点帧` 的 UTF-8 CSV。若用 JSON，可按下例同时提供事件和台词。

```json
{"rate":24,"frames":72,"cuts":[{"start":0,"stop":48},{"start":48,"stop":72}],"events":[["抬眼",27]],"dialogue":[[6,30,"放了几勺？","妈妈"]]}
```

`--srt` 检查文字、时间码、重叠与片尾。有 JSON 台词才逐条对照 SRT 文本和时间，容差 1 毫秒，忽略空白。事件只查帧号范围。报告中的响度、真峰值、头尾偏差和帧数不能证明嘴形、硬字幕或音效已经对齐。

## 独立配音版

有对白的剪辑按[配音与复听](tts.md)使用 tts，或给 edit 传 --tts-version 同时出原版和配音版。默认预排不收费，实际送出须在当前授权内。
