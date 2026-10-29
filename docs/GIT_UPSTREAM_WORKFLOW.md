# Suite 自有开发与官方同步

## 两个 remote

|Remote|仓库|用途|
|---|---|---|
|`origin`|`carlchanchina/suite`|自己的源码、中文维护、定制开发及发布；向这里推送|
|`upstream`|`frappe/suite`|官方源码；获取和比较官方更新|

`upstream` 是 Git remote 的名称；`main` 跟踪的 `origin/main` 也会被 Git 称作 tracking upstream，这两个含义不同。日常 `git pull` 应根据当前分支的跟踪关系从自己的仓库拉取；获取官方代码应显式使用 `git fetch upstream`。

分支约定：自己的 `main` 为验收后的稳定版本，自己的 `develop` 为开发集成分支，功能/同步工作从 `codex/...` 或团队约定的功能分支开始。官方主开发分支是 **`upstream/develop`**，不是 `upstream/main`。本轮发布后自己的 main/develop 从同一已验收提交开始。

## 2026-10-29 官方更新检查

收尾前已 fetch 两个 remote：自己的 `origin/develop` 为 `976e31f66`；官方 `upstream/develop` 为 `2831a5da7`。相对原本地基线双方分叉：自有 4 个提交、官方新增 5 个提交。自有提交包含中文维护规范和 Drive 查询兼容修复，不能用 reset 或强制覆盖来“同步官方”。

官方新增：

- `33adc33eb`：Meet SFU UDP 缓冲与主机限制配置。
- `5ec282752`：共享舞台与摄像头订阅同步。
- `2463d0c9c`：视频发送前等待接收方就绪。
- `25c74348f`：共享舞台和固定画面稳定性。
- `2831a5da7`：防止残留屏幕共享画面。

以上涉及 Meet 前端、录制及 SFU 服务，共 49 个文件；没有 P0 中文或 Office/图片修复的直接依赖。本次不合入，以保持当前已验收发布范围。若使用 Meet，应下一轮在独立同步分支合入这批修复，验证前端与 SFU/录制服务兼容，并检查官方主机参数部署要求，不能只更新前端。

## 平时开发

```bash
git fetch origin
git switch develop
git pull --ff-only origin develop
git switch -c codex/your-change
# 开发、检查、提交
git push -u origin codex/your-change
```

向自己的 `develop` 提 PR，验证后合并；发布时将 develop 合到自己的 main。不得把自己的业务配置、Secret、站点文件或构建临时文件提交到 Git。站点配置和数据库备份独立维护。

## 同步官方更新

先保持工作目录干净，获取并比较：

```bash
git fetch origin --prune
git fetch upstream --prune
git log --oneline origin/main..upstream/develop
git diff --stat origin/main...upstream/develop
git switch -c codex/sync-upstream-YYYYMMDD origin/develop
git merge upstream/develop
```

在同步分支解决冲突，保留自己的中文、Office、Drive 兼容修复；按改动运行相关测试与完整构建。涉及数据库、API、权限或独立服务的变化应先阅读对应模块规范并在测试环境验证。不要用 `git reset --hard upstream/develop` 或 force push 覆盖自己的历史。

验证后推送到 **origin**，向自己的 develop 提 PR；验收通过再发布到 main。保留 merge 历史便于下一轮判断哪些官方提交已经合入。不在运行中的业务目录直接做冲突合并。

## 部署更新

GitHub 推送与服务器部署是两个步骤。本轮现场修复已经部署；后续不能仅凭 GitHub 的 main 更新认定业务站点也更新。

1. 在测试环境从自己的 origin/main 获取待发布版本，备份代码、站点配置、数据库及私有文件。
2. 安装与锁文件匹配的依赖，生成需要的 locale 和前端资源，运行适用检查。
3. 只有确实涉及元数据/迁移时才执行对应站点迁移；按部署方式重启或重载服务。
4. 再验收图片、Office 打开/编辑/保存及原生 Writer/Sheets 路由。Meet 更新还需独立服务验收。

现场 bench：`/home/frappe/pilot/benches/dev-bench`，站点 `carl`。ONLYOFFICE 所需的 `onlyoffice_internal_base_url` 为站点配置，不存入仓库。旧 Office blob 当前保留，物理存储回收需另行设计引用安全策略。
