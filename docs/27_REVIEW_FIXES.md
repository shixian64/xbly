# 审查修复、回归与升级清单

这里记录本轮可复现的 45 项问题。账号资料、个人计划等功能基线与修复分开提交。
下列数字是构造输入或测试观测，不代表实际发生频率。测试使用合成账号、消息和回执，未对线上服务执行发帖、提现、登录、回放或清理。

## 行为变化和验收

表内“原行为”说明触发条件；“现在应当看到”同时是回归标准。末列为 `tests/test_<名称>.py`，PG 代表需要空的、已迁移的 PostgreSQL 测试库。浏览器用例分别在 `client_layout` 和 `admin_layout` 中。

### 登录、资料与账号

| 编号 | 原行为 | 现在应当看到 | 回归入口 |
|---|---|---|---|
| R01 | 同一浏览器换账号得到新 SID，却继续复用旧运行时和缓存 | 新对象完成认证后再接管；成功退休旧会话，失败不污染原账号 | session_restore、web_contracts |
| R02 | 重认证后冷读，实名、会员等级及头像退回默认值 | 重认证与登录使用同一组持久化字段；丢弃热缓存后仍一致 | jd_chat_session、jd_history_integration（PG） |
| R07 | CLI 退出后重读本地文件仍有密码等字段 | 只保留允许的设备字段，原子替换文件，旧凭据不能随进程重启恢复 | jd_chat_session |
| R22 | 修改昵称后热读已变，数据库和重启后的读取仍旧 | 确认成功后按账号和快照版本同步，旧响应不能覆盖新资料 | apk_profile_editing、jd_history_integration（PG） |
| R23 | 签名写入字符串“0”后被读成空串 | 普通文本保留原值，资源占位符只在资源字段处理 | apk_profile_editing |
| R24 | 外部相册从 9 张增到 10 张，旧界面仍可清空相册 | 校验完整相册，超出可编辑范围的相册只读，过期版本不能删除 | apk_profile_editing、client_layout |
| R25 | 短信接口要求等待 600 秒，前端 300 秒就解锁 | 短信倒计时与轮询退避分开，按短信期限恢复 | client_layout |
| R28 | 两端退出收到 503 后静默失败，刷新还能进入后台 | 立即隐藏私有数据；跨刷新和标签页保留未完成标记，明确重试后再恢复登录流程 | client_layout、admin_layout |
| R29 | 设置回执仍要求邀请码，管理页却提示已关闭 | 目标与回执不一致时重读，不显示虚假成功 | admin_layout |
| R41 | A 的客户端关闭卡住，B 也无法查询会话 | 锁内只摘除对应代次，锁外关闭；并行恢复不复活已退出的会话 | session_restore |
| R45 | “昵称已修改成功”被前缀匹配为不可用 | 解析完整回执，不明确时只读核对，不重复写入 | apk_profile_editing |

### 写入、计时与奖励

| 编号 | 原行为 | 现在应当看到 | 回归入口 |
|---|---|---|---|
| R03 | 成功评论正文含“登录失效”时发生两次 POST | 业务正文不触发重认证；只有明确允许的只读请求能自动重放 | protocol_contracts |
| R04 | 发帖成功码与失败标志冲突，界面清空草稿 | 否定证据优先；拒绝或结果不明都保留草稿，送审不等于公开 | apk_profile_editing、client_layout |
| R05 | 专注 317 秒后提交遇 429，计时丢失 | 原子冻结真实时长；明确拒绝后可重新确认，未知只核对，迟到回执不清新计时 | apk_personal_plan |
| R06 | 同日同任务 ID 从 100 条变为 200 条后沿用旧已领状态 | 按活动版本判断；待核对及无版本旧记录防重复，但不虚报到账 | moment_rewards |
| R34 | BFF 丢掉下一页信息，私密评论无法翻页 | 使用明确分页信号，不推算私密总数；异常游标不前移，可原页重试 | apk_profile_editing、client_layout |
| R37 | 熔断阈值 3，连续 4 次异常 HTML 会发出 4 次或 2 次请求 | HTTP 与格式判定合成一次记账，前三次计失败，第四次短路 | web_contracts |
| R38 | 提现写后 504 被包装成普通成功响应，表单再次开放 | 出站前按账号和请求 ID 保留凭据；未决状态跨窗口和进程生效，不自动重发 | wallet_receipts、jd_history_integration（PG）、client_layout |
| R39 | 提现金额 `12.345` 被传到上游 | 用十进制校验正金额及小数精度，非法输入不出站 | wallet_receipts |
| R44 | “送审…如审核失败…”被当成确定失败并删除已提交附件 | 区分未派发、拒绝、受理及未知；仅在确定没有引用时清理本次新对象 | apk_profile_editing、flash_photo_contracts |

### 消息、归档与保留

| 编号 | 原行为 | 现在应当看到 | 回归入口 |
|---|---|---|---|
| R09 | 匹配 ID 的 ACK 带否定标志仍入队并解除隐藏 | 先核对归属再判定状态，异 ID 或无归属不能确认拒绝；只有确认送达才能提交副作用 | outbound_delivery、message_reliability_regressions |
| R10 | HTTP 降级未发送引用，归档却保存引用 | 缺少引用能力时不切换到该通道；归档与实际发送一致 | outbound_delivery、message_quote_contracts |
| R11 | 控制游标已推进，重启后撤回失效 | 控制事件与消息同事务写入后再推进；先到的撤回按双方和消息保留限期标记 | jd_live、jd_history_integration（PG） |
| R12 | 收到的撤回消息仍可见原文、引用或媒体 | 统一输出遮蔽；历史重放不能恢复已撤回内容，摘要同步失效 | jd_archive_projection、jd_history_integration（PG） |
| R13 | JD 规范化有引用，SQL 与冷读却为空 | 分别读取 JD 顶层引用和 TIM 自定义字段，保留已确认的关联号 | message_quote_contracts、jd_history_integration（PG） |
| R14 | 跨通道同序号、跨会话同 ID、同格式同时间和随机号的消息互相覆盖 | 按账号、会话、方向、来源和原生 ID 分域；只有无冲突的两种 TIM 编码可互认。旧归档的共享 provider 不等于显式来源，浏览器不能签发 JD 回执 | jd_archive_projection、jd_history_integration（PG）、client_layout |
| R21 | 过期正文仍可搜，物理清理后预览仍有原文 | 用事件期限过滤归档、搜索、媒体及 Agent 读路径；摘要绑定截止时间，迟到历史不续期 | jd_history_integration（PG）、web_contracts |
| R36 | 181 天前的访客记录清理后仍可读 | 访客事件和关系卡片按来源与原始时钟过滤，分批清理 180 天前的数据，不影响好友、授权或拉黑关系 | jd_history_integration（PG） |

### Agent、队列与后台同步

| 编号 | 原行为 | 现在应当看到 | 回归入口 |
|---|---|---|---|
| R15 | Agent 写后 504 被当作确定失败 | 统一进入未知结果，保留动作标识，停止自动派发并要求核对 | agent_receipts |
| R16 | 模型返回 `finish_reason=length` 的半句话仍被派发 | 首次生成、改写、定时动态均要求正常停止且为纯文本；失败仍记用量，不派发截断内容 | byok_model_runner_contracts |
| R17 | 夏令时回拨时算出的静默截止时间早于当前 45 分钟 | 沿真实时间轴选择未来且已离开静默窗口的时刻，覆盖跨日、重叠及跳时 | byok_autonomous_agent_contracts |
| R18 | 相同 RQ 任务 ID 发生两次入队 | 控制扫描和 Agent 任务原子唯一入队；区分重复与队列错误 | queue_uniqueness |
| R19 | 过期队列副本提前消费尚未到期的下一次尝试 | 校验尝试号和令牌；输出键按尝试隔离，收尾时复核撤回、配额及对象归属 | outbox_integration（PG） |
| R20 | 不可重放的兼容发帖写后 504 进入重试 | 派发前持久化状态；不明结果停放核对，不能当作普通暂时失败重发 | compatibility_outbox、outbox_integration（PG） |
| R42 | 前 500 个未到期账号遮住第 501 个已到期账号 | 数据库先过滤到期条件再限量认领 | jd_history_integration（PG） |
| R43 | 上一任务仍在队列，下一分钟又排一条 | 排队和运行租约独立于下次期望时间；过期可恢复，旧令牌不能提交新进度 | jd_history_integration（PG） |

### 媒体、浏览器与发布

| 编号 | 原行为 | 现在应当看到 | 回归入口 |
|---|---|---|---|
| R08 | 切流后邀请码确认 503，源槽一直无法排空 | 发起、验证、确认、取消均留在源槽；清零并确认目标路由后才开放新登录 | deployment_controls、deployment_gateway、blue_green_deploy |
| R26 | 同一个标为 immutable 的版本地址返回不同字节 | 校验实际发送的字节，版本不符或重复参数返回 410 且不缓存，提示保留草稿 | production_contracts |
| R27 | 管理页显示剩余 3 GiB，实际 1 字节也无法预留 | 概览、编辑、原生上传和归档共用有效上限，计入未失效的预留 | admin_media_quota_contracts、outbox_integration（PG） |
| R30 | 单机配置关闭管理接口，发布却依赖热加载 | 网关只开容器内本地管理 socket，预检不通过时停止；旧配置先受控迁入 | deployment_gateway、blue_green_deploy |
| R31 | 缓存 11 项、限额 10 项时误删 10 项 | 每回收一项重算数量与字节缺口，够用即停，记账异常不扩大删除 | moment_video_compat_contracts |
| R32 | 静态 JS 相同时旧槽也能通过新槽检查 | 经网关检查目标进程本次代次并复核资源，一旦不匹配禁止排空 | deployment_controls、blue_green_deploy |
| R33 | 播放测试立即断言通过，等两帧后稳定失败 | 分别验证播放成功、拒绝和原生加载错误，等异步回调完成再断言 | client_layout |
| R35 | 前 200 项对象桶失配，后续过期项长期饥饿 | 按下次可处理时间和删除租约认领，失配项隔离；恢复后幂等释放额度 | outbox_integration（PG） |
| R40 | 连续切换 hash 导致最终页面发起两次读取 | 丢弃过期事件，合并同会话同地址在途读取，不影响显式刷新 | client_layout |

### 额外回归边界

- 新旧归档混读：旧版 `provider=tim` 曾代表共享存储。与 JD 重合时仅对缺少明确来源且 UUID 完全一致的记录保留兼容匹配；明确不同来源，即使 UUID 相同也不能合并。JD 正式归档由服务端发送、实时流或历史回补写入，浏览器兜底不能使用保留的 `jd-send:` 标识。
- 先跑原生媒体发送测试再跑配额测试，原先会多出 1,024 字节。测试改在外层事务内完成，成功失败均回滚；在同一空库连续执行两轮，账本不受前一轮影响。
- 无关联 ID 的 NACK 单独到达不代表本条消息被拒绝。带正确关联 ID 的拒绝与未能关联的回执分别验证；两种情况都不能重复出站。

## 生产升级前

这不是可直接上线的授权。下面的检查只在有对应权限的环境中执行。完整操作顺序和失败后的槽位处理见[部署手册 §8.1](./14_PRODUCTION_DEPLOYMENT.md#81-更新)。

1. 保存可以配套恢复的数据库、队列状态、密钥配置、对象存储映射和运行版本。先在脱敏副本确认从当前修订到目标的耗时、锁等待、事务日志和恢复时间。不要把数据库连接串、队列原始载荷、聊天正文或凭据贴到工单里。
2. 若从 `20261224_0032` 升级，先做以下只读盘点。消息别名数仅用于估算需核对的规模，**多个别名不等于串线**。曾被覆盖的数据不能靠重建索引还原。只从可信历史分批核对，无证据不删行、不自动拆行。
3. 首次升级到含任务令牌和 RQ 2.12.0 的版本，先暂停调度与旧版本任务生产，确认执行中的任务正常收尾，优雅停止旧消费者，再允许新代码投递。核对普通、同步、消息、Agent 及转码队列，不清空 Redis。使用已准备好的同版镜像推进迁移、Web 切换和后台启动。确认新消费者健康后恢复调度，观察积压下降。旧消费者不能领取含新参数的任务；若发布失败，只在确认队列参数和数据库与旧版本兼容时才恢复旧消费者，否则保持调度暂停，使用兼容版本恢复。
4. 旧网关若为 `admin off`、未启用后端网关或源 App 还没有排空接口，先按部署手册在维护窗口迁入。不得直接把目标槽设为登录入口或跳过实际网关探针。仅有 HTTP 200、Compose 配置合法或静态文件相同不能证明切流成功。

```sql
BEGIN READ ONLY;
SELECT version_num FROM alembic_version;
SELECT provider, count(*) AS messages,
       count(*) FILTER (WHERE jsonb_array_length(
           CASE WHEN jsonb_typeof(metadata->'raw_upstream_message_ids') = 'array'
                THEN metadata->'raw_upstream_message_ids' ELSE '[]'::jsonb END
       ) > 1) AS multiple_aliases
FROM messages GROUP BY provider;
SELECT provider, event_type, count(*) AS events
FROM activity_events
WHERE (provider = 'beibeiwu' AND event_type IN (
         'social.visit.received', 'social.visit.sent', 'api.api.social.visit', 'api.api.social.visitors'))
   OR (provider = 'web-local' AND event_type IN (
         'social.profile.visit.incoming', 'social.profile.visit.outgoing'))
GROUP BY provider, event_type;
SELECT kind, count(*) AS projections FROM relationships
WHERE provider = 'beibeiwu' AND kind IN ('visitor','profile_view') GROUP BY kind;
SELECT r2_bucket, status, count(*) AS expired
FROM media_objects WHERE deleted_at IS NULL AND retention_expires_at <= now()
GROUP BY r2_bucket, status;
SELECT operation_type, status, count(*) AS jobs FROM operation_outbox
WHERE status NOT IN ('completed','cancelled') GROUP BY operation_type, status;
ROLLBACK;
```

### 迁移与恢复边界

| 修订 | 作用与上线检查 |
|---|---|
| 0033 | 新增 `provider_write_receipts` 和每账号一笔未决提现的部分唯一索引。不能靠删表、清会话或超时解除未决。 |
| 0034 | 回填 JD 通道，用触发器兼容仅写元数据的写入端，重建 `uq_messages_owner_source`。在副本上评估写锁；旧版查询仍不理解跨会话重号，不能混跑旧归档消费者。 |
| 0035 | 新增有期限的 `jd_message_recalls`。撤回先到时也要保留标记，不应仅为回滚删除标记。 |
| 0036 | 绑定摘要期限，遮蔽已过期或被撤回的旧摘要。降级不会恢复失效内容。 |
| 0037 | `sync_cursors` 增加历史任务租约 ID 和截止时间。不要把尚在排队的任务当作失败重新投递。 |
| 0038 | 媒体对象记录删除代次、下次处理时刻及租约；核实桶配置，不能把旧桶的键直接交给当前桶删除。 |
| 0039 | 分批从旧快照回填访客原始时间，保留原事件 ID；过期判断优先使用 `visit_observed_at`。 |

迁移后核对单一 head、通道分布、旧唯一键冲突数、未决动作与删除队列。旧唯一键冲突数非零可能是**正常新数据**，此时 0034 禁止降级。回退优先使用理解新模式和队列的兼容应用；若必须恢复整库，要同时隔离队列及核对快照后已派发的外部操作，防止二次提交。

```sql
BEGIN READ ONLY;
SELECT version_num FROM alembic_version;
SELECT archive_channel, direction, count(*) FROM messages GROUP BY archive_channel, direction;
SELECT count(*) AS unrepresentable_groups FROM (
  SELECT 1 FROM messages GROUP BY owner_user_id, provider, upstream_message_id HAVING count(*) > 1
) AS collisions;
SELECT kind, count(*) AS pending, min(created_at) AS oldest
FROM provider_write_receipts WHERE state = 'pending' GROUP BY kind;
SELECT count(*) AS active_leases FROM sync_cursors WHERE history_lease_until > now();
SELECT count(*) AS deferred_deletes FROM media_objects
WHERE deleted_at IS NULL AND retention_expires_at <= now() AND delete_after > now();
ROLLBACK;
```

### 未决操作处理

- **提现**：在受控后台按账号和请求号核对上游流水。未取得明确结果就保持 `pending`；超时、网关失败、余额没有变化都不是拒绝证据。确认后由有权限的维护者按[写入日志接口](../bbw_web/write_journal.py)调用 `complete(request_id, "withdrawal", state)`，只允许 `accepted` 或 `rejected`。须命中正确账号下该笔未决且只更新一行；零行先重读，不重复提交。保留终态防重。独立 BFF 对应的是 `bbw_web/data/withdrawals.sqlite3` 的同账号记录，不是生产 PostgreSQL。
- **附件与发帖**：确认送审不代表已经公开。未决附件按同一账号及请求定位，仅在上游明确拒绝且没有引用时清理此次新上传的对象；删除未完成仍保留核对记录。不得用定时清空待核对表替代对账。
- **异步任务**：`provider_result_outcome_ambiguous` 或 Agent 未知结果先核对上游，不手工批量重试。媒体桶失配时核实对象归属和桶的可达性，等到 `delete_after` 后由正常清理流程重试；不能手工扣减已用额度。
- **静态资源**：相同版本参数只对应同一份字节。旧页面请求过期资源收到 410 时先保留草稿再刷新，不应将旧版本地址重定向到新 JS。

## 本轮核验结果

- **原问题复核**：隔离复验脚本的 41 个用例和 PostgreSQL 的 16 个用例合计覆盖 R01–R45。部分问题有多个对照或跨端验证，不把它们当成新增问题，也不与仓库套件累加。接口变化处按修复后的字段和状态检查，保留原始失败对照。
- **项目回归**：Windows 下启用 WebKit 和独立 PostgreSQL 16.16，发现 1,986 项，1,984 项通过，2 项要求 Linux 网关环境。Linux 上用真实 Caddy 2.10.2 补跑这两项，连同 7 项蓝绿脚本模拟测试共 9 项通过。另用 Chromium 运行 333 项用户及管理界面测试，全部通过。未编译、未执行容器发布。
- **存量演练**：空库升到唯一 head 后核对 39 个迁移、public 模式下的 55 张表，Alembic 未发现待生成的模式差异。另从 0032 的合成存量升级，覆盖过期与撤回摘要、媒体期限、1,001 条访客事件、502 张关系卡片和不应清理的黑名单；本页两段只读 SQL 分别在升级前后执行通过。
- **并发对照**：4 轮、每轮 8 个工作线程并发争用同一账号的模拟提现预约和终态，每轮各只有一个成功；8 个调度器并发认领 21 个账号，没有重复认领，旧令牌无法释放新租约。同一原始消息 ID 跨两个通道并发写入 8 次，生成两条记录，其余为重放。用该库尝试回退到旧唯一约束时，迁移拒绝降级，版本和两条记录均保持不变。

## 本地验证

已有依赖和测试浏览器的 Windows 环境，可从仓库根执行下列测试。不设置 `BBW_TEST_DATABASE_URL` 时数据库用例跳过；如需启用，必须使用**专用、空白、已迁移到 head 的测试库**，不能复用开发或生产库。所有浏览器测试都使用模拟数据。

```powershell
python -B -m unittest discover -s tests -p "test*.py"
```

在 Linux 上用 `XBLY_TEST_CADDY` 指向已安装的 Caddy 可执行文件，运行 `test_deployment_gateway`。此项只启动回环监听和临时网关，检查单机与分离后端两种路由。蓝绿脚本测试中的 Docker 和 Compose 操作使用替身；它们不等同于真实容器升级、外部存储或线上联调。
