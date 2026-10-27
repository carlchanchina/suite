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
