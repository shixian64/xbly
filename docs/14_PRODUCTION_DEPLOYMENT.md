# Web 与协议核生产部署方案

本文记录本项目已经确认的生产部署决策、Docker 拓扑、安全边界和上线步骤。目标环境是 Ubuntu 24.04 LTS、3 vCPU、2 GB RAM、30 GB 磁盘，服务器已经配置 Swap；当前规模为不超过 100 个测试用户、同时在线不超过 20 人。

## 1. 已确认范围

- Web 和 `bbw_protocol` 位于同一个应用镜像，由 FastAPI/Uvicorn 提供服务。
- 单机运行 Caddy、应用、PostgreSQL、Redis、RQ Worker 和调度器。
- Uvicorn 固定 1 个 worker；媒体归档和同步工作由单独 RQ Worker 执行。
- PostgreSQL 与 Redis 仅连接内部 Docker 网络，不向宿主机发布端口。
- Cloudflare DNS 开启代理，Caddy 只接受 Cloudflare 网段来源的业务请求。
- Cloudflare R2 使用私有 Bucket，禁止公开开发 URL；媒体不做额外应用层加密。
- 上游账号、密码和 Token 使用应用主密钥加密后保存；数据库不保存明文凭据。
- 网站采用邀请码；一个 Web 用户只绑定一个上游账号。
- 管理端位于 `/admin`，只允许一个超级管理员。日常 TOTP 可选，但查看明文密码或 Token 必须重新验证管理员密码和 TOTP，解锁有效 15 分钟。
- 所有用户仍有效的普通聊天和关联媒体长期保留，直至手动处理。闪图仍限一次查看，按原期限保存；上游原始响应脱敏并加密保存 7 天，管理员审计日志保存 180 天。
- 用户自助注销、停用和删除语义本轮不实现，不能把普通退出描述为数据删除。

## 2. 运行拓扑

```text
浏览器
  |
  | HTTPS / WebSocket
  v
Cloudflare Proxy
  |
  v
Caddy（只发布宿主机 80/443）
  |
  v
FastAPI + Uvicorn（1 worker，端口仅容器内 8000）
  |                    |
  |                    +--> 上游业务接口 / 腾讯 TIM / Cloudflare R2
  |
  +--> PostgreSQL：用户、凭据密文、会话、聊天、关系、审计、归档元数据
  +--> Redis：Session 辅助状态、限流、幂等、RQ 队列、调度锁

RQ Worker --> 上游媒体下载、文件验证、EXIF 清理、R2 归档、同步补漏
Transcode Worker --> 动态视频 H.264/AAC 兼容转换（独立单并发队列）
Scheduler --> 每分钟派发同步/清理任务
```

Docker 网络划分：

- `public`：只有 Caddy 和 App，用于反向代理以及 App 出站访问。
- `database`：内部数据库网络，仅 PostgreSQL、App、普通 Worker 和一次性迁移容器接入；转码 Worker 不接入。
- `queue`：内部队列网络，仅 Redis、App、Worker 和 Scheduler 接入；Scheduler 在网络层也无法访问 PostgreSQL。
- `egress`：仅普通 Worker 与转码 Worker 使用的出站网络，不包含数据库公网入口；转码 Worker 只挂载 R2 凭据，不挂载数据库、应用主密钥或腾讯 IM Secret。

### 2.1 通过 Tailscale 分离入口与后端

需要把公网入口和业务运行环境拆到两台机器时，入口机只运行
`compose.edge.yaml` 中的 Caddy，后端机使用 `compose.yaml` 加
`compose.backend.yaml` 运行 App、Worker、PostgreSQL 和 Redis。

入口机 `.env` 设置：

```dotenv
APP_UPSTREAM=100.83.127.12:18000
# 没有第二台后端时可省略；蓝绿跨主机时填写待命后端地址。
APP_STANDBY_UPSTREAM=100.83.127.13:18000
```

后端机 `.env` 设置自己的稳定 Tailscale IPv4 和监听端口：

```dotenv
BBW_TAILSCALE_IP=100.83.127.12
BBW_BACKEND_PORT=18000
```

启动命令：

```bash
# 后端机；所需 APP_IMAGE 必须已经存在或先从镜像仓库拉取。
docker compose -f compose.yaml -f compose.backend.yaml up -d --no-build

# 入口机。
docker compose -f compose.edge.yaml up -d --no-build
```

后端应用端口只绑定 Tailscale 地址，不能发布到公网或局域网地址。Tailnet
ACL 应进一步限制为仅允许入口机访问该端口。切换前必须先停止旧入口机的
App、Scheduler 和全部 Worker，再生成最终 PostgreSQL/Redis 快照；禁止复制
仍在写入的数据库卷，也不能同时运行两套 Scheduler 或 Worker。

## 3. 仓库中的部署文件

| 文件 | 作用 |
|---|---|
| `Dockerfile` | Python 3.12 非 root 应用镜像，只复制运行时所需文件 |
| `.dockerignore` | 默认全部排除，再显式允许源码；APK、Git、Session、Secret 永不进入上下文 |
| `compose.yaml` | 完整单机服务拓扑、健康检查、资源限制和 Docker secrets |
| `compose.blue-green.yaml` | 可选的 App 绿色槽位；与 `app` 蓝色槽位配合完成单活切换 |
| `compose.backend.yaml` | 后端机覆盖配置：关闭公网 Caddy，并只在 Tailscale 地址发布 App |
| `compose.edge.yaml` | 入口机独立 Caddy，只把 Cloudflare 流量转发到 Tailscale 后端 |
| `Caddyfile` | HTTPS、Cloudflare 来源限制、可信客户端 IP 和安全响应头 |
| `.env.example` | 非敏感环境变量模板 |
| `requirements.txt` | FastAPI、数据库、Redis/RQ、R2、加密和媒体依赖 |
| `docker/entrypoint.sh` | 从数据库密码 Secret 构造 SQLAlchemy URL |
| `docker/redis.conf` | AOF、RDB、96 MB 上限和 `noeviction` 策略 |
| `docker/init-secrets.sh` | 生成本地密钥并录入 R2/Turnstile Secret |
| `docker/prepare-host.sh` | 预创建非 root Caddy 的证书和配置持久目录 |
| `docker/healthcheck.py` | App 容器健康检查 |

镜像不会包含 `beibeiwu.apk`、`xbly.apk`、`.git`、本地 `session.json`、`sessions/`、`bbw_web/data/` 或 `docker/secrets/`。

## 4. Cloudflare 配置

### 4.1 DNS 和 TLS

1. 为 `APP_DOMAIN` 创建 A 记录；服务器有可用 IPv6 时再创建 AAAA 记录。
2. DNS 记录开启 Cloudflare 代理。
3. Cloudflare 的 SSL/TLS 模式设置为 `Full (strict)`，不能使用 `Flexible`。
4. 开启 WebSocket 支持；不要缓存 `/api/*` 和管理端页面。
5. Caddy 自动申请和续期源站公开证书，80/443 必须能够从 Cloudflare 节点到达。

`Caddyfile` 同时维护 Cloudflare 官方 IPv4/IPv6 网段。Cloudflare 公布网段变更时，必须同步更新 Caddyfile 和云厂商安全组。推荐在云厂商防火墙中：

- TCP 80、TCP/UDP 443 只允许 Cloudflare 网段。
- SSH 只允许管理员固定 IP，禁止向全网开放。
- 8765、8000、5432、6379 不得加入安全组公网入站规则。
- 出站至少允许上游 HTTPS；使用 RoomKit 功能时还需允许其 TCP 8080，最好按目标地址收敛。

Caddy 会覆盖传给应用的 `CF-Connecting-IP`、`X-Real-IP` 和 `X-Forwarded-For`，应用不能直接信任浏览器伪造的同名请求头。

### 4.2 R2

创建一个专用私有 Bucket，并创建只对该 Bucket 具有对象读写权限的 S3 API Token：

- 禁止开启 R2 Public Development URL。
- 不给 Token 账户管理、其他 Bucket 或 Cloudflare 全局权限。
- Access Key ID 和 Secret Access Key 只写入 Docker secret。
- 用户归档媒体由数据库保存随机对象键、类型、大小、哈希和归属；动态兼容视频使用不可逆 URL 摘要生成的确定性私有缓存键。
- 用户归档下载签名当前为 300 秒；最长 10 分钟的动态兼容视频签名为 900 秒。
- 预签名 URL 的路径会被已授权浏览器看到，这是直接访问私有 R2 的必要例外；用户归档键保持随机、兼容缓存键只含摘要，且签名 URL 不得进入访问日志、审计详情或 Referrer。
- 应用会按最近访问时间清理 `compat/moments/h264-main-1280-v1/`，默认保留 30 天、最多 2 GiB/2000 个对象；仍建议在 R2 为该前缀配置 30 天生命周期规则，作为 Redis 索引丢失时的兜底。

Web-native 上传和私有媒体读取都会由浏览器通过预签名 URL 直接访问 R2，因此 Bucket 必须配置只允许正式 Web Origin 的 `PUT`、`GET`、`HEAD` CORS，并精确允许签名要求的 `Content-Type`、`Cache-Control` 和 `x-amz-meta-*` 请求头；禁止使用 `*` 开放写入。完整规则见第 12 节。

## 5. 首次部署

以下命令在 Ubuntu 24.04 服务器的项目目录执行。Docker Engine 和 Compose Plugin 应使用 Docker 官方仓库安装的稳定版本。

### 5.1 准备非敏感配置

```bash
cp .env.example .env
nano .env
chmod 600 .env
```

至少修改：

- `APP_DOMAIN`
- `ACME_EMAIL`
- `R2_ACCOUNT_ID`
- `R2_BUCKET`
- `TURNSTILE_SITE_KEY`，暂未配置时可留空
- `BBW_DATA_ROOT`，默认 `/var/lib/bbw`

`.env` 不能保存数据库密码、主密钥、部署控制令牌、管理员密码、R2 Secret 或 Turnstile Secret。
生产配置会主动拒绝把凭据主密钥、HMAC 密钥、部署控制令牌、腾讯 IM Secret 或 RoomKit Token 直接放进容器环境变量，必须使用对应的 `*_FILE` Docker Secret；这样这些值不会出现在 `docker inspect` 的环境块中。

### 5.2 生成和录入 Secret

```bash
chmod 700 docker/init-secrets.sh docker/prepare-host.sh
bash docker/init-secrets.sh
```

脚本会生成：

- PostgreSQL 随机密码。
- 32 字节凭据加密主密钥。
- 空的版本化凭据旧密钥 keyring；后续轮换会把旧主密钥写入该文件。
- 独立手机号 HMAC 密钥和 Session HMAC 密钥。
- 独立的蓝绿排空/恢复控制令牌；内部接口只接受该 Bearer 凭据，不信任客户端地址或代理头。
- 随机初始管理员密码。

录入的 R2 API Token 必须限制到目标 Bucket，并选择 **Object Read &
Write** 权限。`Object Read` 只能读取对象，媒体归档所需的 `PutObject` 和
`DeleteObject` 都会返回 `AccessDenied`。
- 交互录入腾讯 IM Secret Key 和 RoomKit Business Token。
- 交互录入 R2 Access Key ID、R2 Secret Access Key。
- 可选录入 Turnstile Secret Key。

Secret 目录权限应为 `0700`，file-backed Compose Secret 文件应为只读 `0444`：

```bash
find docker/secrets -maxdepth 1 -type f ! -name README.md ! -name .gitignore -exec chmod 444 {} \;
```

主密钥、版本化 keyring、两个 HMAC 密钥丢失会分别导致凭据无法解密或索引/会话验证失效。至少在独立安全介质保存离线副本，但不能把它们和数据库备份放在同一公开位置。

为非 root Caddy 创建可写且不公开的证书目录：

```bash
sudo env BBW_DATA_ROOT=/var/lib/bbw bash docker/prepare-host.sh
```

这里的路径必须与 `.env` 中的 `BBW_DATA_ROOT` 一致。不要让 Docker 自动创建 root 所有的空目录，否则 Caddy 无法保存或续期证书。

### 5.3 配置检查和启动

```bash
docker compose config --quiet
docker compose build --pull app
docker compose up -d
docker compose ps
```

`app`、`migrate`、全部 Worker 和 `scheduler` 共用同一个
`APP_IMAGE` 与 Dockerfile。禁止在本项目中执行不带服务名的
`docker compose build --pull`：Compose 会并行构建多个目标，多个 BuildKit
导出器同时写入同一镜像标签时会发生竞态，常见报错为
`image "docker.io/library/bbw-app:<tag>": already exists`。使用
`docker compose build --pull app` 只导出一次镜像，随后 `docker compose up -d`
会让其余服务复用该标签。

`migrate` 是一次性容器，先执行 `alembic upgrade head`；迁移成功后 App 和 Worker 才启动。Scheduler 只等待 Redis 并负责入队，即使更早启动，Worker 也会在迁移完成前保持未运行。项目规则禁止代理自行执行编译/构建，因此上述构建命令需要由服务器管理员实际执行。

查看启动日志：

```bash
docker compose logs --tail 100 postgres redis migrate app worker im-ingest-worker sync-worker agent-worker transcode-worker scheduler caddy
```

健康验证：

```bash
curl -fsS "https://你的域名/api/health"
curl -fsS "https://你的域名/livez"
curl -fsS "https://你的域名/readyz"
docker compose exec app python /app/docker/healthcheck.py
docker compose exec postgres sh -c 'pg_isready -h 127.0.0.1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
docker compose exec redis redis-cli ping
```

预期 `migrate` 状态为成功退出，其他服务为 Running/Healthy。PostgreSQL、Redis 和 App 没有宿主机端口，不能用公网地址直接连接。

### 5.4 管理员和邀请码

数据库还没有管理员时，应用使用：

- 用户名：`.env` 中的 `ADMIN_INITIAL_USERNAME`。
- 密码：`docker/secrets/admin_initial_password`。

通过 `https://你的域名/admin` 登录。首次登录后立即修改密码。管理员密码使用 Argon2id 哈希，不能把哈希改为可逆加密。邀请码由管理端创建、禁用、设置有效期和使用次数；数据库只保存邀请码哈希，审计日志记录创建、禁用和使用结果。

初始密码修改成功后，原密码已经失效，但仍建议把 bootstrap Secret 更换为新的随机值，避免未来数据库被误清空时重新启用曾经暴露过的初始密码。这个值只用于“数据库中不存在管理员”的灾难性空库场景，不能写成当前管理员密码：

```bash
sudo sh -c 'umask 077; openssl rand -base64 32 | tr -d "\n" > docker/secrets/admin_initial_password; chmod 0444 docker/secrets/admin_initial_password'
```

管理端当前提供：

- 管理员登录、退出、密码修改和 30 分钟空闲/8 小时绝对 Session。
- TOTP 首次绑定、验证和重新绑定。
- 密码加 TOTP 解锁明文凭据 15 分钟；每次查看仍需填写理由并写审计。
- 邀请码创建、筛选和禁用；原码只在创建成功时显示一次。
- 用户启用/停用；停用会撤销该用户全部 Web Session 并暂停后台同步。
- 用户资料、会话、聊天、媒体、关系和活动查看；7 天内原始响应内容与明文凭据共用密码加 TOTP 的敏感解锁保护。
- 私有 R2 用户归档媒体最长 5 分钟临时访问地址；动态兼容视频最长 15 分钟。
- 系统概览和不可由管理端删除的审计日志。

管理员 Session 绑定登录时的可信客户端 IP；网络出口变化后需要重新登录。管理端页面不使用 `localStorage`、`sessionStorage`、IndexedDB 或 Cache Storage 保存管理数据，退出、401、页面隐藏和敏感解锁到期时会清空相关 DOM。手动锁定或页面隐藏还会尽力调用服务端锁定接口，立即撤销数据库与 Redis 中的敏感解锁；如果浏览器在卸载阶段无法送达请求，本地仍会先清空，服务端授权最迟按 15 分钟上限失效。

## 6. 资源预算

当前资源预算面向 16 逻辑 CPU、约 15 GiB 内存的后端主机。建议宿主机至少配备 12 GiB 内存，16 GiB 更适合同时运行系统服务、监控和运维工具。Compose 已设置以下硬上限：

| 服务 | 内存上限 | CPU 上限 | 说明 |
|---|---:|---:|---|
| PostgreSQL | 1536 MB | 1.50 | 40 连接，256 MB shared buffers，关闭 JIT |
| Redis | 384 MB | 0.50 | 数据上限 192 MB，`noeviction`，为 AOF 重写保留余量 |
| App | 768 MB | 1.50 | Uvicorn 1 worker、64 并发上限 |
| RQ Worker | 1024 MB | 1.50 | 媒体使用临时文件和流式处理，禁止整段视频入内存 |
| IM Ingest Worker | 512 MB | 1.00 | 独立处理 IM 入站队列 |
| Sync Worker | 768 MB | 1.25 | 独立处理同步队列和外部请求 |
| Agent Worker | 768 MB | 1.25 | 独立处理 BYOK 后台控制与无人值守任务 |
| Transcode Worker | 1024 MB | 1.25 | 单线程转码，为高分辨率视频保留内存余量 |
| Scheduler | 192 MB | 0.25 | 单实例 Redis 锁 |
| Caddy | 96 MB | 0.25 | 非 root，内部监听 8080/8443 |
| Migrate（一次性） | 256 MB | 0.30 | 只在升级阶段运行，不计入稳态合计 |

后端模式下九个常驻服务的内存硬上限合计 6976 MiB、CPU 上限合计 10.00；Migrate 运行时再增加 256 MiB、0.30 CPU。Caddy 通常部署在独立边缘主机；如与后端同机，再增加 96 MiB、0.25 CPU。硬上限不等于常驻占用，但宿主机仍应保留至少 4 GiB 内存供系统、文件缓存和运维进程使用。Swap 只负责缓冲瞬时压力，不代表能够提高稳定并发。

检查资源：

```bash
docker stats --no-stream
free -h
df -h
docker system df
```

30 GB 本地磁盘只保存容器层、PostgreSQL、Redis 和有限日志；聊天媒体必须及时归档 R2。Docker 日志已限制为每容器 3 个、每个 10 MB。

## 7. 数据与安全策略

### 7.1 登录和 Session

- Web Session 空闲 7 天、绝对最长 30 天。
- 管理员 Session 空闲 30 分钟、绝对最长 8 小时。
- 同一管理员最多保留 3 个有效管理 Session；新登录会撤销更旧的会话。
- 已撤销或超过绝对期限的 Session 数据库记录保留 7 天排障宽限后自动清理；Cookie 和 Redis 热状态会更早失效。
- Cookie 使用 `__Host-` 前缀、`Secure`、`HttpOnly` 和严格 SameSite。
- 登录成功、权限变化和敏感操作后轮换 Session ID。
- 用户端仅在原账号服务拒绝密码或短信凭据时累计失败。服务不可用、连接中断及请求限流不计入。历史失败不再触发 15 分钟禁止登录。
- 浏览器密码登录每次只提交一次，单次 POST 最多等待 45 秒，超过 4 秒在原按钮提示等待。服务端从收到请求开始扣除校验和排队时间；超时不使用迟到结果，不自动重发密码或跟随重定向。上游明确返回故障时立即反馈。
- 每个 Web 进程最多同时处理 8 个密码登录，满载即返回可重试的 503，不挤占全部聊天请求线程。此预算仅用于 Web 密码登录，不延长短信、管理员代登录、会话恢复或普通接口的等待时间。
- Turnstile 启用时，账号或可信客户端 IP 在 15 分钟内累计 2 次拒绝后需完成人机验证。通过后即可提交，仍执行账号状态检查、原账号验证和独立的请求频率限制。

### 7.2 凭据

- 上游账号、密码和 Token 使用 AES-256-GCM 字段级加密。
- 主密钥从 `/run/secrets/app_master_key` 读取，密钥版本由 `BBW_CREDENTIAL_KEY_VERSION` 指定。
- 手机号索引和 Session 哈希分别使用独立 HMAC 密钥，不能复用加密主密钥。
- 日志、错误响应、审计详情和管理列表中默认不出现明文密码或 Token。
- 管理员查看明文凭据时必须已绑定 TOTP，并重新验证密码和 TOTP；解锁窗口 15 分钟。审计只记录查看对象、字段、原因、IP 和时间，不记录明文。
- TOTP 绑定信息只在 Redis 中以应用主密钥加密暂存 10 分钟；重新绑定确认前旧 TOTP 继续有效，开始或确认重绑都会撤销既有敏感解锁。管理员主动取消、退出、页面隐藏或绑定 Session 失效时会尽力立即删除暂存信息，最迟仍由 10 分钟 TTL 清理。

`credential_keyring` 通过只读 Docker Secret 同时挂载给 App 和 Worker，初始内容为 `{}`，配置加载时会拒绝非规范版本号、重复版本以及“活动主密钥与 keyring 同版本但内容不同”的危险状态。

当前暂不提供在线或自动主密钥轮换脚本：主密钥文件、keyring 和 `.env` 活动版本分属多个文件，在没有单一原子 keyset、独占锁、断电恢复和批量重加密工具前，自动修改可能让旧密文永久不可读。不要直接覆盖 `app_master_key` 或手工递增版本。后续实现必须采用单文件版本化 keyset 或等价的事务化密钥管理，并先在离线副本完成断电、回滚和旧密文解密演练；在此之前，疑似密钥泄露应视为停机维护事件，由人工同时保全数据库与全部 Secret 快照。

#### JD 独立聊天会话

- 上游登录凭据与 JD 聊天凭据不是同一个字段。成功的上游登录分别写入 `external_accounts.token_encrypted` 和 `jd_chat_token_encrypted`。后者使用现有密钥环、独立用途、外部账号 ID 和上游 UID 绑定；换号、退出或新登录未返回聊天凭据时，不继承原来的运行时聊天凭据。普通个人资料刷新、设备字段和请求参数均不能设置聊天凭据。
- `20261224_0031` 只新增可空列，Alembic 不接触密钥、不搬运存量数据。Web、已授权的短时运行时与后台补拉从同一密文恢复；存在但损坏的密文不得改从个人资料取值。没有独立凭据时沿用兼容客户端原有的通用会话行为，不自动重登。
- **仅经授权时**，停止旧版本写入后，在部署了新版本的应用容器中运行 `docker compose exec -T app python -B -m bbw_prod.migrate_chat_sessions` 只读统计。检查 `eligible`（可迁移）与 `untouched`（不处理）。确认数量及范围后可追加 `--apply --expected-count N`，将 `N` 替换为复核过的可迁移数（本次单批硬上限为 7，不得拆批扩大处理范围）。禁止把任何凭据写入命令行。全程仅输出数量，绝不打印原资料或密文。
- 仅迁移旧登录流程写入的顶层 `user_token`，要求账号有效、允许同步、上游 UID 与资料 ID 一致、存在未标记过期的已认证通用会话且目标列为空。冲突、字段歧义或不符合范围的记录保持原样。事务内锁定、加密并回读核验后，才从原资料移除相应字段；计数变化或校验失败回滚。再次执行统计，结合正常调度核对授权和归档，不按账号批量发起网络请求。
- 回退时保留新增列和密文。旧镜像的 Alembic 不认识新修订号，不能直接用旧迁移器回退；使用包含该修订和聊天会话读取支持的兼容镜像。列中已有数据时降级会被拒绝，不要把凭据写回普通资料。

### 7.3 聊天同步

由于没有腾讯 IM 控制台回调权限，本地归档采用双路径：

1. 浏览器发送、接收、加载历史或收到撤回/状态变化时，非阻断上报 `/api/archive/messages`。
2. 后台对账：活跃用户每 5 分钟，非活跃用户每 60 分钟；登录和打开消息页立即同步。

消息使用上游 ID、消息键和幂等键去重，`owner_user_id` 必须从服务端 Session 推导，禁止信任浏览器提交的 owner。浏览器上报不是可信事实源，后台同步负责补漏；上游接口本身没有返回的数据无法保证恢复。

#### 普通聊天归档与管理端

- 会话列表的「发送数量」「接收数量」按当前用户、当前会话的有效归档记录分方向统计；不是未读数或对方已读数。发送中、失败、拒绝、取消及方向不明的记录不计，已撤回的收发事件仅保留原有撤回标记和时限，不显示原文。历史未同步或已清除的内容不在统计中。
- `20270101_0040` 仅延长迁移时仍有效的普通聊天、可核对的会话预览和关联媒体。新增普通聊天沿用这一策略。保留既有非空时间字段和索引，以 UTC `9999-01-01` 代表手动保留；管理端返回 `retention_mode=manual` 和空的截止时间。不要把 `BBW_CHAT_RETENTION_DAYS` 设为 0 或调大：它仍用于上游历史的首次导入窗口、闪图等有限期内容，不是普通聊天的滚动清理期限。
- 不恢复已过期、撤回、删除或已进入删除流程的内容。上传租约、故障回收、独立头像与动态资源、撤回后的媒体失效、闪图、安全审计及原始响应沿用各自的规则。不要停用清理任务。

#### 聊天发送回执

- `/api/im/rest/send` 的 HTTP 202 表示待确认，不能把 `ok=true` 当作对方收到。不要重发，先等实时消息或同账号、同消息标识的历史记录核对。未匹配不等于确定丢失。本地归档也不等于对方已读。
- `jd_send_pending` 只记录固定分类：`ack_timeout`（已尝试写入，等待确认超时）、`ws_unconfirmed`（写入结果不明）、`ack_unverified`（确认不充分）、`provider_pending`（上游 202）、`unverified_response`（其他未确认）。不采集消息、编号、令牌、请求参数或回包内容。
- 文本和二进制 JSON 确认帧使用相同的消息标识校验。心跳、无效帧或其他消息的确认不结束当前等待，也不会延长发送后 5 秒的回执时限（不含连接和上传）。已读控制帧仅在原有的 30 毫秒窗口内检查对应拒绝，不要求上游返回正向确认。
- 线上排查用 [按状态码汇总的脱敏日志](21_WEB_EXPERIENCE.md#上线后日志口径)。历史接口的可选 `X-XBLY-Pending-Sends` 只用于本次响应的精确核对，不要将该头加入接入日志或透传上游。
- 列表（`im-list`）、历史查询（`im-read`）与标记已读（`im-read-receipt`）分别熔断。仅当浏览器标明纯 JD 会话、没有 TIM 逐条回执且服务端已成功向 JD 标记全部目标时，返回 `compatibility_sync=not_required`，不再排队执行无关的 TIM 已读。混合历史、旧客户端和显式 TIM 回执保留原有流程。TIM 暂停期间不要手动重放过时的已读任务。
- 本地 502 不等于上游返回了 502。用 `interactive_dependency_call` 区分 JD 返回的 5xx（`failure_http_status`）和请求未发出的 `short_circuit`。只在 JD 历史熔断时，`/api/im/messages` 才会返回 `jd_history_retry_after`（秒）。此时当前网页暂缓其他会话的同源历史与预览，列表、实时消息及归档核对不受影响；普通单会话错误不暂停其他会话。兼容历史可展示，但不能据此确认 JD 已读、补齐缺口或翻页到底。
- 发送时遇到没有明确拒绝信息的 5xx，不要把它当作未发出去。文字和附件以同一条消息的回执或回显核对，不能用内容匹配；闪图没有可核对的 JD 消息标识，结果不明时不自动重发。

#### TIM 暂停时的后台历史补拉

- `sync-worker` 遇到 TIM 60020 或已有暂停标记，不再反复调用 TIM。仅对启用了同步的有效绑定，从已知会话候选中轮转，每轮最多查询 3 个获准的 JD 会话，每个最多 100 条近期消息；不会自动登录、发送消息或确认已读。只读取服务端绑定的会话凭据，不从个人资料恢复令牌。
- 只有完整、属于当前账号的双向黑名单快照和逐对象授权均通过才允许查询。授权中途撤销、凭据失效、回包异常、落库失败均不能算成功。候选列表不是远端聊天记录，不创建空会话。有效空页与没有请求是两种不同情况。
- 只看 RQ 的 `Job OK`、队列为空或接口 HTTP 200 不能证明补拉成功。查看 `docker compose logs --since 2h sync-worker 2>&1 | grep history_sync_result`；仅统计该事件，不对外提供整份任务日志。可与 `sync_cursors` 中 `source=beibeiwu`、`stream=chat-history` 的最近一次结果对照。游标中的对端水位和任务参数不应导出。
- `history_state=synced` 表示本轮正常完成。JD 补拉还需核对 `jd_requests`（尝试数）、`history_synced_peers`（已提交的会话数，含有效空页）、`messages_created` 与 `messages_existing`。后两者是新增与幂等命中，不代表用户已读或对方已收到。正常 TIM 对账不需要 JD 请求。
- `idle` 表示没有会话或没有可查询的对象；`blocked` 表示需先恢复前置条件；`partial` 和 `failed` 表示部分或全部失败。四者均不刷新上次成功时间。临时失败由现有调度器退避，不能靠清队列、清暂停标记或批量重放消息来恢复。
- `jd_access_cooldown` 表示上次 JD 拒绝后的一小时内先跳过该账号的 JD 后台读取，不解密聊天凭据、不请求其他会话、不延长冷却时间。正常上游登录更新、首次迁入独立聊天会话后即可在下一轮重新判断。TIM 恢复检查和前台操作不受影响。
- `jd_pair_mismatch` 表示未得到有效消息，且能解析出的记录都有明确的收发双方，但都不属于请求的账号与对端组合；仅凭此不能推断原因。缺少必要字段、无有效时间等仍报 `jd_invalid_response`。两者都在首个问题页停止，不写入该页、不推进该对端水位或轮转位置；之前成功提交的对端保留，整轮记为 `partial`。
- `jd_invalid_response` 的当前失败任务附带 `jd_validation`，仅含固定分类，如 `empty_body`、`non_json`、`ambiguous_collections`、`missing_participants`、`missing_message_id`、`invalid_timestamp`、`future_timestamp`、`projection_error`。带 `timestamp` 的明确成功列表可解析，但外层时间不会填入消息；检查时不要采集原始载荷。退避时不请求，不产生新校验结果。
- 仅当整页拒绝且 `jd_validation=mixed_participants` 时，工作进程事件另列 `jd_participant_classes`，如 `native_notice`（原生系统通知）、`different_peer`（另一会话）、`foreign_pair`（双方均非本账号）。仅记录去重后的固定分类，不记录行序、身份或内容，不写入游标；这些分类不能用来改变消息归属或放宽准入。
- `service_sender`（客服来源）、`self_pair`（收发方同为本账号）和 `positive_sender_notice`（正编号发送方的通知类型）单独计类。即使与原生系统通知同页也不归为纯通知页，仍拒绝并退避。
- `jd_notice_quarantined`：仅当原始列表的每一行都是明确发给本账号的 `SYSTEM` / `OFFENSE_REVIEW`，且同时含非正编号系统发送方和非目标、非本人、非客服的正编号发送方，所有行身份、时间和唯一消息标识校验通过时，按请求的会话单独退避一小时。仍在该页停止，不落库、不推进该会话水位、不把该页记为成功。不得仅靠日志分类推断符合条件。
- 下一轮自然调度跳过隔离中的会话（`jd_notice_skipped`），仍最多请求 3 个授权对端；仅有跳过项时为 `idle / jd_notice_cooldown`，不刷新成功时间、不延长退避。内部游标保存有界的会话摘要键和首次拒绝时间，不进入日志或任务返回值；绑定或登录变化后旧键不匹配。普通消息混入、身份或授权异常、无法验证完整原页、退避表已满时，原有账号级保护不变。已开始的账号级退避不会因升级而提前清除。
- `jd_system_pages` 仅统计整页都是发给本账号、发送方为非正编号的合法原生系统通知（`SYSTEM` / `OFFENSE_REVIEW`）。此类页占用原有请求预算，不归属私聊、不写入、不改会话水位，继续轮转至下一获准会话。整轮只有此类页时记 `idle / jd_system_only`，不刷新成功时间。普通消息的零编号、无效编号、收件人不符或混杂无效记录不适用此规则。
- 之后一小时内分别显示 `jd_pair_cooldown` 或 `jd_invalid_cooldown`，与访问被拒时相同，只暂停该账号的后台 JD 请求，不延长原始时间。升级前整批校验失败且没有成功对端的旧结果只按通用校验失败处理。排查只看固定分类和计数，不记录响应、会话标识或凭据；不要通过改写收发双方、补全缺失身份或跨账号重试来处理。
- 仅当 `jd_invalid_response` 的一小时退避已完整结束、原会话仍有效、两份策略齐备并且还有其他候选时，下一轮 JD 会先检查后续位置，不在本轮折回问题位置。`jd_rotation_resumed=true` 只表示调整了这一次的轮转起点，不代表问题页已修复。该位置的水位保留，后续仍正常轮到。`jd_access_denied`、`jd_pair_mismatch` 不适用，正常 TIM 不受影响。
- `jd_policy_not_ready` 需通过正常登录后的授权流程完成双向黑名单同步。两份完整标记均匹配当前绑定后，仅将此类受阻任务的下次检查提前到下一轮调度，不直接发起请求、不跳过授权或重置其他退避。`jd_session_missing`、`jd_session_expired`、`jd_access_denied` 先检查正常登录状态和账号授权，不能改用明文密码兜底。遇到限流或提供方异常，核对后续自然调度结果。不要将一次成功视为全部历史已补齐。
- 获取黑名单的两条请求均从登录会话取 `uid`。原生关系行按 `getMyBlackList` 的 `yourid`、`getBlackListMe` 的 `myid` 取对端，不拿关系记录 `id` 当人。HTTP 200 的字面量 `false` 或已确认的空列表才可清空对应方向。错误回包、残缺记录、方向不符、分页不全都不得覆盖有效快照。若新快照写入失败，本次会话不能再用旧数据库快照覆盖新拦截，直到成功刷新。
- 黑名单的读取结果和增删操作由同步的权限写入路径生效。后台保留审计事件，但不再重复写关系，避免旧列表或旧操作晚到覆盖更新的决定。
- `message_block_snapshot` 的 `direction` 仅表示 `own` 或 `incoming`。`reason` 为传输状态异常 `transport`、空正文 `empty_body`、业务未通过 `rejected`、名单不可验证 `malformed_list`、写入失败 `persistence_failed` 或上锁/读取异常 `guard_or_fetch_failed`。仅统计分类，禁止输出接口响应或用户标识。

#### 访客和任务结果的核对

- 访客快照以原始访问时间（含 `custom_time`，支持秒和毫秒，未标时区按北京时间）归档。新事件的 `visit:v2:` 标识按绑定、方向、双方和时间生成；在线状态和头像变化不代表再次访问。重复拉取会兼容原有 `snapshot:` 记录，不重写历史；无有效时间不新建时间线事件。访问上报返回空正文时结果待确认，不重发。
- 来访和浏览按原始事件时间保存 180 天，到期立即从读取、计数和历史补拉中排除。旧快照先提取原始时钟，无时间才以入库时间为界；无时间的卡片重复拉取不续期。每轮分别清理最多 5,000 条访客事件和过期的访客资料，不删除好友、黑名单、授权等其他关系。
- 手动领取和浏览动态达标后的自动领取共用 Redis 防重。只有浏览动态可在已授权且真实浏览的前提下自动领取。日任务以北京时间切日；没有明确日周期的手动任务仅短时保护（15 分钟）。结果不明时通过“更新进度”只读核对，不能将 HTTP 成功或普通 `OK` 当作到账。不要清 Redis 或重放领取来验证。
- 仅“最新”“附近”的后续分页遇到 HTTP 200、业务码 500、“没有更多内容了”且无条目时判定到底；真正的 HTTP 错误仍需排查。

### 7.4 媒体

- 收到消息后异步下载媒体，校验实际文件头、MIME、扩展名和长度，再上传私有 R2。
- Web-native 新媒体先由同源 API 创建短时上传意图，浏览器只使用服务端签发的预签名 PUT 写入本人随机 staging key；完成接口会复验对象大小、SHA-256、类型和元数据后才生成 PostgreSQL `MediaAsset`。浏览器不能选择 Bucket、对象 key、owner 或长期访问 URL。
- 私聊附件、资料头像和动态媒体共用同一套本地 asset。头像与动态通过 owner-bound 当前引用授权，替换头像或删除动态后旧站内路径立即失效；已经签发给浏览器的 R2 GET URL 仍可能在最长 300 秒的签名有效期内可读，因此不能把路径失效描述成对象字节瞬时撤销。仍有当前引用的对象不得被清理或转为私聊附件。
- 图片去除 EXIF/GPS；拒绝 SVG、脚本和伪装文件。
- 当前 2 GB 服务器不运行 ClamAV。
- 默认单用户总额度 100 MiB，系统归档总额度 8 GiB，以实际配置和管理端额度为准。长期保留不扩容，达到额度时新媒体可能无法归档，不会靠淘汰旧聊天腾出空间。关注 PostgreSQL 磁盘、备份和 R2 用量，确保 R2 正式归档路径没有独立的定期删除规则。
- 管理端图片缩略图只为有权查看的可用图片按需生成，受会话鉴权、限流和审计保护，不自动预览闪图。点击才申请短期原图地址；临时地址的有效时间不是文件的保存期限。
- 图片、闪图和音频各 20 MiB，视频 100 MiB，普通附件 40 MiB；语音时长最多 60 秒。
- 闪图对接收用户保持一次查看语义，按原服务器期限（默认 180 天）保存，不转为普通聊天的长期保留。

### 7.5 日志与保留期

- Caddy 默认不启用完整访问日志，避免 URL 查询、Cookie 或敏感搜索条件进入通用日志。
- Uvicorn 访问日志关闭，错误日志输出到容器标准输出并轮转。
- PostgreSQL 只记录超过 2 秒的慢 SQL，不开启全语句日志。
- 管理敏感操作写入不可由管理端删除的审计表，保存 180 天。
- 普通聊天及关联媒体长期保留；其他业务数据仍执行各自的保留期，脱敏并加密的原始上游响应保存 7 天。
- 清理任务必须先标记数据库记录，再删除 R2 对象，失败进入可重试队列，避免数据库与对象状态静默分叉。

## 8. 日常运维

### 8.1 更新

生产更新必须使用蓝绿单活流程，不能直接执行不带服务名的
`docker compose up -d`。后者会先停止唯一 App 再创建新容器，在 Caddy 与新 App
之间留下数秒没有可用上游的窗口。

使用 [蓝绿脚本](../docker/blue-green-deploy.sh)，开始时必须是 `app` 单活、`app-green`
未运行，且网关已占有入口。不要提前修改 `.env` 的镜像或上游，也不要在发布过程中
重启网关。脚本在 Linux 上使用 `flock`、Python 3.9+ 与 Compose，要求新镜像已经在本地。

#### 本次普通聊天保留策略切换

升级到 `20270101_0040` 前确认备份可恢复，并为表更新和 WAL 留出空间。迁移在事务内执行，锁等待超时应先查占用，不要跳过迁移。完成下述蓝绿流程、所有旧 App 和旧 Worker 停止写入后，在该版本执行一次：

```bash
docker compose exec -T app python -B -m migrations.versions.20270101_0040_manual_chat_retention
```

命令按相同条件补齐切换期间由旧程序写入的仍有效记录，只输出各表变更数，可重跑核对（无新增旧版本写入时应均为 0）。未升级到指定版本会拒绝执行。回退程序或 Alembic 版本不应自动恢复定期清理，否则长期保存的记录可能在下一轮被批量删除。

#### 首次迁入和升级前检查

- 先保存数据库、Secret 和 `.env` 的配套快照。先在脱敏副本演练迁移、估算锁表时间。
  本轮 `0033`–`0039` 有消息唯一约束重建和存量时钟回填，见
  [升级与恢复清单](./27_REVIEW_FIXES.md)。不要直接降级有跨会话重号的库。
- 单机入口和分离后端都用容器私有的 `unix//tmp/caddy-admin.sock`，
  不发布管理端口。单机与独立边缘的旧配置若为 `admin off`，
  **仅替换文件无法热启管理接口**。先用当前镜像校验新配置，再在维护窗口只替换
  Caddy 容器，保留证书卷和正在服务的 App。示例为单机；独立边缘使用
  `docker compose -f compose.edge.yaml`，不能执行后端蓝绿脚本。
- 如果后端仍直接把 App 绑定到宿主机端口，先在维护窗口排空旧登录，再将监听职责
  一次性交给 `compose.backend.yaml` 的 `backend-gateway`，验证走网关的蓝槽正常。
  旧版若连排空接口都没有，须先关闭新登录入口，等待在途请求与待验证登录结束。
  脚本不会为抢占端口自动停掉原服务。

```bash
# 仅旧单机入口首次迁入。先确认 APP_UPSTREAM=app:8000 与当前服务一致。
docker compose exec -T caddy caddy validate --config - --adapter caddyfile < Caddyfile
docker compose up -d --no-deps --no-build --force-recreate caddy
docker compose exec -T caddy test -S /tmp/caddy-admin.sock
docker compose exec -T caddy wget -q -O - http://127.0.0.1:8080/readyz
```

#### 正常发布

```bash
git pull --ff-only
# 根据拓扑二选一；第二个参数是普通 worker 的目标副本数，以下以 2 为例。
bash docker/blue-green-deploy.sh bbw-app:2026.12.30-1 2 --single-host
# 分离后端（仅在后端机上）
# bash docker/blue-green-deploy.sh bbw-app:2026.12.30-1 2
```

1. 检查运行槽、socket 和 Compose 配置，执行向前兼容迁移。启动绿槽并预热，
   获取由槽名与本次进程随机代次组成的身份。候选槽暂停接纳登录，仍可通过就绪检查。
2. 一般请求优先发往候选槽，旧槽仍是后备；`LOGIN_UPSTREAM` 只在热加载时注入，
   将登录、发码、邀请码确认和取消全部固定到旧槽，不做失败重放。脚本先校验再
   加载同一份宿主机配置，避免单文件挂载仍指向旧 inode。实际命令使用
   `caddy reload --address unix//tmp/caddy-admin.sock --config - --adapter caddyfile`。
3. 在网关容器本机经真实代理请求 `/readyz`，验证候选槽与进程代次；再比对
   `app.js`、`message-delivery.js`、`logout-guard.js` 的字节并复核身份。
   公网请求不转发探针头，健康接口对外只返回布尔状态。仅有静态资源相同不代表切换成功。
4. 验证通过才排空源槽。新发起的登录短暂收到可重试的 503；已经开始的登录仍可
   结束，邀请码仍可确认或取消。存在待处理流程时返回 409，最多轮询 210 次、每次
   间隔 2 秒，覆盖 300 秒有效期和在途时间。计数清零才将源槽标记为不就绪。
5. 将所有请求切至目标槽，重新验证，通过后原子更新 `.env` 并恢复登录；
   再次确认才替换旧槽。由绿回蓝重复同一过程，确认后停止绿槽、更新后台服务。
   **本次首次引入带令牌的队列任务时，先按升级清单隔离旧消费者，不能让旧版本领取新参数。**

#### 故障处理

- 校验、切流探针、排空或持久化失败：脚本在目标槽尚未允许新登录时恢复源槽接纳、
  重新加载源槽路由并核验，保留两个容器。绿回蓝阶段失败时，已确认的源槽会是绿槽。
  若控制台显示恢复失败，先查 `docker compose --profile blue-green ps`、网关日志和
  `.env`，不要停止任一槽。不要直接重新运行脚本覆盖绿槽。
- 如果目标槽已持久化但 `resume` 回执丢失，路由保持在已验证的目标上，避免已受理的
  新登录被切回旧进程。确认目标后，在该槽执行
  `docker compose --profile blue-green exec -T <槽名> python /app/docker/healthcheck.py resume`。
  对照容器内的 `identity` 与本机网关探针，确认稳定后再停空槽。在两次切换之间
  如网关意外重启，旧容器的环境不会同步读取新 `.env`；须按最后确认的路由重新校验、
  热加载并验证。不要改公开健康接口或用反复提交短信、密码的方式确认。
- 只有确认蓝槽已接管全部流量、绿槽没有待处理登录且退出后，才能从头发布下一版。
  后台服务单独补齐，避免无服务名的全量操作误启停用槽。

```bash
docker compose --profile blue-green ps
docker compose --profile blue-green logs --tail 100 migrate app app-green worker im-ingest-worker sync-worker agent-worker transcode-worker scheduler
```

不要为共用同一标签的每个服务分别构建，也不要使用无服务名的全量构建命令；
否则可能在镜像导出阶段遇到并发冲突。数据库迁移必须向前兼容正在运行的旧代码。
涉及删除列、重写大量数据或密钥轮换时，应拆为多次发布，不能在单次启动迁移中
长时间锁表。

### 8.2 进程和队列

```bash
docker compose logs --since 30m app worker im-ingest-worker sync-worker agent-worker transcode-worker scheduler
docker compose exec redis redis-cli INFO memory
docker compose exec redis redis-cli INFO persistence
docker compose exec redis redis-cli --scan --pattern 'rq:*' | head
```

Redis 采用 `noeviction`。达到 96 MB 后会明确拒绝写入，而不是自动驱逐 Session 或 RQ Job；此时应排查失败任务、过长结果和异常限流键，并扩容，不能改为随机淘汰。

### 8.3 数据库手工备份基线

自动备份和异地恢复方案按当前决策留到后续实现。但在保存真实用户数据前，至少应能生成并验证一份手工数据库备份：

```bash
mkdir -p backups
chmod 700 backups
docker compose exec -T postgres sh -c 'PGPASSWORD="$(cat /run/secrets/postgres_password)" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom --no-owner' > "backups/bbw-$(date -u +%Y%m%dT%H%M%SZ).dump"
chmod 600 backups/*.dump
```

备份集合必须同时覆盖：

1. PostgreSQL 数据和 R2 对象元数据。
2. R2 中的实际私有对象或其独立版本副本。
3. 全部 Docker Secret，特别是当前主密钥、版本化旧密钥 keyring、两个 HMAC 密钥、部署控制令牌、协议密钥和 R2 凭据；必须单独加密保存。
4. `.env` 中的非敏感部署参数和使用中的镜像版本。

只有实际在隔离环境完成恢复并抽样读取消息、媒体、账号密文后，备份才可视为有效。R2 不是数据库备份，单独复制 R2 对象也无法恢复对象归属和聊天关系。

## 9. 上线检查表

- [ ] Cloudflare DNS 已代理，SSL/TLS 为 Full (strict)。
- [ ] 云安全组只向 Cloudflare 开放 80/443，SSH 只向管理员 IP 开放。
- [ ] R2 Bucket 为私有，Token 权限只限目标 Bucket。
- [ ] R2 已为 `compat/moments/h264-main-1280-v1/` 配置 30 天生命周期兜底规则。
- [ ] `.env` 不含任何密码或 Secret。
- [ ] `docker/secrets` 目录权限为 0700、实际 Secret 文件为只读 0444，并已有独立离线副本。
- [ ] `docker compose config --quiet` 通过。
- [ ] `migrate` 成功退出，App/PostgreSQL/Redis 健康。
- [ ] 外网只能通过正式域名访问，8000/5432/6379 无公网入口。
- [ ] 管理员已修改初始密码并完成 TOTP 绑定测试。
- [ ] `/admin` 与 `/admin/` 都能打开管理端；跨站 POST 被拒绝，管理 Cookie 不可由 JavaScript 读取。
- [ ] 管理员查看聊天、媒体、关系、活动和原始响应均产生审计记录。
- [ ] 明文凭据在未绑定 TOTP、未解锁或解锁过期时均无法读取。
- [ ] 邀请码创建、禁用、次数和过期行为已验证。
- [ ] 普通用户无法读取其他用户聊天、媒体和关系数据。
- [ ] 登录限流、异常 Turnstile、Session 超时和退出清理已验证。
- [ ] 图片 EXIF 清理、文件类型拒绝、大小限制和 R2 私有下载已验证。
- [ ] 浏览器预签名 PUT 只允许正式 Origin 和精确 staging key；头像替换、动态删除、动态可见范围及旧 `/api/media/native/.../content` 路径失效已在真实私有 R2 上验证。
- [ ] HEVC 动态触发异步兼容转换，PC/手机能播放 H.264/AAC 版本，失败态只有“重试”且没有原视频打开/下载入口。
- [ ] 浏览器实时上报和后台消息补漏都能幂等入库。
- [ ] 日志中没有密码、Token、Cookie、聊天正文和 R2 Secret。
- [ ] `bbw_protocol/sign.py` 和 RoomKit 适配器中的内置业务密钥已迁移到 Secret、在上游轮换，并关闭生产环境本地 UserSig/管理员级回退。
- [ ] 已执行一次隔离恢复演练，或明确标记自动备份为上线阻塞项。

## 10. 当前需要后续完成的事项

- 自动化 PostgreSQL PITR、R2 版本副本和异地加密备份。
- 在腾讯 IM/RoomKit 控制台轮换历史上曾进入源码的旧密钥，并净化 Git 历史；运行时代码已经只从 Docker Secret 读取。
- 定期恢复演练及备份失败告警。
- Cloudflare 网段自动核对和防火墙规则更新。
- 用户导出、删除、停用或注销的产品语义和数据处理策略。
- 超过 100 用户或持续高并发后，将 PostgreSQL 与应用拆到不同节点，并重新评估连接池、对象流量和 RQ Worker 数量。

在这些事项完成前，本方案适合当前小规模受控测试；不能把免费额度、单机磁盘或 Swap 当作生产 SLA。

## 11. 协议侧 Secret 迁移说明

生产容器不会再从源码读取腾讯 IM 或 RoomKit 密钥，启动前必须准备以下 Docker Secret：

- `docker/secrets/txim_secret_key`
- `docker/secrets/roomkit_business_token`

`docker/init-secrets.sh` 会交互式读取这两项，并分别映射为 `BBW_TXIM_SECRET_KEY_FILE`、`BBW_ROOMKIT_BUSINESS_TOKEN_FILE`。非交互执行时，先通过进程环境提供 `TXIM_SECRET_KEY`、`ROOMKIT_BUSINESS_TOKEN`；不要把值写入 `.env`。RoomKit/Rong 的公开 App Key 不是认证 Secret，仍可作为客户端集成标识保留在代码中。

旧源码、分析文档、工具文件和 Git 历史曾包含协议密钥，因此旧值应视为已经暴露。当前没有相应上游控制台权限时，可以先完成 Secret 化以避免继续进入镜像和运行配置，但“轮换旧值、清理历史、验证新值”仍是正式开放前的阻塞项。`tools/bbw_client.py`、早期静态分析文档以及本地旧 `__pycache__` 不进入镜像；对外分发源码包前仍应另行清理。

媒体归档主机由 `MEDIA_ALLOWED_HOSTS` 配置，默认只允许官方 OSS 和腾讯云后缀。上线后应根据实际抓到的媒体域名继续收紧，禁止配置为任意主机通配符，以免破坏 SSRF 防护。

## 12. R2 浏览器访问策略

Bucket 必须保持私有。用户归档对象只签发最长 5 分钟的 GET 地址；动态兼容视频因最长可播放 10 分钟，签名最长 15 分钟。Web-native 上传还会签发只允许写入随机 staging key 的短时 PUT，应用完成接口复验后才转为可用 asset。R2 CORS 必须只允许正式 Web Origin，并覆盖读取与这条受控直传链路：

- Allowed Origins：只填写正式站点 `https://你的域名`。
- Allowed Methods：`PUT`、`GET`、`HEAD`。
- Allowed Headers：`Range`、`Content-Type`、`Cache-Control`、`x-amz-meta-*`。
- Expose Headers：`ETag`、`Content-Length`、`Content-Range`、`Accept-Ranges`。
- Max Age：不超过 300 秒。

不要允许任意 Origin，不要开放浏览器 `DELETE`，也不要启用 R2.dev 公共地址。允许 `PUT` 不等于公开写入：浏览器仍必须持有服务端为本人、精确对象 key、精确 Content-Type/Cache-Control/metadata 签发的短时 URL。更换 Bucket 前必须迁移旧对象和数据库元数据；清理任务会安全拒绝跨 Bucket 删除，避免误删其他存储空间。

## 13. 已明确暂缓或受外部条件限制的事项

- 自动 PostgreSQL PITR、R2 版本副本、异地加密备份和定期恢复演练：按当前决定暂缓；本文只保留手工备份基线。
- 用户自助注销/删除：本阶段不实现，退出仅撤销会话，历史业务数据继续按既定保留策略保存。
- 腾讯 IM 控制台回调：当前无控制台权限，采用浏览器实时上报加 5/60 分钟主动对账，无法保证恢复上游接口从未返回的数据。
- 协议密钥轮换和 Git 历史净化：运行时已经 Secret 化，旧值仍必须在取得上游权限后轮换；对外分发源码前还要清理历史分析产物。
- 本地 UserSig 与腾讯 REST 备用通道：当前为无控制台条件下保留可用性的兼容路径，密钥只在服务端 Secret 中；待服务端签名接口和回调稳定后应通过配置关闭，并复测消息发送、撤回和降级提示。
- 当前环境没有真实 PostgreSQL、Redis、R2、Cloudflare 与上游账号，已完成静态检查和本地合同测试，但正式开放前仍必须在隔离服务器做端到端联调与恢复演练。
- 管理端列表仍使用有上限的 OFFSET 分页，当前限制每页最多 50 条、页码最多 1000；在约 100 个用户的规模内可接受，数据显著增长后应改为游标分页。
- 管理概览使用数据库精确计数，当前低频管理访问可接受；数据量增长后应增加短时缓存或预聚合，不能通过提高管理 API 限流来硬扛。
- 管理员停用用户可以撤销本站 Web Session 和停止同步，但在没有腾讯控制台服务端能力时，不能立即吊销浏览器此前获得的上游 TIM 会话；客户端会在本站 API 失效后清理本地状态。
- 管理员普通登录按已确认方案不强制 TOTP；明文凭据和原始响应内容必须完成密码加 TOTP 的 15 分钟敏感解锁。若未来风险模型提高，可再把 TOTP 提升为每次管理登录必需。
- 当前没有在线 TOTP 恢复码或“仅凭密码重置”能力，避免管理员密码单点泄露后绕过第二因素。首次绑定时必须把手动输入密钥保存到独立安全介质；如果当前验证器和备份密钥同时丢失，只能在停机维护窗口进行离线受控恢复，自动化恢复工具留待后续实现。
- 管理员密码同样没有网页找回入口；遗失后需要停机、备份数据库并执行单独审计的离线重置流程。不要把初始管理员 Secret 当作现有账号的找回密码，它只在空数据库 bootstrap 时生效。
- 凭据主密钥自动轮换和批量重加密暂未实现；当前版本化 keyring 只负责安全读取已有旧版本密文，禁止直接覆盖主密钥或复用版本号。
- Python 基础镜像、PostgreSQL/Redis/Caddy 标签和 Python 依赖目前使用受限版本范围而非已验证 digest/哈希锁。首次真实联调通过后，应记录 `docker image inspect` 得到的镜像 digest，并把依赖解析结果固化到受审查的锁文件；在此之前不能把一次成功构建视为可永久复现。
