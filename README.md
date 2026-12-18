# Service

基于 **FastAPI + PostgreSQL + Redis** 的英语学习服务后端，提供用户认证、腾讯云口语评测、大模型点评、英语句子生成与知识库检索、Fish Audio 文字转语音，以及带任务判断的场景自由对话能力。

项目同时内置了一个浏览器功能测试台 `/test`，可以直接操作各项业务流程，而不需要手写 HTTP 请求。

## 功能特性

- **用户与认证**
  - 任意邮箱注册，服务端通过 QQ 邮箱 SMTP 发送 6 位验证码
  - 验证码 10 分钟有效、60 秒发送冷却、一次性使用
  - 邮箱密码登录，密码使用 Argon2 哈希存储
  - JWT `access_token` + `refresh_token`，支持 refresh token 刷新与轮换
- **语音评测**
  - 对接腾讯云智聆口语评测新版接口
  - 支持 pcm / wav / mp3 / speex
  - 支持 9 种评测模式（0-8），根据模式返回不同评测结构
- **大模型点评**
  - 基于语音评测结果生成中文整体点评、纠错建议和练习建议
  - 支持普通 JSON 与 SSE 流式输出
  - 兼容 OpenAI 接口，默认配置 SiliconFlow
- **英语句子生成**
  - 按主题、难度（`low` / `medium` / `high`）、数量生成英文句子和中文翻译
  - 句子直接包含 Fish Audio S3 Pro 语音标注（情绪、语速、停顿、重音等）
  - 低/中/高三档分别约束词数、句式、词汇、情感和标注数量
  - 使用 RD 随机引导、显式多样性约束、Verbalized Sampling、解码参数控制
  - 使用 SHA256 精确哈希 + embedding 余弦距离 + PostgreSQL advisory lock 去重并写入知识库
- **知识库检索**
  - 不调用对话生成模型，直接按主题、难度过滤返回已有句子
  - 不传 `query` 时随机返回；传入 `query` 时仅调用 embedding 做向量近邻排序
  - 作为句子生成的快速/兜底接口
- **文字转语音**
  - 对接 Fish Audio，默认模型 `s3-pro-free`
  - 支持 mp3 / wav / pcm / opus、语速、音量、参考音色
  - 支持非流式和 chunked 流式音频返回
- **场景自由对话**
  - 8 个预设场景，每个场景包含背景、AI/用户角色、任务和完成标准
  - AI 以角色身份进行多轮英文对话，保留上下文
  - 每轮对话后判断任务是否完成，返回进度、缺失项和提示
  - 对话消息保存到 Redis，24 小时滑动过期，不写入 PostgreSQL
- **文档与测试页**
  - Swagger UI：`/docs`
  - ReDoc：`/redoc`
  - 静态 API 文档：[docs/API.md](docs/API.md)
  - OpenAPI 导出：[docs/openapi.json](docs/openapi.json)
  - 功能测试台：`/test`（根路径 `/` 自动跳转）

## 技术栈

- Python 3.14 + uv
- FastAPI、Pydantic v2、Uvicorn
- PostgreSQL 16 + psycopg 3
- pgvector（未安装时自动回退为 `DOUBLE PRECISION[]` 存储 embedding）
- Redis（异步客户端）
- PyJWT、Argon2（`pwdlib[argon2]`）
- OpenAI Python SDK、httpx、websockets
- 外部服务：QQ 邮箱 SMTP、腾讯云 SOE、OpenAI 兼容大模型/Embedding、Fish Audio

## 项目结构

```text
Service/
├── docs/
│   ├── API.md                 # 完整 API 文档
│   └── openapi.json           # 静态 OpenAPI 描述
├── src/service/
│   ├── api/
│   │   ├── deps.py            # JWT 鉴权依赖
│   │   └── routes/            # auth/users/health/speech/feedback/sentences/tts/conversation
│   ├── core/
│   │   ├── config.py          # 环境变量配置
│   │   ├── security.py        # JWT、密码哈希、验证码哈希
│   │   ├── mailer.py          # QQ 邮箱 SMTP 发信
│   │   ├── soe_client.py      # 腾讯云语音评测客户端
│   │   ├── llm.py             # OpenAI 兼容大模型/Embedding 客户端
│   │   ├── redis.py           # Redis 异步客户端
│   │   └── scenarios.py       # 预设对话场景
│   ├── db/
│   │   └── connection.py      # 数据库连接、建表与 pgvector 初始化
│   ├── repositories/          # 数据访问层
│   ├── schemas/               # Pydantic 请求/响应模型
│   ├── services/              # 业务逻辑层
│   ├── static/                # 功能测试台前端静态文件
│   ├── app.py                 # FastAPI 应用入口
│   └── __init__.py            # `service` 启动命令入口
├── .env.example               # 带中文注释的环境变量示例
├── .gitignore
├── LICENSE                    # MIT License
├── pyproject.toml
└── README.md
```

## 快速开始

### 环境要求

- Python >= 3.14
- [uv](https://docs.astral.sh/uv/)
- PostgreSQL（推荐 16，建议安装 pgvector 扩展）
- Redis
- 外部服务账号/Key：QQ 邮箱 SMTP、腾讯云 SOE、OpenAI 兼容大模型、Fish Audio

### 安装与配置

```bash
git clone <repository-url>
cd Service

# 安装依赖
uv sync

# 复制环境变量模板
cp .env.example .env
```

编辑 `.env`，按类别填写实际配置。**不要提交 `.env`**。

常用配置分组：

| 分组 | 关键变量 | 说明 |
|---|---|---|
| 数据库 | `DATABASE_URL` | PostgreSQL 连接地址 |
| JWT | `JWT_SECRET_KEY`、`JWT_ALGORITHM`、`ACCESS_TOKEN_EXPIRE_MINUTES`、`REFRESH_TOKEN_EXPIRE_DAYS` | Token 签名与有效期 |
| 邮件 | `SMTP_USERNAME`、`SMTP_PASSWORD`（QQ 邮箱授权码） | 注册验证码发信 |
| 腾讯云 SOE | `SOE_APP_ID`、`SOE_SECRET_ID`、`SOE_SECRET_KEY` | 口语评测 |
| 大模型 | `LLM_BASE_URL`、`LLM_API_KEY`、`LLM_MODEL` | OpenAI 兼容对话模型 |
| 句子生成 | `LLM_SENTENCE_*`、`LLM_EMBEDDING_MODEL`、`DEDUP_THRESHOLD` | 生成参数、embedding 与去重 |
| Fish Audio | `FISH_API_KEY`、`FISH_TTS_MODEL`、`FISH_REFERENCE_ID` | 文字转语音 |
| Redis | `REDIS_HOST`、`REDIS_PORT`、`REDIS_DB`、`REDIS_PASSWORD`、`CONVERSATION_TTL_HOURS` | 自由对话缓存，默认 24 小时滑动过期 |
| 自由对话 | `LLM_CHAT_TEMPERATURE`、`LLM_CHAT_MAX_TOKENS`、`LLM_CHAT_TIMEOUT_SECONDS`、`LLM_CHAT_MAX_CONTEXT_MESSAGES` | 角色回复与任务判断参数 |

完整的变量说明见 [.env.example](.env.example) 和 [docs/API.md](docs/API.md)。

### 启动服务

```bash
uv run service
```

或者带自动重载：

```bash
uv run uvicorn service.app:app --host 0.0.0.0 --port 8000 --reload
```

启动时会自动执行数据库初始化（建表、索引、pgvector 检查与回退）。

### 查看测试页面与文档

服务启动后访问：

- 功能测试台：`http://127.0.0.1:8000/test`
- Swagger UI：`http://127.0.0.1:8000/docs`
- ReDoc：`http://127.0.0.1:8000/redoc`
- 静态 API 文档：[docs/API.md](docs/API.md)

测试台会直接调用真实服务：

- “发送验证码”会真实发送邮件
- 语音评测、点评、句子生成、TTS、自由对话会调用对应外部服务
- 登录 Token 保存在浏览器 `localStorage`

## 主要接口

| 模块 | 接口 | 说明 |
|---|---|---|
| 健康检查 | `GET /health` | 检查服务和 PostgreSQL |
| 认证 | `POST /auth/send-code`、`POST /auth/register`、`POST /auth/login`、`POST /auth/refresh` | 验证码、注册、登录、刷新 Token |
| 用户 | `GET /users/me` | 当前用户信息 |
| 语音评测 | `POST /speech/evaluate` | 上传音频进行腾讯云 SOE 评测 |
| 大模型点评 | `POST /speech/feedback`、`POST /speech/feedback/stream` | 结构化点评与 SSE 流式点评 |
| 句子生成 | `POST /sentences/generate` | 按主题、难度、数量生成带标注句子 |
| 知识库检索 | `POST /sentences/retrieve` | 按主题/难度过滤，支持向量语义检索 |
| 文字转语音 | `POST /tts`、`POST /tts/stream` | Fish Audio 非流式与流式 TTS |
| 自由对话 | `GET /conversations/scenarios`、`POST /conversations`、`POST /conversations/{id}/messages` 等 | 场景对话、上下文与任务判断 |

除健康检查、注册和登录相关接口外，业务接口均需要：

```http
Authorization: Bearer <access_token>
```

## 数据库与 Redis 说明

- PostgreSQL 表：
  - `users`：用户
  - `refresh_tokens`：refresh token 哈希与撤销状态
  - `email_verification_codes`：注册验证码哈希、过期时间与使用状态
  - `sentences`：知识库句子、文本哈希、embedding、主题与难度
- 句子 embedding：
  - 检测到 pgvector 时使用 `vector(1024)`，并创建 HNSW 余弦索引
  - 未安装 pgvector 时自动回退为 `DOUBLE PRECISION[]`，在 Python 中计算余弦距离
- 自由对话：
  - 消息保存于 Redis key `conversation:{conversation_id}`，用户索引为 `user_conversations:{user_id}`
  - 每次发送消息刷新 TTL，超过 `CONVERSATION_TTL_HOURS`（默认 24 小时）无活动自动过期
  - 对话消息不写入 PostgreSQL

## 开发说明

- 外部服务密钥只放在 `.env` 中，`.env` 已被 `.gitignore` 忽略
- 生产环境请使用随机且足够长的 `JWT_SECRET_KEY`
- 免费 Fish Audio 档位使用 `s3-pro-free`，生产使用可按需切换为 `s3-pro`
- 句子难度只接受 `low` / `medium` / `high`（兼容中文 低/中/高）
- 句子生成后会自动去重，去重前会剥离 Fish Audio 语音标注
- 高难度句子生成耗时可能接近超时阈值，必要时调大 `LLM_SENTENCE_TIMEOUT_SECONDS`

## License

本项目采用 [MIT License](LICENSE)。
