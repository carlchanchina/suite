# Suite 简体中文本地化维护方案

## 目标

在 `carlchanchina/suite` 仓库内持续维护 Suite 的简体中文体验，不创建额外 Frappe App，不修改 `wekona_china`，不把业务源码直接改成中文，并尽量保持与官方 `frappe/suite` 上游兼容。

本仓库的中文工作定位为：**Suite 中文补全与 i18n 修复**，不是重新开发一个中国版 Suite。

## 基本原则

1. 继续使用 Suite 现有 gettext / locale / `.po` 国际化体系。
2. 优先维护各模块现有 `zh.po`。
3. 不直接把英文源码替换成中文。
4. 只有当某个可见英文字符串没有进入现有 i18n/gettext 流程时，才修改源码，让它进入翻译系统。
5. 不修改业务逻辑、数据库结构、API、权限模型和文档模型。
6. 不创建新的中国化 App，不把本项目汉化内容放进 `wekona_china`。
7. 上游更新优先，中文补丁应尽量保持小而清晰，减少未来合并冲突。

## 优先级

### P0：优先完成

- Drive
- Writer / 文档相关界面
- Sheets

这些模块与当前文档中心、标准解析、结构化数据和模板输出流程直接相关。

### P1：第二阶段

- Mail
- Calendar

### P2：暂缓全面处理

- Slides
- Meet

只修明显影响使用的中文缺失，不要求当前阶段做到 100% 覆盖。

## 扫描分类

每次汉化维护前，将可见英文分为四类：

### A. 已存在且已翻译

`zh.po` 已有对应 `msgid` 和有效 `msgstr`。

处理：不修改，除非译文明显错误或术语不统一。

### B. 已存在但未翻译

`zh.po` 中存在 `msgid`，但 `msgstr` 为空或仍为英文。

处理：直接补充简体中文译文。

### C. `.pot` 已存在，但 `zh.po` 缺少对应项

处理：同步或补齐 `zh.po`，保持 gettext 格式正确。

### D. 源码硬编码，未进入 i18n

例如按钮、菜单、提示语直接在 Vue/TS/JS/Python 中写死英文，导致 `.pot` / `zh.po` 无法覆盖。

处理：只做最小必要修改，使字符串进入现有 i18n/gettext 流程，然后再补 `zh.po`。禁止顺手重构业务逻辑。

## 术语基线

以下术语优先保持统一：

- Drive → 文件 / 云盘（根据界面语境统一，不要混用）
- Writer → 文档
- Sheets → 表格
- Slides → 演示
- Mail → 邮件
- Calendar → 日历
- Meet → 会议
- Workspace → 工作区
- Folder → 文件夹
- Document → 文档
- Spreadsheet → 表格
- Presentation → 演示文稿
- Shared → 共享
- Shared with me → 与我共享
- Recent → 最近使用
- Trash → 回收站
- Settings → 设置
- Save → 保存
- Cancel → 取消
- Delete → 删除
- Rename → 重命名
- Download → 下载

避免生硬直译和同一术语在不同页面出现多个中文版本。

## 标准维护流程

每次同步官方 Suite 后：

1. 同步上游代码。
2. 扫描 P0 模块的新增/残留英文。
3. 按 A/B/C/D 四类归档。
4. 优先补 B/C。
5. 对 D 类仅做最小 i18n 修复。
6. 更新相应 `zh.po`。
7. 构建前端并运行现有测试。
8. 在中文语言环境下验收主要页面。
9. 在本文件的“维护记录”中追加本轮结果。

## 验收要求

### Drive

至少检查：

- 左侧导航
- 文件列表
- 新建文件夹
- 上传
- 重命名
- 删除
- 下载
- 分享
- 权限相关弹窗
- 设置
- 空状态
- 错误提示

### Writer / 文档

至少检查：

- 新建文档
- 打开/保存
- 编辑器菜单
- 文档标题
- 分享
- 导出
- 设置
- 常见提示与错误信息

### Sheets

至少检查：

- 新建表格
- 表格菜单
- 行列操作
- 保存
- 导入/导出
- 分享
- 常见提示与错误信息

## 禁止事项

- 不创建 `suite_cn`、`suite_china` 等额外 App。
- 不修改 `wekona_china` 来承载 Suite 基础翻译。
- 不把英文 UI 文案直接替换成中文硬编码。
- 不为了汉化顺带改数据库、权限、API、路由或业务流程。
- 不进行大规模前端重构。
- 不删除现有 Crowdin / gettext 国际化配置。

## 建议的提交粒度

尽量拆成可追踪的小提交，例如：

- `i18n: complete zh_CN translations for Drive`
- `i18n: add missing Writer Chinese translations`
- `i18n: wrap hardcoded Drive strings for gettext`
- `docs: update Chinese localization status`

## 维护记录

### 2026-10-27

建立本维护规范。

当前已确认：

- 仓库：`carlchanchina/suite`
- 默认分支：`develop`
- Suite 已存在 gettext / `.pot` / `.po` 国际化体系
- Drive 已存在 `suite/drive/locale/zh.po`
- 仓库已存在 Crowdin 配置

下一步：先扫描 P0（Drive、Writer/文档、Sheets）可见英文并完成首轮中文补全。

### 2026-10-27：P0 第一轮简体中文补全

同步：本地 `develop` 从 `26f911e79` 快进至 `origin/develop` 的 `976e31f66`，工作开始前无本地改动。本轮只修改 P0 文案、翻译目录、翻译加载及相关测试，没有修改 API、数据库、权限或业务流程。

#### 扫描与修复

按每模块唯一可见文案计数（跨模块重复计数），详情及文件清单见 [P0 审计清单](CHINESE_LOCALIZATION_P0_AUDIT.md)。此为静态源码及动态提示追查，不能代替站点内逐页验收。

|模块|扫描项|A 已有中文|B 空译文/英文|C 模板有、中文缺失|D 硬编码|额外提取缺口|C/D/提取缺口已修复|
|---|---:|---:|---:|---:|---:|---:|---:|
|Drive|246|46|0|19|154|27|200|
|Writer / 文档|151|9|0|2|140|0|142|
|Sheets|433|0|0|0|433|0|433|
|合计（按模块）|830|55|0|21|727|27|775|

额外发现 27 条原源码已经调用 gettext、但旧 `.pot` 未提取的文案。这种情况不符合原四类定义，故单列，不将其冒充硬编码 D；本轮已补入 `.pot` 和中文目录。

另检查原 Drive `zh.po` 全部 225 条：修复 B 类历史空译文 8 条，修订术语 32 条。历史空译文当前没有同名的前端直接引用，不混入上表的当前 UI 数量。

结果：

- 新增应用级 `suite/locale/zh.po`，共 758 条，其中 683 条为相对原 Drive 中文目录新增的中文译文、32 条为修订旧译文、40 条沿用旧中文、3 条保留技术名称/排序符号。加上原 Drive 目录补齐的 8 条历史空译文，本轮新增或修复中文共 723 条（全局去重，不重复计算两份目录中相同的术语修订）。
- 全局去重的硬编码 D 接入 gettext 共 678 条；按模块分别计数为 727 条。模板新增 623 条，原模板内容与 Crowdin 配置保留。
- 根中文目录是合并后 Suite 的应用级目录，当前 `get_all_translations(language)` 接口可读取；保留原 `suite/drive/locale/zh.po` 并同步术语。现有 Crowdin 只同步 Drive/Mail 子目录，不包含根目录，根中文目前随本仓库维护。
- Sheets 新增与 Drive/Writer 相同的翻译加载入口。三个 P0 模块进入页面前等待翻译请求完成，避免首次进入时菜单固定为英文。复用现有翻译 API，没有修改接口。
- 保留文档内部 `Untitled` 等模型值，仅在显示层翻译，避免影响自动命名或协作内容。

#### 已补齐的主要界面文案

- Drive：侧栏、文件列表操作、常用空状态、新建文件夹/链接、上传入口、重命名、移动、删除/恢复/永久删除确认、下载错误、共享权限弹窗、信息及存储/S3/WebDAV 设置。
- Writer：文档列表空状态、文档操作、导出入口、共享入口、工具栏标签及标题/对齐菜单、目录标签页按钮、文档/打印设置、版本与评论入口、保存和常见错误提示。
- Sheets：首页、筛选/搜索及空状态、回收站、共享权限、主要工具栏、行列操作、查找替换、导入导出入口、条件格式/数据验证入口、图表/透视表/命名区域主要操作、快捷键及常见错误提示。

#### 未完成

- 未在已安装 Suite 的中文站点中逐页操作验收，不能据本轮静态补全宣称以上页面已完全通过验收。
- Writer 依赖内置的表格右键菜单、媒体插入及颜色弹窗仍可能有英文；本轮只翻译应用传入的标签，不修改依赖包。
- Sheets 部分高级图表/透视表说明、AI 返回内容、公式帮助、历史操作描述和其他动态拼接文案仍待下一轮扫描。
- Drive 部分上传进度/动态文件操作提示、服务端原始异常及共享外壳应用菜单仍待复核。
- 文件名、用户内容、内部默认标题、公式/格式代码、品牌名称保留原值。

#### 验证结果

- **通过**：应用根中文 758 条、原 Drive 中文 225 条和 Suite 模板 3189 条的 gettext/Babel 解析、重复项与格式检查；两份中文目录无空译文，占位符一致；成功编译临时 `.mo` 并通过 6 个独立中文查表期望。
- **通过**：利用本机缓存的 Vue 编译器和 Babel 解析器，对 86 个已跟踪的改动 Vue/JS/TS 文件进行脚本/模板编译语法检查；新增 runtime 与测试另经 TypeScript 转译语法检查。
- **通过**：直接执行三模块实际 runtime 与共享翻译函数的隔离行为检查 6 项，覆盖等待异步中文表、占位符替换及复用已有语言表；`git diff --check`。
- **已新增、未运行成功**：`frontend/src/apps/sheets/runtime.test.ts`，覆盖加载完成时序、复用语言表及错误传播。正式 Vitest 相关测试命令因缺少 `vitest` 退出 127；Drive 文件页/列表与 Sheets 图表相关现有测试同样未能启动。
- **未通过环境准备**：`yarn install --frozen-lockfile` 遇到依赖仓库连接故障；尝试离线缓存及 npm 官方仓库后仍未完成安装，未修改锁文件。
- **构建受阻**：`yarn build` 在 prebuild 阶段因缺少 `@workadventure/noise-suppression` 资源退出 1，尚未进入 Vite 构建，不能宣称构建通过。
- **类型检查受阻**：`yarn exec tsc --noEmit` 找不到 `tsc`。仓库没有前端 lint 脚本，因此没有前端 lint 通过结论。
- **站点 locale 编译受阻**：尝试 `bench compile-po-to-mo --app suite --locale zh`，当前目录不是 bench，未加载 Frappe 命令。独立 `.po` 编译校验已通过；仍需在实际 bench 中生成站点使用的 locale 并验收。

后续先恢复依赖安装，执行前端构建、类型检查与相关 Vitest，再在中文站点逐页验收；不要将本轮结果标记为最终全量中文验收通过。


### 2026-10-29：后续 Drive 故障修复期间的验证补充

用户后续要求修复 ONLYOFFICE 打开/保存及指定 JPEG 预览，已另行完成并部署，详见 [Office/图片验收记录](audits/ONLYOFFICE_DRIVE_ACCEPTANCE_2026-10-29.md)。这是后续授权的功能修复，不计入前一轮 B/C/D 翻译数量。

利用服务器已安装依赖的隔离副本，前端完整构建通过，Drive 62 项测试通过，Office 后端 30 项测试及相关 Python lint 通过。此前本机缺依赖的构建阻塞不再适用于此次服务器构建；类型检查仍受既有 TS6305/TS5101 配置阻塞，仓库无前端 lint 脚本。此结果不替代 Writer/Sheets 中文逐页验收，也不将第三方编辑器的中文界面计作 Suite gettext 翻译补全。

### 2026-10-29：GitHub main 收尾验证

将全部待提交源码同步至服务器隔离环境后重新验证：前端全套 227 个测试文件中 226 个通过、1 个跳过，共 **2885 项通过、1 项跳过**，包含本轮 Sheets runtime 测试。完整前端构建通过。两份中文目录及模板共 758 / 225 / 3189 条再次通过 Babel 检查，中文目录编译 `.mo` 并独立查表通过。Office 后端 30 项测试及相关六文件 Ruff 检查通过。类型检查仍为前述既有配置限制，未在业务站点执行全量后端集成测试。

已检查官方新增 5 个提交，均为 Meet 改动，本轮不混入 P0/Office 发布；自有 main/develop 的职责与后续同步流程见 [Git 上游维护说明](GIT_UPSTREAM_WORKFLOW.md)。前述“本机无法启动正式 Vitest/构建”为早期环境记录，本次服务器隔离环境已完成正式验证；中文逐页覆盖范围的限制仍保留。

### 2026-11-02：Drive PDF 工具 V1 文案

随独立功能分支新增 PDF 工具、合并排序、后台状态、Stirling 设置及错误提示的 gettext 接入。应用根中文及原 Drive 中文各补充 76 条译文，模板补充 75 条缺失条目；保留既有内容和 Crowdin 配置，不重排旧目录。中文术语继续采用“云盘、文件夹、保存”等基线。此为新增 PDF 功能，不改变前一轮 P0 扫描数量。功能与验证范围见 [Stirling-PDF 说明](STIRLING_PDF.md)。

### 2026-12-17：S2.1 中文翻译外置盘点 + 译文缺口补齐

按 `wekona-workspace/docs/governance/SUITE-UPSTREAM-STRATEGY.md` 的 S2.1 盘点 `git diff 624a166558..HEAD` 中 116 个被修改的官方文件，实测结论：

- 70+ 个 Drive / Sheets / Writer 官方 `.vue/.js` 文件的改动**不是直接写入中文文案**，而是把原本的英文串用 `__('...')` 包裹并引入 `translate as __`（全部 123 个前端改动文件中，只在 2 个测试文件里出现新增中文硬编码）。中文译文本身已经存放在 `suite/translations/zh.csv`、`suite/locale/zh.po`、`suite/drive/locale/zh.po`。
- frappe-ui 的 `Button` / `Dialog` / `FormControl` 等组件不会自动翻译传入的 `label` / `title` / `placeholder`，`__()` 调用点就是翻译入口。因此**不能**把这些官方文件直接还原成上游原版，否则中文界面会整体退回英文；真正的外置需要单独的编译期自动 i18n 层（属后续设计，不在本次改动范围）。
- 本轮补齐：对三个应用的全部 `__()` 字面量（864 条）与三份中文目录交叉核对，发现 22 条缺失译文（Drive PDF 工作台与 Office 转换设置、Sheets/Writer 源文档导入失败提示、Writer 导航栏等），已按既有术语基线补入 `suite/translations/zh.csv`（Frappe 直接读取该文件，无需 `.mo` 编译）。
- 新增离线守卫测试 `suite/tests/test_zh_translations.py`：扫描 Drive / Sheets / Writer 的 `__('...')` 字面量，校验每条都有非空中文译文、占位符 `{n}` 不丢失、`zh.csv` 行格式与 msgid 不重复；无需 bench、node_modules 或 gettext 编译即可运行。
- 验证：`python3 -m unittest suite.tests.test_zh_translations` 4 项通过；`git diff --name-status 624a166558..HEAD | grep ^M | wc -l` 保持不变（官方文件未改动）。

### 2026-12-18：S2 官方前端翻译外置落地（编译期 i18n overlay）

- 新增 `frontend/i18n-patches.json` + `frontend/scripts/i18n-patches-plugin.ts`：把原本散落在 83 个官方/混合前端文件里的 `__()` 包装与 `translate as __` 导入改为编译前内存注入；插件同时接入 `frontend/vite.config.ts` 与 `frontend/vitest.config.ts`。
- 62 个纯翻译官方前端文件已恢复为上游基线（相对 `624a166558` 零差异）；其余 34 个带功能补丁的官方前端文件仅保留功能 diff，官方前端改动文件数由 96 降至 34，前端差异行数由约 1767 降至约 856（不含新增组件/测试）。
- 新增 `frontend/src/test/i18nPatches.test.ts` 与 `suite/tests/test_zh_translations.py` 中的 manifest 应用校验：每条替换必须恰好命中一次；`PATCHES.yaml` 校验脚本同时保证 `frontend/i18n-patches.json` 登记在清单中。
- 验证：`python3 -m unittest suite.tests.test_zh_translations` 6 项通过；前端完整 Vitest 236 个文件（2932 项通过、1 项跳过）通过；`npx vite build` 构建通过；PATCHES 校验与单测通过。
- 维护方式：上游更新若导致 overlay 替换不再唯一命中，Vite/Vitest 构建与 `i18nPatches.test.ts` 会立即失败并指出文件名和条目，需更新 `frontend/i18n-patches.json`；不要再把 `__()` 包装直接写回官方文件。
