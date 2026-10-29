# Drive / ONLYOFFICE 修复与线上验收（2026-10-29）

## 结果

已部署到 `192.168.10.204` 的 `carl` 站点。用户提供的 Excel 可进入 ONLYOFFICE 编辑器；使用专用副本分别完成 S3 Excel、磁盘 Word 的真实编辑、保存、服务端重新读取验证。指定 JPEG 已在原链接实际显示（3804×5706）。原始报价单及 Word 源文件未编辑，验收前后 SHA-256 一致。

本次是用户后续授权的 Office/预览故障修复，独立于此前 P0 中文补全。没有新建 App、修改数据库结构、全局站点地址或业务权限规则；复用现有 Drive 权限与存储路径。未修改 ONLYOFFICE 容器配置。

## 已确认并修复的原因

1. 编辑器 SDK 需要容器的字符串 ID，原代码传入 DOM 对象，导致空白且不抛错。改为稳定唯一 ID，并处理就绪、错误、超时、文件切换及卸载。
2. `word/cell/slide` 应填入 `documentType`，原代码混用 `type`。按实际文件扩展名提供正确配置。
3. 上传 DOCX 被普通打开/分享路径送往原生 Writer。现在依据 `content_doctype` 区分原生文档与 Office 文件，保留原生应用路由。
4. 原 S3 写回 key 与实际读取 key 不同，且启用 S3 后可能错误处理磁盘附件。改为通过现有事务式存储覆盖入口写回，维护元数据、配额及操作记录。
5. Document Server 的 Bearer JWT 被 Frappe 当作普通 OAuth 凭据拒绝。仅对专用下载/回调路径注册签名认证，绑定文件、用户、用途、文档 key 与有效期，并复查现有读写权限。
6. JSON 回调请求的 URL 参数不会自动并入 Frappe JSON 参数字典，原必填参数会缺失。显式读取 query 参数，并返回 ONLYOFFICE 要求的顶层 `{"error":0}`。
7. 默认生成的 Tailnet 地址实际指向另一服务，返回缺少 ONLYOFFICE 方法。仅增加站点专用 `onlyoffice_internal_base_url=http://192.168.10.204:8000`；不修改全局 `host_name`。局域网下载与签名转换已成功。
8. 保存采用独立新 blob，再在事务中发布新版本；不原地覆盖或删除旧 blob，避免影响 Frappe 去重后共享同一地址的其他附件。下载前捕获期望版本，拒绝并发陈旧写回。磁盘回滚删除新 blob，保留旧内容。
9. 开启 `editorConfig.customization.forcesave`，点击“保存”触发 status 6 写回；关闭最后一个编辑器的 status 2 仍走同一受保护路径。
10. 指定 JPEG 同时有两处问题：`JPG/JPEG` 未映射到图片组件；图片 GET 携带 JSON/站点专用请求头，重定向到外站后触发失败的 CORS 预检。新增类型别名，删除多余请求头，继续使用浏览器默认同源会话。没有改图片记录或重新上传图片。

## 线上验收证据

|项目|实际操作及独立结果|
|---|---|
|用户原 Excel `893437930a`|打开原链接，ONLYOFFICE 表格工具栏与内容实际呈现；未编辑原件|
|S3 验收副本 `06c06aa327`|在 Z100 写入 `OO-SAVE-VERIFIED-20261029`，保存并退出后，经 FileManager 重新读取 S3，openpyxl 验证内容一致|
|点击保存即时写回|再次打开同一副本，在 Z101 写入 `OO-FORCESAVE-VERIFIED-20261029`，点击保存并保持编辑器打开；File.modified 已更新为 `2026-10-29 14:49:44.333138`，随后独立解析实际文件验证两个标记均存在|
|磁盘 Word 验收副本 `cc021196a0`|真实 Word 编辑器输入 `OO-DOCX-DISK-VERIFIED-20261029`，保存退出；重新读取实际 DOCX 的 XML 找到标记，URL 切换到 `/private/files/office-4662bfbbc249e3df2d0d.docx`|
|指定 JPEG `98b1f8e43d`|原链接实际显示图片，浏览器解码 3804×5706；内容接口 200/image/jpeg，1,689,961 字节|
|配置入口|设置 → 管理 → 存储空间下方已有 ONLYOFFICE 区块和实际服务器 URL；Secret 留空显示且空值不覆盖已有密钥|
|无配置/编辑器失败|前端自动化测试覆盖无配置、异步错误与超时进入 Microsoft 回退；未关闭线上服务做破坏性模拟|

原文件独立校验：

- Excel `893437930a`：12,693 字节，SHA-256 `d13ae51edb01d04cabc0714375a0ecb5ebd271367f88fe06c262791ab6c0a1c2`，Z100/Z101 均为空，修改时间未变。
- Word 源文件 `627c0e79e7`：36,878 字节，SHA-256 `384cd6d6fbdf2c351077a06ce189c3222fb53ee35c8400be2aae44127f917bf2`，没有验收标记，修改时间未变。
- Excel 最终副本：14,138 字节，SHA-256 `caf14f431e31c3ca633dfb5a39e05eb19c081f9b0dc12e8a84b973a60aa24c21`。
- Word 已保存副本：40,267 字节，SHA-256 `bd247228c3734b63e83ca884531f884a9de64289fdafa27cfbe7a695ed93b994`。

保留上述明确命名的验收副本作为证据。首次普通上传 Word 曾被框架去重到原件地址，发现后未编辑该副本，改用独立内容副本验证。

## 代码文件

Office 核心：

- `suite/drive/api/onlyoffice.py`：签名配置、会话、下载、认证、回调及写回适配。
- `suite/drive/webdav/put.py`：复用事务式覆盖流程，增加 Office 版本检查和保留旧 blob 的写入选项；普通 WebDAV 默认行为不变。
- `suite/hooks.py`：仅注册专用 Office 认证 hook。
- `suite/drive/api/files.py`：允许上传的二进制 Office 下载，保留原生文档下载限制。
- `suite/drive/api/product.py`：支持清空 URL 禁用集成，空 Secret 保留原值。
- `frontend/src/apps/drive/components/FileTypePreview/MSOfficePreview.vue`：编辑器生命周期和回退。
- `frontend/src/apps/drive/utils/files.js`、`frontend/src/apps/drive/ui/drive/js/utils.js`：上传 Office 的打开/分享路由。

图片：

- `frontend/src/apps/drive/components/FileRender.vue`：兼容 JPG/JPEG 类型。
- `frontend/src/apps/drive/components/FileTypePreview/ImagePreview.vue`：删除触发外站预检的请求头。

测试：

- `suite/drive/api/tests/test_onlyoffice.py`。
- `frontend/src/apps/drive/components/FileTypePreview/MSOfficePreview.test.ts`。
- `frontend/src/apps/drive/components/FileTypePreview/ImagePreview.test.ts`。
- `frontend/src/apps/drive/components/FileRender.test.ts`。
- `frontend/src/apps/drive/utils/openEntity.test.ts`。
- `frontend/vitest.config.ts`：测试图标 alias。

之前已存在的设置区块及 Drive Disk Settings 字段保留。上述部分文件同时包含前一轮中文补全，不能把整个工作目录差异全部归为 Office 修复。

## 验证与部署

在服务器隔离副本 `/tmp/suite-office-repair-20261028` 使用实际安装依赖执行：

- `frontend: yarn test src/apps/drive`：**9 文件、62 测试通过**；图片请求回归先失败后通过。最后补充恢复 URL spy 后，该测试再次通过。
- `frontend: yarn build`：**通过**，包含 Vite 主构建及 service worker 构建。现有字体资源、crypto 浏览器 external 等警告仍存在。
- ONLYOFFICE Python unittest：**30 测试通过**，包含签名、权限撤销、用途范围、只读限制、URL/重定向约束、JSON query、并发版本与磁盘/S3 共享 blob 保护。使用模拟数据库，未在业务站点运行集成测试套件。
- `ruff check`：Office 后端及相关六文件 **通过**。
- `git diff --check`：**通过**。
- `tsc --noEmit`：**受既有项目配置阻塞**，TS6305（vite.config.d.ts 未从引用项目构建）及 TS5101（TypeScript 6 的 baseUrl 弃用）；未修改无关类型配置。仓库无前端 lint 脚本。
- 前后端专项代码审查已通过；未进行全 Suite 多用户集成回归。

部署到 `/home/frappe/pilot/benches/dev-bench/apps/suite`。前端产物同步保留旧 hash 资源，避免已打开页面请求旧 chunk 失败。站点为 `carl`。未提交或推送本地 Git 改动。

部署前备份：`/home/frappe/onlyoffice-repair-backup-20261028-1600`，包含原相关源码、前端产物及站点配置备份；配置备份仅维护账号可读。报告不包含 JWT、会话 token 或 Secret。

## 使用范围与后续事项

- 可编辑：有写权限的私有上传 `docx/xlsx/pptx`。业务字段绑定附件、公共文件、外部 URL、旧 Office/OpenDocument 格式为只读，避免破坏父业务字段引用或发生隐式格式转换。原生 Writer/Sheets/Slides 继续走各自应用。
- Microsoft 回退入口已恢复，但其公网服务必须能够访问源地址；局域网部署不保证 Microsoft 预览成功。
- Office 保存保留旧 blob，以保护共享引用及事务安全；**物理存储会增长，本轮没有实现旧版本自动回收**。后续需采用引用感知的保留/清理策略，不能直接删除旧路径。
- 图片请求的跨域故障已修复；图片组件原有的其他下载异常仍缺少完整可见错误处理，不代表所有外站图片都支持 CORS。
- 24 小时会话有效期；长时间停留后应重新打开文件获取新会话。未验收跨天持续编辑与多人长会话。

## GitHub 收尾补充

2026-10-29 将完整待提交工作树同步到隔离环境，重新执行全套前端测试：**2885 通过、1 跳过（226 测试文件通过、1 文件跳过）**；全量前端构建、Office 后端 30 测试、相关六文件 Ruff、gettext 解析与中文 `.mo` 编译均通过。此次为自有 main/develop 发布收尾，不引入官方新增加的 5 个 Meet 提交。后续分支维护方式见 [Git 上游维护说明](../GIT_UPSTREAM_WORKFLOW.md)。前文“未提交或推送”是现场部署时状态；GitHub 收尾以实际 Git 提交及远程分支为准。
