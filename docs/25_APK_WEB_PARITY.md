# APK v162 与网页版逐页对照

这是一份**本地实现和复验清单**。目标是同一个乐园账号在两端能完成同一件事，不是把每个 Android Activity 都做成一个网页菜单。本次没有向真实手机号发短信、创建账号、修改资料、上传到实际对象存储或签发生产邀请码。本清单的注册、资料、社交扩展和离线转写仍为本地验证，已单独上线的仅是聊天语音播放修复。

[手机与电脑界面预览（模拟数据）](../output/ux/apk-account/index.html) · [语音交互、发布与本机识别实验](./26_VOICE_EXPERIENCE.md) · [已有的四栏导航及聊天交互](./23_WEB_UX_IMPLEMENTATION.md) · [v162 聊天和举报适配](./20_APK_V162_DIFF.md)

## 先从这里试用

| 入口 | 现在怎么用 | 关键边界 |
|---|---|---|
| 登录页 → 短信登录 / 注册 | 输入手机号（数字可带分组空格或短横线），同意协议后获取并填写短信验证码，选择“验证并继续”。已有账号继续登录，新号码交给原账号服务决定是否注册。 | **没有独立的网页账号库或本地注册密码**。原服务验证、网页人机验证、网页邀请均保留。不在验证码验证前显示手机号是否存在。 |
| 首次使用网页 | 如果账号已验证但尚不具备网页访问资格，单独进入邀请码步骤。 | 上游账号成立不等于网页会话成立。邀请码失败不会在浏览器伪造登录；不自动二次提交验证码。 |
| 我的 → 换头像 | 点击本人头像，选图，拖动、双指或滑块缩放、旋转、还原，点保存才上传；键盘也可用方向键移动。 | 头像与相册是不同的接口。只提交重新编码的方图，圆形仅为显示预览。重选失败保留原裁剪，上传中返回也不会并发上传。结果不明时改为刷新。 |
| 我的 → 编辑资料 | 一次填写昵称、签名、地区、性别、年龄、属性；只发送变化字段。地区支持省市二级选择，也可直接输入。 | 已实名账号不可直接改性别。改名、改属性先查询上次记录，需单独确认可能消耗的资格。实名、次数、费用、审核以服务端为准。中断后保留未保存内容，不重提已成功项；结果不明用“核对修改”只读回查，不自动继续保存。 |
| 资料编辑 → 继续编辑 | 在网页内切页，回来还能继续编辑。其他设备改过同一项时，可选“使用最新”或“保留草稿”。 | 草稿只留在当前页面内存，不保存卡片授权。已发送请求不会因切页撤销；刷新、退出或明确取消会丢弃本地草稿。 |
| 编辑资料 → 个人相册 | 选 1–9 张、逐张裁剪、排序或移除、明确提交审核。已存在记录时先展示状态。 | 不会选完即上传；匿名展示不等同私密相册。移除整本相册需要二次确认并核对当前版本。 |
| 编辑资料 → 语音介绍 | 点开始录音，5–60 秒，录完试听，可以删除本次录音、重录或提交。 | 不是聊天语音。关闭、退到后台停止采集；服务端按真实音频时长校验，审核中不当成已通过。 |
| 编辑资料 → 个人标签 | 合并可申请的标签和本人申请状态；查看条件、选择证明图片、提交。 | 审核中和已通过不可重复申请。非公开资料不要作为证明上传。服务端按目录复核，不接受随意指定标签。 |
| 我的 / 设置 → 隐私设置 | 显示服务端可读的互动规则和可见范围。 | 不补造开关；受会员限制项禁用；匿名相册、App 通知内容只有原资料返回对应值才显示。网页通知设置与 App 通知内容不是同一开关。 |
| 我的 → 资料与礼仪；设置 → 意见反馈 | 查已有性格测试结果；填写并发送文字反馈。 | 不代答测试、不模拟奖励；反馈发给原 App 服务，不能附带客户端提供的账号身份。 |
| 消息 → 列表和对话 | 列表不显示时间，右侧是已知的在线状态与未读数；会话内保留时间。语音可播放、暂停、拖动，在操作菜单调倍速。 | 新的转文字交互只在本地验证，能展现现有文字，不代表每个浏览器能识别。独立模型没有接入。 |
| 消息 → 通讯录 → 点好友姓名 | 读入自己的好友备注，修改、确认清除；可按原昵称或备注搜索。会话列表和聊天标题显示自己的称呼。 | 不进对方资料、不记访客。备注不是对方公开昵称，不写入聊天记录、发送内容或浏览器本地存储。写入前核实已有好友关系和旧备注；结果不明只重新读取。 |
| 聊天详情 / 对方资料 → 黑名单设置 | 核对当前账号的名单，显示对方昵称、编号和当前能做的操作。通讯录 → 黑名单也可移出。 | 不自动访问资料，不自动取关或删除。移出个人黑名单不代表恢复聊天权限；仍须确认双方状态。 |
| 聊天详情 / 资料 / 收到的申请 / 动态 → 举报 | 核对对象，选择原因或填写说明。聊天、头像和好友申请可添加证据图，点图查看大图。关系中心还可按编号举报。 | 每张不超过 8 MB，共 16 MB、最多 9 张；不自动附带私信、截图、附件或申请留言。换对象或场景会清空图片。不自动拒绝、拉黑或重试。 |
| 身边 → 匹配 → 喜欢记录 | 分页查看「喜欢我的」「我喜欢的」。进入名单不自动打开个人页，切换方向会取消旧请求。 | 只取当前账号能看到的名单；被隐藏、被限制和空列表区分。操作不建立好友、聊天权限或消费。 |
| 查看资料 | 除基础资料外，读取当前资料卡返回的公开相册、个人标签及性格。语音介绍如有明确通过状态，可手动播放。 | 不调用他人的审核接口。语音只有路径和时长时不展示，不自动加载或播放；退出资料页停止。 |
| 社区 → 发布动态 | 纯文字保留所有可见范围。已实名、绑定手机后，可在公开动态中添加 1–9 张照片或一个短视频。选完在本机预览，点两张照片可交换位置，点“公开发布”才上传。 | **审核提交不等于已经公开**。媒体链接可能独立于动态可见范围，非公开暂不发附件；不会把私密动态改为公开。 |
| 我的 → 自律计划 | 按日管理个人计划、分类、标记完成或恢复待完成；今天未完成的个人计划可开启专注计时。统计分累计和当日记录。 | 与任务奖励分开。计时不自动完成计划，不代提交。监督订单只读，含附件的计划不编辑或删除；需要完整网页服务和 Redis 才显示专注入口。 |

## 互通范围和后续顺序

- **互通的是账号和服务端业务数据。** 网页不用另一个手机号账号库。验证码验证后取得的原服务 UID 决定身份，网页邀请只管网页访问资格。修改资料、头像、备注、隐私和提交审核均由原服务处理，本地页面没有替它作最终决定。
- **不承诺实时双向推送。** 另一个端修改后，请重新进入相关页面核对。聊天首屏使用已有的本人备注，进通讯录再读取；审核中的头像、照片或动态也要等服务端确认。网页侧的临时录音、编辑草稿、图片裁剪状态和未保存专注计时不会出现在 APK 里。
- **测试证明的是网页行为及请求格式。** 没有向实际服务发起注册或写入。授权测试前，不能保证新手机号一定获准注册、所有账号都能改某项资料，或审核多久完成。

| 后续优先级 | 范围 | 开始条件及验收重点 |
|---|---|---|
| 先验证本轮 | 短信、邀请、资料与审核 | 隔离的新老账号；核对两端 UID、头像回读与缓存、待审核和已拒绝，确认错误不会导致二次扣卡。 |
| 低风险补齐 | 好友分组、举报进度、话题及分享、相册展示 | 先确认原端确实有可用接口和展示权限；空状态与无权限区分。私密附件必须用无权账号实际验证直链不可访问。 |
| 独立联调 | 账号找回、换绑、设备管理与实名 | 原账号服务提供完整的本人验证和会话撤销流程；不将网页邀请码、旧的已登录状态或普通短信登录回执作为换绑凭据。 |
| 分开设计 | 群聊、语音房、音视频通话 | 分别需要群权限及事件同步、房间会话、实时媒体授权。用获准的多端测试账号验收入退群、断网恢复、设备拒绝与挂断后释放。 |
| 最后单列 | 自习室、监督关系、订单与权益 | 需要多账号并发、座位或履约状态、取消及退款测试。原有关闭的购买入口不在本次范围内。 |

## 证据和取舍

- 依据本地 `xbly.apk`，包名 `xin.banghua.beiyuan0`，版本名 `162`；文件大小 234,942,725 字节，SHA-256：`ac4b817d6ebc2a4815d589d7896d503a2b2f7ae01fbf0759210fc63aff5ecbdc`。不是对官网最新版的声明。
- 从 AndroidManifest 的 `activity` 声明中筛选应用和内置 `xin.banghua` 组件，逐项归类 147 条。辅以布局资源、按钮监听、页面跳转、表单字段和 Web 端实际路由检查。页签、Fragment、远程 WebView 和服务器按账号下发的功能并非一一对应；**这不是 147 个独立功能，也不按 Activity 数计算覆盖率**。
- `Signin/SignupActivity` 与 `Signin/LoginSmsActivity` 在短信验证通过后复用原有的账号会话交换。存在旧的 `me/RegisterActivity`、`me/setting/AvatarEditActivity` 类，不代表它们是当前注册/换头像的正式入口。APK 的注册设置有跳过选项，网页不根据昵称空白或首次使用邀请推断是否新注册，更不会强制所有用户补资料。注册是否开放、风控/邀请码要求、首次登录后的补全条件仍需授权测试号联调。
- `Main5Branch/ResetPersonalInfoFragment`、`Main5Branch/ResetActivity`、`me/setting/NicknameEditActivity` 与 `SignEditActivity` 对应字段和限制；`OkHttpInstance.resetPersonalInfo` 对应实际 multipart 表单。昵称 10、签名 30，按 Android 与 HTML 一致的 UTF-16 长度校验；年龄 18–50，属性 Z / B / 双，性别男 / 女。地区取自 `assets/addr_china.json` 中的省与市名称，不包含通讯录或用户定位。
- 原网页将“签名设置 / 地区设置”写为“个性签名设置 / 城市设置”，并用英文提交性别。本次在服务端保留旧字段别名，向原服务发送 APK 格式。头像是独立的 `userPortrait` 文件，非文本 URL 或网页私有资产 ID。个人资料回读严格匹配当前 UID，不再回退到第一条记录，不采纳资料响应中的登录凭据。
- `AlbumActivity`、`PictureSelectorFrame`、`AudioRecorderFrame`、`Personage/tag/MyTagActivity`、`MyTagApplyActivity` 和 `PrivateSettingActivity` 分别提供照片数量、方形裁剪、录音时长、申请状态与开关语义的依据。语音介绍位于 Fragment 内，不是另一个独立 Activity。
- `more/publish/PublishPostActivity` 的普通动态有图片路径、视频与封面、宽高、时长（秒）及审核回执；不会因为单独的请求成功就显示已公开。App 的十分钟上限没有照搬，首版网页侧收窄至 1–60 秒和 20 MiB，不涉及付费背景或招募令。
- `more/Personage_SetRemarkAndTagActivity` 与 `LaunchActivity`：`friendsremark` 可能是当前账号的整份好友备注，不能作为普通资料文字展示。网页只在已登录账号范围解析，当前联系人明确对应的单条备注才可编辑，网页限制 24 个 UTF-16 单位，不接受英文冒号、分号和控制字符。列表与写入后均不请求好友的个人资料。
- `Adapter/BlackListAdapter`、`OkHttpInstance`：黑名单写入针对本人和对方用户编号，名单记录 ID 不是用户 ID。网页先读本人名单，写入一次再查整份名单，不用单方向名单替代双向私聊策略。
- `PersonageActivity`、`ReportCauseActivity`、`ReportCauseAdapter`、`ReportActivity` 和 `OkHttpInstance`：原端区分举报场景、对象与说明，支持多图。网页将原因和说明合为一段，并按图片顺序发送。已核实的三个用户场景使用对方用户编号；动态编号仅用于原有文字举报，不猜测其他场景的附件归属。
- `Main3Activity` → `TantanLikeActivity` → `TantanLikeFragment`：`UserLikeList` 区分发送方、接收方和内嵌用户卡，关系编号不是 UID；从第 0 页开始。只接入原有两个名单的读取，未把付费动作混入个人页。资料展示以 `UserInfoLayout.initShow`、`PersonageActivity` 与实际可识别的公开字段为准。网页对语音审核要求更严格，缺少审核标志时保守隐藏。
- `DrawUpAPlanDialog`、`NewPlanTypeDialog`、`PlanListFragment`、`PlanEditActivity`、`ConcentrationActivity` 和 `StatisticsActivity` 对应计划、分类、完成状态、专注与统计。对齐个人计划交互，不将监督或交易指令混进个人计划。
- “本轮”指已完成网页控件、后端处理与本地模拟验证；“对应”只说明当前网页已有等效入口；“部分”在右列写出边界；“待接 / 原生依赖 / 沿用限制”均**不算完成**。下表中的类名相对于主包；组件包保留自己的前缀。

### 账号与设置

| 页面组 | APK 声明 | Web 状态 | 使用与缺口 |
|---|---|---|---|
| 启动与主壳 | `LaunchActivity`、`Signin/SigninActivity`、`Main5Activity`、`Main4Activity`、`Main3Activity`、`Main2Activity`、`MainActivity` | 对应 | 保留网页四个一级入口和默认消息页。启动恢复、服务慢、未登录与邀请验证分开，不复制原生页栈。 |
| 短信登录和注册 | `Signin/LoginSmsActivity`、`Signin/SignupActivity` | 本轮 | 原手机号短信验证。登录与注册共用入口，支持规范化分组数字、验证码前导零。已有账号沿用原 UID，网页邀请单独校验；开通与否由原账号服务决定。 |
| 注册补全资料 | `Signin/Userset` | 部分 | 登录后从“我的”自愿补全资料，未做一律跳转或注册时多次代填。是否首登由账号服务决定。 |
| 绑定、找回密码、重置密码 | `Signin/BindAccountActivity`、`Signin/FindPasswordActivity`、`me/setting/PhoneBindActivity`、`me/setting/PasswordResetActivity` | 待接 | 需要正式重置凭证、旧密码或短信证明，以及重置后的会话处置。没有把登录短信当作改密凭据。 |
| 退出与注销 | `me/setting/LogOutPhoneSmsActivity`、`me/setting/LogOutActivity`、`me/setting/LogOutVerifyActivity` | 部分 | 退出当前网页会话已有；永久注销、短信二次确认和账号解绑不等于退出，仍在 App 操作。 |
| 设置、通知与通用 | `Main5Branch/SettingActivity`、`Main5Branch/SoundActivity`、`Main5Branch/CommonSettingActivity` | 部分 | 已有浏览器内消息提醒、会话显示范围、退出。Android 通知渠道、系统铃声、清除原生缓存不能照搬。 |
| 意见反馈、帮助 | `me/setting/FeedbackActivity`、`Main5Branch/HelpCenter` | 部分 | 设置中可发文字反馈；未移植包含用户令牌的远程帮助页。 |
| 多账号 | `Main5Branch/MultiUserActivity` | 待接 | 不保存多组明文密码；需设计独立会话容器及切号时的聊天、草稿和媒体清理。 |
| 运营商登录和微信回调 | `Signin/OneKeyLogInActivityResult`、`wxapi/WXEntryActivity`、`xin/banghua/onekeylogin/ModeSelectActivity`、`xin/banghua/onekeylogin/DisplayActivity`、`xin/banghua/onekeylogin/login/OneKeyLoginActivity`、`xin/banghua/onekeylogin/auth/CustomWebViewActivity`、`xin/banghua/onekeylogin/login/OneKeyLoginDelayActivity`、`xin/banghua/onekeylogin/auth/NumberAuthActivity`、`xin/banghua/onekeylogin/auth/PersonActivity`、`xin/banghua/onekeylogin/MessageActivity` | 原生依赖 | 包含厂商授权、回调和示例壳。只保留网页版密码/短信方式，不模拟运营商或微信授权。 |

### 个人主页

| 页面组 | APK 声明 | Web 状态 | 使用与缺口 |
|---|---|---|---|
| 编辑资料 | `me/setting/SignEditActivity`、`me/setting/NicknameEditActivity`、`Main5Branch/ResetPersonalInfoActivity`、`Main5Branch/ResetActivity`、`me/setting/PersonalInfoEditActivity` | 本轮 | 头像裁剪与双指缩放；昵称、签名、地区、性别、年龄、属性按项保存。跨视图保留未保存内容，同一字段发生变化时手动选版本。改名与属性先查上次记录，再确认可能消耗卡片。实名、名额及审核以原服务为准。 |
| 隐私设置 | `Main5Branch/PrivateSettingActivity` | 本轮 | 好友申请、群组、状态、距离、直接聊天、关注/粉丝、在线、隐身访问、App 通知内容及相册匿名。不可读的值不猜测。 |
| 相册 | `Main5Branch/AlbumActivity` | 本轮 | 读取、选图、排序、裁剪、提交审核、状态及二次确认移除。只在明确可公开时展示其他用户相册。匿名展示不等于私有存储。 |
| 个人标签和认证申请 | `Personage/tag/MyTagActivity`、`Personage/tag/MyTagApplyActivity`、`Main5Branch/ApplyTagActivity` | 部分 | 从目录和本人申请合成状态；选择符合条件的标签并提交图片。不把旧 ApplyTag 壳另算一个完成项。 |
| 性格测试 | `Main5Branch/MBTIActivity` | 部分 | 可查已有结果；原题库、评分、首次奖励依赖官方页面，没有在浏览器仿制。 |
| 实名与进阶用户申请 | `Main5Branch/advanced_user/AdvancedUserApplyActivity`、`Main5Branch/RPManualActivity`、`Main5Branch/RPVerifyActivity` | 原生依赖 | 可查实名状态；活体、手工证件审核和进阶资质不在网页代办。 |
| 礼仪、等级、热度与圈子 | `Main5Branch/EtiquetteScoreActivity`、`Main5Branch/HotActivity`、`Main5Branch/LevelActivity`、`Main5Branch/CircleActivity` | 部分 | 礼仪分可查；等级权益、热度和旧圈子需逐一确认服务与有效入口。 |

### 消息与关系

| 页面组 | APK 声明 | Web 状态 | 使用与缺口 |
|---|---|---|---|
| 私聊、历史、图片查看 | `chat/PicturePagerActivity`、`Conversation/HistoryConversationActivity`、`xin/banghua/jd_chat/ui/ChatMainActivity` | 部分 | 会话同步、未读、消息搜索/导出、录音试听、语音拖动/倍速与可用归档兼容播放。转文字视通道和浏览器而定，群消息及 SDK 卡片仍有差异。 |
| 好友与个人页 | `custom_ui/SelectUserActivity`、`Personage/FollowAndFansActivity`、`Main2Branch/BlackListActivity`、`Main5Branch/SawMeActivity`、`Main2Branch/AddFriend`、`Main2Branch/NewFriend`、`Personage/PersonageActivity`、`Main5Branch/sawme/SawMeNewActivity` | 部分 | 通讯录、好友申请同意/拒绝、关注、粉丝、双向访客与提醒；可在聊天和资料页核对并修改自己的黑名单。展示公开相册、标签、性格和已确认通过的语音介绍。群成员选择另算。 |
| 好友备注、分组 | `Personage/SetFriendsTagActivity`、`Personage/SetRemarkAndTagActivity` | 部分 | 通讯录可改名、清除和检索，回读确认后聊天也显示备注。好友分组仍有示例标签与“功能开发中”分支，不伪造分组同步。 |
| 违规举报 | `custom_ui/report/ReportCauseActivity`、`custom_ui/report/ReportActivity`、`Main4Branch/InformReasonActivity` | 部分 | 动态、用户资料可文字举报。聊天、头像、好友申请支持七类原因或文字描述，可选证据图片，逐张预览和移除。原服务处理进度、群组和动态附件未接。 |
| 群成员和管理员 | `Main3Branch/GeneralGroupManagementActivity`、`Main3Branch/GeneralGroupManagerActivity`、`Main3Branch/AllGeneralGroupMembersActivity` | 待接 | 需群身份、成员列表、权限和群事件；不能复用一对一私信授权。 |
| 语音房、主播申请、音视频通话 | `play/ApplyServiceActivity`、`RTCHome/HomeActivity`、`chatroom/ChatHomeActivity`、`chatroom/AnchorApplyActivity`、`chat/VideoChatViewActivity`、`chat/VoiceChatViewActivity` | 原生依赖 | 有部分房间、通话服务代码，不等于可用通话。独立房间会话、RTC 授权、来电/挂断和设备生命周期未全对齐。 |
| 关系绑定与申请 | `cp/CPActivity`、`cp/MySendActivity`、`cp/SendMeActivity` | 待接 | 涉及双向确认、卡片消耗及解除关系，不能由单方在本地直接成立。 |

### 身边

| 页面组 | APK 声明 | Web 状态 | 使用与缺口 |
|---|---|---|---|
| 匹配及记录 | `match/MatchRecord`、`match/MatchActivity`、`match/OnlineMatchActivity` | 部分 | 在线、同城、匹配条件、消耗提醒和历史已有。网页语音匹配入口现为关闭，不把已有 SDK 文件算作可用。 |
| 滑卡与双向喜欢 | `Main3Branch/tantan/TantanLikeActivity`、`MainBranch/SwipeCardActivity` | 部分 | 身边 → 匹配 → 喜欢记录，单独查看「喜欢我的 / 我喜欢的」，支持分页和资料查看。未做滑卡、回赞、撤销、屏蔽与付费直聊。 |
| 搜索与地图 | `map/MapTencentActivity`、`map/MapHWActivity`、`map/LocalSearchActivity`、`MainBranch/SousuoResultActivity`、`MainBranch/SousuoActivity` | 部分 | 身边和通讯录搜索、按编号找人、地区选择已有；地图 SDK、组合检索及地点授权待接。 |
| 漂流瓶 | `match/DraftBottle/MyDraftBottle`、`match/DraftBottle/DraftBottleActivity` | 按要求排除 | 不恢复独立入口或交互。 |

### 社区

| 页面组 | APK 声明 | Web 状态 | 使用与缺口 |
|---|---|---|---|
| 动态、话题与评论 | `publish/PublishPostActivity`、`topic/TopicPostActivity`、`Main4Branch/PublishPostNewActivity`、`comment/CommentListActivity`、`Main4Branch/FabugentieActivity`、`Main4Branch/PostListActivity` | 部分 | 推荐、附近、最新、关注、搜索、话题、评论/回复、内容管理和文字发布可用。公开动态支持图片排序、短视频预览、手动提交和审核回执，非公开暂限文字，链接分享未接。 |
| 个人动态、视频浏览 | `Main4Branch/DouyinActivity`、`Main4Branch/VideoPlayActivity`、`Main5Branch/SomeonesluntanActivity`、`Personage/Someonesluntan1Activity`、`Personage/SomeonesluntanDatingActivity` | 部分 | 个人动态、图文及视频阅读已有；并非所有原生全屏手势与交友子频道都已对齐。 |
| 链接分享与其他发布类型 | `publish/ForwardPostActivity`、`publish/PublishPostPlayingActivity`、`publish/PublishPostDatingActivity` | 待接 | 链接分享、约玩和交友发布不是普通动态。先确认分类、内容审核及可见范围；不恢复招募令。 |

### 自律与学习

| 页面组 | APK 声明 | Web 状态 | 使用与缺口 |
|---|---|---|---|
| 计划、分类、专注与统计 | `discipline/StatisticsActivity`、`discipline/ConcentrationActivity`、`discipline/PlanEditActivity`、`discipline/PlanActivity` | 本轮（部分） | 个人计划按日查看，创建/编辑文本、删除、完成和恢复待完成、新建分类、专注计时与统计。附件、监督订单、结伴与自习室未接。 |
| 自习室列表和座位 | `discipline/study/StudyRoomSeatActivity`、`discipline/study/StudyRoomListActivity` | 待接 | 需座位占用、离席释放、断网恢复与在线状态。 |
| 结伴与监督 | `discipline/friend/FindFriendDetailActivity`、`discipline/friend/FindFriendListActivity`、`discipline/SupervisorApplyActivity`、`discipline/SupervisionOrderActivity`、`discipline/supervision/apply/PlanEditSupervisionActivity`、`discipline/supervision/apply/PlanSupervisionActivity`、`discipline/supervision/apply/RefundSupervisionActivity`、`discipline/supervision/apply/FindSupervisionDetailActivity`、`discipline/supervision/FindSupervisionListActivity` | 待接 | 需求、申请、订单、履约和退款是独立流程；未开启真实申请或收费行为。 |

### 权益与平台

| 页面组 | APK 声明 | Web 状态 | 使用与缺口 |
|---|---|---|---|
| 钱包、账单、道具和优惠券 | `Main5Branch/BillActivity`、`Main5Branch/CouponActivity`、`Main5Branch/wallet/MyOrderActivity`、`card/MyPropsActivity`、`Main5Branch/WalletNewActivity`、`card/CardActivity`、`Main5Branch/WalletActivity` | 部分 | 余额、礼物背包、权益只读和原有提现边界保留。账单明细、道具及订单页未一一对齐；项目已停用的优惠券查询也未重新启用。 |
| 商店、会员和支付 | `me/StoreActivity`、`wxapi/WXPayEntryActivity`、`Main5Branch/VipSetActivity`、`Main5Branch/wallet/StoreNewActivity`、`Main5Branch/VipNewActivity`、`Main5Branch/StoreActivity`、`Main5Branch/BuysvipActivity`、`Main5Branch/BuyvipActivity` | 沿用限制 | 项目明确禁用购买、充值和会员开通，未重启交易或第三方支付回调。 |
| 选择器、看图和内嵌网页 | `custom_ui/FrescoActivity`、`SliderWebViewActivity`、`xin/banghua/mediapicker/Image/ImageActivity`、`xin/banghua/mediapicker/Video/VideoActivity` | 部分 | 使用浏览器文件选择、双指裁剪、照片排序、证据大图预览、明确的协议链接；不引入任意 WebView 或复制系统选择器。 |
| 广告、推送、传感器及组件壳 | `chat/ADActivity`、`Main5Branch/ADnetActivity`、`AAAAA/ShakeDetectorActivity`、`PushPackage/Oppo/OppoMessageReceiverActivity`、`JDActivity`、`xin/banghua/jd_relationship/ui/RelationshipMainActivity`、`xin/banghua/jd_moderation/ui/ModerationMainActivity`、`xin/banghua/jd_upload/ui/UploadMainActivity` | 原生依赖 | 厂商推送、广告、摇动检测及模块启动壳不等同用户菜单；没有按类名虚增完成度。 |

## 实现与复验

- `bbw_protocol/modules/auth.py`、`bbw_web/sms_auth.py`、`bbw_web/api.py`、`bbw_web/bff_server.py`：短信发送和登录独立校验。请求成功但没有明确短信回执时不显示“已发送”，允许继续填码。验证必须收到明确成功状态，拒绝空响应、笼统的 HTTP 成功与矛盾标志；会话交换使用新会话，失败不复用浏览器原账号。`bbw_protocol/receipts.py` 检查内层返回的拒绝、审核状态和互相矛盾的提示；不把外层成功码一概当作写入成功。
- `bbw_protocol/modules/profile.py`、`bbw_web/profile_service.py`、`profile_privacy.py`、`profile_showcase.py`：统一使用登录账号，不接受客户端覆盖所有者。对“反转”式开关，先读当前值和用户看到的旧值；当目标已达成时直接返回，冲突时要求刷新，只提交一次并回读。网页账号级互斥不等于能锁住同时操作的原生 App。
- `bbw_web/profile_images.py`、`profile_audio.py`、`flash_photo.py`：验证实际文件，不信扩展名。头像、相册和证明选取 JPG、PNG、WebP，单张原图不超过 8 MiB，最多 1600 万像素；相册和标签处理后合计不超过 18 MiB。语音依赖 HTTPS 或本机、浏览器录音能力与服务器 FFmpeg。媒体只接受文件内容，由服务端生成路径，不接受浏览器传入的任意 URL。对明确未提交的部分上传做尽力清理；结果不明时不擅自删除可能已被审核引用的对象。
- `bbw_web/static/account-tools.js`、`profile-showcase.js`、`personal-plan.js` 按需加载，打开消息页不触发相册、录音、个人标签、隐私或地区查询。此次新增的资料草稿、选图和录音不写入浏览器本地存储。只在使用者点击提交后发送。刷新页面或退出会丢弃本地未提交内容。
- `bbw_web/contact_remarks.py`、`tests/test_apk_contact_remarks.py`：只信任本人资料和已成立的双边关系，备注修改不接受任意所有者。消息首屏只使用已有会话中的备注，不因备注额外查询通讯录；点开通讯录再单独核实，网络失败不阻碍好友列表。`bbw_prod/services.py` 在登录、刷新及还原用户资料时过滤通讯录映射，不主动清理历史存储。
- `bbw_web/withdrawal.py`、`bbw_web/write_journal.py`：提现按正十进制金额确认，前后端统一两位小数。浏览器每次核对生成独立的 `X-XBLY-Withdrawal-Id`；写入前先提交账号预约，同一账号跨标签页、跨实例最多一个未决请求。超时、空响应和冲突回执保持待核对，不自动重发。迁移 `20261230_0033` 必须先于新服务上线；独立 BFF 使用 `bbw_web/data/withdrawals.sqlite3`，不与生产库混用。
- 核对流程：仅由有权限的运维人员按外部账号、请求 ID 和创建时间定位 `provider_write_receipts` 中的 `pending`。确认没有仍在派发的进程，再以服务方受理记录为准；核实受理或明确未受理后，按账号、请求 ID、类型和 `state='pending'` 条件调用 `ProviderJournal.complete` 标记 `accepted` 或 `rejected`，检查只更新一行，保留提现请求 ID 防重。独立 BFF 使用同名方法。无确证时保留原状态，不能按超时释放、删除表或回滚丢失未决记录。账本不含金额、收款人和帐号明文。
- 生产环境的多媒体审核在派发前保存本次生成的对象键密文。明确受理后移除跟踪行；结果不明、清理不完整时保留。人工只读核对已发布和待审引用；确证仍被引用只结束跟踪，确证全无引用才可回收本次新对象并结束跟踪。未找到公开内容不等于没有待审引用。
- `bbw_web/moment_publish.py`、`moment_clip.py`、`static/moment-attachments.js`：明确公开才接受 multipart，新媒体单独提交，不接受本地资产编号、路径、作者或外链。每张不超过 8 MiB、合计 20 MiB。MP4/MOV 需服务器具备 FFmpeg、ffprobe 和 H.264 编码器。原文件不直接入对象存储；服务器去元数据、重新编码及生成封面。浏览器无法解码时必须先在本机相册核对；服务器仍独立检查。审核中和结果不明时不删除可能已被引用的附件。
- `bbw_web/personal_plan.py`、`static/personal-plan.js`、`tests/test_apk_personal_plan.py`：以 UTC+8 选择今天；修改前读回当前账号、计划版本和监督关系，操作后核对。专注计时由网页后端 Redis 保存最多 24 小时，跨网页标签恢复；仅在用户确认时按实际经过秒数记录，满 5 分钟可保存、最多计入设定时长。未完成的计时器不宣称能与 App 共享；只读统计缺失不填零。
- `bbw_web/social_report.py`、`static/report-editor.js`、`tests/test_apk_social_safety.py`：举报场景、可用原因、证据排序、提交与失败恢复。黑名单用当前账号的关系数据核对，避免把名单记录号当成用户编号。
- `tests/test_offline_auth_mode_contracts.py`、`tests/test_apk_profile_editing.py`：模拟上游、对象存储与数据库边界，检查表单、UID、权限、审核、冲突、失败和只读核对。用合成静音片段验证真实时长与编码，不使用麦克风。
- `tests/apk_browser_flow.py`、`tests/test_client_layout.py::ClientLayoutTests::test_phone_registration_to_profile_and_avatar_over_actual_http`：浏览器通过仅绑定 `127.0.0.1` 的临时 HTTP 服务访问实际 Web 处理器，原账号请求被 `MockTransport` 截获，数据库与限流存储使用替身。覆盖同意协议、发码、验码、设置会话 Cookie、修改签名、裁剪头像转 JPEG，在新标签页靠 Cookie 恢复同一 UID 并回读资料。另一个 `test_phone_registration_over_http_keeps_an_invite_failure_separate_from_the_sms_exchange` 用例检查邀请失败后只重填邀请码、临时 Cookie 与正式 Cookie 分离，并且不重发短信。两者均不连接真实短信、媒体存储或账号服务。回环测试使用 HTTP，保留生产的脚本和媒体加载规则，在测试页面中移除强制升级 HTTPS 的指令；真实部署的 HTTPS、反向代理、Cookie 策略仍需单独验收。
- `tests/test_client_layout.py`：使用拦截网络的 Chromium 和 WebKit 场景，覆盖短屏、大字号、桌面、注册、邀请、短信重定向防重发、地区联动、资料分项保存、好友备注与迟到响应、喜欢列表切换与资料返回、头像、相册、语音、个人标签、反馈、隐私和社区媒体预览、切换可见范围、超时后只读核对、跨日计划、手动保存专注与统计。实际浏览器、手机厂商差异与真实账号审核不能用这些结果替代。

### 消息首屏检查

在 Chromium 与 WebKit 分别用 320 × 568、1440 × 950 打开模拟会话列表，再进入一条会话。两次都检查浏览器资源列表：主入口的脚本只有 `message-delivery.js`、`voice-playback.js` 和 `app.js`。没有预加载账号工具、举报编辑、个性展示、专注、社区附件或本机转写模块，没有调用兼容媒体接口。原有的 `/api/profile/users` 仍用于批量补齐会话头像和昵称，没有因本轮新增功能主动打开资料页或读取通讯录。

详情与真机验收见[语音体验说明](./26_VOICE_EXPERIENCE.md)。以上为模拟浏览器的资源请求检查，不代表公网加载时间。

### 在本机重复关键路径

在已有 Python、项目测试依赖及 Playwright 浏览器的环境中，从仓库根目录运行以下 PowerShell 命令。这里的短信、资料与头像回执都是模拟的，无需输入自己的手机号或账号。

```powershell
python -B -m pytest -q -p no:cacheprovider tests/test_offline_auth_mode_contracts.py tests/test_apk_profile_editing.py tests/test_apk_social_safety.py tests/test_voice_playback.py tests/test_apk_contact_remarks.py tests/test_apk_personal_plan.py tests/test_provider_boundaries.py
$oldEngine = $env:XBLY_LAYOUT_ENGINE
try {
    foreach ($engine in "chromium", "webkit") {
        $env:XBLY_LAYOUT_ENGINE = $engine
        python -B -m pytest -q -p no:cacheprovider tests/test_client_layout.py -k "phone_registration or profile or portrait or remark or blacklist or report or voice_chat"
        if ($LASTEXITCODE -ne 0) { throw "$engine 测试未通过" }
    }
} finally {
    $env:XBLY_LAYOUT_ENGINE = $oldEngine
}
```

## 上线前需要用户另行确认的验收

1. 在隔离测试环境用获准的新号码和已有账号各走一次短信流程；核对两端 UID，新号码需要的补全步骤与邀请码；错误、过期或限流不能得到会话。不要在截图里显示手机号、验证码和令牌。
2. 用测试账号只改一项可逆资料并用 App 重新打开核对；对会消耗卡片、触发公开审核、实名或实名变更的动作另行确认。检查审核中与拒绝状态，不用真实用户的信息做测试。
3. 对照 App 与 Web 的隐私开关方向和会员到期边界，跨端改动后先刷新。尤其确认匿名相册不等同于限制链接访问、App 通知与网页通知互不混淆。
4. 用授权测试媒体核对上传权限、审核状态、最终显示与取消；真机检查 Android 厂商浏览器、iOS Safari 选图、麦克风权限、后台中断及返回键。
5. 用隔离账号验证好友备注的增、改、清除和原生端回读，确认双方只看到自己的称呼。检查收到和发出两种喜欢记录的分页、隐藏状态与可见权限；确认在对方公开资料上具有可展示的审核标记时才显示语音。用隔离账号核对个人计划日期、完成状态、专注时长与 App 统计单位。核验多端同时编辑时的版本冲突、当日跨零点与 Redis 不可用时的界面。
6. 群功能、实时房间、原生认证和含资金/权益的动作需独立的服务授权、交互与异常验收，不以隐藏按钮或模拟成功替代。未经确认不进行编译、部署或改动真实账号。
