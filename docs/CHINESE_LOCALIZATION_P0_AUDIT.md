# P0 简体中文静态审计（2026-10-27）

基线：`976e31f66`（已与 `origin/develop` 同步）。

## 口径

按每模块唯一可见英文文案计数，同一文案在不同模块分别计数。覆盖三个模块自有 Vue/JS/TS 中的 gettext 调用、静态菜单/弹窗、可访问性标签，以及本轮人工追查的确认提示、错误与动态占位符。排除测试、注释、字体品牌、协议名、公式名、格式代码、样例地址和内部状态值。表中定位为本轮完成后的源码位置。

A/B 对照原 Drive 中文目录，C 对照原 Suite 模板，D 严格指原源码未接入 gettext 的文案。另发现“已接入 gettext、旧模板却漏提取”的缺口：它不符合规范中 B/C/D 的定义，故如实单列，不计入硬编码 D 数量。全部已补入模板及根中文目录。

根 `suite/locale/zh.po` 为合并后 Suite 的实际应用级目录；原 Drive 中文目录保留并统一术语。Crowdin 现配置仍只同步 Drive/Mail 子目录，本轮未修改配置，根中文目录需在本仓库维护。

## 扫描汇总

|模块|A|B|C|D（硬编码）|额外提取缺口|合计|
|---|---:|---:|---:|---:|---:|---:|
|drive|46|0|19|154|27|246|
|writer|9|0|2|140|0|151|
|sheets|0|0|0|433|0|433|

上表列出的 B/C/D 和额外提取缺口均已补齐。另检查原 Drive `zh.po` 全部 225 条，补齐 8 个历史空译文（当前前端已无直接同名引用），修订 32 个已有译文的术语；不将历史条目混入当前界面扫描数量。

根中文目录共 758 条（含沿用旧译文和保留技术名称）；全局去重硬编码 D 为 678 条。不同模块有相同文案，不能将分模块 D 之和作为全局去重数量。

## 逐项记录

“已补齐”仅指源码接入 gettext 且根中文目录含译文，不等同于已完成中文浏览器验收。

|模块|原分类|英文文案|源码位置|结果|
|---|---|---|---|---|
|drive|C|API Access|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:58`|已补齐|
|drive|C|API Key|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:61`|已补齐|
|drive|C|API Secret|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:83`|已补齐|
|drive|D|AWS Key|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:35`|已补齐|
|drive|D|AWS Secret|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:41`|已补齐|
|drive|D|Access|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:63`|已补齐|
|drive|D|Accessible to all|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:153`|已补齐|
|drive|D|Accessible to invited members|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:144`|已补齐|
|drive|D|Accessible to organization|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:149`|已补齐|
|drive|提取缺口|Actions for {0}|`frontend/src/apps/drive/components/DriveListRow.vue:153`|已补齐|
|drive|D|Add email|`frontend/src/apps/drive/ui/drive/components/TagInput/TagInput.vue:48`|已补齐|
|drive|D|Add files to this folder.|`frontend/src/apps/drive/pages/Folder.vue:8`|已补齐|
|drive|D|Add people or groups|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:42`|已补齐|
|drive|A|Added|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:31`|已补齐|
|drive|D|Administration|`frontend/src/apps/drive/components/Settings/SettingsDialog.vue:53`|已补齐|
|drive|D|All|`frontend/src/apps/drive/pages/Notifications.vue:10`|已补齐|
|drive|D|All favourites cleared|`frontend/src/apps/drive/resources/files.js:202`|已补齐|
|drive|D|All items in your Trash will be deleted forever. This is an irreversible process.|`frontend/src/apps/drive/utils/confirmActions.js:110`|已补齐|
|drive|D|All your favourite items will be cleared.|`frontend/src/apps/drive/utils/confirmActions.js:99`|已补齐|
|drive|D|All your recently viewed files will be cleared.|`frontend/src/apps/drive/utils/confirmActions.js:88`|已补齐|
|drive|提取缺口|Allow WebDAV access to my files|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:21`|已补齐|
|drive|D|Are you sure you want to preview?|`frontend/src/apps/drive/components/FileTypePreview/MSOfficePreview.vue:21`|已补齐|
|drive|D|Are you sure?|`frontend/src/apps/drive/utils/confirmActions.js:87`|已补齐|
|drive|C|Attachments|`frontend/src/apps/drive/components/Sidebar.vue:204`|已补齐|
|drive|A|Automatic|`frontend/src/apps/drive/components/Sidebar.vue:106`|已补齐|
|drive|D|Backend Type|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:24`|已补齐|
|drive|D|Browse|`frontend/src/apps/drive/components/Sidebar.vue:200`|已补齐|
|drive|D|Can edit|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:174`|已补齐|
|drive|D|Can upload|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:168`|已补齐|
|drive|D|Can view|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:165`|已补齐|
|drive|D|Cannot open file|`frontend/src/apps/drive/components/FileRender.vue:7`|已补齐|
|drive|A|Characters|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:45`|已补齐|
|drive|A|Clear|`frontend/src/apps/drive/components/Navbar.vue:318`|已补齐|
|drive|D|Clear your Trash|`frontend/src/apps/drive/utils/confirmActions.js:109`|已补齐|
|drive|提取缺口|Client Configuration|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:29`|已补齐|
|drive|D|Confirm|`frontend/src/apps/drive/components/SyncBreakdown.vue:30`|已补齐|
|drive|D|Confirm Password|`frontend/src/apps/drive/pages/Signup.vue:60`|已补齐|
|drive|提取缺口|Connect Drive to desktop, mobile, and other file apps|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:4`|已补齐|
|drive|提取缺口|Connect any WebDAV client with these details. The mount shows your Home folder and the shared Everyone tree.|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:33`|已补齐|
|drive|D|Copied to your clipboard.|`frontend/src/apps/drive/ui/drive/js/utils.js:34`|已补齐|
|drive|A|Copy Link|`frontend/src/apps/drive/components/GenericPage.vue:562`|已补齐|
|drive|D|Copy link|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:93`|已补齐|
|drive|D|Could not load general access.|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:206`|已补齐|
|drive|D|Could not move this file.|`frontend/src/apps/drive/resources/files.js:294`|已补齐|
|drive|D|Could not prepare this download|`frontend/src/apps/drive/utils/download.js:37`|已补齐|
|drive|D|Could not rename this file.|`frontend/src/apps/drive/ui/drive/js/resources.js:59`|已补齐|
|drive|D|Create|`frontend/src/apps/drive/components/Navbar.vue:343`|已补齐|
|drive|D|Create a folder|`frontend/src/apps/drive/components/NewFolderDialog.vue:2`|已补齐|
|drive|D|Create in the current Drive folder|`frontend/src/apps/drive/pages/DriveLayout.vue:99`|已补齐|
|drive|D|Create presentations using Slides.|`frontend/src/apps/drive/pages/Slides.vue:7`|已补齐|
|drive|C|Dark|`frontend/src/apps/drive/components/Sidebar.vue:101`|已补齐|
|drive|A|Delete|`frontend/src/apps/drive/components/GenericPage.vue:665`|已补齐|
|drive|D|Delete forever|`frontend/src/apps/drive/components/GenericPage.vue:527`|已补齐|
|drive|提取缺口|Delete selected files|`frontend/src/apps/drive/components/GenericPage.vue:247`|已补齐|
|drive|D|Delete {0}|`frontend/src/apps/drive/utils/confirmActions.js:72`|已补齐|
|drive|D|Deleted {0}.|`frontend/src/apps/drive/utils/confirmActions.js:79`|已补齐|
|drive|A|Developer|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:101`|已补齐|
|drive|D|Disk|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:26`|已补齐|
|drive|D|Disk path:|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:111`|已补齐|
|drive|D|Document|`frontend/src/apps/drive/components/Navbar.vue:346`|已补齐|
|drive|A|Documentation|`frontend/src/apps/drive/components/Sidebar.vue:83`|已补齐|
|drive|D|Documents|`frontend/src/apps/drive/components/Sidebar.vue:210`|已补齐|
|drive|A|Download|`frontend/src/apps/drive/components/FileRender.vue:11`|已补齐|
|drive|D|Download failed|`frontend/src/apps/drive/utils/download.js:28`|已补齐|
|drive|D|Drive|`frontend/src/apps/drive/components/Settings/SettingsDialog.vue:34`|已补齐|
|drive|D|Email|`frontend/src/apps/drive/pages/Signup.vue:25`|已补齐|
|drive|A|Empty|`frontend/src/apps/drive/components/Navbar.vue:332`|已补齐|
|drive|C|Empty folder|`frontend/src/apps/drive/components/DriveListRow.vue:23`|已补齐|
|drive|提取缺口|Enable WebDAV|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:10`|已补齐|
|drive|D|Endpoint URL|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:55`|已补齐|
|drive|D|Enter AWS Key|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:37`|已补齐|
|drive|D|Enter AWS Secret|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:43`|已补齐|
|drive|D|Enter Endpoint URL|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:56`|已补齐|
|drive|D|Entity actions|`frontend/src/apps/drive/components/Navbar.vue:28`|已补齐|
|drive|提取缺口|Everyone|`frontend/src/apps/drive/components/BottomBar.vue:43`|已补齐|
|drive|提取缺口|External Access|`frontend/src/apps/drive/components/Settings/SettingsDialog.vue:43`|已补齐|
|drive|D|Failed to update favourite status|`frontend/src/apps/drive/resources/files.js:222`|已补齐|
|drive|A|Favourite|`frontend/src/apps/drive/components/GenericPage.vue:626`|已补齐|
|drive|D|Favourites|`frontend/src/apps/drive/components/BottomBar.vue:51`|已补齐|
|drive|D|Files attached to documents will show up here.|`frontend/src/apps/drive/pages/Attachments.vue:7`|已补齐|
|drive|D|Filter|`frontend/src/apps/drive/components/DriveToolBar.vue:55`|已补齐|
|drive|A|Find|`frontend/src/apps/drive/components/DriveToolBar.vue:31`|已补齐|
|drive|D|First Name|`frontend/src/apps/drive/pages/Signup.vue:37`|已补齐|
|drive|D|Folder|`frontend/src/apps/drive/components/Navbar.vue:363`|已补齐|
|drive|A|General|`frontend/src/apps/drive/pages/DriveLayout.vue:143`|已补齐|
|drive|D|General access|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:18`|已补齐|
|drive|C|Generate Keys|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:71`|已补齐|
|drive|D|Go|`frontend/src/apps/drive/resources/files.js:285`|已补齐|
|drive|D|Go Back|`frontend/src/apps/drive/components/ErrorPage.vue:16`|已补齐|
|drive|D|Go Home|`frontend/src/apps/drive/components/ErrorPage.vue:24`|已补齐|
|drive|D|Go to folder|`frontend/src/apps/drive/ui/drive/js/resources.js:17`|已补齐|
|drive|C|Go to original|`frontend/src/apps/drive/components/GenericPage.vue:585`|已补齐|
|drive|A|Home|`frontend/src/apps/drive/components/BottomBar.vue:31`|已补齐|
|drive|D|ID:|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:107`|已补齐|
|drive|D|Information|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:9`|已补齐|
|drive|D|Invite|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:94`|已补齐|
|drive|D|Is there an issue with your configuration?|`frontend/src/apps/drive/components/SyncBreakdown.vue:125`|已补齐|
|drive|A|Last Modified|`frontend/src/apps/drive/components/ListView.vue:32`|已补齐|
|drive|D|Last Name|`frontend/src/apps/drive/pages/Signup.vue:45`|已补齐|
|drive|提取缺口|Let WebDAV clients (Windows Explorer, Finder, rclone…) connect to Drive.|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:12`|已补齐|
|drive|C|Light|`frontend/src/apps/drive/components/Sidebar.vue:96`|已补齐|
|drive|D|Link|`frontend/src/apps/drive/components/Navbar.vue:368`|已补齐|
|drive|D|Link name|`frontend/src/apps/drive/components/NewLinkDialog.vue:12`|已补齐|
|drive|提取缺口|List|`frontend/src/apps/drive/components/GenericPage.vue:230`|已补齐|
|drive|D|Loading...|`frontend/src/apps/drive/components/DriveToolBar.vue:51`|已补齐|
|drive|D|Log in|`frontend/src/apps/drive/pages/Signup.vue:156`|已补齐|
|drive|A|Log out|`frontend/src/apps/drive/components/Sidebar.vue:125`|已补齐|
|drive|D|Login|`frontend/src/apps/drive/components/ErrorPage.vue:27`|已补齐|
|drive|A|Manage|`frontend/src/apps/drive/components/Sidebar.vue:77`|已补齐|
|drive|D|Members|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:32`|已补齐|
|drive|A|Modified|`frontend/src/apps/drive/components/DriveToolBar.vue:193`|已补齐|
|drive|A|Move|`frontend/src/apps/drive/components/GenericPage.vue:618`|已补齐|
|drive|提取缺口|Move selected files|`frontend/src/apps/drive/components/GenericPage.vue:241`|已补齐|
|drive|D|Move to Trash|`frontend/src/apps/drive/utils/confirmActions.js:44`|已补齐|
|drive|D|Move {0} to Trash|`frontend/src/apps/drive/utils/confirmActions.js:42`|已补齐|
|drive|D|Moved to {0}|`frontend/src/apps/drive/resources/files.js:283`|已补齐|
|drive|D|Moved {0} to Trash.|`frontend/src/apps/drive/utils/confirmActions.js:63`|已补齐|
|drive|D|Moving to:|`frontend/src/apps/drive/ui/drive/components/MoveDialog.vue:85`|已补齐|
|drive|A|Name|`frontend/src/apps/drive/components/DriveToolBar.vue:185`|已补齐|
|drive|D|Name:|`frontend/src/apps/drive/components/NewFolderDialog.vue:11`|已补齐|
|drive|D|New Link|`frontend/src/apps/drive/components/NewLinkDialog.vue:2`|已补齐|
|drive|D|New folder|`frontend/src/apps/drive/pages/DriveLayout.vue:96`|已补齐|
|drive|D|Next|`frontend/src/apps/drive/components/FileTypePreview/PDFPreview.vue:15`|已补齐|
|drive|D|No Storage Used|`frontend/src/apps/drive/components/Settings/StorageSettings.vue:31`|已补齐|
|drive|D|No attachments yet|`frontend/src/apps/drive/pages/Attachments.vue:6`|已补齐|
|drive|D|No documents yet|`frontend/src/apps/drive/pages/Documents.vue:6`|已补齐|
|drive|D|No favourites yet|`frontend/src/apps/drive/pages/Favourites.vue:6`|已补齐|
|drive|D|No files yet|`frontend/src/apps/drive/pages/Personal.vue:10`|已补齐|
|drive|D|No new files are available.|`frontend/src/apps/drive/components/SyncBreakdown.vue:42`|已补齐|
|drive|D|No notifications|`frontend/src/apps/drive/pages/Notifications.vue:62`|已补齐|
|drive|D|No presentations yet|`frontend/src/apps/drive/pages/Slides.vue:6`|已补齐|
|drive|D|No recent files|`frontend/src/apps/drive/pages/Recents.vue:8`|已补齐|
|drive|D|No shared files|`frontend/src/apps/drive/pages/Personal.vue:5`|已补齐|
|drive|D|No users found|`frontend/src/apps/drive/ui/drive/components/TagInput/TagInput.vue:135`|已补齐|
|drive|D|Nothing here|`frontend/src/apps/drive/pages/Folder.vue:7`|已补齐|
|drive|提取缺口|Notifications|`frontend/src/apps/drive/components/Sidebar.vue:150`|已补齐|
|drive|D|OK|`frontend/src/apps/drive/components/UploadTracker.vue:78`|已补齐|
|drive|提取缺口|Off by default — turn on before connecting a client.|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:22`|已补齐|
|drive|A|Open|`frontend/src/apps/drive/components/GenericPage.vue:544`|已补齐|
|drive|C|Open in Desk|`frontend/src/apps/drive/components/GenericPage.vue:597`|已补齐|
|drive|提取缺口|Open in new tab|`frontend/src/apps/drive/components/GenericPage.vue:550`|已补齐|
|drive|提取缺口|Open selected file in new tab|`frontend/src/apps/drive/components/GenericPage.vue:253`|已补齐|
|drive|C|Organization|`frontend/src/apps/drive/components/DriveListRow.vue:282`|已补齐|
|drive|A|Others|`frontend/src/apps/drive/components/Sidebar.vue:115`|已补齐|
|drive|A|Owner|`frontend/src/apps/drive/components/DriveToolBar.vue:189`|已补齐|
|drive|D|Owner (you)|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:66`|已补齐|
|drive|D|Password|`frontend/src/apps/drive/pages/Signup.vue:53`|已补齐|
|drive|提取缺口|Please copy the API secret now. You won't be able to see it again!|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:79`|已补齐|
|drive|D|Please set up your Drive Settings.|`frontend/src/apps/drive/components/FileTypePreview/MSOfficePreview.vue:53`|已补齐|
|drive|D|Presentation|`frontend/src/apps/drive/components/Navbar.vue:351`|已补齐|
|drive|D|Presentations|`frontend/src/apps/drive/components/Sidebar.vue:216`|已补齐|
|drive|D|Prev|`frontend/src/apps/drive/components/FileTypePreview/PDFPreview.vue:13`|已补齐|
|drive|A|Preview|`frontend/src/apps/drive/components/GenericPage.vue:538`|已补齐|
|drive|A|Public|`frontend/src/apps/drive/components/DriveListRow.vue:281`|已补齐|
|drive|A|Reading time|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:51`|已补齐|
|drive|D|Recents|`frontend/src/apps/drive/components/BottomBar.vue:37`|已补齐|
|drive|C|Regenerate Secret|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:71`|已补齐|
|drive|D|Remove|`frontend/src/apps/drive/ui/drive/components/ShareDialog.vue:159`|已补齐|
|drive|A|Remove from Recents|`frontend/src/apps/drive/components/GenericPage.vue:652`|已补齐|
|drive|D|Removed invite|`frontend/src/apps/drive/resources/permissions.js:62`|已补齐|
|drive|A|Rename|`frontend/src/apps/drive/components/GenericPage.vue:612`|已补齐|
|drive|D|Restore|`frontend/src/apps/drive/components/GenericPage.vue:520`|已补齐|
|drive|D|Restore {0}|`frontend/src/apps/drive/utils/confirmActions.js:22`|已补齐|
|drive|D|Restored {0}.|`frontend/src/apps/drive/utils/confirmActions.js:33`|已补齐|
|drive|D|Restricted|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:176`|已补齐|
|drive|D|Root Folder Name|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:17`|已补齐|
|drive|D|S3 Bucket|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:50`|已补齐|
|drive|D|S3 Settings|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:32`|已补齐|
|drive|D|S3 settings updated successfully|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:144`|已补齐|
|drive|A|Search|`frontend/src/apps/drive/components/Sidebar.vue:144`|已补齐|
|drive|C|Select all|`frontend/src/apps/drive/components/GenericPage.vue:229`|已补齐|
|drive|提取缺口|Select all visible items|`frontend/src/apps/drive/components/ListView.vue:16`|已补齐|
|drive|提取缺口|Select all {0}|`frontend/src/apps/drive/components/DriveToolBar.vue:11`|已补齐|
|drive|提取缺口|Select {0}|`frontend/src/apps/drive/components/DriveListRow.vue:73`|已补齐|
|drive|C|Server URL|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:40`|已补齐|
|drive|A|Settings|`frontend/src/apps/drive/components/FileTypePreview/MSOfficePreview.vue:17`|已补齐|
|drive|A|Share|`frontend/src/apps/drive/components/GenericPage.vue:605`|已补齐|
|drive|A|Shared|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:84`|已补齐|
|drive|提取缺口|Shared with me|`frontend/src/apps/drive/data/breadcrumbs.ts:155`|已补齐|
|drive|C|Shared with {0} users|`frontend/src/apps/drive/components/DriveListRow.vue:284`|已补齐|
|drive|A|Show Info|`frontend/src/apps/drive/components/GenericPage.vue:556`|已补齐|
|drive|D|Sign In|`frontend/src/apps/drive/components/Navbar.vue:21`|已补齐|
|drive|提取缺口|Sign in with your Frappe password, or with the API key and secret below in place of username and password.|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:44`|已补齐|
|drive|D|Signature Version|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:61`|已补齐|
|drive|D|Site|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:166`|已补齐|
|drive|A|Size|`frontend/src/apps/drive/components/DriveToolBar.vue:197`|已补齐|
|drive|A|Smart|`frontend/src/apps/drive/components/DriveToolBar.vue:212`|已补齐|
|drive|D|Spreadsheet|`frontend/src/apps/drive/components/Navbar.vue:357`|已补齐|
|drive|D|Starting syncing.|`frontend/src/apps/drive/components/SyncBreakdown.vue:108`|已补齐|
|drive|C|Statistics|`frontend/src/apps/drive/components/Settings/SettingsDialog.vue:37`|已补齐|
|drive|A|Stats|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:37`|已补齐|
|drive|A|Storage|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:2`|已补齐|
|drive|D|Successfully synced|`frontend/src/apps/drive/components/SyncBreakdown.vue:114`|已补齐|
|drive|A|Support|`frontend/src/apps/drive/components/Sidebar.vue:88`|已补齐|
|drive|提取缺口|Sync|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:4`|已补齐|
|drive|D|Sync files from S3|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:122`|已补齐|
|drive|D|Terms and Policies|`frontend/src/apps/drive/pages/Signup.vue:73`|已补齐|
|drive|C|Theme|`frontend/src/apps/drive/components/Sidebar.vue:93`|已补齐|
|drive|D|There is already a folder with this name here.|`frontend/src/apps/drive/ui/drive/components/MoveDialog.vue:314`|已补齐|
|drive|D|There was an error while clearing recents.|`frontend/src/apps/drive/resources/files.js:242`|已补齐|
|drive|D|There was an error.|`frontend/src/apps/drive/components/SyncBreakdown.vue:123`|已补齐|
|drive|D|These items|`frontend/src/apps/drive/utils/confirmActions.js:12`|已补齐|
|drive|D|Timed out preparing download|`frontend/src/apps/drive/utils/download.js:83`|已补齐|
|drive|D|Trash|`frontend/src/apps/drive/components/Sidebar.vue:192`|已补齐|
|drive|D|Trash is empty|`frontend/src/apps/drive/pages/Trash.vue:6`|已补齐|
|drive|D|Trashed files will show up here - you can restore them.|`frontend/src/apps/drive/pages/Trash.vue:7`|已补齐|
|drive|D|Try opening something to see it here.|`frontend/src/apps/drive/pages/Recents.vue:9`|已补齐|
|drive|D|Try out Drive|`frontend/src/apps/drive/components/Navbar.vue:22`|已补齐|
|drive|A|Type|`frontend/src/apps/drive/components/DriveToolBar.vue:201`|已补齐|
|drive|D|URL|`frontend/src/apps/drive/components/NewLinkDialog.vue:13`|已补齐|
|drive|D|Uh oh!|`frontend/src/apps/drive/components/ErrorPage.vue:7`|已补齐|
|drive|A|Unfavourite|`frontend/src/apps/drive/components/GenericPage.vue:639`|已补齐|
|drive|D|Unread|`frontend/src/apps/drive/pages/Notifications.vue:7`|已补齐|
|drive|提取缺口|Unselect all|`frontend/src/apps/drive/components/DriveToolBar.vue:11`|已补齐|
|drive|D|Update|`frontend/src/apps/drive/components/Settings/BackendSettings.vue:67`|已补齐|
|drive|D|Upload File|`frontend/src/apps/drive/components/Navbar.vue:378`|已补齐|
|drive|D|Upload Folder|`frontend/src/apps/drive/components/Navbar.vue:383`|已补齐|
|drive|D|Upload failed|`frontend/src/apps/drive/components/UploadTracker.vue:73`|已补齐|
|drive|D|Upload file|`frontend/src/apps/drive/pages/DriveLayout.vue:105`|已补齐|
|drive|D|Upload to get started!|`frontend/src/apps/drive/pages/Personal.vue:11`|已补齐|
|drive|D|Upload to the current Drive folder|`frontend/src/apps/drive/pages/DriveLayout.vue:108`|已补齐|
|drive|C|Username|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:41`|已补齐|
|drive|D|Verification code|`frontend/src/apps/drive/pages/Signup.vue:97`|已补齐|
|drive|D|Verification code sent to your email|`frontend/src/apps/drive/pages/Signup.vue:233`|已补齐|
|drive|C|View Shortcuts|`frontend/src/apps/drive/pages/DriveLayout.vue:142`|已补齐|
|drive|D|We'll give you an update when it's done.|`frontend/src/apps/drive/components/SyncBreakdown.vue:110`|已补齐|
|drive|A|With you|`frontend/src/apps/drive/components/DriveToolBar.vue:22`|已补齐|
|drive|A|Words|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:39`|已补齐|
|drive|A|You|`frontend/src/apps/drive/components/DriveListRow.vue:290`|已补齐|
|drive|D|You can save your favourites here.|`frontend/src/apps/drive/pages/Favourites.vue:7`|已补齐|
|drive|D|You can share files easily on Drive - try it out!|`frontend/src/apps/drive/pages/Personal.vue:6`|已补齐|
|drive|提取缺口|You don't have an API key yet. Generate one to sign in without your password.|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:66`|已补齐|
|drive|提取缺口|Your account uses two-factor authentication, which WebDAV clients cannot perform with a password — sign in with an API key and secret instead.|`frontend/src/apps/drive/components/Settings/WebDAVSettings.vue:51`|已补齐|
|drive|提取缺口|Yours|`frontend/src/apps/drive/components/DriveToolBar.vue:18`|已补齐|
|drive|D|an item|`frontend/src/apps/drive/utils/confirmActions.js:8`|已补齐|
|drive|D|its original location|`frontend/src/apps/drive/utils/confirmActions.js:24`|已补齐|
|drive|A|people|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:89`|已补齐|
|drive|A|person|`frontend/src/apps/drive/ui/drive/components/InfoDialog.vue:89`|已补齐|
|drive|A|selected|`frontend/src/apps/drive/components/DriveToolBar.vue:8`|已补齐|
|drive|D|their original locations|`frontend/src/apps/drive/utils/confirmActions.js:24`|已补齐|
|drive|D|{0} items|`frontend/src/apps/drive/utils/confirmActions.js:8`|已补齐|
|drive|D|{0} items favourited|`frontend/src/apps/drive/resources/files.js:206`|已补齐|
|drive|D|{0} items unfavourited|`frontend/src/apps/drive/resources/files.js:205`|已补齐|
|drive|D|{0} will be deleted — you can no longer access it. This is an irreversible action.|`frontend/src/apps/drive/utils/confirmActions.js:73`|已补齐|
|drive|D|{0} will be moved to Trash. Items in trash are deleted forever after 30 days.|`frontend/src/apps/drive/utils/confirmActions.js:43`|已补齐|
|drive|D|{0} will be restored to {1}.|`frontend/src/apps/drive/utils/confirmActions.js:23`|已补齐|
|writer|D|Above|`frontend/src/apps/writer/components/WriterSettings.vue:50`|已补齐|
|writer|D|Add tab|`frontend/src/apps/writer/components/ToC.vue:92`|已补齐|
|writer|D|Align|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:114`|已补齐|
|writer|D|Align Center|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:88`|已补齐|
|writer|D|Align Left|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:87`|已补齐|
|writer|D|Align Right|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:89`|已补齐|
|writer|D|All Tabs|`frontend/src/apps/writer/components/Navbar.vue:205`|已补齐|
|writer|D|Are you sure?|`frontend/src/apps/writer/components/VersionsSidebar.vue:295`|已补齐|
|writer|D|Automatic|`frontend/src/apps/writer/components/VersionsSidebar.vue:42`|已补齐|
|writer|D|Below|`frontend/src/apps/writer/components/WriterSettings.vue:59`|已补齐|
|writer|D|Blockquote|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:156`|已补齐|
|writer|D|Blog|`frontend/src/apps/writer/components/Navbar.vue:424`|已补齐|
|writer|D|Bold|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:106`|已补齐|
|writer|D|Bottom left|`frontend/src/apps/writer/components/WriterSettings.vue:92`|已补齐|
|writer|D|Bottom right|`frontend/src/apps/writer/components/WriterSettings.vue:100`|已补齐|
|writer|D|Bullet List|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:153`|已补齐|
|writer|D|Clear Cache|`frontend/src/apps/writer/components/Navbar.vue:462`|已补齐|
|writer|D|Clear formatting|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:133`|已补齐|
|writer|D|Code|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:157`|已补齐|
|writer|D|Comment|`frontend/src/apps/writer/components/CoreEditor.vue:271`|已补齐|
|writer|D|Comments|`frontend/src/apps/writer/components/CoreEditor.vue:175`|已补齐|
|writer|D|Confirm|`frontend/src/apps/writer/components/VersionsSidebar.vue:302`|已补齐|
|writer|A|Copy Link|`frontend/src/apps/writer/components/Navbar.vue:289`|已补齐|
|writer|D|Could not save the document.|`frontend/src/apps/writer/composables/useYjs.ts:135`|已补齐|
|writer|D|Create|`frontend/src/apps/writer/components/NewVersionDialog.vue:7`|已补齐|
|writer|D|Create Version|`frontend/src/apps/writer/components/VersionsSidebar.vue:62`|已补齐|
|writer|C|Create a document to get started.|`frontend/src/apps/writer/components/RoundedListView.vue:138`|已补齐|
|writer|D|Create tab|`frontend/src/apps/writer/components/ToC.vue:92`|已补齐|
|writer|D|Current Tab|`frontend/src/apps/writer/components/Navbar.vue:213`|已补齐|
|writer|D|Custom Spacing|`frontend/src/apps/writer/components/SpacingDialog.vue:8`|已补齐|
|writer|D|Dedent|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:65`|已补齐|
|writer|A|Delete|`frontend/src/apps/writer/components/FloatingComments.vue:105`|已补齐|
|writer|D|Document actions|`frontend/src/apps/writer/components/Navbar.vue:90`|已补齐|
|writer|D|Document editor|`frontend/src/apps/writer/components/CoreEditor.vue:23`|已补齐|
|writer|D|Document settings|`frontend/src/apps/writer/pages/Document.vue:160`|已补齐|
|writer|A|Download|`frontend/src/apps/writer/components/Navbar.vue:283`|已补齐|
|writer|D|Download failed|`frontend/src/apps/writer/utils/index.js:438`|已补齐|
|writer|D|Edit|`frontend/src/apps/writer/components/FloatingComments.vue:127`|已补齐|
|writer|D|Editing is disabled until you exit.|`frontend/src/apps/writer/components/VersionsSidebar.vue:17`|已补齐|
|writer|D|Embed|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:161`|已补齐|
|writer|D|Everywhere|`frontend/src/apps/writer/components/WriterSettings.vue:182`|已补齐|
|writer|D|Exit|`frontend/src/apps/writer/components/VersionsSidebar.vue:22`|已补齐|
|writer|D|Export|`frontend/src/apps/writer/components/Navbar.vue:391`|已补齐|
|writer|D|Export DOCX|`frontend/src/apps/writer/components/Navbar.vue:201`|已补齐|
|writer|A|Favourite|`frontend/src/apps/writer/components/Navbar.vue:317`|已补齐|
|writer|D|Folder|`frontend/src/apps/writer/components/Navbar.vue:407`|已补齐|
|writer|D|Font Color|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:111`|已补齐|
|writer|D|Font family|`frontend/src/apps/writer/components/WriterSettings.vue:17`|已补齐|
|writer|D|Font size|`frontend/src/apps/writer/components/WriterSettings.vue:25`|已补齐|
|writer|D|FontOptions|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:144`|已补齐|
|writer|D|Footer left|`frontend/src/apps/writer/components/WriterSettings.vue:91`|已补齐|
|writer|D|Footer right|`frontend/src/apps/writer/components/WriterSettings.vue:99`|已补齐|
|writer|D|Footer separator line|`frontend/src/apps/writer/components/WriterSettings.vue:124`|已补齐|
|writer|D|Go|`frontend/src/apps/writer/components/FloatingComments.vue:333`|已补齐|
|writer|D|Go Home|`frontend/src/apps/writer/components/ErrorPage.vue:38`|已补齐|
|writer|D|Grid|`frontend/src/apps/writer/components/RoundedListView.vue:24`|已补齐|
|writer|D|Header & footer|`frontend/src/apps/writer/components/WriterSettings.vue:72`|已补齐|
|writer|D|Header left|`frontend/src/apps/writer/components/WriterSettings.vue:77`|已补齐|
|writer|D|Header right|`frontend/src/apps/writer/components/WriterSettings.vue:84`|已补齐|
|writer|D|Header separator line|`frontend/src/apps/writer/components/WriterSettings.vue:118`|已补齐|
|writer|D|Heading|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:101`|已补齐|
|writer|D|Heading 1|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:81`|已补齐|
|writer|D|Heading 2|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:82`|已补齐|
|writer|D|Heading 3|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:83`|已补齐|
|writer|D|Heading 4|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:84`|已补齐|
|writer|D|Hide|`frontend/src/apps/writer/components/ToC.vue:11`|已补齐|
|writer|D|Image / Gallery|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:159`|已补齐|
|writer|D|Import|`frontend/src/apps/writer/components/Navbar.vue:431`|已补齐|
|writer|D|Indent|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:72`|已补齐|
|writer|D|Italic|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:107`|已补齐|
|writer|D|Last seven days|`frontend/src/apps/writer/components/WriterDocumentsSkeleton.vue:36`|已补齐|
|writer|D|Line spacing|`frontend/src/apps/writer/components/SpacingDialog.vue:22`|已补齐|
|writer|D|Link|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:110`|已补齐|
|writer|D|List|`frontend/src/apps/writer/components/CommentEditor.vue:91`|已补齐|
|writer|D|Loading...|`frontend/src/apps/writer/components/DocumentList.vue:23`|已补齐|
|writer|D|Lock|`frontend/src/apps/writer/components/Navbar.vue:365`|已补齐|
|writer|D|Locked document.|`frontend/src/apps/writer/pages/Document.vue:28`|已补齐|
|writer|D|Log out|`frontend/src/apps/writer/components/Navbar.vue:242`|已补齐|
|writer|D|Login|`frontend/src/apps/writer/components/ErrorPage.vue:41`|已补齐|
|writer|D|Manual|`frontend/src/apps/writer/components/VersionsSidebar.vue:43`|已补齐|
|writer|A|Move|`frontend/src/apps/writer/components/Navbar.vue:300`|已补齐|
|writer|D|Move to Trash|`frontend/src/apps/writer/components/RemoveDialog.vue:52`|已补齐|
|writer|D|Move {0} to Trash|`frontend/src/apps/writer/components/RemoveDialog.vue:48`|已补齐|
|writer|D|Moved {0} to Trash.|`frontend/src/apps/writer/components/RemoveDialog.vue:56`|已补齐|
|writer|D|Name:|`frontend/src/apps/writer/components/NewVersionDialog.vue:2`|已补齐|
|writer|D|New|`frontend/src/apps/writer/components/Navbar.vue:70`|已补齐|
|writer|D|New comments aren't supported on this doc.|`frontend/src/apps/writer/components/CoreEditor.vue:370`|已补齐|
|writer|D|New document|`frontend/src/apps/writer/pages/WriterLayout.vue:39`|已补齐|
|writer|C|No documents yet.|`frontend/src/apps/writer/components/RoundedListView.vue:134`|已补齐|
|writer|D|Ordered List|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:154`|已补齐|
|writer|D|Outdated|`frontend/src/apps/writer/components/CoreEditor.vue:189`|已补齐|
|writer|D|Page Break|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:167`|已补齐|
|writer|D|Paint Styles|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:124`|已补齐|
|writer|D|Paragraph|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:80`|已补齐|
|writer|D|Paragraph Spacing|`frontend/src/apps/writer/components/SpacingDialog.vue:25`|已补齐|
|writer|D|Paragraph spacing|`frontend/src/apps/writer/components/WriterSettings.vue:41`|已补齐|
|writer|D|Print settings|`frontend/src/apps/writer/components/WriterSettings.vue:70`|已补齐|
|writer|A|Rename|`frontend/src/apps/writer/components/Navbar.vue:306`|已补齐|
|writer|D|Reply|`frontend/src/apps/writer/components/FloatingComments.vue:156`|已补齐|
|writer|D|Resolved|`frontend/src/apps/writer/components/CoreEditor.vue:182`|已补齐|
|writer|D|Restore|`frontend/src/apps/writer/components/RemoveDialog.vue:42`|已补齐|
|writer|D|Restore {0}|`frontend/src/apps/writer/components/RemoveDialog.vue:35`|已补齐|
|writer|D|Restored {0}.|`frontend/src/apps/writer/components/RemoveDialog.vue:45`|已补齐|
|writer|D|Saved document|`frontend/src/apps/writer/components/CoreEditor.vue:416`|已补齐|
|writer|D|Search templates...|`frontend/src/apps/writer/components/TemplateDialog.vue:13`|已补齐|
|writer|D|Search through documents...|`frontend/src/apps/writer/components/SearchDialog.vue:11`|已补齐|
|writer|D|Settings|`frontend/src/apps/writer/components/WriterSettings.vue:4`|已补齐|
|writer|A|Share|`frontend/src/apps/writer/components/Navbar.vue:275`|已补齐|
|writer|A|Show Info|`frontend/src/apps/writer/components/Navbar.vue:312`|已补齐|
|writer|D|Show page numbers|`frontend/src/apps/writer/components/WriterSettings.vue:112`|已补齐|
|writer|D|Something has gone wrong - please contact support.|`frontend/src/apps/writer/components/CoreEditor.vue:326`|已补齐|
|writer|D|Start thinking...|`frontend/src/apps/writer/components/CoreEditor.vue:14`|已补齐|
|writer|D|Starting export...|`frontend/src/apps/writer/utils/exports.js:6`|已补齐|
|writer|D|Strike|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:109`|已补齐|
|writer|D|Tab name|`frontend/src/apps/writer/components/ToC.vue:28`|已补齐|
|writer|D|Tab options|`frontend/src/apps/writer/components/ToC.vue:55`|已补齐|
|writer|D|Table|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:163`|已补齐|
|writer|D|Table of Contents|`frontend/src/apps/writer/components/ToC.vue:10`|已补齐|
|writer|D|Task List|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:51`|已补齐|
|writer|D|Templates|`frontend/src/apps/writer/components/Navbar.vue:450`|已补齐|
|writer|D|This document|`frontend/src/apps/writer/components/WriterSettings.vue:183`|已补齐|
|writer|D|This document has multiple tabs. Export just the current tab, or all of them?|`frontend/src/apps/writer/components/Navbar.vue:202`|已补齐|
|writer|D|This document uses an old schema. Collaborative editing is disabled.|`frontend/src/apps/writer/pages/Document.vue:222`|已补齐|
|writer|D|Today|`frontend/src/apps/writer/components/WriterDocumentsSkeleton.vue:26`|已补齐|
|writer|D|Top left|`frontend/src/apps/writer/components/WriterSettings.vue:78`|已补齐|
|writer|D|Top right|`frontend/src/apps/writer/components/WriterSettings.vue:85`|已补齐|
|writer|D|Try out Drive|`frontend/src/apps/writer/components/Navbar.vue:62`|已补齐|
|writer|D|Uh oh!|`frontend/src/apps/writer/components/ErrorPage.vue:9`|已补齐|
|writer|D|Underline|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:43`|已补齐|
|writer|A|Unfavourite|`frontend/src/apps/writer/components/Navbar.vue:335`|已补齐|
|writer|D|Unlocked document temporarily.|`frontend/src/apps/writer/pages/Document.vue:21`|已补齐|
|writer|D|Untitled|`frontend/src/apps/writer/components/ToC.vue:41`|已补齐|
|writer|D|Update|`frontend/src/apps/writer/components/WriterSettings.vue:135`|已补齐|
|writer|D|Versions|`frontend/src/apps/writer/components/Navbar.vue:444`|已补齐|
|writer|D|Video|`frontend/src/apps/writer/components/core-editor/menu-buttons.js:160`|已补齐|
|writer|D|View|`frontend/src/apps/writer/components/Navbar.vue:360`|已补齐|
|writer|D|Wide|`frontend/src/apps/writer/components/Navbar.vue:377`|已补齐|
|writer|D|Writer|`frontend/src/apps/writer/components/Navbar.vue:252`|已补齐|
|writer|D|Yesterday|`frontend/src/apps/writer/components/WriterDocumentsSkeleton.vue:31`|已补齐|
|writer|D|You are viewing the version history of|`frontend/src/apps/writer/components/VersionsSidebar.vue:7`|已补齐|
|writer|D|You're offline|`frontend/src/apps/writer/components/Navbar.vue:36`|已补齐|
|writer|D|an item|`frontend/src/apps/writer/components/RemoveDialog.vue:32`|已补齐|
|writer|D|its original location|`frontend/src/apps/writer/components/RemoveDialog.vue:37`|已补齐|
|writer|D|their original locations|`frontend/src/apps/writer/components/RemoveDialog.vue:37`|已补齐|
|writer|D|to close|`frontend/src/apps/writer/components/TemplateDialog.vue:84`|已补齐|
|writer|D|to insert|`frontend/src/apps/writer/components/TemplateDialog.vue:80`|已补齐|
|writer|D|to navigate|`frontend/src/apps/writer/components/TemplateDialog.vue:74`|已补齐|
|writer|D|to search|`frontend/src/apps/writer/components/SearchDialog.vue:25`|已补齐|
|writer|D|will be moved to Trash.<br/><br/> Items in trash are deleted forever after 30 days.|`frontend/src/apps/writer/components/RemoveDialog.vue:49`|已补齐|
|writer|D|will be restored to {0}.|`frontend/src/apps/writer/components/RemoveDialog.vue:36`|已补齐|
|writer|D|{0} items|`frontend/src/apps/writer/components/RemoveDialog.vue:32`|已补齐|
|sheets|D|(current)|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:106`|已补齐|
|sheets|D|(first 6 rows)|`frontend/src/apps/sheets/components/SheetEditor/PivotDialog.vue:115`|已补齐|
|sheets|D|(optional)|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:50`|已补齐|
|sheets|D|2-colour (low → high)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4733`|已补齐|
|sheets|D|3-colour (low → mid → high)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4734`|已补齐|
|sheets|D|A key is currently configured.|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:43`|已补齐|
|sheets|D|AI Assist|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:2`|已补齐|
|sheets|D|AI settings|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1925`|已补齐|
|sheets|D|Accessible to all|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:263`|已补齐|
|sheets|D|Actions|`frontend/src/apps/sheets/pages/Home.vue:168`|已补齐|
|sheets|D|Active cell {0}|`frontend/src/apps/sheets/components/SheetEditor/index.vue:318`|已补齐|
|sheets|D|Add|`frontend/src/apps/sheets/components/SheetEditor/index.vue:638`|已补齐|
|sheets|D|Add / edit comment|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:110`|已补齐|
|sheets|D|Add a comment…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1121`|已补齐|
|sheets|D|Add field|`frontend/src/apps/sheets/components/SheetEditor/PivotDialog.vue:105`|已补齐|
|sheets|D|Add people|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:62`|已补齐|
|sheets|D|Add sheet|`frontend/src/apps/sheets/components/SheetEditor/index.vue:654`|已补齐|
|sheets|D|Aggregate|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:67`|已补齐|
|sheets|D|Aggregate slices|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:67`|已补齐|
|sheets|D|Alignment|`frontend/src/apps/sheets/components/SheetEditor/index.vue:232`|已补齐|
|sheets|D|All|`frontend/src/apps/sheets/components/SheetEditor/FindReplace.vue:26`|已补齐|
|sheets|D|All borders|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:23`|已补齐|
|sheets|D|All versions|`frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue:90`|已补齐|
|sheets|D|Allow, but show a warning|`frontend/src/apps/sheets/components/SheetEditor/index.vue:997`|已补齐|
|sheets|D|And|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1174`|已补齐|
|sheets|D|Anthropic API key|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:35`|已补齐|
|sheets|D|Apply|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:41`|已补齐|
|sheets|D|Apply to selection|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:22`|已补齐|
|sheets|D|Arrows (red/grey/green)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4738`|已补齐|
|sheets|D|Ask|`frontend/src/apps/sheets/components/SheetEditor/AskBar.vue:22`|已补齐|
|sheets|D|Ask AI|`frontend/src/apps/sheets/components/SheetEditor/index.vue:107`|已补齐|
|sheets|D|Ask AI to work on your selection|`frontend/src/apps/sheets/components/SheetEditor/index.vue:108`|已补齐|
|sheets|D|Ask the owner to share it with you, then reload.|`frontend/src/apps/sheets/components/SheetEditor/index.vue:24`|已补齐|
|sheets|D|Auto (locale)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1832`|已补齐|
|sheets|D|Auto-fit height|`frontend/src/apps/sheets/components/SheetEditor/index.vue:786`|已补齐|
|sheets|D|Auto-fit width|`frontend/src/apps/sheets/components/SheetEditor/index.vue:771`|已补齐|
|sheets|D|Average|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:208`|已补齐|
|sheets|D|Back to home|`frontend/src/apps/sheets/components/SheetEditor/index.vue:28`|已补齐|
|sheets|D|Back to sheets|`frontend/src/apps/sheets/pages/Trash.vue:6`|已补齐|
|sheets|D|Bar colour|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1225`|已补齐|
|sheets|D|Between|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4718`|已补齐|
|sheets|D|Bold|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:115`|已补齐|
|sheets|D|Bold (Ctrl+B)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:220`|已补齐|
|sheets|D|Borders|`frontend/src/apps/sheets/components/SheetEditor/index.vue:284`|已补齐|
|sheets|D|Bottom|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:15`|已补齐|
|sheets|D|Bottom border|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:29`|已补齐|
|sheets|D|Building pivot…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:384`|已补齐|
|sheets|D|Can edit|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:267`|已补齐|
|sheets|D|Can view|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:266`|已补齐|
|sheets|D|Cancel|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:72`|已补齐|
|sheets|D|Cells|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:67`|已补齐|
|sheets|D|Center|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:9`|已补齐|
|sheets|D|Chart type|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:31`|已补齐|
|sheets|D|Chart…|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:86`|已补齐|
|sheets|D|Checkbox|`frontend/src/apps/sheets/components/SheetEditor/index.vue:919`|已补齐|
|sheets|D|Circles (empty → full)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4740`|已补齐|
|sheets|D|Clear|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1080`|已补齐|
|sheets|D|Clear cell|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:146`|已补齐|
|sheets|D|Clear formatting|`frontend/src/apps/sheets/components/SheetEditor/index.vue:269`|已补齐|
|sheets|D|Click here|`frontend/src/apps/sheets/components/SheetEditor/index.vue:899`|已补齐|
|sheets|D|Clip|`frontend/src/apps/sheets/components/SheetEditor/index.vue:2454`|已补齐|
|sheets|D|Close|`frontend/src/apps/sheets/components/SheetEditor/AskBar.vue:26`|已补齐|
|sheets|D|Colors|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:134`|已补齐|
|sheets|D|Colour scale|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4727`|已补齐|
|sheets|D|Comma|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:60`|已补齐|
|sheets|D|Commit + move right|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:149`|已补齐|
|sheets|D|Condition|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1170`|已补齐|
|sheets|D|Conditional formatting|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1148`|已补齐|
|sheets|D|Conditional format…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:814`|已补齐|
|sheets|D|Contains|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1902`|已补齐|
|sheets|D|Copy|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:151`|已补齐|
|sheets|D|Copy link|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:135`|已补齐|
|sheets|D|Could not sort sheets|`frontend/src/apps/sheets/pages/Home.vue:617`|已补齐|
|sheets|D|Couldn't load sheets|`frontend/src/apps/sheets/pages/Home.vue:97`|已补齐|
|sheets|D|Couldn't open this sheet|`frontend/src/apps/sheets/components/SheetEditor/index.vue:21`|已补齐|
|sheets|D|Count|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:209`|已补齐|
|sheets|D|Create one to get started|`frontend/src/apps/sheets/pages/Home.vue:116`|已补齐|
|sheets|D|Create one to get started.|`frontend/src/apps/sheets/pages/Home.vue:519`|已补齐|
|sheets|D|Currency|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1824`|已补齐|
|sheets|D|Custom|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:27`|已补齐|
|sheets|D|Custom colour|`frontend/src/apps/sheets/components/SheetEditor/ColorPicker.vue:46`|已补齐|
|sheets|D|Custom format…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:2395`|已补齐|
|sheets|D|Custom number format|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1032`|已补齐|
|sheets|D|Cut|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:152`|已补齐|
|sheets|D|Data bars|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4728`|已补齐|
|sheets|D|Data validation|`frontend/src/apps/sheets/components/SheetEditor/index.vue:913`|已补齐|
|sheets|D|Data validation…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:813`|已补齐|
|sheets|D|Decimal|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1820`|已补齐|
|sheets|D|Decimal — Indian (1,23,456)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1821`|已补齐|
|sheets|D|Decrease decimal places|`frontend/src/apps/sheets/components/SheetEditor/index.vue:201`|已补齐|
|sheets|D|Delete|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:59`|已补齐|
|sheets|D|Delete all|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1127`|已补齐|
|sheets|D|Delete chart|`frontend/src/apps/sheets/components/SheetEditor/ChartOverlay.vue:37`|已补齐|
|sheets|D|Delete column|`frontend/src/apps/sheets/components/SheetEditor/index.vue:766`|已补齐|
|sheets|D|Delete failed|`frontend/src/apps/sheets/pages/Home.vue:665`|已补齐|
|sheets|D|Delete forever|`frontend/src/apps/sheets/pages/Trash.vue:42`|已补齐|
|sheets|D|Delete forever?|`frontend/src/apps/sheets/pages/Trash.vue:50`|已补齐|
|sheets|D|Delete pivot|`frontend/src/apps/sheets/components/SheetEditor/usePivotIntegration.js:172`|已补齐|
|sheets|D|Delete row|`frontend/src/apps/sheets/components/SheetEditor/index.vue:784`|已补齐|
|sheets|D|Delete rows / columns|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:155`|已补齐|
|sheets|D|Delete rule|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1162`|已补齐|
|sheets|D|Deleted sheets show up here.|`frontend/src/apps/sheets/pages/Trash.vue:25`|已补齐|
|sheets|D|Detect|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:17`|已补齐|
|sheets|D|Detect automatically|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:59`|已补齐|
|sheets|D|Detect fields|`frontend/src/apps/sheets/components/SheetEditor/PivotDialog.vue:32`|已补齐|
|sheets|D|Display text|`frontend/src/apps/sheets/components/SheetEditor/index.vue:899`|已补齐|
|sheets|D|Does not contain|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4720`|已补齐|
|sheets|D|Done|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:69`|已补齐|
|sheets|D|Duplicate|`frontend/src/apps/sheets/components/SheetEditor/index.vue:729`|已补齐|
|sheets|D|Duplicate failed|`frontend/src/apps/sheets/pages/Home.vue:701`|已补齐|
|sheets|D|Edit|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:58`|已补齐|
|sheets|D|Edit cell|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:145`|已补齐|
|sheets|D|Edit cell / commit + move down|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:148`|已补齐|
|sheets|D|Edit chart|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:2`|已补齐|
|sheets|D|Edit link|`frontend/src/apps/sheets/components/SheetEditor/LinkPreviewCard.vue:51`|已补齐|
|sheets|D|Edit pivot|`frontend/src/apps/sheets/components/SheetEditor/usePivotIntegration.js:171`|已补齐|
|sheets|D|Enable AI Assist|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:26`|已补齐|
|sheets|D|Enter value or formula|`frontend/src/apps/sheets/components/SheetEditor/index.vue:332`|已补齐|
|sheets|D|Equal to|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4716`|已补齐|
|sheets|D|Equals|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1903`|已补齐|
|sheets|D|Error message (optional)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:988`|已补齐|
|sheets|D|Existing|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:47`|已补齐|
|sheets|D|Export|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1911`|已补齐|
|sheets|D|Export as CSV|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1912`|已补齐|
|sheets|D|Export as PDF|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1914`|已补齐|
|sheets|D|Export as XLSX|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1913`|已补齐|
|sheets|D|Extend selection|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:131`|已补齐|
|sheets|D|Failed to load cell history|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4903`|已补齐|
|sheets|D|File|`frontend/src/apps/sheets/components/SheetEditor/index.vue:115`|已补齐|
|sheets|D|Fill colour|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1184`|已补齐|
|sheets|D|Fill down|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:105`|已补齐|
|sheets|D|Fill right|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:106`|已补齐|
|sheets|D|Filter column|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1071`|已补齐|
|sheets|D|Filter columns…|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:84`|已补齐|
|sheets|D|Filter mode|`frontend/src/apps/sheets/components/SheetEditor/index.vue:554`|已补齐|
|sheets|D|Find|`frontend/src/apps/sheets/components/SheetEditor/FindReplace.vue:11`|已补齐|
|sheets|D|Find & Replace|`frontend/src/apps/sheets/components/SheetEditor/FindReplace.vue:4`|已补齐|
|sheets|D|Find & replace|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:85`|已补齐|
|sheets|D|Find next|`frontend/src/apps/sheets/components/SheetEditor/FindReplace.vue:24`|已补齐|
|sheets|D|First row is header|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:21`|已补齐|
|sheets|D|Font family|`frontend/src/apps/sheets/components/SheetEditor/index.vue:210`|已补齐|
|sheets|D|Font size|`frontend/src/apps/sheets/components/SheetEditor/index.vue:213`|已补齐|
|sheets|D|Format|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:57`|已补齐|
|sheets|D|Format as currency|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:161`|已补齐|
|sheets|D|Format as date|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:160`|已补齐|
|sheets|D|Format as number|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:158`|已补齐|
|sheets|D|Format as percent|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:162`|已补齐|
|sheets|D|Format as time|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:159`|已补齐|
|sheets|D|Format code|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1037`|已补齐|
|sheets|D|Format painter|`frontend/src/apps/sheets/components/SheetEditor/index.vue:268`|已补齐|
|sheets|D|Freeze cols to here|`frontend/src/apps/sheets/components/SheetEditor/index.vue:810`|已补齐|
|sheets|D|Freeze rows to here|`frontend/src/apps/sheets/components/SheetEditor/index.vue:808`|已补齐|
|sheets|D|Freeze up to this column|`frontend/src/apps/sheets/components/SheetEditor/index.vue:775`|已补齐|
|sheets|D|Freeze up to this row|`frontend/src/apps/sheets/components/SheetEditor/index.vue:790`|已补齐|
|sheets|D|General|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1815`|已补齐|
|sheets|D|General Access|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:19`|已补齐|
|sheets|D|Greater or equal|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4714`|已补齐|
|sheets|D|Greater than|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1904`|已补齐|
|sheets|D|Greater than or equal|`frontend/src/apps/sheets/components/SheetEditor/index.vue:962`|已补齐|
|sheets|D|Grid view|`frontend/src/apps/sheets/pages/Home.vue:46`|已补齐|
|sheets|D|Hide column|`frontend/src/apps/sheets/components/SheetEditor/index.vue:772`|已补齐|
|sheets|D|Hide row|`frontend/src/apps/sheets/components/SheetEditor/index.vue:787`|已补齐|
|sheets|D|Horizontal|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:7`|已补齐|
|sheets|D|Icon set|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1238`|已补齐|
|sheets|D|Import|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1917`|已补齐|
|sheets|D|Import / export|`frontend/src/apps/sheets/components/SheetEditor/index.vue:115`|已补齐|
|sheets|D|Import CSV|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1918`|已补齐|
|sheets|D|Import XLSX|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1919`|已补齐|
|sheets|D|Increase decimal places|`frontend/src/apps/sheets/components/SheetEditor/index.vue:202`|已补齐|
|sheets|D|Inner borders|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:25`|已补齐|
|sheets|D|Insert|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1025`|已补齐|
|sheets|D|Insert N columns…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:765`|已补齐|
|sheets|D|Insert N rows…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:783`|已补齐|
|sheets|D|Insert chart|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:188`|已补齐|
|sheets|D|Insert chart…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:821`|已补齐|
|sheets|D|Insert column left|`frontend/src/apps/sheets/components/SheetEditor/index.vue:763`|已补齐|
|sheets|D|Insert column right|`frontend/src/apps/sheets/components/SheetEditor/index.vue:764`|已补齐|
|sheets|D|Insert hyperlink|`frontend/src/apps/sheets/components/SheetEditor/index.vue:896`|已补齐|
|sheets|D|Insert hyperlink (Ctrl+L)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:280`|已补齐|
|sheets|D|Insert pivot table…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:820`|已补齐|
|sheets|D|Insert row above|`frontend/src/apps/sheets/components/SheetEditor/index.vue:781`|已补齐|
|sheets|D|Insert row below|`frontend/src/apps/sheets/components/SheetEditor/index.vue:782`|已补齐|
|sheets|D|Insert rows / columns|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:154`|已补齐|
|sheets|D|Insert slicer|`frontend/src/apps/sheets/components/SheetEditor/index.vue:822`|已补齐|
|sheets|D|Invite|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:130`|已补齐|
|sheets|D|Is empty|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1906`|已补齐|
|sheets|D|Is not empty|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1907`|已补齐|
|sheets|D|It may have been deleted, or the link is wrong.|`frontend/src/apps/sheets/components/SheetEditor/index.vue:25`|已补齐|
|sheets|D|Italic|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:116`|已补齐|
|sheets|D|Italic (Ctrl+I)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:221`|已补齐|
|sheets|D|Item|`frontend/src/apps/sheets/components/SheetEditor/index.vue:942`|已补齐|
|sheets|D|Items|`frontend/src/apps/sheets/components/SheetEditor/index.vue:929`|已补齐|
|sheets|D|Jump to data-region edge|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:132`|已补齐|
|sheets|D|Jump to start / end|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:133`|已补齐|
|sheets|D|Keep|`frontend/src/apps/sheets/components/SheetEditor/AskBar.vue:48`|已补齐|
|sheets|D|Keyboard shortcuts|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1062`|已补齐|
|sheets|D|Label colour|`frontend/src/apps/sheets/components/SheetEditor/index.vue:934`|已补齐|
|sheets|D|Labels|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:53`|已补齐|
|sheets|D|Last Modified|`frontend/src/apps/sheets/pages/Home.vue:470`|已补齐|
|sheets|D|Left|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:8`|已补齐|
|sheets|D|Left border|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:30`|已补齐|
|sheets|D|Less or equal|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4715`|已补齐|
|sheets|D|Less than|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1905`|已补齐|
|sheets|D|Less than or equal|`frontend/src/apps/sheets/components/SheetEditor/index.vue:964`|已补齐|
|sheets|D|Link URL|`frontend/src/apps/sheets/components/SheetEditor/index.vue:900`|已补齐|
|sheets|D|List of items|`frontend/src/apps/sheets/components/SheetEditor/index.vue:920`|已补齐|
|sheets|D|List view|`frontend/src/apps/sheets/pages/Home.vue:38`|已补齐|
|sheets|D|Load More|`frontend/src/apps/sheets/pages/Home.vue:250`|已补齐|
|sheets|D|Load more|`frontend/src/apps/sheets/pages/Home.vue:181`|已补齐|
|sheets|D|Load more failed|`frontend/src/apps/sheets/pages/Home.vue:617`|已补齐|
|sheets|D|Loading…|`frontend/src/apps/sheets/components/SheetEditor/CellHistoryPopover.vue:4`|已补齐|
|sheets|D|Log out|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1367`|已补齐|
|sheets|D|Max|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:211`|已补齐|
|sheets|D|Max colour|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1210`|已补齐|
|sheets|D|Medium|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1864`|已补齐|
|sheets|D|Members|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:39`|已补齐|
|sheets|D|Merge / unmerge|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:70`|已补齐|
|sheets|D|Merge / unmerge cells|`frontend/src/apps/sheets/components/SheetEditor/index.vue:289`|已补齐|
|sheets|D|Mid|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1205`|已补齐|
|sheets|D|Mid colour|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1206`|已补齐|
|sheets|D|Middle|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:14`|已补齐|
|sheets|D|Min|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:210`|已补齐|
|sheets|D|Min colour|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1202`|已补齐|
|sheets|D|Model|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:46`|已补齐|
|sheets|D|Mono|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1800`|已补齐|
|sheets|D|More|`frontend/src/apps/sheets/components/SheetEditor/index.vue:310`|已补齐|
|sheets|D|Move column left|`frontend/src/apps/sheets/components/SheetEditor/index.vue:768`|已补齐|
|sheets|D|Move column right|`frontend/src/apps/sheets/components/SheetEditor/index.vue:769`|已补齐|
|sheets|D|Move selection|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:127`|已补齐|
|sheets|D|Move to trash|`frontend/src/apps/sheets/pages/Home.vue:290`|已补齐|
|sheets|D|Move to trash?|`frontend/src/apps/sheets/pages/Home.vue:274`|已补齐|
|sheets|D|My sheets|`frontend/src/apps/sheets/pages/Home.vue:480`|已补齐|
|sheets|D|Name|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:12`|已补齐|
|sheets|D|Name is empty or already used.|`frontend/src/apps/sheets/components/SheetEditor/index.vue:5301`|已补齐|
|sheets|D|Name this version|`frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue:72`|已补齐|
|sheets|D|Named ranges|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:2`|已补齐|
|sheets|D|Named ranges…|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:89`|已补齐|
|sheets|D|Named versions only|`frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue:91`|已补齐|
|sheets|D|New Sheet|`frontend/src/apps/sheets/pages/Home.vue:117`|已补齐|
|sheets|D|New line in cell|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:150`|已补齐|
|sheets|D|New name|`frontend/src/apps/sheets/components/SheetEditor/index.vue:744`|已补齐|
|sheets|D|New sheet|`frontend/src/apps/sheets/pages/Home.vue:365`|已补齐|
|sheets|D|New title|`frontend/src/apps/sheets/pages/Home.vue:261`|已补齐|
|sheets|D|No border|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:34`|已补齐|
|sheets|D|No data|`frontend/src/apps/sheets/components/SheetEditor/ChartView.vue:11`|已补齐|
|sheets|D|No matches for "{0}"|`frontend/src/apps/sheets/pages/Home.vue:509`|已补齐|
|sheets|D|No matching fields|`frontend/src/apps/sheets/components/SheetEditor/PivotFieldPicker.vue:55`|已补齐|
|sheets|D|No matching values|`frontend/src/apps/sheets/components/SheetEditor/index.vue:606`|已补齐|
|sheets|D|No named ranges defined yet.|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:48`|已补齐|
|sheets|D|No named versions yet.|`frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue:16`|已补齐|
|sheets|D|No notes yet.|`frontend/src/apps/sheets/components/SheetEditor/index.vue:431`|已补齐|
|sheets|D|No saved versions yet.|`frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue:16`|已补齐|
|sheets|D|No sheets yet|`frontend/src/apps/sheets/pages/Home.vue:115`|已补齐|
|sheets|D|None (plot each row)|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:206`|已补齐|
|sheets|D|Not between|`frontend/src/apps/sheets/components/SheetEditor/index.vue:960`|已补齐|
|sheets|D|Not equal to|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4717`|已补齐|
|sheets|D|Nothing shared with you yet|`frontend/src/apps/sheets/pages/Home.vue:513`|已补齐|
|sheets|D|Number|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1819`|已补齐|
|sheets|D|Number format|`frontend/src/apps/sheets/components/SheetEditor/index.vue:190`|已补齐|
|sheets|D|Numbers|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:63`|已补齐|
|sheets|D|Numeric only|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:79`|已补齐|
|sheets|D|Open Sheets menu|`frontend/src/apps/sheets/components/SheetEditor/index.vue:38`|已补齐|
|sheets|D|Open on desktop|`frontend/src/apps/sheets/pages/SheetEditor.vue:13`|已补齐|
|sheets|D|Options|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:124`|已补齐|
|sheets|D|Outside borders|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:24`|已补齐|
|sheets|D|Overflow|`frontend/src/apps/sheets/components/SheetEditor/index.vue:2453`|已补齐|
|sheets|D|Owner|`frontend/src/apps/sheets/pages/Home.vue:462`|已补齐|
|sheets|D|Paste|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:153`|已补齐|
|sheets|D|Paste formats only|`frontend/src/apps/sheets/components/SheetEditor/index.vue:797`|已补齐|
|sheets|D|Paste formulas only|`frontend/src/apps/sheets/components/SheetEditor/index.vue:798`|已补齐|
|sheets|D|Paste values only|`frontend/src/apps/sheets/components/SheetEditor/index.vue:796`|已补齐|
|sheets|D|Percent|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1822`|已补齐|
|sheets|D|Percentage|`frontend/src/apps/sheets/components/SheetEditor/index.vue:198`|已补齐|
|sheets|D|Period|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:62`|已补齐|
|sheets|D|Pick a column|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:62`|已补齐|
|sheets|D|Pick a series to see a preview|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:176`|已补齐|
|sheets|D|Pivot table options|`frontend/src/apps/sheets/components/SheetEditor/index.vue:534`|已补齐|
|sheets|D|Pivot table…|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:85`|已补齐|
|sheets|D|Plain text|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1817`|已补齐|
|sheets|D|Preview|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:173`|已补齐|
|sheets|D|Protect range|`frontend/src/apps/sheets/components/SheetEditor/index.vue:815`|已补齐|
|sheets|D|Quick filter on column|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:111`|已补齐|
|sheets|D|Range|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:27`|已补齐|
|sheets|D|Redo|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:102`|已补齐|
|sheets|D|Redo (Ctrl+Y)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:262`|已补齐|
|sheets|D|Refresh data|`frontend/src/apps/sheets/components/SheetEditor/ChartOverlay.vue:34`|已补齐|
|sheets|D|Reject the input|`frontend/src/apps/sheets/components/SheetEditor/index.vue:996`|已补齐|
|sheets|D|Remove|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:53`|已补齐|
|sheets|D|Remove access|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:328`|已补齐|
|sheets|D|Remove item|`frontend/src/apps/sheets/components/SheetEditor/index.vue:945`|已补齐|
|sheets|D|Remove link|`frontend/src/apps/sheets/components/SheetEditor/LinkPreviewCard.vue:59`|已补齐|
|sheets|D|Remove protection|`frontend/src/apps/sheets/components/SheetEditor/index.vue:816`|已补齐|
|sheets|D|Remove rule|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1005`|已补齐|
|sheets|D|Remove slicer|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1075`|已补齐|
|sheets|D|Rename|`frontend/src/apps/sheets/components/SheetEditor/index.vue:728`|已补齐|
|sheets|D|Rename sheet|`frontend/src/apps/sheets/components/SheetEditor/index.vue:742`|已补齐|
|sheets|D|Rename this version|`frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue:72`|已补齐|
|sheets|D|Repeat last action|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:104`|已补齐|
|sheets|D|Replace|`frontend/src/apps/sheets/components/SheetEditor/FindReplace.vue:25`|已补齐|
|sheets|D|Replace URL with its title?|`frontend/src/apps/sheets/components/SheetEditor/LinkPreviewCard.vue:76`|已补齐|
|sheets|D|Replace with|`frontend/src/apps/sheets/components/SheetEditor/FindReplace.vue:20`|已补齐|
|sheets|D|Reply…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1121`|已补齐|
|sheets|D|Reset|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:135`|已补齐|
|sheets|D|Reset zoom|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:82`|已补齐|
|sheets|D|Resolved|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1097`|已补齐|
|sheets|D|Restore|`frontend/src/apps/sheets/pages/Trash.vue:41`|已补齐|
|sheets|D|Restore failed|`frontend/src/apps/sheets/components/SheetEditor/useVersionHistory.js:225`|已补齐|
|sheets|D|Restore this version|`frontend/src/apps/sheets/components/SheetEditor/VersionPreviewBanner.vue:39`|已补齐|
|sheets|D|Restricted|`frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue:262`|已补齐|
|sheets|D|Retry|`frontend/src/apps/sheets/pages/Home.vue:99`|已补齐|
|sheets|D|Retry save|`frontend/src/apps/sheets/components/SheetEditor/index.vue:83`|已补齐|
|sheets|D|Right|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:10`|已补齐|
|sheets|D|Right border|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:31`|已补齐|
|sheets|D|Rows sharing the same {0} are grouped and summarised.|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:71`|已补齐|
|sheets|D|Rule type|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1166`|已补齐|
|sheets|D|Rules on this sheet|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1155`|已补齐|
|sheets|D|Save|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:67`|已补齐|
|sheets|D|Scroll one screen|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:135`|已补齐|
|sheets|D|Search fields…|`frontend/src/apps/sheets/components/SheetEditor/PivotFieldPicker.vue:37`|已补齐|
|sheets|D|Search sheets…|`frontend/src/apps/sheets/pages/Home.vue:76`|已补齐|
|sheets|D|Search…|`frontend/src/apps/sheets/components/SheetEditor/index.vue:586`|已补齐|
|sheets|D|Select all|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1079`|已补齐|
|sheets|D|Select column|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:140`|已补齐|
|sheets|D|Select data / all|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:141`|已补齐|
|sheets|D|Select entire sheet|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:142`|已补齐|
|sheets|D|Select row|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:139`|已补齐|
|sheets|D|Semicolon|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:61`|已补齐|
|sheets|D|Separator|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:3`|已补齐|
|sheets|D|Series|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:76`|已补齐|
|sheets|D|Serif|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1799`|已补齐|
|sheets|D|Share|`frontend/src/apps/sheets/components/SheetEditor/index.vue:165`|已补齐|
|sheets|D|Share this sheet|`frontend/src/apps/sheets/components/SheetEditor/index.vue:166`|已补齐|
|sheets|D|Share · {0}|`frontend/src/apps/sheets/components/SheetEditor/index.vue:165`|已补齐|
|sheets|D|Shared with me|`frontend/src/apps/sheets/pages/Home.vue:481`|已补齐|
|sheets|D|Shared ·|`frontend/src/apps/sheets/pages/Home.vue:162`|已补齐|
|sheets|D|Sheet|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:18`|已补齐|
|sheets|D|Sheet name|`frontend/src/apps/sheets/components/SheetEditor/index.vue:744`|已补齐|
|sheets|D|Sheets|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1350`|已补齐|
|sheets|D|Sheets others share with you show up here.|`frontend/src/apps/sheets/pages/Home.vue:514`|已补齐|
|sheets|D|Show data labels|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:127`|已补齐|
|sheets|D|Show formulas|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:94`|已补齐|
|sheets|D|Show grid lines|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:128`|已补齐|
|sheets|D|Show legend|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:126`|已补齐|
|sheets|D|Show the “Ask” entry point for everyone on this site.|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:27`|已补齐|
|sheets|D|Single colour rule|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4726`|已补齐|
|sheets|D|Single side|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:27`|已补齐|
|sheets|D|Smart Fill (Ctrl+E)|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:72`|已补齐|
|sheets|D|Smart Fill could not run.|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1488`|已补齐|
|sheets|D|Smart Fill from examples|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:107`|已补齐|
|sheets|D|Smooth curves|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:129`|已补齐|
|sheets|D|Something went wrong|`frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue:103`|已补齐|
|sheets|D|Something went wrong. Check your connection and retry.|`frontend/src/apps/sheets/pages/Home.vue:623`|已补齐|
|sheets|D|Sort ascending|`frontend/src/apps/sheets/components/SheetEditor/index.vue:545`|已补齐|
|sheets|D|Sort descending|`frontend/src/apps/sheets/components/SheetEditor/index.vue:546`|已补齐|
|sheets|D|Source|`frontend/src/apps/sheets/components/SheetEditor/PivotDialog.vue:12`|已补齐|
|sheets|D|Source range|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:7`|已补齐|
|sheets|D|Space|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:63`|已补齐|
|sheets|D|Split text to columns|`frontend/src/apps/sheets/components/SheetEditor/index.vue:818`|已补齐|
|sheets|D|Stacked|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:130`|已补齐|
|sheets|D|Strikethrough|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:58`|已补齐|
|sheets|D|Strikethrough (Ctrl+Shift+X)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:224`|已补齐|
|sheets|D|Sum|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:207`|已补齐|
|sheets|D|System|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1801`|已补齐|
|sheets|D|Tab|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:64`|已补齐|
|sheets|D|Text colour|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1176`|已补齐|
|sheets|D|Text length|`frontend/src/apps/sheets/components/SheetEditor/index.vue:922`|已补齐|
|sheets|D|Text wrapping|`frontend/src/apps/sheets/components/SheetEditor/index.vue:275`|已补齐|
|sheets|D|Thick|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1865`|已补齐|
|sheets|D|Thin|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1863`|已补齐|
|sheets|D|This range is protected and can’t be edited|`frontend/src/apps/sheets/components/SheetEditor/index.vue:3680`|已补齐|
|sheets|D|This sheet is protected|`frontend/src/apps/sheets/components/SheetEditor/index.vue:3679`|已补齐|
|sheets|D|This value is not allowed|`frontend/src/apps/sheets/components/SheetEditor/index.vue:989`|已补齐|
|sheets|D|Thousands separator|`frontend/src/apps/sheets/components/SheetEditor/index.vue:199`|已补齐|
|sheets|D|Title|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:49`|已补齐|
|sheets|D|Toggle filter|`frontend/src/apps/sheets/components/SheetEditor/index.vue:271`|已补齐|
|sheets|D|Top|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:13`|已补齐|
|sheets|D|Top border|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:28`|已补齐|
|sheets|D|Traffic lights|`frontend/src/apps/sheets/components/SheetEditor/index.vue:4739`|已补齐|
|sheets|D|Trash|`frontend/src/apps/sheets/pages/Home.vue:357`|已补齐|
|sheets|D|Trash is empty|`frontend/src/apps/sheets/pages/Trash.vue:24`|已补齐|
|sheets|D|Trashed|`frontend/src/apps/sheets/pages/Trash.vue:98`|已补齐|
|sheets|D|Try a different name.|`frontend/src/apps/sheets/pages/Home.vue:509`|已补齐|
|sheets|D|Type|`frontend/src/apps/sheets/components/SheetEditor/index.vue:917`|已补齐|
|sheets|D|Underline|`frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js:117`|已补齐|
|sheets|D|Underline (Ctrl+U)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:222`|已补齐|
|sheets|D|Undo|`frontend/src/apps/sheets/components/SheetEditor/AskBar.vue:47`|已补齐|
|sheets|D|Undo (Ctrl+Z)|`frontend/src/apps/sheets/components/SheetEditor/index.vue:261`|已补齐|
|sheets|D|Unfreeze cols|`frontend/src/apps/sheets/components/SheetEditor/index.vue:811`|已补齐|
|sheets|D|Unfreeze columns|`frontend/src/apps/sheets/components/SheetEditor/index.vue:776`|已补齐|
|sheets|D|Unfreeze rows|`frontend/src/apps/sheets/components/SheetEditor/index.vue:791`|已补齐|
|sheets|D|Unhide all columns|`frontend/src/apps/sheets/components/SheetEditor/index.vue:773`|已补齐|
|sheets|D|Unhide all rows|`frontend/src/apps/sheets/components/SheetEditor/index.vue:788`|已补齐|
|sheets|D|Untitled Sheet|`frontend/src/apps/sheets/pages/Home.vue:261`|已补齐|
|sheets|D|Update chart|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:188`|已补齐|
|sheets|D|Value|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1172`|已补齐|
|sheets|D|Value flagged by data validation rule|`frontend/src/apps/sheets/components/SheetEditor/index.vue:3243`|已补齐|
|sheets|D|Value rejected by data validation rule|`frontend/src/apps/sheets/components/SheetEditor/index.vue:3231`|已补齐|
|sheets|D|Values|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:76`|已补齐|
|sheets|D|Values are split into three equal buckets across the range.|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1240`|已补齐|
|sheets|D|Variant|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1198`|已补齐|
|sheets|D|Version history|`frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue:4`|已补齐|
|sheets|D|Vertical|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:12`|已补齐|
|sheets|D|View|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:79`|已补齐|
|sheets|D|View mode|`frontend/src/apps/sheets/pages/Home.vue:34`|已补齐|
|sheets|D|View only|`frontend/src/apps/sheets/components/SheetEditor/index.vue:94`|已补齐|
|sheets|D|When the value is invalid|`frontend/src/apps/sheets/components/SheetEditor/index.vue:994`|已补齐|
|sheets|D|Workbook|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:88`|已补齐|
|sheets|D|Wrap|`frontend/src/apps/sheets/components/SheetEditor/index.vue:2455`|已补齐|
|sheets|D|Wrap text|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:59`|已补齐|
|sheets|D|X axis|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:53`|已补齐|
|sheets|D|X value|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:71`|已补齐|
|sheets|D|You don't have access to this sheet|`frontend/src/apps/sheets/components/SheetEditor/index.vue:19`|已补齐|
|sheets|D|You don't own any sheets yet|`frontend/src/apps/sheets/pages/Home.vue:518`|已补齐|
|sheets|D|You have view access. Ask the owner for edit access to make changes.|`frontend/src/apps/sheets/components/SheetEditor/index.vue:93`|已补齐|
|sheets|D|Zoom in|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:80`|已补齐|
|sheets|D|Zoom out|`frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js:81`|已补齐|
|sheets|D|decimal ·|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1046`|已补齐|
|sheets|D|e.g. 0|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1172`|已补齐|
|sheets|D|e.g. 100|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1174`|已补齐|
|sheets|D|e.g. ::|`frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue:33`|已补齐|
|sheets|D|e.g. A1:D20|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:12`|已补齐|
|sheets|D|e.g. A1:F100|`frontend/src/apps/sheets/components/SheetEditor/PivotDialog.vue:27`|已补齐|
|sheets|D|e.g. B2:B100|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:28`|已补齐|
|sheets|D|e.g. Revenue|`frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue:13`|已补齐|
|sheets|D|label|`frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue:71`|已补齐|
|sheets|D|more rows at the bottom|`frontend/src/apps/sheets/components/SheetEditor/index.vue:640`|已补齐|
|sheets|D|of|`frontend/src/apps/sheets/pages/Home.vue:252`|已补齐|
|sheets|D|optional digit ·|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1045`|已补齐|
|sheets|D|padded digit ·|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1045`|已补齐|
|sheets|D|percent ·|`frontend/src/apps/sheets/components/SheetEditor/index.vue:1046`|已补齐|
|sheets|D|permanently deleted|`frontend/src/apps/sheets/pages/Trash.vue:54`|已补齐|
|sheets|D|sheet|`frontend/src/apps/sheets/components/SheetEditor/index.vue:346`|已补齐|
|sheets|D|this sheet doesn't exist|`frontend/src/apps/sheets/components/SheetEditor/index.vue:20`|已补齐|

## 未完成范围

- 尚未逐页在已安装 Suite 的中文站点上验收；未启动站点或更改用户语言/数据库。
- Writer 依赖内置的表格右键菜单、插入媒体弹窗、颜色选择器等仍可能有英文；本轮仅覆盖应用传入的工具栏与标题/对齐选项。
- Sheets 部分高级图表、透视表说明、AI 返回内容、公式帮助、历史操作描述，以及未纳入静态字面量规则的动态拼接文案仍需下一轮审计。
- Drive 上传进度、部分动态文件操作提示、服务端返回的原始异常，以及共享外壳的应用切换/命令面板文案仍需复核。
- 文件名、用户内容、默认内部标题、公式与格式代码保留原值；不能把这些内容字段直接翻译。

## 本轮修改文件

- `docs/CHINESE_LOCALIZATION.md`
- `docs/CHINESE_LOCALIZATION_P0_AUDIT.md`
- `frontend/src/apps/drive/components/BottomBar.vue`
- `frontend/src/apps/drive/components/DriveToolBar.vue`
- `frontend/src/apps/drive/components/ErrorPage.vue`
- `frontend/src/apps/drive/components/FileRender.vue`
- `frontend/src/apps/drive/components/FileTypePreview/MSOfficePreview.vue`
- `frontend/src/apps/drive/components/FileTypePreview/PDFPreview.vue`
- `frontend/src/apps/drive/components/GenericPage.vue`
- `frontend/src/apps/drive/components/Navbar.vue`
- `frontend/src/apps/drive/components/NewFolderDialog.vue`
- `frontend/src/apps/drive/components/NewLinkDialog.vue`
- `frontend/src/apps/drive/components/Settings/BackendSettings.vue`
- `frontend/src/apps/drive/components/Settings/SettingsDialog.vue`
- `frontend/src/apps/drive/components/Settings/StorageSettings.vue`
- `frontend/src/apps/drive/components/Sidebar.vue`
- `frontend/src/apps/drive/components/SyncBreakdown.vue`
- `frontend/src/apps/drive/components/UploadTracker.vue`
- `frontend/src/apps/drive/pages/Attachments.vue`
- `frontend/src/apps/drive/pages/Documents.vue`
- `frontend/src/apps/drive/pages/DriveLayout.vue`
- `frontend/src/apps/drive/pages/Favourites.vue`
- `frontend/src/apps/drive/pages/Folder.vue`
- `frontend/src/apps/drive/pages/Notifications.vue`
- `frontend/src/apps/drive/pages/Personal.vue`
- `frontend/src/apps/drive/pages/Recents.vue`
- `frontend/src/apps/drive/pages/Signup.vue`
- `frontend/src/apps/drive/pages/Slides.vue`
- `frontend/src/apps/drive/pages/Trash.vue`
- `frontend/src/apps/drive/resources/files.js`
- `frontend/src/apps/drive/resources/permissions.js`
- `frontend/src/apps/drive/runtime.ts`
- `frontend/src/apps/drive/ui/drive/components/InfoDialog.vue`
- `frontend/src/apps/drive/ui/drive/components/MoveDialog.vue`
- `frontend/src/apps/drive/ui/drive/components/ShareDialog.vue`
- `frontend/src/apps/drive/ui/drive/components/TagInput/TagInput.vue`
- `frontend/src/apps/drive/ui/drive/js/resources.js`
- `frontend/src/apps/drive/ui/drive/js/utils.js`
- `frontend/src/apps/drive/utils/confirmActions.js`
- `frontend/src/apps/drive/utils/download.js`
- `frontend/src/apps/sheets/components/SheetEditor/AISettingsDialog.vue`
- `frontend/src/apps/sheets/components/SheetEditor/AskBar.vue`
- `frontend/src/apps/sheets/components/SheetEditor/CellHistoryPopover.vue`
- `frontend/src/apps/sheets/components/SheetEditor/ChartDialog.vue`
- `frontend/src/apps/sheets/components/SheetEditor/ChartOverlay.vue`
- `frontend/src/apps/sheets/components/SheetEditor/ChartView.vue`
- `frontend/src/apps/sheets/components/SheetEditor/ColorPicker.vue`
- `frontend/src/apps/sheets/components/SheetEditor/FindReplace.vue`
- `frontend/src/apps/sheets/components/SheetEditor/LinkPreviewCard.vue`
- `frontend/src/apps/sheets/components/SheetEditor/NamedRangesDialog.vue`
- `frontend/src/apps/sheets/components/SheetEditor/PivotDialog.vue`
- `frontend/src/apps/sheets/components/SheetEditor/PivotFieldPicker.vue`
- `frontend/src/apps/sheets/components/SheetEditor/ShareDialog.vue`
- `frontend/src/apps/sheets/components/SheetEditor/SplitTextPopover.vue`
- `frontend/src/apps/sheets/components/SheetEditor/VersionHistory.vue`
- `frontend/src/apps/sheets/components/SheetEditor/VersionPreviewBanner.vue`
- `frontend/src/apps/sheets/components/SheetEditor/index.vue`
- `frontend/src/apps/sheets/components/SheetEditor/toolbar.config.js`
- `frontend/src/apps/sheets/components/SheetEditor/usePivotIntegration.js`
- `frontend/src/apps/sheets/components/SheetEditor/useShortcuts.js`
- `frontend/src/apps/sheets/components/SheetEditor/useVersionHistory.js`
- `frontend/src/apps/sheets/pages/Home.vue`
- `frontend/src/apps/sheets/pages/SheetEditor.vue`
- `frontend/src/apps/sheets/pages/Trash.vue`
- `frontend/src/apps/sheets/runtime.test.ts`
- `frontend/src/apps/sheets/runtime.ts`
- `frontend/src/apps/writer/components/CommentEditor.vue`
- `frontend/src/apps/writer/components/CoreEditor.vue`
- `frontend/src/apps/writer/components/DocumentList.vue`
- `frontend/src/apps/writer/components/ErrorPage.vue`
- `frontend/src/apps/writer/components/FloatingComments.vue`
- `frontend/src/apps/writer/components/Navbar.vue`
- `frontend/src/apps/writer/components/NewVersionDialog.vue`
- `frontend/src/apps/writer/components/RemoveDialog.vue`
- `frontend/src/apps/writer/components/RoundedListView.vue`
- `frontend/src/apps/writer/components/SearchDialog.vue`
- `frontend/src/apps/writer/components/SpacingDialog.vue`
- `frontend/src/apps/writer/components/TemplateDialog.vue`
- `frontend/src/apps/writer/components/ToC.vue`
- `frontend/src/apps/writer/components/VersionsSidebar.vue`
- `frontend/src/apps/writer/components/WriterDocumentsSkeleton.vue`
- `frontend/src/apps/writer/components/WriterSettings.vue`
- `frontend/src/apps/writer/components/core-editor/menu-buttons.js`
- `frontend/src/apps/writer/composables/useYjs.ts`
- `frontend/src/apps/writer/pages/Document.vue`
- `frontend/src/apps/writer/pages/WriterLayout.vue`
- `frontend/src/apps/writer/runtime.ts`
- `frontend/src/apps/writer/utils/exports.js`
- `frontend/src/apps/writer/utils/index.js`
- `frontend/src/router/index.ts`
- `suite/drive/locale/zh.po`
- `suite/locale/main.pot`
- `suite/locale/zh.po`
