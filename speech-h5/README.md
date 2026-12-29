# 演讲 H5

把一句主题、一份定稿或一组作品素材做成可现场演讲、可在手机浏览的 H5。首页按章节找路，进入分支后可逐步展示案例、细节和作品。讲者台显示当前讲稿、计时和下一步。

## 在 Codex 中使用

把完整的 `speech-h5` 目录放入用户技能目录，例如 `~/.codex/skills/speech-h5`。让 Codex 加载技能后，可以直接提出需求。

> 用 $speech-h5 把这份稿子做成一场 12 分钟的演讲。保留原句和案例顺序，按听众与内容设计画面，做完后走查翻页笔和手机操作。

每次新作先比较不同的构图与动效。已安装 [Motion Atlas](https://github.com/meta-xucong/motion-atlas) 时可用于选材。视觉设计、项目样式与素材随讲稿保存。演讲成品可在浏览器中独立打开。

## 运行最小示例

从当前目录执行，使用 Python 3.10 或更高版本。示例来自[制作接口](references/format.md)，演示一次按键如何从主画面展开细节，再进入下一个画面。试音由现场演示者完成，示例没有内置音轨。

```sh
python -B -X utf8 scripts/build.py examples/string/talk.json --designed --out demo-output
```

用浏览器打开 `demo-output/演讲.html`。按右方向键或 PageDown 前进，左方向键或 PageUp 后退，Home 回全图。手机点底部的前进与后退按钮。切换主题后可继续刚才的步骤。

| 输出 | 用途 |
| --- | --- |
| `演讲.html` | 离线主讲文件，包含讲者提示。 |
| `site/` | 对外分享时复制整个目录。生成器会移除私有提词，发布前仍需核对可见文字和素材。 |
| `build.json`、`qa/` | 留在工作区核对顺序、文件和走查结果。 |

## 走查与维护

构建只需 Python 标准库。浏览器走查另需 Node.js、Playwright 和 Chromium。在独立的工作目录准备依赖，已有可用环境时可以直接运行。

```sh
python -B -X utf8 scripts/selftest.py
python -B -X utf8 scripts/build.py examples/string/talk.json --designed --out demo-output --verify
```

通过走查后打开 `demo-output/qa/art.html` 查看实屏。可加 `--compare` 及另一份已获准、已验收的成品目录，检查不同题材是否沿用了相同构图。视觉质量、论证方向和拖放等场景内操作仍需单独审看。

[技能入口](SKILL.md) · [内容判断](references/argument.md) · [页面结构](references/direction.md) · [独立美术](references/studio.md) · [验收](references/qa.md)
