# 制作接口

每次在新的主题文件夹写 UTF-8 JSON。不要让用户填表。入口为作者原稿或一句话，脚本接收你排好的数据。文件名用 talk.json 时同目录的 talk.lock.json 自动读取。只在本次项目保存原始素材、源稿、约束和验收资料，交付时只带所需部分。

## 最小示例

```json
{
  "title":"一根弦的秘密","accent":"秘密","byline":"听觉实验",
  "chapters":[{"id":"listen","title":"听见振动",
    "branches":[{"id":"instrument","title":"一根弦",
      "pages":[{"id":"experiment","title":"按住中点，再拨一次",
        "views":[{"id":"before","label":"先听","text":"先听空弦。"},
                 {"id":"observe","label":"看细节","mode":"detail","lead":"看清手指按在哪里。"},
                 {"id":"after","label":"再听","title":"声音变高了","accent":"变高了"}]}]}]}]
}
```

数字、案例、台词、配图和章数不得沿用示例。id 全局唯一，用字母开头，后随字母、数字、短横线或下划线，至多 64 位。home 保留给总览。换序保持原 id。

## 结构

- 顶层必需 title 和非空 chapters。另可写 accent（题内连续原文）、byline、subtitle、language、theme（默认 dark，可选 light）、cover、assets、sources。文本纯文字，换行用 JSON 换行符，不能用 HTML。
- 每章 id、title、branches。可选 opener 是一整张独立页，默认 quote。若要在本章某一分支后才出现，在 opener 写 after 为该分支 id。分支有 id、title、pages，可选 group 显示短分组名、cases 为获准案例代号数组。同一案例多屏仍只归一支。
- 每一页 id、title，可带以下任意相关字段。没有 views 时，页本身就是一步。有 views 时每项另有全局唯一 id，视图覆盖该页同名字段，**不再多生成一张父页**。每项都从父页继承，视图间不互相继承。第一项 mode 必须为 tab 或省略。下一次标签前可排任意多个 detail、popup 或 beat（逐步揭晓）。label 给按钮和索引，短到能一眼点中。想将多个标签做成一条操作链时给每个 tab 写 label。下层 label 不能带出还没揭晓的答案。
- 页面或视图可写 accent、lead、text、label、cue（离线提词）、time（建议秒数）、refs（公开来源代号数组）、link 与 target（外链文字与完整 HTTP(S) 地址成对）。不在 cue 内藏密钥。网页保留公开的 text 和 lead，私有提词只在离线文件。
- kind 选择 story（默认）、quote、figure、compare、bars、sequence、show、close。quote 和 close 用大字。sequence 用 items 短语数组。figure、compare 和 bars 使用 values，每组如 `{"label":"第一组","value":"24","unit":"次","note":"同一时段","amount":24}`。value 是文字，amount 是柱图必需非负数，compare 恰好两组，figure 通常一个。避免用过长的数字填充窄屏。
- 画面用 art，背景用 background。它们和 cover 可为素材 id 或 `{"dark":"kd","light":"kl"}`。封面使用图片。背景可用图片或自主编写的本地 HTML 动态场景，背景不参与点击，需自行留字位、实现双主题和暂停。frame 可选 window、disc、full、bleed、open（让透明图窗融入舞台）或 source（在专属背景中展示作品，同时在 art 放一张可点特写的真实原图）。caption 只写必需图注，position 为背景焦点如 `"78% 46%"`。tint 取 cool、warm、jade、rose。effect 可选 ribbon 流光、network 弧线、shards 碎裂、pulse 聚焦、orbit 环轨、burst 绽放、dust 基础环境、quiet 留白。按意思选，不按章序轮播。换背景要保留文字、前景、动效和操作。
- sources 是代号到 `{"name":"来源名","url":"https://..."}` 的对象。assets 是代号到相对文件名或 `{"file":"media/item.webp","small":"media/item-mobile.webp","alt":"内容","credit":"署名","source":"https://..."}` 的对象。路径限讲稿目录内。支持 JPG、PNG、WebP、AVIF、GIF、MP4、WebM，以及自行编写的本地 HTML 场景。视频可填 poster 为静帧素材代号。视频所在的页面或视图可设 autoplay 为 true，入场时静音播完整原片，关闭动效时仍可手动播，K 键暂停/继续。反复使用同一图只允许同一主画面内的状态，跨页必要回扣时在资产写 repeat 和理由。公开网页只打包引用到的素材，预览图与高清图各司其职。链接全部另开。
- 进阶实机演示可给 art 使用单独一份自己编写、无外部依赖的 HTML。它运行在只允许脚本的受限 iframe，禁止远程脚本，不能用未审查的第三方页面。图像嵌入可用 `[[asset:代号]]`，在 assets 声明图像。背景与主要场景可以分别控制，但同一时间宜只运行一个高开销场景。通过 message 接收 `{speaker:"stage",theme:"dark"或"light",paused:布尔值}`，限制来自 parent。收到后重画主题。暂停要保留累计时间，停在当前状态，恢复时重设上一帧时间戳。透明画布要跟随主题设置底色。需要步骤时分成若干有不同初始状态的本地文件，顺序、按钮和键盘全部由播放器管理。不要随意传消息或访问父窗口 DOM。
- 内容太多时，多给屏数。桌面不应滚动找关键句。窄屏标题、图片、解释保持可读。主题切换保留当前步骤，媒体可重播。

## 独立检查单

下例只说明格式。按批准材料独立填写。核对单和 build.json 不属于公开网站。

```json
{
 "path":["before","observe","after"],
 "expect":{"after":{"title":"声音变高了"}},
 "ban":["删除过的文字"],
 "must":["按住中点，再拨一次"],
 "cases":{},
 "reveal":[{"term":"声音变高了","at":"after"}],
 "gates":[{"at":"after","task":"听觉判别","takeaway":"音高发生变化","wrong":"只听音量","evidence":"当场对照","avoid":"声音变响了"}]
}
```

path 精确覆盖每次按键落点，含章首、每个视图与弹窗，不含 home 和有 views 的父页。expect 锁定指定代号的字段或实际步骤的 page、branch、mode。ban / must 检查删除与保留文字。cases 是批准案例 id 到分支 id 的字典。reveal 检查首次出现在屏幕上的时机。gates 保留思路核对依据，avoid 可选。程序能检查结构和原文，结论是否倒置、图片里的文字、主题一致性及事实强弱仍须复述、看图和核查来源。

修改后再次构建到原输出目录。若输出被手工修改，另用 --out 创建新目录。所有样式和动作在技能 assets，某一讲独有的程序留在讲稿目录。
