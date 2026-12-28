# 在 OpenMontage 实际编排和续做

用于需要 Studio 编排的长流程。仅分析或局部改声音时按任务缩短。用当前 OpenMontage 连接器执行下列操作。脚本负责准备经过核对的文件和调用参数，不持有 Studio 登录、运行权限或支付凭据。执行前按当前连接器声明复核参数，服务约束有变时据实调整。

## 建立或接回制作

先按 [宿主联查](preflight.md) 确认登录和当前制作。将核对过的制作 ID 单独保存到 `private/studio.json` 的 `projectId` 字段。新建前只查列表，禁止为了测试建立空项目。新建后用实际 ID 复查，发布后继续执行下方逐镜回读。

1. 首次设置按 `setup_guide`。工作先用 `load` 顺序读取 `studio:bootstrap`、`studio:orchestration`，再读 `skill:production.scene-plan` 及其 `resource=references/scene-format.md`，按需加载 film 指南。检查账户、设备、权限、处理风格、用户选择和资金来源。只做核查用 `production list/read`，不启动运行。
2. 续做按本地保存的 projectId 调 `production read`。无 ID 先按片名 `list`，对照输入和已交付物。新片才 `production create` 一次，写稳定 requestId、title、intent 和 scope。多镜头用 kind=film，按任务设 music 和 narration。用户授权的预算和自主模式按原意传入。保存返回的项目 ID、revision，断线重开原项目。
3. 用已保存的用户输入或答复的 continuationId 发起 `production begin`，传 projectId、producerId 和稳定 requestId。使用返回的 access 执行写入。新指令用 `production_input` 保留原意，传 clientSubmissionId、text、attachmentIds 和需要的目标。不要伪造授权或答复。把项目关联、请求号、jobId、artifactId、revision 记在本地 `private/`，不把 access、令牌或整包返回数据放进工程交付。
4. `workspace` 只读用 `{projectId,operation}`。写入用 `{access,requestId,operation}`，项目 ID 已在 access 内，勿再传顶层 projectId。按受理回执中的 `job.id`、`job.jobId` 或 `jobId` 识别原单，再按当前接口用 `jobs wait/read` 查询。大结果用 `jobs result` 的 nextOffset 和首屏 SHA 逐页取。断线或等待超时先查该单，取消等待不等于取消任务。身份或授权失效时按 Studio 指引恢复。
5. 用 `workspace import` 的 paths 导入获准的本地原件、角色图或已拍素材。只使用返回的输入引用。创作源写在 `project:scenes/`，过程素材和回单分别在 `project:artifacts/` 与其子目录，正式成品在 `project:deliverables/`。不要直接改 Studio 目录和控制文件。

## 剧本、分镜、画面

有对白时，在分镜前先读 `skill:production.script` 及其适用资源，按 [对白导演](dialogue.md) 在同一份剧本安排语速、力度、呼吸、潜台词与落点。编排使用 `skill:production.scene-plan`。转写、词时间和试听使用当前 Studio 已有能力，先按已选路线核实适用性和授权。外部 Grok 的提示词需要在其真实请求处另行核对。

`studio b01 --script` 为 `project:scenes/SCRIPT.md` 单独准备 script-write-source.json、script-publish.json，先后按下方工作区步骤处理，回读对照原词与演法。更新时用剧本自己的 `--old-sha`。随后 `studio b01` 为分镜准备另一对文件。两份文档使用各自的版本和摘要。仅准备参数不会写入 Studio。

先核对实拍条件。按资源类型 preflight，核查当前模式、路由、最大连续时长、可控时长、参考图数及授权。把可连续拍摄的镜头归组，剪辑分镜各自留 SH 编号，预算按生成段算。遇到换首帧、错嘴风险、实拍末帧依赖等需要拆单时在分场 basis 记录依据。按故事和当前能力选择媒介。配乐和声线单独核对。

1. 在本地运行 `board`。读 `BRIEF.md`、`SCRIPT.md` 和 `SCENE_PLAN.md`，核对剧情、机位、连续时间、主体、字面台词、转折和声音。用户已有稿时保留最新改动。把简报和剧本按 Studio 当前源文档流程保存、发布。工作用 `plan.json` 管拍摄批次、输入、回单和映射，Studio 分镜的唯一正式文本是 `SCENE_PLAN.md`。
2. 新版计划执行 `studio b01`。修订先用 `workspace read-source` 取回原 SCENE_PLAN.md 及当前内容哈希。合并用户修改，保留场号和镜号，以新版本运行 `studio b02 --old-sha 原文哈希`。只改一小处也可按 Studio 要求用 `edit-source` 保持精确原文匹配。
3. `studio` 命令准备两个文件。按顺序把 `write-source.json`、`publish.json` 的 requestId、operation 与本次 access 合并调用 `workspace`，前一步成功才做下一步。先写 `project:scenes/SCENE_PLAN.md`，再对同一引用 publish。勿用普通文档登记替代这一步。冲突时重读修订，不覆盖。未收到成功结果只标「本地已准备」。
4. `production read` 取得 `storyboard`。仅截取 scenes[].id、shots[].id/start/end/revision/currentArtifactId 和 plan.revision 供本地比对。`compare snapshot.json --plan 本地SCENE_PLAN.md` 核对镜号、顺序、时间和缺图项。首次发布后缺图属待办。不要在分镜发布前绑定图片。
5. 每张可用画面完成后以对应的 `publication.shot={id,expectedRevision,current:true}` 落在分镜。已在项目内的画面可通过 `workspace storyboard`，传 planArtifactId、expectedPlanRevision、shots 各自的 id、expectedRevision、保留的 artifactIds 及 currentArtifactId。拿当次读回的 revision。一个生成段跨多个编辑镜头时，按各自的实际画面逐个绑定。重拍保留旧资产。再读回，检查画面真实内容和对应关系，不能只查有没有 ID。
6. 画幅、素材或结局变更要同步剧本、板上镜头和实际剪辑表。实测声音或选定音乐后再将时间标为 locked。保留历史预排，不能用它覆盖实剪。进入下一版时列明两套编号与选用素材的对应。

## 生产、预算、答复和交付

- 用户指定本地工作流时，Studio 做编排和登记，按本次明确授权的外部工具做相应步骤，再按当前 Studio 规则导入。Studio 承担的生成用选择的付款路径、`invoke` 和本次 access。不要对同一段再发外部订单，不以脚本规避被拒绝的登录、授权、资金或预算。不要把密钥传入 MCP。
- Studio 内按 bootstrap 和项目实际自主模式处理。Standard 首次付费先按 `request_decision` 的 cost 汇总报价。Autopilot 在预算内按当前规则处理。余额、项目上限和用户更低限额分别核实。Studio 积分和个人账户美元单列，只有可证实结算额才写实扣。需要用户选项时用正确的 revision 和稳定 ID。若返回 waiting，用 `production finish` 将本轮设为 waiting，保留订单。以 `events afterRevision` 或重新读取接续最新已保存答复。
- 当前项目中不可用时如实标出断在哪一步。允许的本地工作继续，保留待导入的源文档和清单。不可声称已在 Studio 编排或交付。
- 最终片、字幕、说明、可编辑源按用户范围导入并通过 `workspace publish` 登记，主成品 purpose=final，配套 companion。修订用原 artifactId 与 expectedRevision，避免旧混音继续列为推荐版。回读 currentDeliverableIds 和相应版本，核实可打开的交付物。完成时 `production finish` 使用当前 access、稳定 requestId 与 completed。只登记项目内部成果，外部发布另看用户授权。
