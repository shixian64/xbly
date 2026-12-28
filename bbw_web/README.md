# bbw_web — 产品化 Web 客户端

`bbw_web` 将 APK 的主要业务能力映射到浏览器，但不再把“协议可调用”描述成“所有 APK 体验都已完整复刻”。默认运行在**产品模式**；高风险协议调试能力必须显式开启 Lab。

```text
Browser SPA（五主导航 · PC 侧栏 / 手机底栏）
        │ HttpOnly + SameSite=Strict Cookie
        ▼
bbw_web BFF（语义 API、会话隔离、安全响应头）
        │
        ▼
bbw_protocol → banghua 后端
```

## 启动

```powershell
cd <repo-root>
python -m bbw_web --port 8765
# http://127.0.0.1:8765/
```

该 memory-only 入口没有邀请码数据库，只能查看界面和使用旧 BFF，不能完成两阶段邀请码登录，也不提供动态视频兼容转换接口。浏览器原生支持的 H.264 视频仍可在用户点击后播放；HEVC 等不兼容格式只显示明确的运行模式提示，不会反复请求不存在的接口。需要完整登录和动态视频兼容播放时，请按仓库根目录 README 的“Windows 本地测试管理端”章节启动 `bbw_web.api:app`，并准备 PostgreSQL、Redis、监听 `transcode-v2,transcode` 队列的 RQ 转码 Worker、ffmpeg/ffprobe、R2 和本地 Secret。

完整入口采用两阶段登录：先验证账号密码或短信验证码，再显示邀请码输入；每次交互式登录成功都会原子消耗邀请码的一次可用次数，后台 Token 重认证不会重复消耗。

默认行为：

- Cookie-only 会话，不把 SID 写入 `localStorage`、URL 或 JSON。
- CORS 关闭；协议台、任意 action、浏览器会话枚举关闭。普通用户登录页及其公开 API 不接受仅凭手机号登录；完整生产入口只允许已登录管理员从“用户管理”输入手机号进入已存在、状态正常且上游 UID 匹配的用户端，并写入审计日志。`--enable-lab` 不会恢复该浏览器入口。
- Web session 仅保存在内存，不落盘保存密码或原始登录响应。
- 在线心跳跟随可见浏览器页面按需发送，不默认创建长期后台线程。

可选开发参数：

```powershell
# 仅本机授权研究时启用协议台；不要对公网开放
python -m bbw_web --enable-lab

# HTTPS 反代后使用
python -m bbw_web --secure-cookie

# 明确允许某个跨域来源（默认不需要）
python -m bbw_web --cors-origin http://127.0.0.1:3000

# 可选保存精简会话；不会保存 password/raw_user
python -m bbw_web --persist-sessions

# 可选由服务端维持心跳线程；默认由前端可见性驱动单次心跳
python -m bbw_web --auto-heartbeat
```

### 手机访问与录音

- 默认地址 `http://127.0.0.1:8765/` 仅供运行 BFF 的电脑本机访问；手机自己的 `127.0.0.1` 并不是电脑。
- 手机浏览器使用麦克风必须处于浏览器认可的 HTTPS 安全上下文，并使用手机信任的证书；普通局域网 HTTP 页面只能发送已有文件，不能录音。
- 推荐由同机 HTTPS 反向代理转发到仍绑定 `127.0.0.1` 的 BFF，并同时启用 `python -m bbw_web --secure-cookie`。
- `--secure-cookie` 只为 Cookie 添加 `Secure` 属性，不会让 Python BFF 自己提供 TLS。
- 仅在确需可信局域网访问时使用 `python -m bbw_web --host 0.0.0.0`，并通过防火墙限制来源，禁止直接暴露到公网。

## 信息架构

手机底栏与电脑侧栏共用四项一级导航，默认进入消息。查看[手机和电脑截图](../output/ux/index.html)或[交互及验收说明](../docs/23_WEB_UX_IMPLEMENTATION.md)。

| 主导航 | Web 能力 |
|---|---|
| **消息** | 最近会话、通讯录、未读筛选、聊天记录搜索与批量管理。保留逐对象的私信限制；附件与录音按账号权限及设备能力显示。支持录音时，在空白且未编辑的输入框长按，松开只试听，确认后才发送。 |
| **身边** | 在线、附近和匹配。在线/同城匹配显示机会或消耗，点击匹配才发起请求。 |
| **社区** | 推荐、附近、最新、关注，支持搜索、话题、评论与回复、发布、查看资料和本人动态管理。 |
| **我的** | 好友/关注/粉丝/访客统计、资料、改昵称、实名说明、礼仪分、推荐码、退出 |

消息页同时提供 APK 162 的聊天记录导出语义接口：向 `POST /api/im/export`
提交 `peer`（对方 UID）及可选的分页字段，BFF 会将当前登录 UID
绑定到上游 `ExportChatRecord` 请求并返回 CSV 结果或上游下载信息；不接受任意
协议 action 或伪造身份字段。

关系中心、我的钱包、任务奖励和设置归入“我的”。钱包展示余额、礼物背包和服务端下发的会员状态，并保留提现能力；不提供购买、充值、会员开通、试用或余额兑换入口。关系中心包含通讯录、好友申请、关注、粉丝、访客和黑名单。访客保留“谁看过我 / 我看过谁”双列表；旧的 `#/friends`、`#/visitors` 仍可跳转到对应标签。

“浏览动态任务进度同步”默认关闭，仅管理员可在用户详情中逐人开启。它复用真实浏览，只有正式任务列表中有符合条件的未完成任务时才核对进度，不会批量刷次数或自动领奖。持久化部署须先应用 `20261224_0032` 迁移，静态资源须包含 `theme.css`。

## 明确边界

| 类型 | Web 状态 |
|---|---|
| HTTP 业务能力 | 通过语义 BFF 覆盖主要流程；冷门 action 仅 Lab 可调 |
| IM 实时体验 | 普通账号不下发 UserSig，好友、匹配和已有会话统一使用经过 BFF 逐对象鉴权的 REST 文本/闪图通道。首次鉴权前会同步“我拉黑的人”和“拉黑我的人”两份快照；任一方向都会覆盖好友、匹配和已有会话授权，首次同步失败时私聊及 UserSig 下发都会临时关闭，后续刷新失败则保留最近一次有效阻断。只有管理员授予“非匹配主动私信”全局权限的账号才会获得服务端 UserSig，并使用固定版本 TIM SDK 和上传插件实时收发富媒体。UserSig 是账号级凭证，无法限定单个聊天对象；浏览器直连 TIM 不经过 BFF 的逐对象鉴权，管理员撤权后前端会断开直连，但已经建立的上游会话仍存在短暂吊销窗口 |
| 5 秒闪图 | 支持按住查看、松手关闭并最长展示 5 秒；受浏览器权限模型限制，Web 无法阻止操作系统截图或录屏 |
| 刷脸实名 | Web 展示状态并引导官方 App；活体仍依赖阿里云 ZIM |
| 服务端会员权益 | 保留 `vip` / `svip` 下发、会话持久化和只读展示，不提供客户端开通入口 |
| RTC/语音房 | 有限支持：旧版推荐榜单、RoomKit 独立登录与 APK 原生房间列表读取；Web 尚未接入实时音频 |

### 语音房分层

- 当前 `/api/room/top` 对接 APK 的旧版 `getRoomTop` 推荐入口；上游返回 `false` 时按“暂无推荐房间”处理，不再展示为操作失败。
- 旧版 `createRoom0` 返回 `no/false` 时，会明确展示为账号资格或服务端业务开关导致的建房不可用，不把具体原因误判为实名限制。
- APK v162 的完整房间列表属于独立 RoomKit 链路：BFF 通过房间服务登录取得独立 `Authorization`，再请求 `GET /mic/room/list?page=1&size=10&type=1`。它不复用现有微擎 `AUTHOR-TOKEN`。
- 页面上的“读取 APK 房间列表”会显式触发该链路；凭证仅缓存在当前 BFF 用户的内存会话中，响应只返回房间 DTO 和非敏感连接状态。
- 即使房间列表可读，浏览器进入房间收听、上麦和通话仍需要可用的融云 Web 实时音频能力。

## 消息处理边界

- `bff_server.py` 校验会话、接收人和私信权限。通过校验后，`message_sender.ChatSender` 固定发送方、接收方和客户端消息 ID，负责本地、JD、TIM 之间的路由。只有明确未写出时才允许切换通道。
- `jd_messages.py` 负责识别消息双方、统一字段、合并重复记录和清除撤回内容；`jd_conversations.py` 负责按对端选取会话摘要。`jd_live.py` 与 `jd_history.py` 直接复用这些规则，不通过 HTTP 处理器读取消息。历史分页按上游原始条数判断，不按去重后的可见条数判断。
- `conversation_state.py` 统一已读和隐藏水位。消息序号相同或可比较时优先依据序号，避免客户端时钟偏差让已隐藏的旧消息重新出现。
- 浏览器先加载 `static/message-delivery.js`，再加载 `static/app.js`。前者负责文本、图片、音视频、文件和表情的 REST 请求及回执判定，后者处理会话、界面更新和历史核对。HTTP 202、空回执或网络中断均不算发送成功；已确认的实时消息不被迟到的回执覆盖。
- 修改任一脚本后，同步更新 `static/index.html` 中该文件的 `?v=`（文件 SHA-256 的前 16 位小写十六进制）。前后端共用 `tests/fixtures/chat_delivery.json` 校验哪些回执可以触发归档。

## 验证

无需构建：

```powershell
python -B -m unittest discover -s tests -p "test*.py" -v
node --test tests/frontend_runtime.test.cjs
```

主要文件：

- `bff_server.py`：BFF、安全边界与语义路由
- `store.py`：多用户内存会话、SID 旋转、可选精简持久化
- `normalize.py`：用户、礼物、轮播、话题、房间、歌曲、漂流瓶等 DTO
- `static/`：五主导航 SPA 与响应式 UI
