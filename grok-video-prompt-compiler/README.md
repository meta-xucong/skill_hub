# Grok 视频提示词编译器

`identity.appearance` 可用一行话保留原始比例与材质，随动作进入生成提示词。

2.6.0 可独立使用，也可与 [AI 短剧导演与制作](../direct-ai-short-drama/README.md) 配合。将具体镜头需求编译成提示词，核对参考图用途、动作连续性和对白可用时间。编译过程仅使用本地 Python 标准库，不上传素材或发起生成。安装器和编译命令统一输出 UTF-8，支持非中文系统下的中文路径与提示词。

可用 `performance.direction` 将一句自然语言表演提示带进编译结果和验收提示，配合短剧导演 2.8.0 做离线排练。无需额外填写情绪类别或时间曲线。

## 离线示例

只编译提示词时无需安装视频软件。要从分镜一路做到交付，请让 AI 按[短剧完整安装指南](../direct-ai-short-drama/references/install.md)配置 Remotion 技能和运行环境、OpenMontage Studio 与 MCP、媒体工具和生成入口。联装会检查并复用可用的编译器。

在本目录用 Python 3.10 或更新版本运行以下命令，查看内置示例的提示词、风险说明和验收建议。

```shell
python -B scripts/compile_prompt.py --example complex-outfit
```

自定义镜头可参照 [SceneSpec](references/scenespec.md) 和[表演指导](references/performance-direction.md)。输出路径应与输入不同。

```shell
python -B scripts/compile_prompt.py --input scene.json --output report.json
```

## 安装与检查

```shell
python -B scripts/install_codex.py
python -B scripts/test_compile_prompt.py
```

安装到当前用户的 `$HOME/.agents/skills`，可用 `--skills-dir` 改变父目录。已有同名技能时安装器会停止，避免覆盖。完整测试可用 `python -B -m pytest -q scripts`，上传工具的测试用模拟响应。

[参考图上传](references/reference-upload.md)为独立可选操作，需要 requests。该脚本向第三方服务发送文件，会生成公网地址。仅在用户授权对应上传时使用。模型能力和费用以当前接口核验为准。
