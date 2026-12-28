---
name: grok-video-prompt-compiler
display_name: "Grok 视频 Prompt 编译器"
description: "将视频创意、人物参考和表演要求编译成 Grok 可用的短提示词。用于单镜设计、参考输入和接口风险核对、生成前审稿及回片对照。"
version: 2.4.1
author: meta-xucong
agent_created: true
---

# Grok 视频提示词

先弄清这个镜头要让人看懂什么。把它说成可以拍出来的一小段话，保留原词、不可替换的动作和用户认可的感觉。镜头里的变化可以很小。没有指定机位、节拍或表情时，不为填满参数自行加戏。

有表演或对白时见[表演指导](references/performance-direction.md)。有上游剧本时沿用已经确定的角色意图和同一版原词。按真实说话、观察和反应所需时间安排，别从旧分镜的秒数反推字速。用户明确锁定时长时尊重它。执行时核对最终发出的文字，有单独的送拍稿就直接读那一份。

人物的稳定音色与当下的演法分开描述。易误读的词随语义在表演提示中交代，保留原词。参考录音只在本地听，先核实用户真正认可的版本。

同一镜内留意说话人轮换。核对每次接话都属于原来的角色，最后回听剪辑导出的混音。只有用户已确认的样声才作为定声参照。

## 编译和核对

按 [SceneSpec 接口](references/scenespec.md)把已经作出的选择传给脚本。只写与本镜有关的可选信息。`performance`、`pacing`、`continuity` 等参数服务于当前创作。没有明示的节拍不用猜时码，关键空间关系、物品交接和相邻片段的衔接按镜头内容处理。复杂场面可以保留，也可以在不丢信息的前提下换拍法。任何降级都要说明影响。

```powershell
python -B "$skill\scripts\compile_prompt.py" --input scenespec.json --output report.json
```

`$skill` 是本技能绝对目录。编译离线运行。查看 `prompt_for_mcp`、`dialogue_timing`、`creation_policy` 和报告里的风险、能力依据及降级。硬限制用当前服务的真实契约，默认文字预算只是提示。检查原话是否只出现一次，错误演法是否混进正文。编译通过不证明表演成立。

## 只在请求制作时调用服务

沿用用户选定的入口。统一媒体 MCP 可按相邻 `image-2` 的发现方法检查 `media_capabilities` 和 `media_prepare`，已获本次授权并满足接口条件再提交 `media_submit`。直连工具走自身核准的契约。先查[能力记录](references/grok-capability-matrix.md)和[服务配置](references/provider-profile.md)，按当前实际加载的接口、路由与模型复核。不同连接的认证、余额和字段不能互相替代。

区分首帧、造型参考和时间关键帧。核对每张图片的来源、角色、实际内容和当前通道是否支持。`reference.input_ledger` 里只提交批准的直接输入，淘汰帧留作内部诊断。需要严格延续时先验收上游画面。无法维持参考语义时说明影响，不擅自改成首帧或纯文字。对未经验证的视觉通道，只有用户明确接受试验才提交。仅在确实需要外部地址且获授权时，按[上传说明](references/reference-upload.md)处理并验证。不在提示词或报告里写私密凭据。

回片先核对原单和实际输入。重点看这次最在意的部分是否在运动、声音和剪点里成立。找出偏差来源再决定用现有素材、调整表演或补拍。结果不明时只查原单，避免重复付费。
