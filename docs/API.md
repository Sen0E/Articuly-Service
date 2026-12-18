# Service API 文档

- 版本：`0.1.0`
- 基础地址：`http://127.0.0.1:8000`（部署后替换为实际域名）
- 在线文档：
  - Swagger UI：`/docs`
  - ReDoc：`/redoc`
  - OpenAPI JSON：`/openapi.json`（静态导出见 [openapi.json](./openapi.json)）
  - 功能测试台：`/test`（浏览器中直接操作登录、语音评测、点评、句子、TTS 和自由对话）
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

| 状态码 | 含义                               |
| ------ | ---------------------------------- |
| 200    | 请求成功                           |
| 201    | 创建成功                           |
| 202    | 已接受（验证码已发送）             |
| 400    | 验证码错误或已过期                 |
| 401    | 未认证或 token 无效/过期           |
| 409    | 邮箱已注册                         |
| 422    | 请求参数校验失败                   |
| 429    | 请求过于频繁                       |
| 503    | 服务不可用（数据库或邮件发送失败） |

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

| 状态码 | 说明                     |
| ------ | ------------------------ |
| 409    | 该邮箱已注册             |
| 422    | 邮箱格式错误             |
| 429    | 发送过于频繁，请稍后再试 |
| 503    | 验证码邮件发送失败       |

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

| 状态码 | 说明               |
| ------ | ------------------ |
| 400    | 验证码错误或已过期 |
| 409    | 该邮箱已注册       |
| 422    | 请求参数校验失败   |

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

| 状态码 | 说明             |
| ------ | ---------------- |
| 401    | 邮箱或密码错误   |
| 422    | 请求参数校验失败 |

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

| 状态码 | 说明                               |
| ------ | ---------------------------------- |
| 401    | refresh_token 无效、已失效或已过期 |
| 422    | 请求参数校验失败                   |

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

| 状态码 | 说明                                     |
| ------ | ---------------------------------------- |
| 401    | 未提供 token 或 access_token 无效/已过期 |

---

## 7. 语音评测

`POST /speech/evaluate`

上传音频文件并传入参考文本，服务端调用腾讯云智聆口语评测（新版）返回评测结果。需要 JWT 鉴权。

请求头：

```
Authorization: Bearer <access_token>
Content-Type: multipart/form-data
```

表单参数：

| 参数               | 类型   | 必填 | 说明                                                                                                                                                                       |
| ------------------ | ------ | ---- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| audio              | file   | 是   | 音频文件，支持 pcm/wav/mp3/speex，不超过 10MB，音频要求 16000Hz、16bit、单声道                                                                                             |
| ref_text           | string | 否   | 被评估的参考文本，仅支持中文和英文；除自由说模式（eval_mode=3）外必填。多分支/多组文本用 `\|` 分隔                                                                        |
| keyword            | string | 否   | 主题词和关键词，仅在段落模式（eval_mode=2）和情景评测模式（eval_mode=5）生效；多个主题词用 `\|` 分隔，主题词组用 `#` 分隔，负向主题词使用 `{::cmd{F_UKEY=true}}` 前缀 |
| text_mode          | int    | 否   | 输入文本模式：`0` 普通文本（默认），`1` 音素结构文本                                                                                                                   |
| server_engine_type | string | 否   | 模型引擎：`16k_zh`（默认，中文）、`16k_en`（英文）                                                                                                                     |
| eval_mode          | int    | 否   | 评测模式，默认 `1`；见下方模式表                                                                                                                                         |
| score_coeff        | float  | 否   | 评价苛刻指数 `1.0-4.0`，默认 `1.0`                                                                                                                                     |
| voice_format       | int    | 否   | 语音编码：0 pcm、1 wav、2 mp3、4 speex；不传则按文件名后缀推断，无法推断按 pcm                                                                                             |

评测模式（`eval_mode`）：

| 值 | 模式         | 说明 / 文本与时长限制                                               |
| -- | ------------ | ------------------------------------------------------------------- |
| 0  | 单词/单字    | 英文文本=1 个单词，中文文本=1 个汉字；音频≤60 秒                   |
| 1  | 句子         | 英文≤30 个单词，中文≤30 个汉字；音频≤60 秒                       |
| 2  | 段落         | 英文≤120 个单词，中文≤120 个汉字；音频≤300 秒；支持 `keyword`  |
| 3  | 自由说       | 不需要 `ref_text`；音频≤300 秒                                   |
| 4  | 单词音素纠错 | 文本=1 个单词；音频≤60 秒                                          |
| 5  | 情景评测     | 每个分支≤30 个单词/汉字；音频≤60 秒；支持 `keyword`、多分支文本 |
| 6  | 句子多分支   | 每个分支≤30 个单词/汉字；音频≤60 秒；多分支文本用 `\|` 分隔      |
| 7  | 单词实时     | 每个分支 1 个单词/汉字；音频≤60 秒；多分支文本用 `\|` 分隔        |
| 8  | 拼音评测     | 中文拼音，数字标调（如 `ni3 hao3`）；音频≤60 秒                  |

> 不同评测模式支持的引擎与参数能力以腾讯云文档为准，模式不匹配时腾讯云会返回对应错误码，本接口会以 502 透传错误信息。

请求示例：

```bash
# 句子模式
curl -X POST "$BASE/speech/evaluate" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -F "audio=@hello.wav" \
  -F "ref_text=hello" \
  -F "server_engine_type=16k_en" \
  -F "eval_mode=1"

# 情景评测模式（多分支 + 主题词）
curl -X POST "$BASE/speech/evaluate" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -F "audio=@sentence.wav" \
  -F "ref_text=i go to school by bus. | i go to school by train." \
  -F "keyword=bus |{::cmd{F_UKEY=true}}train" \
  -F "server_engine_type=16k_en" \
  -F "eval_mode=5"

# 自由说模式（不需要 ref_text）
curl -X POST "$BASE/speech/evaluate" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -F "audio=@speech.wav" \
  -F "eval_mode=3"
```

响应 `200`：

```json
{
  "voice_id": "4b6016cd-c669-44ce-aac9-cb7055943935",
  "result": {
    "SuggestedScore": 98.91950988769531,
    "PronAccuracy": 98.91950988769531,
    "PronFluency": 0.9318865537643433,
    "PronCompletion": 1,
    "Words": [
      {
        "MemBeginTime": 180,
        "MemEndTime": 890,
        "PronAccuracy": 98.91950988769531,
        "PronFluency": 0.9318865537643433,
        "ReferenceWord": "hello_0",
        "Word": "hello",
        "MatchTag": 0,
        "KeywordTag": 0,
        "PhoneInfos": [
          {
            "MemBeginTime": 180,
            "MemEndTime": 300,
            "PronAccuracy": 98.70289611816406,
            "DetectedStress": false,
            "Phone": "hh",
            "ReferencePhone": "",
            "ReferenceLetter": "",
            "Stress": false,
            "MatchTag": 0
          }
        ],
        "Tone": {
          "Valid": false,
          "RefTone": -1,
          "HypothesisTone": -1
        }
      }
    ],
    "SentenceId": -1,
    "RefTextId": -1,
    "KeyWordHits": null,
    "UnKeyWordHits": null
  }
}
```

响应字段说明（参考腾讯云文档“返回结果说明/评测维度”）：

| 字段                                                | 类型                       | 说明                                                                                                                                                                                                                                                                            |
| --------------------------------------------------- | -------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| voice_id                                            | string                     | 本次评测的音频流唯一标识                                                                                                                                                                                                                                                        |
| result.SuggestedScore                               | float                      | 建议评分。常规模式为百分制 [0,100]；单词纠错模式（eval_mode=4）为 0-1 一分制。句子/段落/句子多分支模式为 `PronAccuracy × PronCompletion × (2 - PronCompletion)`；单词/单词纠错/拼音模式取 `PronAccuracy`；单词实时模式取中间结果精准度；自由说/情景模式可能需要进一步计算 |
| result.PronAccuracy                                 | float                      | 整体发音精准度。单词纠错模式（eval_mode=4）为 0-1 一分制，其余模式一般为 [0,100]                                                                                                                                                                                                |
| result.PronFluency                                  | float                      | 整体发音流利度，范围 [0,1]                                                                                                                                                                                                                                                      |
| result.PronCompletion                               | float                      | 整体完整度，范围 [0,1]；自由说模式为 -1；情景评测模式表示切题度，-1 表示有主题词未命中，1 表示全部命中                                                                                                                                                                          |
| result.Words                                        | array                      | 单词级评测结果，各模式返回内容不同                                                                                                                                                                                                                                              |
| result.Words[].MemBeginTime / MemEndTime            | int                        | 单词开始/结束时间（毫秒）；自由说模式为 -1                                                                                                                                                                                                                                      |
| result.Words[].PronAccuracy                         | float                      | 单词精准度，百分制 [0,100]（单词纠错模式仍为百分制）                                                                                                                                                                                                                            |
| result.Words[].PronFluency                          | float                      | 单词流利度，范围 [0,1]                                                                                                                                                                                                                                                          |
| result.Words[].ReferenceWord                        | string                     | 参考文本中的原始词；自由说、中文模式、单词纠错等模式可能为空                                                                                                                                                                                                                    |
| result.Words[].Word                                 | string                     | 评测得到的词（开启标点功能后，标点符号也在此字段返回）                                                                                                                                                                                                                          |
| result.Words[].MatchTag                             | int                        | 匹配情况：0 匹配单词、1 新增单词、2 缺少单词、3 错读的词、4 未录入单词；自由说开启 `F_PUNC` 时标点符号为 5                                                                                                                                                                    |
| result.Words[].KeywordTag                           | int                        | 主题词命中标志：0 未命中、1 命中                                                                                                                                                                                                                                                |
| result.Words[].PhoneInfos                           | array                      | 音素级评测结果；部分模式默认返回空数组                                                                                                                                                                                                                                          |
| result.Words[].PhoneInfos[].Phone                   | string                     | 音素                                                                                                                                                                                                                                                                            |
| result.Words[].PhoneInfos[].ReferencePhone          | string                     | 标准发音音素（单词纠错、拼音等模式用于与实际发音对比）                                                                                                                                                                                                                          |
| result.Words[].PhoneInfos[].ReferenceLetter         | string                     | 音素映射的字母（开启音素到字母映射时返回）                                                                                                                                                                                                                                      |
| result.Words[].PhoneInfos[].PronAccuracy            | float                      | 音素精准度；单词纠错模式为 0-1 一分制，其余模式一般为 [0,100]                                                                                                                                                                                                                   |
| result.Words[].PhoneInfos[].Stress / DetectedStress | bool                       | 参考/识别音素是否为重音                                                                                                                                                                                                                                                         |
| result.Words[].PhoneInfos[].MatchTag                | int                        | 音素匹配情况，规则同 MatchTag                                                                                                                                                                                                                                                   |
| result.Words[].Tone                                 | object                     | 声调检测结果，包含 `Valid`、`RefTone`、`HypothesisTone`                                                                                                                                                                                                                   |
| result.SentenceId                                   | int                        | 句子 ID                                                                                                                                                                                                                                                                         |
| result.RefTextId                                    | int                        | 匹配到的候选文本序号（多组文本用 `\|` 分隔时有效，从 0 开始，-1 表示无效）                                                                                                                                                                                                     |
| result.KeyWordHits                                  | array&lt;float&gt; \| null | 正向主题词命中情况，0 未命中、1 命中（段落/情景模式）                                                                                                                                                                                                                           |
| result.UnKeyWordHits                                | array&lt;float&gt; \| null | 负向主题词命中情况，0 未命中、1 命中（段落/情景模式）                                                                                                                                                                                                                           |

不同评测模式的返回差异：

| eval_mode | 模式            | 返回结果特点                                                                                                                                                                                              |
| --------- | --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0 / 1     | 单词/单字、句子 | 百分制；返回 `Words`，通常包含 `PhoneInfos`（音素精准度、匹配情况、重音/声调等）                                                                                                                      |
| 2         | 段落            | 百分制；返回 `Words`，`PhoneInfos` 通常为空数组；支持多组文本（`RefTextId`）和 `KeyWordHits`/`UnKeyWordHits`                                                                                    |
| 3         | 自由说          | `PronCompletion` 为 -1；`Words` 的时间为 -1、`ReferenceWord` 为空、`PhoneInfos` 为空数组；开启 `F_PUNC` 后标点符号的 `MatchTag` 为 5                                                          |
| 4         | 单词纠错        | 顶层 `SuggestedScore`、`PronAccuracy` 以及 `PhoneInfos.PronAccuracy` 为 **0-1 一分制**；`Words.PronAccuracy` 仍为百分制；`PhoneInfos.ReferencePhone`、`DetectedStress`、`Stress` 有值 |
| 5         | 情景评测        | `PronCompletion` 为切题度（-1 或 1）；返回 `KeyWordHits`/`UnKeyWordHits`，`Words[].KeywordTag` 标记主题词命中，`RefTextId` 为匹配到的分支序号                                                   |
| 6         | 句子多分支      | 百分制；`RefTextId` 表示匹配到的候选文本序号；包含 `Words` 及 `PhoneInfos`                                                                                                                          |
| 7         | 单词实时        | 百分制；`SuggestedScore` 取中间结果（SentenceInfo）精准度；返回 `Words` 及 `PhoneInfos`                                                                                                             |
| 8         | 拼音评测        | 百分制；返回 `Words` 及 `PhoneInfos`，可通过 `ReferencePhone` 判断声调是否正确                                                                                                                      |

其他模式的结果示例：

单词纠错模式（eval_mode=4，注意顶层为一分制）：

```json
{
  "voice_id": "f9376259-5e0f-4de9-96f9-681d1634c281",
  "result": {
    "SuggestedScore": 0.9737,
    "PronAccuracy": 0.9737,
    "PronFluency": 0.9605,
    "PronCompletion": 1,
    "Words": [
      {
        "MemBeginTime": 200,
        "MemEndTime": 650,
        "PronAccuracy": 97.3709,
        "PronFluency": 0.9605,
        "ReferenceWord": "",
        "Word": "happy",
        "MatchTag": 0,
        "KeywordTag": 0,
        "PhoneInfos": [
          {
            "MemBeginTime": 200,
            "MemEndTime": 260,
            "PronAccuracy": 0.9146,
            "DetectedStress": true,
            "Phone": "hh",
            "ReferencePhone": "hh",
            "ReferenceLetter": "",
            "Stress": true,
            "MatchTag": 0
          }
        ],
        "Tone": {"Valid": false, "RefTone": -1, "HypothesisTone": -1}
      }
    ],
    "SentenceId": -1,
    "RefTextId": -1,
    "KeyWordHits": null,
    "UnKeyWordHits": null
  }
}
```

情景评测模式（eval_mode=5，带主题词命中）：

```json
{
  "voice_id": "b5f96d4a-0faa-4b71-99ce-74f316730e58",
  "result": {
    "SuggestedScore": 98.9195,
    "PronAccuracy": 98.9195,
    "PronFluency": 0.9319,
    "PronCompletion": 1,
    "Words": [
      {
        "MemBeginTime": 180,
        "MemEndTime": 890,
        "PronAccuracy": 98.9195,
        "PronFluency": 0.9319,
        "ReferenceWord": "hello_0",
        "Word": "hello",
        "MatchTag": 0,
        "KeywordTag": 1,
        "PhoneInfos": [],
        "Tone": {"Valid": false, "RefTone": -1, "HypothesisTone": -1}
      }
    ],
    "SentenceId": -1,
    "RefTextId": 0,
    "KeyWordHits": [1],
    "UnKeyWordHits": null
  }
}
```

自由说模式（eval_mode=3）：

```json
{
  "voice_id": "5061cd85-d3ae-4cfd-8c24-bebf97b1f005",
  "result": {
    "SuggestedScore": 98.9195,
    "PronAccuracy": 98.9195,
    "PronFluency": 0.9319,
    "PronCompletion": -1,
    "Words": [
      {
        "MemBeginTime": -1,
        "MemEndTime": -1,
        "PronAccuracy": 98.9195,
        "PronFluency": 0.9319,
        "ReferenceWord": "",
        "Word": "hello",
        "MatchTag": 0,
        "KeywordTag": 0,
        "PhoneInfos": [],
        "Tone": {"Valid": false, "RefTone": -1, "HypothesisTone": -1}
      }
    ],
    "SentenceId": -1,
    "RefTextId": -1,
    "KeyWordHits": null,
    "UnKeyWordHits": null
  }
}
```

> 完整字段说明见腾讯云文档 [返回结果说明](https://cloud.tencent.com/document/product/1774/107370) 及其子页面；接口会保留腾讯云返回的额外字段。

错误：

| 状态码 | 说明                                             |
| ------ | ------------------------------------------------ |
| 400    | 音频为空或 ref_text 缺失/格式错误                |
| 401    | 未提供 token 或 access_token 无效/已过期         |
| 413    | 音频文件超过 10MB                                |
| 502    | 腾讯云语音评测服务调用失败（返回腾讯云错误信息） |
| 503    | 语音评测服务未配置                               |

服务端需配置环境变量：`SOE_APP_ID`、`SOE_SECRET_ID`、`SOE_SECRET_KEY`（腾讯云智聆口语评测新版控制台获取）。

---

## 8. 大模型点评与纠错建议

根据 `POST /speech/evaluate` 返回的评测结果，调用 OpenAI 兼容接口（默认 SiliconFlow）生成中文点评、纠错建议和练习建议。两个接口都需要 JWT 鉴权。

请求体：

| 参数               | 类型   | 必填 | 说明                                                                                |
| ------------------ | ------ | ---- | ----------------------------------------------------------------------------------- |
| result             | object | 是   | `/speech/evaluate` 返回的 `result` 对象，结构与语音评测响应中的 `result` 一致 |
| ref_text           | string | 否   | 参考文本，建议传入以提高点评准确性                                                  |
| eval_mode          | int    | 否   | 评测模式，默认 `1`（句子），取值同语音评测                                        |
| server_engine_type | string | 否   | 模型引擎，`16k_zh`（默认）或 `16k_en`                                           |

### 8.1 非流式生成

`POST /speech/feedback`

请求示例：

```bash
curl -X POST "$BASE/speech/feedback" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{
    "ref_text": "hello",
    "eval_mode": 1,
    "server_engine_type": "16k_en",
    "result": {
      "SuggestedScore": 98.9,
      "PronAccuracy": 98.9,
      "PronFluency": 0.93,
      "PronCompletion": 1,
      "Words": [
        {"Word": "hello", "ReferenceWord": "hello_0", "PronAccuracy": 98.9, "PronFluency": 0.93, "MatchTag": 0}
      ]
    }
  }'
```

响应 `200`：

```json
{
  "comment": "整体发音清晰，单词 hello 的发音很准确。",
  "corrections": [
    {
      "word": "hello",
      "issue": "尾音略微偏短",
      "suggestion": "适当延长尾音，让发音更完整"
    }
  ],
  "suggestions": ["可以尝试在句子中练习 hello 的连读"]
}
```

错误：

| 状态码 | 说明                                     |
| ------ | ---------------------------------------- |
| 401    | 未提供 token 或 access_token 无效/已过期 |
| 422    | 请求参数校验失败                         |
| 502    | 大模型服务调用失败或返回内容格式异常     |
| 503    | 大模型服务未配置                         |

### 8.2 流式生成（SSE）

`POST /speech/feedback/stream`

请求体与非流式接口相同，响应类型为 `text/event-stream`：

```
data: {"content": "## 整体点评\n"}

data: {"content": "发音清晰。\n"}

data: {"reasoning_content": "思考内容增量"}

data: [DONE]
```

- `content`：模型正式回复的增量文本
- `reasoning_content`：开启思考模式时返回的思考内容增量
- 结束时返回 `data: [DONE]`；流中发生错误时返回 `data: {"error": "..."}`

请求示例：

```bash
curl -N -X POST "$BASE/speech/feedback/stream" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"ref_text":"hello","eval_mode":1,"server_engine_type":"16k_en","result":{"SuggestedScore":98.9,"Words":[]}}'
```

服务端环境变量配置：

| 变量                | 默认值                            | 说明                                             |
| ------------------- | --------------------------------- | ------------------------------------------------ |
| LLM_BASE_URL        | `https://api.siliconflow.cn/v1` | OpenAI 兼容接口地址                              |
| LLM_API_KEY         | 空                                | 大模型 API Key（也兼容 `SILICONFLOW_API_KEY`） |
| LLM_MODEL           | `deepseek-ai/DeepSeek-V3.2`     | 模型名称                                         |
| LLM_TEMPERATURE     | `0.7`                           | 生成温度                                         |
| LLM_MAX_TOKENS      | `1024`                          | 最大输出 token 数                                |
| LLM_TIMEOUT_SECONDS | `60`                            | 请求超时（秒）                                   |
| LLM_ENABLE_THINKING | `false`                         | 是否开启推理模型思考模式                         |
| LLM_THINKING_BUDGET | `1024`                          | 思考阶段最大 token 数                            |

---

## 9. 生成英语学习句子

`POST /sentences/generate`

根据主题、难度和数量调用大模型生成英语句子及中文翻译，用于业务中的随机句子功能。生成的英文句子会直接包含 Fish Audio S3 Pro 官方支持的语音标注，标注可出现在句首或句子内部任意位置：方括号方向标记（如 `[happy]`、`[whispering]`、`[break]`、`[long-break]`、`[emphasis]` 等，也支持 `[slightly sad]` 这类自然语言描述），以及成对作用域标签（`<whisper>`、`<emphasis>`、`<soft>`、`<fast>`、`<slow>`、`<stress>`、`<forceful>`）；可直接传给 `/tts` 或 `/tts/stream` 接口。需要 JWT 鉴权。

请求体：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| topic | string | 是 | 主题或场景，如 `airport check-in`、`cooking`、`校园生活` |
| difficulty | string | 否 | 难度，默认 `low`；仅支持 `low`（低）、`medium`（中）、`high`（高），也兼容中文 `低`、`中`、`高` |
| count | int | 否 | 生成数量，默认 `5`，范围 1-10 |

请求示例：

```bash
curl -X POST "$BASE/sentences/generate" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"topic":"airport check-in","difficulty":"low","count":3}'
```

难度标准：

| 维度 | low（低） | medium（中） | high（高） |
|---|---|---|---|
| 句子长度 | 4-8 个英文单词（不含标注） | 9-16 个英文单词 | 17-26 个英文单词 |
| 句式结构 | 简单句为主（主谓宾/主系表），不使用复杂从句 | 简单句和并列句为主，可使用 1 个常见从句或介词短语 | 复合句或并列复合句，可包含从句、非谓语结构、插入语等 |
| 词汇难度 | 基础高频词汇（CEFR A1-A2） | 常用进阶词汇（CEFR B1） | 较高级词汇与地道表达（CEFR B2-C1） |
| 情感/语气 | 单一基础情绪/语气，1 个情绪/语气方括号标记 | 1-2 个较细腻的情绪/语气标记 | 1-2 个更有层次的情绪/语气标记，允许句内情绪/语气转折 |
| 语速与停顿 | 语速平稳，1 处简单停顿 `[break]` 或轻量语速标签（`<slow>` / `<fast>` 二选一） | 1-2 处语速或停顿变化，可加 1 处重音标签 `<stress>` / `<emphasis>` | 2-3 处语速变化、停顿和重音设计，节奏层次明显 |
| 标注总数 | 2-3 处 | 3-4 处 | 4-6 处 |

所有难度均要求：每句有语音标注、至少 1 处非句首的句内标注、至少一种语速/停顿/重音变化标注、配对标签成对闭合；服务端会按上述字数和标注数量标准校验候选句子。

响应 `200`：

```json
{
  "topic": "airport check-in",
  "difficulty": "low",
  "sentences": [
    {
      "sentence": "[calm] The luggage <emphasis>is checked</emphasis> [break] by a security officer.",
      "translation": "行李由一名安保人员检查。"
    },
    {
      "sentence": "[in a hurry tone] Show your ticket <fast>to the clerk</fast> [break] <stress>right now</stress>.",
      "translation": "把你的票给工作人员看。"
    }
  ]
}
```

错误：

| 状态码 | 说明 |
|---|---|
| 401 | 未提供 token 或 access_token 无效/已过期 |
| 422 | 请求参数校验失败（如 count 超出 1-10） |
| 502 | 大模型或 embedding 服务调用失败、返回格式异常或数量不足 |
| 503 | 大模型服务未配置 |

**防雷同与去重机制**

- 生成时在提示词开头注入随机的无关领域引导短语（Recoding-Decoding），并为候选句子提供随机联想锚点，打破固定提示词的高概率路径。
- 提示词中加入可检查的多样性约束：任意两句共享实词不超过 2 个、句首结构不同、禁用高频模板等。
- 使用 Verbalized Sampling：让模型返回多于请求数量的候选句子及各自 `probability`，服务端按概率加权采样。
- 解码参数单独配置：`temperature`、`top_p`、`presence_penalty`、`frequency_penalty`。
- 生成的英文句子必须携带 Fish Audio 官方支持的语音标注（方括号方向标记和成对作用域标签均可使用）；标注可出现在句子任意位置，且每句至少包含一处语速/停顿/重音等句内标注；中文翻译不包含标注；
- 生成后去重：去除语音标注后进行文本归一化，计算 SHA256 精确哈希，再通过 embedding 计算余弦距离；在同一事务内使用 `pg_advisory_xact_lock` 按 `topic+difficulty` 串行化“近邻查询 + INSERT”。命中完全重复或语义距离小于阈值时不写入；数量不足时复用已有句子补齐。
- 数据库启用 pgvector 时使用 `VECTOR(维度)` 和 HNSW 索引；未安装 pgvector 时自动回退为 `DOUBLE PRECISION[]` 存储并在事务内计算余弦距离，语义一致。

相关环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| LLM_SENTENCE_TEMPERATURE | `0.9` | 句子生成温度 |
| LLM_SENTENCE_TOP_P | `0.9` | 句子生成 top_p |
| LLM_SENTENCE_PRESENCE_PENALTY | `0.5` | 话题重复惩罚 |
| LLM_SENTENCE_FREQUENCY_PENALTY | `0.5` | 词频重复惩罚 |
| LLM_SENTENCE_MAX_TOKENS | `2048` | 句子生成最大输出 token |
| LLM_SENTENCE_TIMEOUT_SECONDS | `60` | 句子生成请求超时（秒） |
| LLM_EMBEDDING_MODEL | `BAAI/bge-m3` | embedding 模型 |
| LLM_EMBEDDING_DIMENSION | `1024` | embedding 维度，需与模型一致 |
| DEDUP_THRESHOLD | `0.08` | 余弦距离去重阈值，需用自己的语料校准 |

---

## 10. 文字转语音

使用 Fish Audio 将文本转换为语音。两个接口都需要 JWT 鉴权，模型由服务端环境变量 `FISH_TTS_MODEL` 配置（默认 `s3-pro-free`）。`text` 支持 S3 Pro 的语音标注语法，例如 `[happy]`、`[whispering]` 等方括号情绪/语气标记，以及 `<emphasis>...</emphasis>`、`<whisper>...</whisper>` 等配对标签。

### 10.1 非流式合成

`POST /tts`

请求体：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| text | string | 是 | 要合成语音的文本，1-5000 字符 |
| reference_id | string | 否 | 音色模型 ID，不传使用服务端默认音色 |
| format | string | 否 | 输出格式：`mp3`（默认）、`wav`、`pcm`、`opus` |
| speed | float | 否 | 语速倍率 0.5-2.0，默认 1.0 |
| volume | float | 否 | 音量调整（dB），默认 0 |

请求示例：

```bash
curl -X POST "$BASE/tts" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text":"Hello! Welcome to Fish Audio.","format":"mp3"}' \
  --output speech.mp3
```

响应 `200`：对应格式的音频二进制数据，`Content-Type` 为 `audio/mpeg`（mp3）、`audio/wav`、`audio/pcm` 或 `audio/opus`。

### 10.2 流式合成

`POST /tts/stream`

请求体与 `POST /tts` 相同，服务端将 Fish Audio 返回的音频分块直接转发，使用 `Transfer-Encoding: chunked` 流式返回，适合边生成边播放。

```bash
curl -N -X POST "$BASE/tts/stream" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"text":"Hello! Welcome to Fish Audio.","format":"mp3"}' \
  --output speech.mp3
```

错误：

| 状态码 | 说明 |
|---|---|
| 401 | 未提供 token 或 access_token 无效/已过期 |
| 422 | 请求参数校验失败 |
| 502 | Fish Audio 服务调用失败（返回上游错误信息） |
| 503 | 文字转语音服务未配置 |

服务端环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| FISH_API_KEY | 空 | Fish Audio API Key |
| FISH_API_BASE_URL | `https://api.fish.audio` | Fish Audio API 地址 |
| FISH_TTS_MODEL | `s3-pro-free` | TTS 模型 |
| FISH_REFERENCE_ID | `933563129e564b19a115bedd57b7406a` | 默认参考音色 ID |
| FISH_TIMEOUT_SECONDS | `60` | Fish Audio 请求超时（秒） |

---

## 11. 知识库句子检索

`POST /sentences/retrieve`

不调用大模型生成新句子，直接从 PostgreSQL 知识库 `sentences` 表中按主题、难度检索并返回已有句子，可作为句子生成的快速或兜底接口。需要 JWT 鉴权。

请求体：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| topic | string | 否 | 按主题过滤，不传则不过滤 |
| difficulty | string | 否 | 按难度过滤：`low` / `medium` / `high`（兼容 低 / 中 / 高），不传则不过滤 |
| query | string | 否 | 检索文本；不传时随机返回库中句子；传入时用 embedding 计算向量近邻并按余弦距离升序返回（只调用 embedding，不调用对话生成模型） |
| limit | int | 否 | 返回数量，1-20，默认 5 |

请求示例：

```bash
# 按主题 + 难度随机取句子（不调用任何大模型接口）
curl -X POST "$BASE/sentences/retrieve" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"topic":"daily life","difficulty":"low","limit":5}'

# 向量语义检索
curl -X POST "$BASE/sentences/retrieve" \
  -H "Authorization: Bearer $ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"topic":"daily life","difficulty":"low","query":"opening the window","limit":3}'
```

响应 `200`：

```json
{
  "sentences": [
    {
      "id": 31,
      "topic": "daily life",
      "difficulty": "low",
      "sentence": "[excited] <fast>Please open the window</fast> [break] now.",
      "translation": "请现在把窗户打开。",
      "distance": 0.1234
    }
  ]
}
```

- `distance`：与 `query` 的余弦距离，越小越相似；未传 `query` 时为 `null`
- 无匹配数据时返回 `{"sentences": []}`

错误：

| 状态码 | 说明 |
|---|---|
| 401 | 未提供 token 或 access_token 无效/已过期 |
| 422 | 请求参数校验失败 |
| 502 | embedding 服务调用失败（仅传入 query 时） |
| 503 | 大模型服务未配置（仅传入 query 时需要） |

---

## 12. 场景自由对话

自由对话不需要用户自行构造句子，而是选择一个预设场景，由 AI 扮演场景中的角色进行多轮英文对话，并在每轮对话后判断用户是否完成该场景任务。

**存储说明**

- 对话消息保存在 Redis 缓存中，**不写入 PostgreSQL**。
- 对话采用 24 小时滑动过期：每次发送消息都会刷新 Redis key 的过期时间，超过 24 小时无活动后自动清除。
- Redis 与 PostgreSQL 使用同一台服务器，默认端口 6379，无密码；服务重启后对话仍可恢复，也支持多 worker 部署。
- 所有接口都需要 JWT 鉴权。

Redis 相关环境变量：

| 变量 | 默认值 | 说明 |
|---|---|---|
| REDIS_HOST | 8.137.71.244 | Redis 主机 |
| REDIS_PORT | 6379 | Redis 端口 |
| REDIS_DB | 0 | Redis 数据库编号 |
| REDIS_PASSWORD | 空 | Redis 密码，无密码留空 |
| REDIS_SOCKET_TIMEOUT_SECONDS | 5 | Redis 连接/读写超时（秒） |
| CONVERSATION_TTL_HOURS | 24 | 对话滑动过期时间（小时） |

### 12.1 获取预设场景

`GET /conversations/scenarios`

返回每个场景的 `background`（背景）、`ai_role`（AI 角色）、`user_role`（用户角色）、`task`（任务）和 `requirements`（任务完成标准），以及 `opening_message`（AI 开场白）。

```json
{
  "scenarios": [
    {
      "id": "airport_checkin",
      "title": "Airport Check-in",
      "background": "你正在机场准备飞往东京，来到 Sky Airlines 的值机柜台办理手续。",
      "ai_role": "Airline check-in agent",
      "user_role": "Passenger",
      "task": "在值机柜台完成值机，确认行李托运和登机口信息。",
      "requirements": [
        "说明目的地或航班信息",
        "出示护照和机票",
        "确认是否需要托运行李",
        "确认登机口或座位信息"
      ],
      "opening_message": "Good morning! Welcome to Sky Airlines. May I see your passport and ticket, please?"
    }
  ]
}
```

### 12.2 创建对话

`POST /conversations`

请求：

```json
{
  "scenario_id": "airport_checkin"
}
```

响应 `201`：

```json
{
  "conversation_id": "conv_xxx",
  "scenario": {},
  "messages": [
    {
      "role": "assistant",
      "content": "Good morning! Welcome to Sky Airlines. May I see your passport and ticket, please?",
      "created_at": "2026-12-18T16:00:00+00:00"
    }
  ],
  "task": {
    "completed": false,
    "just_completed": false,
    "progress": "对话尚未开始",
    "missing": ["说明目的地或航班信息", "出示护照和机票"],
    "hint": "可以先阅读场景背景和任务要求，然后开始对话。"
  },
  "expires_at": "2026-12-19T16:00:00+00:00"
}
```

### 12.3 发送消息

`POST /conversations/{conversation_id}/messages`

请求：

```json
{
  "content": "Hi! I'm flying to Tokyo today."
}
```

服务端会：

1. 从内存中读取该对话的全部历史消息（受上下文窗口上限约束）；
2. 调用大模型生成符合角色设定的英文回复；
3. 对历史对话和本轮回复做任务完成判断；
4. 把用户消息和 AI 回复追加到内存上下文，并刷新过期时间。

响应 `200`：

```json
{
  "conversation_id": "conv_xxx",
  "reply": {
    "role": "assistant",
    "content": "Great! May I see your passport and ticket, please?",
    "created_at": "2026-12-18T16:01:00+00:00"
  },
  "task": {
    "completed": false,
    "just_completed": false,
    "progress": "用户已说明目的地，但还没有出示证件。",
    "missing": ["出示护照和机票", "确认是否需要托运行李", "确认登机口或座位信息"],
    "hint": "可以回答：Here is my passport and ticket."
  },
  "expires_at": "2026-12-19T16:01:00+00:00"
}
```

任务满足全部 `requirements` 后：

```json
{
  "task": {
    "completed": true,
    "just_completed": true,
    "progress": "已完成值机，确认了托运行李和登机口信息。",
    "missing": [],
    "hint": "任务已完成！你可以继续用英语练习，或结束本次对话。"
  }
}
```

说明：
- `just_completed` 只在任务从“未完成”变为“已完成”的那一轮为 `true`
- 任务完成后 `completed` 保持为 `true`，后续继续聊天时不再重复做完成判断
- 任务判断严格依据用户在对话中实际提供的信息，不会仅因用户声称“完成了”就判定完成

### 12.4 获取对话详情

`GET /conversations/{conversation_id}`

返回场景信息、全部历史消息、任务状态、创建时间、最后活动时间和过期时间，用于客户端刷新或重新进入对话时恢复上下文。

### 12.5 对话列表

`GET /conversations`

返回当前用户未过期的对话列表，按最后活动时间倒序。

### 12.6 结束对话

`DELETE /conversations/{conversation_id}`

主动结束并删除内存中的对话，返回 `204`。

### 12.7 错误

| 状态码 | 说明 |
|---|---|
| 401 | 未提供 token 或 access_token 无效/已过期 |
| 404 | 场景不存在，或对话不存在、已过期、不属于当前用户 |
| 422 | 请求参数校验失败 |
| 502 | 大模型角色回复或任务判断调用失败、返回格式异常 |
| 503 | 大模型服务未配置，或 Redis 会话存储不可用 |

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
