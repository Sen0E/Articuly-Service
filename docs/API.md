# Service API 文档

- 版本：`0.1.0`
- 基础地址：`http://127.0.0.1:8000`（部署后替换为实际域名）
- 在线文档：
  - Swagger UI：`/docs`
  - ReDoc：`/redoc`
  - OpenAPI JSON：`/openapi.json`（静态导出见 [openapi.json](./openapi.json)）
- 数据格式：除特别说明外，请求与响应均为 `application/json`

## 鉴权说明

登录或刷新成功后返回：

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

- `access_token`：访问受保护接口时放在请求头：`Authorization: Bearer <access_token>`，默认有效期 30 分钟。
- `refresh_token`：用于调用 `POST /auth/refresh` 获取新的 token 对，默认有效期 30 天。
- 刷新后旧的 `refresh_token` 立即失效，需要保存新返回的 `refresh_token`。
- `access_token` 与 `refresh_token` 不能混用。

## 通用错误格式

```json
{
  "detail": "错误说明"
}
```

字段校验失败（HTTP 422）时 `detail` 为错误详情数组。

| 状态码 | 含义 |
|---|---|
| 200 | 请求成功 |
| 201 | 创建成功 |
| 202 | 已接受（验证码已发送） |
| 400 | 验证码错误或已过期 |
| 401 | 未认证或 token 无效/过期 |
| 409 | 邮箱已注册 |
| 422 | 请求参数校验失败 |
| 429 | 请求过于频繁 |
| 503 | 服务不可用（数据库或邮件发送失败） |

---

## 1. 健康检查

`GET /health`

检查服务与 PostgreSQL 连接是否正常。

响应 `200`：

```json
{
  "status": "ok",
  "database": "connected"
}
```

响应 `503`：

```json
{
  "detail": "database unavailable"
}
```

---

## 2. 发送注册验证码

`POST /auth/send-code`

向任意邮箱发送 6 位注册验证码，验证码 10 分钟内有效；同一邮箱 60 秒内不能重复发送。重复发送时旧验证码失效。

请求体：

```json
{
  "email": "user@example.com"
}
```

响应 `202`：

```json
{
  "message": "验证码已发送",
  "expires_in": 600
}
```

错误：

| 状态码 | 说明 |
|---|---|
| 409 | 该邮箱已注册 |
| 422 | 邮箱格式错误 |
| 429 | 发送过于频繁，请稍后再试 |
| 503 | 验证码邮件发送失败 |

---

## 3. 邮箱注册

`POST /auth/register`

校验邮箱验证码后创建用户。用户可使用任意邮箱注册，邮箱统一转为小写；验证码使用后立即失效。

请求体：

```json
{
  "email": "user@example.com",
  "password": "password123",
  "code": "123456"
}
```

约束：

- `email`：合法邮箱地址
- `password`：8-128 位
- `code`：6 位数字验证码

响应 `201`：

```json
{
  "id": 1,
  "email": "user@example.com",
  "created_at": "2026-12-18T13:36:03.471862+08:00"
}
```

错误：

| 状态码 | 说明 |
|---|---|
| 400 | 验证码错误或已过期 |
| 409 | 该邮箱已注册 |
| 422 | 请求参数校验失败 |

---

## 4. 邮箱密码登录

`POST /auth/login`

请求体：

```json
{
  "email": "user@example.com",
  "password": "password123"
}
```

响应 `200`：

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

错误：

| 状态码 | 说明 |
|---|---|
| 401 | 邮箱或密码错误 |
| 422 | 请求参数校验失败 |

---

## 5. 刷新 Token

`POST /auth/refresh`

使用 `refresh_token` 换取新的 token 对，旧 `refresh_token` 立即失效。

请求体：

```json
{
  "refresh_token": "eyJhbGciOiJIUzI1NiIs..."
}
```

响应 `200`：

```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIs...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIs...",
  "token_type": "bearer",
  "expires_in": 1800
}
```

错误：

| 状态码 | 说明 |
|---|---|
| 401 | refresh_token 无效、已失效或已过期 |
| 422 | 请求参数校验失败 |

---

## 6. 获取当前用户信息

`GET /users/me`

请求头：

```
Authorization: Bearer <access_token>
```

响应 `200`：

```json
{
  "id": 1,
  "email": "user@example.com",
  "created_at": "2026-12-18T13:36:03.471862+08:00"
}
```

错误：

| 状态码 | 说明 |
|---|---|
| 401 | 未提供 token 或 access_token 无效/已过期 |

---

## 典型调用流程

```bash
BASE=http://127.0.0.1:8000
EMAIL=user@example.com
PASSWORD=password123

# 1. 发送验证码
curl -X POST "$BASE/auth/send-code" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\"}"

# 2. 注册（code 为邮箱中收到的验证码）
curl -X POST "$BASE/auth/register" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\",\"code\":\"123456\"}"

# 3. 登录
TOKENS=$(curl -s -X POST "$BASE/auth/login" \
  -H "Content-Type: application/json" \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}")
ACCESS_TOKEN=$(echo "$TOKENS" | python -c "import sys,json;print(json.load(sys.stdin)['access_token'])")
REFRESH_TOKEN=$(echo "$TOKENS" | python -c "import sys,json;print(json.load(sys.stdin)['refresh_token'])")

# 4. 访问受保护接口
curl "$BASE/users/me" -H "Authorization: Bearer $ACCESS_TOKEN"

# 5. 刷新 token
curl -X POST "$BASE/auth/refresh" \
  -H "Content-Type: application/json" \
  -d "{\"refresh_token\":\"$REFRESH_TOKEN\"}"
```
