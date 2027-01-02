# 剪辑、局部调音、Remotion 与交付

`$skill`、`$d`、`$p` 沿用 [执行手册](run.md) 的定义。下列示意使用本片的真实数据。每一步检查输出，技术结果为 review 时先处理问题。

## 沿用母带

只改画面且保留已认可对白、配乐和节奏时，先对照听者反应、嘴型和实际语音安排镜头。原速容不下时优先换剪点或用当前动作相关的细节镜头，不能让角色在说话前就反应，也别用无关空镜拖时间。动作、词句或角色发生变化时回到分轨重排。仅靠时长相同不能判断嘴型或读音合格。

将已认可的完整混音放在新版 `edits/v02/motion/public/master.wav`，核对来源和 SHA-256。它应是 48 kHz 双声道 PCM。保留 `timeline.json`、`motion/edit.json` 和同版字幕。用已确认的母带摘要替换下面的 `$sha`。

```powershell
python -B $d $p use-master v02 edits/v02/silent.mp4 $sha redub --listen mix02
```

命令只在本地另存同一画面的单音轨版，禁止声画时长不合、拉伸、覆盖或叠加原声。校验画面和字幕后提取这份终混。听审后再交付。若原回片声音未通过，保留原判定，单独验证重配版。两版对照共用一条声音并标明不同剪点。镜头另作声明时也不要冒充原声通过。

## 实剪

按 [后期指南](post.md) 先做嘴形和动作拆分，再依 [样例](sample-edit.json) 编写 `edit.json`。按源素材实际时间戳确认帧率，不沿用预排。样例需同名的两条已验收素材。每镜可以用多次。每段入帧含，出帧不含。

- `width,height,fps` 是交付规格，当前模板使用整数恒帧率。`clips[].id` 取自 plan 中已验收或复用的拍摄单元。`in,out` 为原片帧号。非恒帧率先核时间戳，转工作副本后重新登记。`fit` 默认 contain，明确能安全裁切时改 cover。`freeze_frames` 为成片定格帧数，指定的源区间必须只有一帧。
- `dialogue` 是成片入帧、出帧、实听台词、说话人组成的列表。`events` 为事件名、落点帧。每段可写 `gain` 分贝、`mute`、`audio_shift_samples`。正值让原声更早出现。若有独立 J/L 剪辑、去重音乐或复杂多轨，先在分轨上按采样剪好，再给 `master` 填项目内的最终混音路径，以替换全部现场声音。给定 master 或静帧时仍需确保连续底噪。
- `layers` 可以叠加已获准的配乐、拟音或环境。每层给项目内 file、成片 frame、gain。`trim_samples` 是按 48 kHz 计的音效触点在原音频内的偏移，把这个点放在 frame 上。主轨合成后再加顶层 gain。使用同一段音效前核对是否已有同期声。把音效瞬态与成片动作一起检查。
- 需要精修的对白另看下一节。最终字幕从实际混音对齐，避让脸、爪、手机和屏幕字。简单片段支持单轨相继的中文字幕。多重叠字、贴屏或字幕避让需要改 Remotion 工程。

```powershell
python -B $d $p edit v01 "$p\edit.json"
```

先看 `edits/v01/film.mp4`。这是外置字幕、无后期动效的预览。成片视频只保留一条混音。目录内有 SRT、剪辑时间线、标准化无声镜头、PCM 母带和独立 Remotion 工程。出现变帧率、裁切错误、音画偏差先回到素材检查，保留旧版。

## 调试原声

1. `listen.py` 先按演员连听，标出气口、重读、尾字和底噪。优先回找原声余量。只修字句时避免重拍。原始声音、工作副本、精修片段和最新混音分别留档。
2. `voice.py` 对整数 PCM WAV 做局部调整，优先使用干净人声分轨。每个窗口有 start、end、why。可选 gain_db、pitch_st、duration。各项是 [绝对秒,值] 的升序点列。音高单位为半音，时值为局部倍数，时值增减须在窗口内相抵。曲线首尾回到中性，窗口勿重叠。示意只用于理解字段，先听当前原件再选点。

```json
[{"start":1.0,"end":2.0,"why":"轻收前一个词，让后一个词重读","gain_db":[[1,0],[1.25,-1.5],[1.53,0],[2,0]],"pitch_st":[[1,0],[1.46,0],[1.65,0.6],[1.91,0.6],[2,0]]}]
```

```powershell
python -B "$skill\scripts\voice.py" "$p\dialogue.wav" "$p\changes.json" "$p\fixed.wav"
python -B "$skill\scripts\listen.py" --part "$p\dialogue.wav" 0.8 2.2 --part "$p\fixed.wav" 0.8 2.2 --out "$p\AB.wav"
```

3. 工具在中置声道做调整，保持左右差值，输出 32 位整数 PCM，校验其他时段的采样一致。若有音乐或重叠说话，先找原分轨。时值工具不能补出从未录到的字。先听 A/B，再听未做试听淡化的母带。重混后用新母带生成下版工程。只修声时用 [后期指南](post.md) 的 stream copy，追加 `--same-picture`。保留当前母带和实际基准，不将改声版错误登记成未改的旧工程。

## Motion Atlas 和 Remotion

按每个事件的作用查找案例。如需本机目录，执行以下命令。记录选中 ID、来源、原动作、取舍、成片位置和声画依据。不要为展示效果给每句话加动画。

```powershell
node "$HOME\.agents\skills\motion-atlas\scripts\search.mjs" --query "数字滚动 Scrolling Number" --limit 3
```

模板用实际时间线驱动画面、母带、交互和字幕。`fx` 数组可选 number、spark、card。`at` 和 `frames` 是开始帧及显示长度，`x,y` 是相对画面的中心位置。数字从 from 变到 value，局部第 peak 帧到达。示例里的 189、192 等位置只供看格式，必须按实际动作重新标。

```json
[{"type":"number","label":"八字落点","at":180,"frames":27,"peak":9,"from":1,"value":8,"x":0.73,"y":0.34},{"type":"spark","at":192,"frames":11,"x":0.6,"y":0.4}]
```

复杂动效在新项目副本的 index.jsx 中按帧编写，遵循当前 Remotion 技能。跟踪屏幕四角，手指遮罩放回前景。按屏幕点击、语言重音和碰拳接触帧验收。内置模板的字幕、剪点和动效由 motion/edit.json 数据驱动。希望逐个手柄编辑时拆成单独 JSX 节点。修改时间线后同步字幕和总混，再验。公用素材用 staticFile 加载，依赖采用锁文件。

```powershell
Set-Location -LiteralPath "$p\edits\v01\motion"
npm ci --ignore-scripts --no-fund --no-audit
if ($LASTEXITCODE) { throw '锁文件或依赖安装异常' }
node .\node_modules\@remotion\cli\remotion-cli.js browser ensure
if ($LASTEXITCODE) { throw '浏览器未就绪' }
python -B $d $p preflight --scope render --motion $PWD.Path
if ($LASTEXITCODE) { throw '按预检结果修复后重跑' }
npm run render
if ($LASTEXITCODE) { throw '渲染未完成，核对日志和已有输出' }
python -B $d $p verify v01 edits/v01/motion.mp4
```

有现成浏览器且下载失败时，按本机核实的路径运行 `npm run render -- --browser-executable="$browser"`。预览用 `npm run dev`。渲染前核查已有输出，保留旧片。只需要样片或分析时按范围停止。为完整成片委托渲染终版时，默认选含字幕与动效的 motion.mp4。技术结果仍为 review 的版本不可标最终通过。

## 审片、打包与恢复

使用表演提示或已关联试映的镜头，按[整场试映](acting.md)在最终导出上核对接话、听者反应和剪点。交付命令另加这次成片的 `--screen`，保留已有的画面对照与终混听审。

- 对实际交付的文件从头看听，逐句比对字幕、抢嘴、前后声线、道具、毛发、短切、尾帧和动效。`verify` 可以加 `--before` 指向锁画基准。另验真峰值、同步、包时间戳、SRT，抽帧核硬字幕。用户需要无字版时保留单独文件。不使用只听片段冒充全片审看。
- 实看成片后交付。做过可选的[画面对照](visual.md)时附相应版本，示例为 `python -B $d $p deliver v01 release01 edits/v01/motion.mp4 $reviewNote --visual export01`。有对白时一并指定 `--listened`。命令重新核对文件、时间线和 SRT。交付目录含视频、字幕、技术报告、验收说明、SHA256 清单、已知和待核视频费、可编辑工程包。该费用只覆盖录入的订单，外部图片、音乐、其它工作流和退款另外核对。历史回片重用与本次增量分列。
- `edit.zip` 含标准化剪辑段、母带、时间线、动效代码和依赖锁。原始回片与可调分轨保留在项目。若用户要原始工程，另打包经许可的源文件、分轨、遮罩、脚本、字体要求和依赖表。核对无密钥、私有订单和原始参考的越权分发。解压到新目录验证加载和可重建性。若有自定义文件，按实际引用补全归档。
- 按 [Studio 操作](studio.md) 关联交付并读回验证。保存本地 `handoff.md`，写最新推荐版、当前执行到哪里、已经完成的镜号和成本、未核原单、问题、下一步。交付时告诉用户好用的入口和确实存在的缺口。
