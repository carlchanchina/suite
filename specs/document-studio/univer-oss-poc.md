# Univer 开源编辑 POC 与许可证审计

## 许可证

已克隆并审阅 Univer Workspace 提交 [b5aa99a](https://github.com/dream-num/univer-workspace/tree/b5aa99a89120254cc38463a6c941057610ecd1f8)。仓库 [Apache-2.0](https://github.com/dream-num/univer-workspace/blob/main/LICENSE) 覆盖受该许可的自有源码。可以 Fork、修改、自行部署及再分发。再分发应随附许可文本、保留适用署名和 NOTICE、标记修改。商标、分发签名、发布基础设施、字体及第三方 SDK 分别受各自条款约束。仓库内的 90 天开发凭据只用于其批准用途。

依赖检查以应用 manifest、入口和锁文件为准。Workspace Web 使用 React / TanStack / Lexical，服务依赖数据库与 S3 适配器，Desktop 以 Electron 和 DSH 运行。开源组件仍须按其包许可保留归属，字体另核 OFL 声明。Workspace Web、Server、client-core 和 Space 插件可见大量直接 Pro 引用，含实验性 labs 包。整体发布前仍需针对目标构建生成 SBOM 并逐包核验传递依赖、字体和二进制。Suite 的组合与分发按现有 AGPL-3.0 义务执行。

| 范围 | 可用能力与许可限制 | POC 采用 |
|---|---|---|
| [Web SDK](https://github.com/dream-num/univer) | Apache-2.0 核心与 Docs/Sheets 插件提供本地编辑、快照、基础格式和公式、Facade。图表、数据透视、迷你图、部分 Docs 高级组件及打印 SDK 在 Pro 包中。无签名许可证时，受影响的输出可能带水印。 | 仅 1.5.2 开源包 |
| [Server SDK](https://docs.univer.ai/server/license) | 服务端授权与应用数据权限独立。Collaboration 与 Exchange 各自验证 license 和 key。 | 现有 Frappe、Drive |
| [Collaboration SDK](https://docs.univer.ai/server/collaboration/license) | Pro 客户端、endpoint、service 与 Worktree 等。官方无许可证档为 1 节点、3 个协作编辑连接。合法授权可另外限制域名、类型和节点。 | 保留现有在线 Office 服务 |
| [Exchange SDK](https://docs.univer.ai/server/import-export) | exchange-node / exchange-client 等。官方无许可证档每月 10 次无水印导出，之后完整导出带水印。Office 文件与 UnitData 转换仍需该服务，即使关闭协作。 | 继续走 Suite、GenOffice 或独立开源转换器 |
| [AI SDK](https://docs.univer.ai/ai) | Node CLI 组合层，支持命令、执行、检查、导出与 Worktree。按具体包与输出路径确认授权，Exchange 与在线修订继承其服务限制。开源 Facade 本身可执行局部编辑。 | 复用现有提案/确认流程，Runtime 适配仍待验证 |

官方的免费档属于商业 SDK 许可安排，商业生产使用须按供应商条款采购。POC 没有使用开发或试用凭据，未使用 Pro 输出。

## 可复用边界

- Workspace Web 的 `web/src/routes`、`features/nodes`、`features/resources` 和比较界面可参考。实际 `features/editor/collaboration-editor.tsx`、`resource-editor.tsx` 和 exchange 插件装载依赖 Workspace Unit、身份/协作协议、React 和 Pro，不适合整页移植到 Vue Studio。
- Workspace Server 的 `server/src/modules/blobs`、`resources`、`nodes` 与 HTTP contract 可参考文件 API 设计。直接复用会引入其身份、数据库、存储和 ACL。 `exchange/exchange.service.ts` 还依赖商业转换器。
- Agent Desktop 的 `apps/agent/desktop/src` 提供登录、宿主、协议、更新和诊断实现。它并非可剥离的离线 Office 编辑器，需连接 Workspace 并考虑 DSH、Electron 分发和更新签名。
- Suite 已有 Templates / Mappings / Blocks 负责模板编排、映射和内容片段。当前分支沿用现有模板映射和 Writer 草稿生成，未合并独立 Blocks 工作分支。DS Generation 记录来源，Drive File 承载草稿与 ACL，Writer Document 持久化。已有 Sheets 用 OSS Facade 应用单元格级操作并保存快照；现有 propose/confirm 审核值得作为 Agent Runtime 接入层。
- 不建议 Fork 整个 Workspace。保留 Suite 文档中心、GenOffice 桌面和现有 Euro-Office 入口。借鉴审阅与文件 API 概念，SDK 用 Suite 自己的页面装配。

## POC 操作

在 Studio 新建 Sheets，选择已授权的 Quotation 和已有模板，点 Generate plain-text Univer draft。流程调用现有 Writer Generation 并进入 /studio/docs/:generation。保存会把编辑结果转为段落 HTML，写入同一个生成的 Drive 草稿，保留记录来源。此模式针对纯文本，不保持富格式、表格结构或 OOXML。常规 Writer 草稿入口继续可用。服务端检查 Generation 权限、Drive ACL、Writer 权限和修改时间。只读文档将应用 Docs Facade 只读权限。

GenOffice 继续使用已有 CLI/MCP，可修改通过 Drive 下载的 DOCX 副本。回写须用既有 Drive 上传权限及版本策略。Univer 快照与 OOXML 之间没有本 POC 的可逆格式转换。人工编辑和 AI 应用需要不同验收证据。

## 测试

- Suite 前端 Vite 构建成功，生成 DocsEditor chunk。Python 编译和 diff check 通过。
- 开发 Carl 站点只读检查有 33 条已提交 Quotation、2 条 Quotation 映射。按报价单所有者探测未找到普通用户预览样本。完整生成、人工回写及 Drive 文件交换待开发站点部署和正常权限验收。
- GenOffice v0.13.615 已有 DOCX 读、中文修订、重读和差异夹具证据。本轮用同一夹具运行 DOCX 到 HTML，后台导出 SIGABRT，后续回转未完成。
- LibreOffice headless 对同一 DOCX 实际产出 29,330 字节 PDF。覆盖简单标题和表格夹具的文件生成，未完成复杂模板视觉对照。此路径无需 Exchange，未接入 Suite 的 Univer 文本保存。
- Euro-Office 无变更。新草稿的在线修订、评论、分享及 AI Runtime 到 Facade 的链路仍待端到端验证。

## 2026-11-24 收口：纯文本保存保护与结构化能力调研

### 变更

- 本分支已从 P3 基线剥离，直接基于 `develop`，只包含 Univer 页面与保存保护两个提交，不再携带 #10 的 13 个提交。
- `DS Generation.text_only` 标记纯文本草稿；只有 `create_writer_draft(plain_text=1)` 会设置它，扁平化只发生在创建时。
- `save_draft` 服务端强制校验：`text_only`、Drive 写权限、存储 HTML 仍为纯段落、行锁 `expected_modified`、内容哈希 `expected_hash`。任一不满足即拒绝。
- `load_draft` 返回 `save_mode`（plain / rich / unmarked）、`can_save`、原因与 Writer/Drive 入口；前端对非纯文本文档禁用保存并说明原因。
- `is_plain_html` 只接受 `<p>`、`<br>` 与文本，且拒绝任何属性；出现表格、图片、标题、列表、页眉页脚即判定为富文档。

### 结构化能力调研（未实现，刻意保留）

Univer 1.5.2 的公开 Facade 具备结构化存取基础：

- `FDocument.save(): IDocumentData`，`FUniver.createDocument(data: Partial<IDocumentData>)` 可直接以快照重建文档。
- `IDocumentData` 覆盖 `body`、`headers`/`footers`、`tableSource`（表格）、`lists`、`drawings`、OOXML 兼容命名样式，足以在 Univer 内部往返标题、段落、粗体、表格、列表与图片。

未实现的原因不是接口缺失，而是数据单一真源问题：若把快照写入独立存储，Writer 与 Euro-Office 读不到该内容，同一 Drive 文件会出现两套正文。正确做法是"快照为唯一正文 + 打开其他编辑器时转换"，而快照到 DOCX 的转换依赖 Univer Exchange SDK（商业授权，免费档每月 10 次无水印导出）。因此本轮维持纯文本边界，结构化保存列为独立设计项。

### 验收（隔离站 ds-v1-preview.localhost，真实 HTTP 会话）

编辑用户、只读用户、无权限用户均由普通角色创建，不使用 Administrator 事务：

| 用例 | 结果 |
|---|---|
| 编辑用户加载纯文本草稿，`save_mode=plain`、`can_save=true` | PASS |
| 编辑用户保存，返回新 `content_hash` | PASS |
| 同一修订二次保存（另一标签页） | PASS（417） |
| 修改时间最新但哈希错误 | PASS（417） |
| 富文档（含表格）加载只读并给出原因 | PASS |
| 富文档保存被拒（403） | PASS |
| 只读用户加载只读、保存被拒 | PASS |
| 无权限用户与不存在的记录（403 / 404） | PASS |

保存后回读数据库：纯文本草稿仅含 `<p>`，追加行已落库；富文档仍保留 `<table>`，被拒的扁平化内容未写入。

单测：`test_text_draft.py` 18 条纯函数用例；后端相关集 81 passed / 3 skipped。

