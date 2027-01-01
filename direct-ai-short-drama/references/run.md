# 执行手册 · 从委托到验收回片

首次使用先完成[安装与验收](install.md)。续拍时 `frame` 默认保留原画幅。若经核看需要等比居中裁切，可加 `--fit 宽x高`，例如竖屏项目用 `--fit 720x1280`，详见[拍摄与回单](shoot.md)。

命令由代理执行。以下是 PowerShell 实例，替换本片的真实项目路径、输入和版本。单纯审片不进入生产。Python 3.12、FFmpeg、ffprobe、Node 与本机可用的媒体连接各自独立。运行 `python -B $d -h` 看入口，运行 `python -B $d $p 子命令 -h` 查参数。脚本不会自动替你发 Studio 请求或填写审美结论。

```powershell
$skill = Join-Path $HOME '.codex\skills\direct-ai-short-drama'
$d = Join-Path $skill 'scripts\drama.py'
$p = Join-Path $HOME 'drama-projects\garden-01'
python -B $d $p init '风里的红围巾' --ratio 16:9 --full
python -B $d $p status
```

已有项目只运行 `status`。先读项目真实状态、原单、最新审阅、交付校验表和 Studio 当前版。状态摘要只是定位线索。旧工程没有 project.json 时，新建独立工作目录，记录原件路径和摘要，将需要的原片、角色参考和可用回片复制进项目。不给旧素材虚构订单。新项目的 plan.json、调色稿和剪辑表每轮改前另存版本。只有同时在做另一个片子才另开项目。

进入制作前由代理运行 [项目预检](preflight.md)。已有项目跳过初始化，完整流程用 `--record` 接入检查。首次建片先测试列表，创建后把实际 projectId 关联到本地，再实测原制作读取。没有开拍授权时跳过收费服务查询，继续已授权的本地工作。只写分镜或跑离线示例可用普通 `init`。

## 1　原片、声音和倒推

```powershell
python -B $d $p import $source ref01
python -B $d $p analyse inputs/ref01/original.mp4 a01 --asr
python -B $d $p analyse inputs/ref01/original.mp4 a02 --cuts "$p\analysis\a01\reviewed.json"
python -B $d $p reverse a02 "$p\analysis\a02\director.csv"
```

- `$source` 传原件路径或获准获取的完整 HTTPS 地址，使用 import 实际返回的文件名。抖音短链读取公开移动分享页，按作品 ID 匹配播放文件。其他公开链接用 yt-dlp。无法取得时检查用户已有授权文件、平台正常下载或连接器，仍缺原件才询问。只分析能证实的区间，不把页面简介当实片。没有访问权限时不绕过限制。
- `analyse` 全量解码，保存 `pts.json`、`speech.wav`、`cuts.json`、`page-*.jpg`、页格索引和 `director.csv`。把 `evidence.json` 与页面时长、音轨头尾、最后动作和平台尾页比对。机器阈值默认 0.18，可调 `--threshold`。每页从左向右、从上到下，打开对应图片。帧页不能替代全片。按需用视频理解工具，另用原速播放或听取导出的声音，逐段确认主角、声源、画面变化和口型。只得到抽样时说明范围。
- `--asr` 使用本地 SenseVoice 给出粗略时间窗。缺模型时可先去掉该选项，使用其他授权转写，或用 `asr analysis/a01/speech.wav analysis/a01/transcript.json` 补跑。逐字听校，尤其核对人名、数字、异读和抢话，分离设备声、拟音、画外音。若音视频起点不同按报告校正。不要把转写窗口当作字幕。
- `reviewed.json` 是核看后按从零开始的帧号写的递增数组，首项 0、末项为总帧数。快速切、亮闪和叠化逐帧检查。可通过 `frame 输入视频 帧号 analysis/某帧.png` 精确抽帧。校正后在新版本分析。按 [导演指南](directing.md) 填每一行，无法判断写明原因。`reverse` 检查所有入出点和必填字段，写 `reverse.md`。
- 在同一目录撰写 `interpretation.md`。分段列起承转合和时间证据，画出“目标、阻力、误会、揭晓、回扣”的节奏。写出机位、反打、留白、重音、剪切或音乐如何改变情绪。另建对照表 `参考镜号 → 叙事功能 → 新人物怎么演 → 新镜号 → 改动原因`。没有出现的环节无需套用。动机属于推断。仅做分析时到此交付。

## 2　改编、定稿和板上编排

以情绪为重的场次先按[排练与整场试映](acting.md)找出导致人物改变的细节。可先 `screen` 参考并记下所见，再用 `rehearse` 和 `use-play` 选本次表演提示，最后出分镜、核对 Studio 和实际送拍稿。

无参考片跳过取材倒推，依据用户文字与角色资料写剧本。有对白先按 [对白导演与听审](dialogue.md) 使用 Studio 的剧本技能，保留原词、分段演法和试读窗口。关键台词见 [片段示例](dialogue-example.json)。

以 [sample-plan.json](sample-plan.json) 为结构示例，改写项目的 `plan.json`。角色参考用 `references` 数组，每项有 `role` 与项目内的 `image` 相对路径，先看图后逐项说明。将原始角色、场景或产品参考留在这里，后续抽帧另存。可在片级或镜头级用一行 `visual_note` 说明本片视觉意图，镜头说明优先。详见[画面对照](visual.md)。记录 `analysis` 版本号和真实声音要求。检查镜头是有权使用的素材。样例不会自带授权、账户或预算。

| 层级 | 写什么 |
|---|---|
| 故事 | `throughline` 一句话、`cast`、`look`、`continuity`、`sound`、`risk`。受众和禁改要求写在 BRIEF。`scenes` 按 SC-01 等固定编号登记观众得到什么、媒介、原因、转场与完成证据 |
| 拍摄批次 | `shots[].id` 是本地生成或复用单元，`scene_id`、`label`、`start/action/end`、`camera`、`seconds`、`lines` 等见 [字段表](tools.md)。`seconds` 为申请秒数，`edit_seconds` 为预计入片长度。复用提供 `mode=reuse`、真实 file/sha256 及相同导演字段 |
| 编辑分镜 | 每段只含一镜填 `panel_id`。一条回片有多镜就用 `panels` 数组，每项有 `id,label,seconds,picture,camera,line_ids`。line_ids 是本段从零起的台词序号数组，每句按序只归一次。一个场号保持连续，改顺序不改已有编号 |
| 生产条件 | 按当下核实的规格填 `route,model,resolution` 与 `capability`、场景 `basis`。原声/设备声、说话次序、试读时长、头尾姿态、留给后期的位置写清楚。不要把实拍时长当作总片长 |

```powershell
python -B $d $p board b01
python -B $d $p studio b01 --script
python -B $d $p studio b01
```

`board` 产出简报、剧本、场景计划、任务清单与待审项。自查对白字面、创作依据、关系变化、构图、道具和结尾回扣，漏项在新版本修订。`studio` 仅准备参数。接着必须执行 [OpenMontage 操作](studio.md)，分镜发布后逐图绑定。以本地为主的独立流程也要保存场景计划。不可把离线文件标成已在软件内发布。

## 3　按图生成、接戏与试拍

1. `image b01 P01` 输出一条任务的 input 和 destination。用 `view_image` 看每张真实参考，核实顺序、毛发、左右、光向和品牌要求。默认用 imagegen 技能，把 input 传给内置生图工具。实际保存新图后打开，留存来源，再放到 destination。双参考对应两张角色图，严禁把整组排版当单帧。工具未报模型版本时如实记录。
2. 有明确 CLI 或模型 API 授权时可用官方 imagegen 脚本。先 `image b01 P01 --cli-dry`。核对 gpt-image-2、参考数、比例、提示与本次费用范围。已获 API 授权且绑定安全环境后才用 `image b01 P01 --explicit-api-request 本次指纹`。这是收费动作。只处理单张。请求中断时检查 private 下登记、实际文件和供应商记录，不盲重发。用户硬性要求精确型号且当前工具无法证明时不要偷偷替换模型。
3. 第一镜执行 `approve P01 stills/P01-b01.png 小写SHA256 核看说明 实际来源`。接戏用 `after` 指明父镜，选好合适的实际接点后执行 `anchor P02 72 new02 --layout "$layout"`。按返回的输入生成新首帧，记录生成来源，对该图走 `approve`，附 `--frame 72`。摘要取 `(Get-FileHash -LiteralPath $img).Hash.ToLower()`。独立对照按需附 `--visual`，详见[接戏](visual.md)。
4. `compile P01 r01` 按单幅首帧生成 SceneSpec，调用本机 `grok-video-prompt-compiler`，可用 `--compiler` 指定其目录。风险报告区分编译器建议与实际送拍稿 actual_prompt，后者和同名 txt、报价正文共用一份文本。对照已核准演法逐句复读，核对真实输入、摘要、时长和降级。自写 `final_prompt` 用一次 `{{dialogue}}` 保留对白及读法，任何改动后以新版本重跑。复用、无编译器或其他模式按 [拍摄检查](shoot.md) 做等效复核。
5. 实际生视频只用当前授权入口。Studio 生产按 [Studio 指南](studio.md)。本机下面的 CLI 专用于独立、明确授权的 Wokey 单图接口。两条路径选其一。旧镜头如已存在直接复用。

## 4　直接 Wokey 的实际操作

用 `route=wokey-direct`、`model=grok-imagine-video-1.5` 和当前支持的分辨率。仅使用安全绑定的 `WOKEY_API_KEY`。此模块使用已有的单图 multipart 协议实现，遇到规格变化先停查。示意中的变量都须来自当前项目。不要整段批量执行。

- `quote P01` 只查询公开规格，检查返回的 fields、图像摘要、模型、秒数、单价和 request。检查原单和所有已知支出。实际预算包含未使用的镜头、图像和其他工具开支。这里的 CLI 只控制该视频账簿，不会核算其他平台。若未明确总上限，按本次授权范围和核实报价计算保守执行上限，不能扩大权限。
- 确认单镜已经获准且计划自审通过后才执行 `submit P01 T01 --verified-request $fp --authorized-total-usd $cap`。这会付费。一次一个尝试号。先拍有复用价值的代表镜头。先写持久化记录再发。已受理但未返回时勿用新编号重发。
- `poll T01 --wait 180` 仅查询和取回，超时再用同一命令。unknown 用原幂等号找回。无法确认就保留原单并查服务记录。明确余额不足立刻报用户，停新增消费，先收回已受理素材。未核清时避免删锁、清账或修改编号绕过检查。
- 对白镜先 `audition T01 listen01`，实际听看填写听审单，再 `check-voice T01 听审单路径`，需要独立[画面对照](visual.md)时附相应参数，例如 `review T01 accepted 实际摘要 验收理由 --listening 听审单路径 --visual take01`。详见 [听审办法](dialogue.md)。未做独立对照时省略 --visual。无台词镜按原流程省略 --listening，仍查画面、动作、环境声、字幕和尾帧。淘汰写 rejected，无关回片写 unrelated。实扣缺失以真实记录用 `settle T01 金额 依据` 补齐。错片核清且有证据才加 `--cleared`。
- 拒片先找最早失败环节，用 `change` 记录修改原因，改实际内容，再做首帧检查、编译和报价。先验后续拍。收齐后运行 `status`，转 [剪辑、调音与交付](finish.md)。

带 `performance_note` 的直连镜头正式选用时，在上述 `review` 命令加回片试映的 `--screen`。尚未决定时，可将 `accepted` 换成 `shortlisted`，照常验画听审，暂不传 `--screen`。候选保留原单费用，不能直接入剪。详见[选用与复看](acting.md)。

## 恢复与环境

`project.json` 保存片名和项目身份，`plan.json` 保存当前镜头和脱敏回单，`private` 中的服务订单只留本机。`status` 是只读入口。异常退出先核实执行进程、原始请求和是否受理，确系失效锁才处置项目内的 project.lock。确认原单前不创建下一单。回片完整时复用已有产物。所有新分析、分镜、剪辑和交付都用新版本号。

可用 `DRAMA_RUNTIME` 指向受信的依赖目录，或在 Python 环境安装 numpy、requests、yt-dlp、sherpa-onnx、praat-parselmouth。预检本机 Python、FFmpeg/ffprobe、Node、npm、中文字体和相关模型。SenseVoice 的模型目录可用 `analyse --model` 指定，放 `model.int8.onnx` 与 `tokens.txt`。验证时使用 k2-fsa/sherpa-onnx 的 asr-models 发行附件 `sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2`，包 SHA-256 为 `7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e`。媒体和供应商密钥不随技能包分发。

## 独立配音版

有对白的剪辑按[配音与复听](tts.md)使用 tts，或给 edit 传 --tts-version 同时出原版和配音版。默认预排不收费，实际送出须在当前授权内。
