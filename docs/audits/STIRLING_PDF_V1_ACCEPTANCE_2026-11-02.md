# Drive × Stirling-PDF V1 验收记录

日期：2026-11-02（Asia/Shanghai）。分支：`codex/stirling-pdf-drive-integration`。仅提交 PR，不合并或部署生产。

## 只读环境检查

通过维护入口检查现有容器和公开接口，未修改 Stirling 登录、Docker、安全配置或业务站点配置。

|项目|实际结果|
|---|---|
|当前服务地址|`http://100.106.198.84:8081`，仅此部署记录使用；应用源码无固定地址|
|`/api/v1/info/status`|HTTP 200，`status=UP`，版本 3.2.2|
|`/swagger-ui/index.html`|HTTP 200|
|`/v1/api-docs`|HTTP 200，按实际 OpenAPI 适配六个接口|
|容器 / image|`stirling-pdf` / `stirlingtools/stirling-pdf:latest`；实际应用版本 3.2.2|
|登录|实际 `enableLogin=true`；不能仅凭容器环境变量判断|
|鉴权|无凭据调用处理接口返回 401；服务端 `X-API-KEY` 验证和实际处理成功|
|Suite 开发机至引擎|健康检查及六项实际处理成功|

密钥仅通过受限临时文件提供给验收进程，未写入 Git、报告、业务站点或测试站点持久配置；本机及开发机临时密钥文件已删除。报告不包含凭据或临时下载 URL。

## 实现与独立验收

实现说明及配置方法见 [集成说明](../STIRLING_PDF.md)。本轮只实现压缩、合并、拆分、OCR、转 Word、文字水印；管理员直达 Stirling 的可选入口未实现。

验收在开发机的隔离源码副本和新建专用站点 `stirling-v1-test.localhost` 进行；测试用户为虚构 `@example.test` 用户。源文件由程序生成，S3 使用专用前缀；没有处理真实业务原件，没有把新源码或前端产物安装到运行中的 Suite。

|场景|结果及独立检查|
|---|---|
|压缩|实际引擎返回有效 PDF，页数保持|
|合并|实际引擎合并两个虚构 PDF，页数及文字顺序正确|
|拆分|实际异步任务生成两个有效单页 PDF|
|OCR|将扫描型图片 PDF 处理为可搜索 PDF，提取到预期虚构文字|
|转 Word|实际生成 DOCX，OOXML 包含预期文档文字|
|水印|实际 PDF 中提取到指定虚构水印文字|
|Disk PDF|经 FileManager 读取、创建新私有 File；源 SHA-256 不变|
|S3 PDF|真实对象存储输入与输出回存成功；源 SHA-256 不变|
|S3 站点中的磁盘源|读取成功，结果回存对象存储，原磁盘文件不变|
|只读源|禁止回存无上传权限的文件夹；允许另存自己的文件夹|
|无权限/禁用用户|源访问被拒绝；其他数据库连接处理中撤权/禁用后，下一引擎请求或发布被阻止|
|配额并发变化|另一连接增加存储占用后，回存看到新值并拒绝超额输出|
|不可达、401、超时|受控 HTTP 测试验证安全错误、终止和不泄漏上游正文；401 另有真实无凭据请求验证|
|非 PDF/加密/损坏输入|本地内容验证拒绝，不调用处理接口|
|大文件异步|约 9 MiB 的有效 PDF 实际触发 `async=true` 并完成轮询及下载|
|实际读取超限|即使元数据未反映真实大小，也在调用处理接口前终止；本地文件采用受限流式读取|
|审计|源 ID、操作、创建者、时间、固定 Stirling 操作路径、新输出 ID 可核对；没有密钥/临时 URL|
|失联 worker|超时 Running/Queued 记录被协调为 Failed，不重放已发布输出|

实际环境发现并已处理：任务 ID 带用户命名空间，必须编码为单个路径段；异步结果先返回文件元数据，再按固定文件 ID 接口下载；水印接口需要显式颜色与间距参数。

## 最终检查结果

|检查|结果|
|---|---|
|`suite.drive.api.tests.test_stirling_pdf`|36 项通过|
|`suite.drive.api.tests.test_stirling_pdf_live`|8 项真实集成测试通过，需显式启用并指定专用测试站点|
|`suite.drive.api.tests.test_onlyoffice`|30 项通过，验证共享 FileManager 默认行为兼容|
|`yarn test src/apps/drive`|11 个文件、69 项通过|
|`yarn build`|完整前端及 service worker 构建通过|
|Ruff 0.12.3|全部 11 个变更 Python 文件的格式及 lint 通过，与仓库 CI 版本一致|
|中文目录|根中文 834 条、Drive 中文 301 条、模板 3264 条；Babel 检查通过，两份中文 `.mo` 编译及独立查表通过|
|`git diff --check`|通过|
|`yarn tsc --noEmit`|受既有 TS6305（vite 配置声明未生成）及 TS5101（baseUrl 弃用）阻塞，未宣称类型检查通过|

本轮新增根中文和 Drive 中文各 76 条，模板补充 75 条缺失条目；没有重排既有翻译或变更 Crowdin 配置。仓库没有独立前端 lint 脚本。

复现后端单元测试须在 Frappe 初始化上下文中加载上述 unittest 模块；默认 CI 不执行真实外部服务测试。真实测试必须同时设置 `STIRLING_PDF_LIVE_TESTS=1`、`STIRLING_PDF_TEST_SITE`、`STIRLING_PDF_SERVER_URL`、受限 `STIRLING_PDF_KEY_FILE`，并显式启用测试站点的 `stirling_pdf_test_mode`；严禁指向业务站点。测试源码包含这些保护条件。

## 尚未验收与发布前事项

- 本轮 UI 通过组件行为测试及完整构建，未部署到浏览器中的生产页面做点击验收。
- 英文扫描件实际 OCR 已验证；简体中文 OCR 依赖引擎的 `chi_sim` 语言包，本轮未安装或验收该语言包。
- 不可达/超时采用受控测试，未中断共享 Stirling 服务制造故障。
- 合并 PR 后仍须另行安排备份、迁移、前端构建、worker/scheduler 重启与测试站点配置验收；本轮没有授权执行生产部署。
