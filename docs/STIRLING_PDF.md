# Drive × Stirling-PDF V1

## 架构与范围

Drive 始终负责 File、文件夹、访问权限、配额及最终存储；ONLYOFFICE 保留 Office 在线编辑职责；Stirling-PDF 仅处理临时输入/结果；MinerU / Wekona Documents 的解析和审核链路保持原样。

```mermaid
sequenceDiagram
    actor User as 用户
    participant UI as Drive
    participant API as Suite PDF Adapter
    participant Job as Frappe long worker
    participant Engine as Stirling-PDF
    participant Store as FileManager（Disk/S3）
    User->>UI: PDF 工具 / 多选合并（排序、文件名）
    UI->>API: 操作、源 File ID、目标文件夹
    API->>API: 检查登录、源 read、目标 upload
    API->>Job: 持久任务 + 提交后排队
    Job->>Store: 受限流式读取源文件
    Job->>Engine: 重新检查 read 后 multipart 上传
    loop 引擎异步任务
        Job->>Engine: 重新检查 read 后查询状态
    end
    Engine-->>Job: 结果文件 ID
    Job->>Engine: 重新检查 read 后按固定接口下载
    Job->>Store: 重新检查 read/upload、配额、上传校验，创建新 File
    Job->>Job: 同一事务记录输出 ID 和 Completed
    UI->>API: 读取自己的任务状态
    API-->>UI: 状态及可访问的新 File ID（无引擎凭据/URL）
```

六项操作固定映射到部署版本 3.2.2 的接口，不接受客户端传入任意 endpoint 或下载 URL：

|操作|接口|输出|
|---|---|---|
|压缩|`/api/v1/misc/compress-pdf`|PDF|
|合并|`/api/v1/general/merge-pdfs`|PDF，保持传入顺序|
|拆分|`/api/v1/general/split-pages`|一个或多个 PDF|
|OCR|`/api/v1/misc/ocr-pdf`|可搜索 PDF，已有文字页跳过|
|PDF 转 Word|`/api/v1/convert/pdf/word`|DOCX|
|添加水印|`/api/v1/security/add-watermark`|文字水印 PDF|

高级 PDF 编辑使用独立的手动交接流程。仅在启用 PDF 工具且管理员配置 `stirling_pdf_editor_url` 后显示：配置值必须是获批准的自托管 Stirling 浏览器入口，不是内部 API URL。Suite 不传递 File ID、会话票据、API Key 或文件给 Stirling；用户下载副本、手动导入编辑并下载导出件，再回到 Drive 上传。未验证 3.2.2 存在可靠的编辑器深链或回调；REST API Key 不等于浏览器登录。登录/OIDC 由 Stirling 自己管理。

交接票据绑定当前账号、源 File、文件夹和 SHA-256，30 分钟过期，回传消费一次。Redis 不保存 PDF 字节；下载文件与 Stirling 端副本由用户按企业策略清理。下载和回传重新检查源的权限及字节哈希；上传复用 Drive 校验、配额与新对象写入，不覆盖源文件。Drive PDF Job 记录人工交接、源与输出哈希、编辑人和时间，无需新增字段或迁移。文件上限 32 MiB。禁用配置即可关闭入口和现有票据。

发布前在 Cal DEV 使用合成 PDF 验证 3.2.2 登录、手动导入和导出，验证过期、跨账号、权限撤销、源变化和重复回传，并比较原件 SHA-256。不要把有签章的原件与编辑副本混用；未批准的外部服务不允许接收企业文件。

## 配置

合并并在测试环境迁移后，进入 Drive → 设置 → 管理 → 存储空间 → Stirling-PDF：

- 启用 Stirling-PDF（默认关闭）。
- 服务地址（默认空，例如 `https://pdf.example.com`；当前部署地址不写入源码）。
- API 密钥：Password 字段，Frappe 加密保存。保存后不回显，留空保留原值。
- 保存 PDF 设置；随后测试连接。测试使用**已保存/已覆盖的有效配置**，不是尚未保存的输入。

连接检查既访问公开 `/api/v1/info/status`，也访问受保护的只读 `/api/v1/ui-data/ocr-pdf`，不会把公开健康检查成功误认为 API 鉴权成功。普通用户只得到 enabled 布尔值。

站点配置优先于 Single 设置，按键是否存在判断；显式 `0` 和空密钥也会覆盖：

|站点键|含义|默认值|
|---|---|---|
|`stirling_pdf_enabled`|启用/禁用|Single 设置|
|`stirling_pdf_server_url`|服务地址|Single 设置|
|`stirling_pdf_api_key`|服务端密钥|Single Password|
|`stirling_pdf_max_bytes`|总输入及结果大小上限（字节）|100 MiB，配置范围 1 KiB～512 MiB|
|`stirling_pdf_timeout`|引擎处理截止时间（秒）|600，范围 10～900|

通过站点 console 输入 Secret 时使用隐藏输入，不将密钥放入命令参数、命令历史、源码或报告：

```python
from getpass import getpass
from frappe.installer import update_site_config
update_site_config("stirling_pdf_api_key", getpass("Stirling API key: "))
```

移除对应站点覆盖键后，数据库设置重新生效。站点配置文件须由维护账号保管。测试连接和设置 API 都复用现有 Drive 管理设置写权限。

## 任务、输出和权限

- 任务 API：`suite.drive.api.stirling_pdf.start_job` / `get_job`；状态为 Queued、Running、Completed、Failed。只有创建者可以经任务 API 查询，且每次仍检查源及输出文件 read 权限。
- 最多 20 个输入文件；单个操作恰好一个 PDF，合并至少两个、不接受重复 ID。每个用户/来源的请求按既有 Frappe rate limiter 限制提交频率。
- 回存默认使用首个源文件所在文件夹；调整合并顺序不改变输出文件夹。无上传权限时可选择“另存到我的文件夹”。只读源允许在自己可上传的文件夹生成副本。
- 仅接受 Active、已上传、未加密的有效 PDF。源文件经 `FileManager.get_file(..., stream=True)` 读取，兼容本地磁盘、S3 和 S3 站点中的磁盘附件。元数据和实际读入大小双重限制。
- 合并始终 `orderProvided`。拆分接受 `all` 或页码/范围，例如 `2,5` 表示在第 2、5 页后切开。
- 默认名为 `源名-压缩.pdf`、`源名-OCR.pdf`、`源名-加水印.pdf`、`源名.docx`、`合并文件-日期.pdf`；多段拆分加序号。重名通过现有 Drive 命名规则处理，物理对象另以新 File ID 命名，避免覆盖原件或共享 blob。
- 每个结果都是新的私有 Frappe File。重用现有上传校验、存储所有者锁、配额、FileManager 上传及文件夹大小统计；发布失败回滚新文件及元数据，源文件不参与删除或替换。
- 持久 `Drive PDF Job` 保存源 ID（有序 JSON）、Suite 操作、Stirling 固定操作路径、创建者/创建时间、状态、目标文件夹及输出 File ID。没有 API Key、JWT、临时 URL 或引擎输出内容。管理员通过既有角色读取审计记录。
- worker 将本次连接的输出事务设为 READ COMMITTED，结束时恢复原 SESSION 默认，确保轮询中的撤权/禁用及存储锁后的配额检查看见其他连接最新提交；不提前提交部分输出。

## 异步与故障处理

Suite 本身总是后台任务，不把长操作留在浏览器请求中；需要 `long` 队列 worker 和正常 scheduler。OCR 及总输入 ≥8 MiB 使用 Stirling 的 `async=true`，也兼容引擎直接返回文件。任务 ID 可包含用户命名空间（如 `admin:`），作为单个路径段编码。

异步结果只取固定 job/files 接口返回的文件 ID，再请求固定下载接口；不跟随响应中的 URL。所有请求禁止重定向，服务端注入 `X-API-KEY`，不会把上游异常正文或凭据写入错误信息。超时、401/403、不可达及无效结果会得到明确且经过清理的错误状态。

拆分 ZIP 不落地解压引擎文件名，输出重新命名；校验解包后总字节数、文件数量（最多 100）及 PDF 内容。Word 结果校验 OOXML 结构和解包大小。临时磁盘目录自动清理。Stirling 自身仍可能按其缓存保留策略短期保留输入/结果；本集成不调用会影响其他任务的全局清理接口，也不把其缓存当作主存储。

Suite worker 超时为 20 分钟；每 5 分钟协调 Running 超过 30 分钟、Queued 超过 24 小时的任务为 Failed，避免进程被杀后审计一直 Running。过期或失败重新提交会产生新任务，不重放已发布输出。

OCR 语言数据必须预先安装在 Stirling；英文默认可用，简体中文选项要求 `chi_sim`。V1 不安装字体/语言包，也不修改引擎登录、安全策略或 Docker 配置。

## 验证和发布边界

测试与命令、版本/鉴权检查及实际结果见 [V1 验收报告](audits/STIRLING_PDF_V1_ACCEPTANCE_2026-11-02.md)。源码在 `codex/stirling-pdf-drive-integration`；本轮仅提交 PR，不合并 main，不部署生产。

正式部署需在 PR 审核后另行安排：备份、迁移 Single 新字段及 Drive PDF Job、构建前端、重启 worker、确认 scheduler，再在测试环境配置服务端密钥并验收。部署前仅拉取 Git 不会自动完成这些步骤。
