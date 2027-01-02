# 角色配音与原声对照

在有对白的短剧里，默认保留同期声，再为本次获准的角色做一条独立配音版。先看最能说明人物的动作和前后话，按本集选声音。先用已有定声，未定声时拿能听出差别的话试一条，再决定整片。只改音色时不重拍画面。原声限定、无对白、只问诊断时跳过。不要把试音自动写成系列定声。

## 准备

系列中使用 [Qwen3 TTS Flash](https://help.aliyun.com/zh/model-studio/qwen-tts-api) 预置中文音色时，档案填 qwen3-tts-flash 与确切的 voice。北京地域以每万字符 0.8 元估算，走多模态语音合成接口，接收流式 WAV 或 PCM。只发送文字、音色与中文语种。语气说明用于本地排演和听审，这个入口不发送表演指令，不能指定 seed、duration、rate 或读音表。依靠原句和标点安排表演，核对实际结果。没有台词的角色不合成。

- 北京地域按角色使用 [Qwen Audio 4 或 3.1 Flash](https://help.aliyun.com/zh/model-studio/qwen-audio-tts-http-api) 或 [CosyVoice 3.5 Plus](https://help.aliyun.com/zh/model-studio/cosyvoice-tts-http-api)。模型 ID 分别为 `qwen-audio-4-tts`、`qwen-audio-3.1-tts-flash`、`cosyvoice-v3.5-plus`。先核对所选模型和音源的兼容性。检查 DASHSCOPE_API_KEY，业务空间专属入口再设 DASHSCOPE_WORKSPACE_ID。Windows 进程未继承时也可读当前用户变量。未指定空间走北京共享入口，失败后不要换账户或地域。只发送对应语句、发音和表演指令，音画、密钥、回单留在本地，密钥只用于请求头鉴权。Python 需要 NumPy 和可执行的 FFmpeg、ffprobe。沿用 voice.py 修音高时还需 Praat Parselmouth。
- 导演先核对这次允许用的服务、人物与花费。TTS 人民币和视频美元、Studio 积分单列。按[当前报价](https://help.aliyun.com/zh/model-studio/model-pricing)核对北京地区标价。Qwen Audio 4、CosyVoice 3.5 Plus 分别按每万字符 1.4 元、1.5 元预估。3.1 Flash 每百万输入、输出令牌分别按 1.5 元、12 元计算。发送前只能估算输出长度，`--max-cny` 控制发送前估价，不保证服务端账单封顶。实际以上游回执与账单为准。遇到严格不可超额的要求先确认服务端额度保障。未获付费许可只做本地预排。不要用第三方接口代替拒绝的 Studio 支付。
- 把另一条无目标对白、长度和画面相同的干净底轨保留下来。可以是分开的音乐、环境和拟音。原声中叠有别的演员时，把他们也放进底轨，或者先单独处理重叠。不能把带原人声的混音当成底轨。缺少可用分轨时先交试音，告知未混合的原因。确实只有干声才能显式用 dry_speech_only。
- 由代理在项目根目录写 tts.json。voices 只列要配的角色，可从系列设定取已确认的音色。已有[定声音源](series.md)的角色可直接写 `{"voices":{"阿青":{}}}`，只列本次获准角色。另作试音时在该角色中显式给 `recast: true`、`model` 和 `voice`。没有指定 character 时沿用 voice_notes。按实际剧情调整某句的说话意图，用 pronunciation 精确写易错字的拼音。保持字幕原字不变。模型提示不等于表演或发音通过。

```json
{
  "voices": {"林师傅": {"voice": "longanhuan_v4"}},
  "bed_tracks": ["inputs/music.wav", "inputs/room.wav"],
  "turns": {"1": {"direction": "看着对方着急地找钱，带笑说慢一点。", "pronunciation": {"银行": "yin2 hang2"}}}
}
```

以上例只适合第一条字幕是林师傅提到银行的对应工程。实际用语、角色和读音随剧本决定。turns 可以省略。编号从 1 开始，对应剪辑表 dialogue 中该句首条字幕。能和剧本逐字对上时自动合并同一镜头内同人同句的拆行，带入 cue 与 reading。对不上时按有署名的字幕拆分，核查原词和读法。through 指定合到哪一条。text 只校正停顿标点。对陌生声线先看人物和场景，不用一套固定的语速或情绪。

## 执行和复用

沿用执行手册中的 $d 和 $p。已有成片默认选 edits 下的 motion.mp4，再选 film.mp4。有不同渲染文件用 --video 指定项目内与底轨对应的同一版。输出用新的短英文版本名。无动效的首次剪辑也可在 edit 后加 --tts-version dub01 和已授权的 --max-cny 一次生成两版。带动效时先渲染原版再配音。

```powershell
python -B $d $p tts dub01 --edit v01
python -B $d $p tts dub01 --edit v01 --line 1 --synthesize --max-cny $approved
python -B $d $p tts dub01 --edit v01 --synthesize --max-cny $remaining
python -B $d $p tts dub02 --edit v01 --cached-only
```

第一条只预排，核对发出的角色、原词、时长、语气和新增标价。第二条按任意一条字幕试听它所在的整句，可以把 `--line 1` 换成 `--first` 选首个配音角色的第一句。优先听容易失去角色感的问答、转折或低声说话，再按正常播放速度对照前后情境。第三条自动补齐缺句并回贴，第一次已取回的相同请求直接复用。最后一条用于本地改混音，可另传 --config 指定项目内配置。每次授权上限按当前剩余金额传入。发现传错声线或断线先查 status 和 private/tts 中的回单。遇到 pending、unknown、rejected 或损坏的原件会停，不删除记录冒险重发。检查账单和原请求，未明时不再提交。明确拒绝的原单经核实后再决定是否另行授权。不要用微调请求来绕过原单。

## 听与对位

时间都用秒。window 是原片里可替换的区间，未指定时按字幕。start 安排起声。默认不指定时长或语速。一句完整的话尽量一口气说完，停顿要听得出人物在想什么。沿用旧版已请求的定长记录时先核对回执。只有 Qwen Audio 4 能显式指定 duration。rate 只在确实需要改变源头语速时用。先按真实回片确认气口和口型。如需对位，sync 是本地放入的起止秒，默认 `fit: natural` 保留原速，不够长的区间会指出具体句子。只在确实需要轻微变速时显式选 `fit: window`。对位报告提供配音间距，需结合其他角色的原声听，不按固定停顿时长判断。回片偏长先听前后角色，找可以移动的剪点。pauses 可列出回片中实听确认的空白区间，程序拒绝在明显有声处切开。use 只留实听过的回片起止秒，不能和 pauses 混用。gain_db、bed_gain_db 分别调角色和底轨。上述本地调整不会重发语音。极少数字的语气仍需局部精修时可用 voice_patch 指向项目内 voice.py 配方，只在新干声上工作。不要把全段变调当作更换音色。

针对网络输出使用响度处理时，先把这版母带交给 Studio 的 audio.finish-tool。把已核对的完整结果复制到项目内，另存配置，添加 finish 对象。file 是成品 WAV 路径，input_sha256 及 sha256 分别取工具回单中的输入和输出摘要。以 --cached-only 和新版本号重新合成，程序将逐一核对。仅初次混音版本保留原声区间外的 PCM 原样，响度处理会影响整条母带。

实际输出在 edits/版本 下，dub.mp4 原画复制，voice.wav 为纯新声，backing.wav 含其余演员和环境，motion/public/master.wav 为新母带。tts.json 记录本地对位、缓存及本步费用。运行 verify 时会对照原画并提取终混。先用 [playReview](dialogue.md#会话试听) 听返回的 listening.preview_input，再用 voice-reel、screen 和正常速度的实际成片对照。确认声线自然、感情准确、读音和口型合适、笑声与交接完整。终混听审名为 listen-加版本名。按原交片流程带 --listened 和需要的 --screen 等依据。未通过留作候选，不自动替换旧片或追加收费。
