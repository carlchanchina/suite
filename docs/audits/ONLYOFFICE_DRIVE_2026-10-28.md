# Drive / ONLYOFFICE 现场排查（2026-10-28）

> 后续状态：本文件保留初次排查历史。2026-10-29 已完成修复、部署及真实保存验收，最新结论见 [修复验收记录](ONLYOFFICE_DRIVE_ACCEPTANCE_2026-10-29.md)。

## 结论

集成代码已经写入当前工作目录，运行站点也加载了配置入口和编辑器脚本；不是“完全没有安装”。但前端初始化、Word 打开路径和保存回调尚未形成可验收的闭环。当前不能认为在线编辑/保存已完成。

首轮只检查代码和运行站点，未修改应用逻辑、存储配置或原文件内容。收到具体失败 JPEG 链接后，已完成文末所述的本地最小修复；未提交、推送或部署。

## 已存在的开发改动

相对当前 HEAD `976e31f66`，ONLYOFFICE 相关改动涉及以下 6 个文件，均尚未提交（部分文件同时包含此前中文补全）：

- `frontend/src/apps/drive/components/Settings/BackendSettings.vue`：新增配置区块与保存参数。
- `frontend/src/apps/drive/components/FileTypePreview/MSOfficePreview.vue`：尝试 ONLYOFFICE，失败后准备回退 Microsoft。
- `suite/drive/api/product.py`：允许保存服务器 URL / JWT Secret。
- `suite/drive/doctype/drive_disk_settings/drive_disk_settings.json`：新增单例设置字段。
- `suite/drive/doctype/drive_disk_settings/drive_disk_settings.py`：字段类型声明。
- `suite/drive/api/onlyoffice.py`：新文件，包含配置、下载、保存回调和写回逻辑。

`Drive Disk Settings` 的 `issingle=1`，数据本来就存于 `tabSingles`，不应以不存在 `tabDrive Disk Settings` 判断“未建表”。同步 DocType 字段元数据和保存单例值是两个步骤。此前 None 的确切原因无法仅凭现在的结果追溯；当前配置读取已成功，不应继续以“缺单例专属表”作为故障结论。

## 现场验证

站点：`http://192.168.10.204:8000/drive`。

|检查项|结果|
|---|---|
|设置入口|已显示，在“设置 → 管理 → 存储空间”的下方，需要向下滚动|
|ONLYOFFICE 地址|界面实际值为 `http://192.168.10.120:8084`，不只是 placeholder|
|JWT Secret|界面主动清空密码显示；`get_config` 返回签名配置，说明后端当前能读取到非空 Secret。未读取或输出明文，未验证它与服务端配置一致|
|Document Server 健康检查|`/healthcheck` 返回 `true`|
|Excel 编辑配置接口|返回 HTTP 200、`mode=edit`、`fileType=xlsx` 和已签名配置|
|Excel 实际打开|复现空白；`window.DocsAPI` 已存在，但页面没有编辑器 iframe，预留容器无 ID 且无子元素|
|文件与回调基地址|当前配置返回 `https://carl-1.taila47902.ts.net`，不同于浏览器访问的局域网地址；尚未验证 ONLYOFFICE 容器能否访问此地址|
|实际 JPG 预览|双击 `s3-test/HAF J0053-9.jpg` 后正常显示，浏览器解码尺寸为 2480×3493，内容接口 HTTP 200 / image/jpeg|
|其他 JPG 抽查|另 4 个磁盘/S3 图片引用的内容接口均返回 HTTP 200、有效 JPEG 文件头；不代表所有图片已逐一验收|
|原文件保存写回|未操作。已有确定的写回路径问题，不能以业务原文件尝试验证成功|

所有配置响应均仅记录状态和非敏感字段，未记录 JWT、下载 token 或密钥。

## 确定的问题

### 1. 编辑器容器参数错误，导致空白且不回退

`MSOfficePreview.vue:104` 调用：

```js
new window.DocsAPI.DocEditor(ooContainer.value, message.config)
```

实际加载的 SDK 对第一个参数执行 `document.getElementById(placeholderId)`，预期为字符串 ID。当前传入 DOM 对象，且模板容器本身没有 ID，找不到目标节点，因此不创建 iframe。SDK 在目标不存在时没有抛错，外层 catch 不会运行，`onlyofficeReady` 仍为 true，Microsoft 回退也不会出现。

修复应为稳定、唯一的容器 ID，加明确的加载/就绪/失败处理和卸载清理；不能只以构造函数“没抛错”判断成功。

### 2. 配置字段混淆

`onlyoffice.py:153-155` 将 `word/cell/slide` 放入 `type`；应使用 `documentType` 表示文档类型，`type` 表示 desktop/mobile/embedded 等编辑器形态。当前配置响应确实缺少 `documentType`。SDK 可以从部分文件扩展名推断文档类型，但当前字段仍不符合其接口约定，不能依赖推断掩盖错误。

### 3. 上传 Word 的正常打开路径仍送往 Writer

`frontend/src/apps/drive/utils/files.js:160-164` 对所有 `file_type === 'Document'` 跳转 `writer-document`，没有只限 `content_doctype === 'Writer Document'`。因此上传 DOCX 的普通打开路径不一定进入修改过的 Office 预览组件。修复应区分上传的二进制 Office 和 Suite 原生文档，保留原生 Writer/Sheets/Slides 路由。

此项为源码确认，本轮未点击已有 Word 进入可能包含导入流程的 Writer 页面。

### 4. 保存目标与读取目标不一致

`onlyoffice.py:244-246` 在启用 S3 时以 `get_s3_key(file.file_url)` 生成写回目标。然而 Drive 原文件读取使用 `storage_key(file.file_url)`。

针对现场 Excel 的 URL，直接执行现有纯存储辅助函数得到：

```text
读取 key：/893437930a
写回 key：/api/method/suite.drive.api.s3.fetch?path=/893437930a
二者不同
```

这会将内容写入另一个对象，原文件不更新。另一个问题是：启用 Drive S3 并不意味着每个文件都在 S3；`/private/files/...` 的框架附件仍在磁盘，但当前回调也会把它们写到 S3。需要复用现有存储定位规则，正确区分 S3 对象、磁盘附件和公共文件，并处理元数据、并发、原子替换及配额一致性后再验收。

### 5. 保存回调尚不具备可靠验收条件

`onlyoffice.py:208-229`：

- 只校验 URL 中的 Drive token，没有验证 Document Server 回调 JWT。
- 对回调 `url` 直接 `requests.get`，没有限定文档服务器来源或重定向目标；当前允许编辑文件的用户可以取得 token，这个 token 不能替代服务器回调认证。
- Python 方法返回 `{'error': 0}`，还需要验证 Frappe 最终响应是否包裹在 `message` 中，确保符合 ONLYOFFICE 要求的顶层响应格式。此项尚未发送真实保存回调，不能写成已复现的响应故障。
- 未见本集成的自动化回归测试；未验证过完整的编辑→回调→读取/下载原文件链路。

## 图片问题的当前判断

首轮对 `HAF J0053-9.jpg` 的抽查没有复现故障，原图片组件也未被 ONLYOFFICE 改动替换。随后用户提供具体失败文件，已确认存在附件类型兼容问题，见文末。

但 `ImagePreview.vue` 对非成功响应或请求异常没有完整的错误状态处理，失败时可能持续加载，看起来像“不支持预览”。这是一处现有可观测性缺口，不能据此断言它就是用户先前图片失败的原因。若失败的是另一张产品图，需要文件名/所在文件夹继续针对性排查，不能通过修改存储路径或重传覆盖来猜测修复。

## 建议的最小处理顺序

1. 保留当前配置，不重新安装服务，也不重复修改单例表结构。
2. 修复容器 ID、配置字段及编辑器就绪/错误生命周期。
3. 修复上传 Office 与 Suite 原生文档的路由区分。
4. 修复并测试回调认证、响应格式和存储写回目标。
5. 使用专用测试副本验收 DOCX/XLSX：编辑一处 → 退出编辑器等待保存 → 重新下载原文件并检查内容；磁盘与 S3 各测一份，并测试只读账号。
6. 再验证失败回退；Microsoft 必须能从其公网服务访问源文件，局域网地址本身不能保证回退可用。
7. 对具体失败图片补充可见错误和复现测试。

不建议在只修到“编辑器能出现”时宣布集成完成。


## 后续：已定位指定 JPEG 并完成本地修复

用户提供：`http://192.168.10.204:8000/drive/f/98b1f8e43d/pexelsphoto8059376-jpeg`。

现场复现“无法打开文件 / Previews are not supported for this file type”。该文件属于 `Item/SKU007` 附件，元数据为：

- 文件名：`pexels-photo-8059376.jpeg`
- `file_type`: `JPG`（框架附件的扩展名类型，而非 Suite 的语义类型 `Image`）
- `mime_type`: 空；`file_size`: 0；外部公开图片 URL
- 原文件内容接口：HTTP 200，`image/jpeg`，1,689,961 字节，JPEG 文件头有效。

根因在 `frontend/src/apps/drive/components/FileRender.vue`：类型支持检查和预览选择都只识别 `Image`，没有识别 `JPG`/`JPEG`，因此在图片组件加载前直接拦截。与 ONLYOFFICE 服务无关，也不是 JPEG 文件损坏。此前另一张图类型为 `Image`，故表现不同。

本地修复：仅在现有渲染映射中增加 `JPG`、`JPEG` 两个别名，复用原 `ImagePreview`。没有修改附件记录、图片 URL、文件内容、数据库、权限或 Office 集成。

相关文件：

- `frontend/src/apps/drive/components/FileRender.vue`：新增两项兼容映射。
- `frontend/src/apps/drive/components/FileRender.test.ts`：新增 6 项预览选择/大小限制/回退测试，输入使用该实际附件的关键元数据；冻结输入，避免修复依赖数据改写。
- `frontend/vitest.config.ts`：增加 `alert-circle` 图标测试 stub 别名，使真实组件可在测试中加载。

验证：实际 Vue 编译 + SSR 隔离测试，修复前 3 项失败、3 项通过；修复后 6 项全部通过。图片组件被 stub，此测试验证分流而非网络解码；实际图片内容另在运行浏览器独立解码验证。`git diff --check` 与 Vue/脚本语法编译通过；独立代码审查未发现回归。正式 `yarn test src/apps/drive/components/FileRender.test.ts` 仍因缺少 `vitest` 退出 127。

部署状态：修复只在本地源码，运行站点尚未构建部署，原链接因此仍显示原错误。需要部署前端资源后，以同一链接验证实际页面加载图片；不能将本地测试通过称为线上修复完成。
