以下是 DeepSeek API 的完整接口文档，涵盖从快速入门到高级功能的所有内容。文档基于 DeepSeek 官方 API 文档整理，版本 1.0.0。

---

# DeepSeek API 接口文档

## 目录

1. [概述与快速开始](#1-概述与快速开始)
2. [模型与价格](#2-模型与价格)
3. [Token 用量计算](#3-token-用量计算)
4. [限速说明](#4-限速说明)
5. [错误码](#5-错误码)
6. [思考模式](#6-思考模式)
7. [多轮对话](#7-多轮对话)
8. [对话前缀续写](#8-对话前缀续写beta)
9. [FIM 补全](#9-fim-补全beta)
10. [JSON 模式](#10-json-模式)
11. [工具调用](#11-工具调用tool-calls)
12. [上下文硬盘缓存](#12-上下文硬盘缓存)
13. [Anthropic API 兼容](#13-anthropic-api-兼容)
14. [API 参考](#14-api-参考)
    - 14.1 [对话补全 (Chat Completion)](#141-对话补全-chat-completion)
    - 14.2 [FIM 补全 (Completion)](#142-fim-补全-completion-beta)
    - 14.3 [列出模型](#143-列出模型)
15. [附录：常用信息](#15-附录常用信息)

---

## 1. 概述与快速开始

### 1.1 兼容性

DeepSeek API 使用与 **OpenAI / Anthropic 兼容**的 API 格式，您可以使用 OpenAI SDK 或 Anthropic SDK 来访问 DeepSeek API，或使用任何兼容的第三方工具。

### 1.2 基础配置

| 参数 | 值 |
|------|-----|
| **Base URL (OpenAI 格式)** | `https://api.deepseek.com` |
| **Base URL (Anthropic 格式)** | `https://api.deepseek.com/anthropic` |
| **API Key** | 需在 [DeepSeek 平台](https://platform.deepseek.com/api_keys) 申请 |

### 1.3 可用模型

- `deepseek-v4-flash`（轻量快速）
- `deepseek-v4-pro`（旗舰性能）
- `deepseek-chat`（**将于 2026/07/24 弃用**，对应 `deepseek-v4-flash` 的非思考模式）
- `deepseek-reasoner`（**将于 2026/07/24 弃用**，对应 `deepseek-v4-flash` 的思考模式）

> **注意**：`deepseek-chat` 与 `deepseek-reasoner` 将于 2026 年 7 月 24 日弃用，请尽快迁移至新模型名。

### 1.4 快速调用示例

**cURL：**
```bash
curl https://api.deepseek.com/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer ${DEEPSEEK_API_KEY}" \
  -d '{
    "model": "deepseek-v4-pro",
    "messages": [
      {"role": "system", "content": "You are a helpful assistant."},
      {"role": "user", "content": "Hello!"}
    ],
    "thinking": {"type": "enabled"},
    "reasoning_effort": "high",
    "stream": false
  }'
```

**Python：**
```python
import os
from openai import OpenAI

client = OpenAI(
    api_key=os.environ.get('DEEPSEEK_API_KEY'),
    base_url="https://api.deepseek.com"
)

response = client.chat.completions.create(
    model="deepseek-v4-pro",
    messages=[
        {"role": "system", "content": "You are a helpful assistant"},
        {"role": "user", "content": "Hello"},
    ],
    stream=False,
    reasoning_effort="high",
    extra_body={"thinking": {"type": "enabled"}}
)

print(response.choices[0].message.content)
```

**Node.js：**
```javascript
import OpenAI from "openai";

const openai = new OpenAI({
    baseURL: 'https://api.deepseek.com',
    apiKey: process.env.DEEPSEEK_API_KEY,
});

async function main() {
    const completion = await openai.chat.completions.create({
        messages: [{ role: "system", content: "You are a helpful assistant." }],
        model: "deepseek-v4-pro",
        thinking: {"type": "enabled"},
        reasoning_effort: "high",
        stream: false,
    });
    console.log(completion.choices[0].message.content);
}
main();
```

---

## 2. 模型与价格

以下价格以 **百万 tokens** 为单位计费。

### 2.1 模型详情

| 属性 | deepseek-v4-flash | deepseek-v4-pro |
|------|-------------------|-----------------|
| **模型版本** | DeepSeek-V4-Flash | DeepSeek-V4-Pro |
| **思考模式** | 支持非思考与思考模式（默认） | 支持非思考与思考模式（默认） |
| **上下文长度** | 1M | 1M |
| **最大输出长度** | 384K | 384K |
| **JSON Output** | 支持 | 支持 |
| **Tool Calls** | 支持 | 支持 |
| **对话前缀续写（Beta）** | 支持 | 支持 |
| **FIM 补全（Beta）** | 仅非思考模式支持 | 仅非思考模式支持 |

### 2.2 价格表

| 计费项 | deepseek-v4-flash | deepseek-v4-pro |
|--------|-------------------|-----------------|
| **百万 tokens 输入（缓存命中）** | ¥0.02 | ¥0.025（2.5 折） |
| **百万 tokens 输入（缓存未命中）** | ¥1.00 | ¥3.00（2.5 折） |
| **百万 tokens 输出** | ¥2.00 | ¥6.00（2.5 折） |

> **优惠说明：**
> - 全系列模型输入缓存命中价格已降至首发价格的 1/10，自 2026/4/26 20:15（北京时间）起生效。
> - `deepseek-v4-pro` 当前 2.5 折优惠，**优惠期延长至 2026/05/31 23:59**（北京时间）。

### 2.3 扣费规则

- 扣减费用 = token 消耗量 × 模型单价，直接从充值余额或赠送余额中扣减。
- 充值余额与赠送余额同时存在时，**优先扣减赠送余额**。
- 产品价格可能发生变动，请定期查看官方页面以获取最新价格信息。

---

## 3. Token 用量计算

Token 是模型处理文本的基本单位，也是计费单元，可理解为"字"或"词"。

### 3.1 换算比例（一般情况）

| 文本类型 | 换算比例 |
|----------|----------|
| 1 个英文字符 | ≈ 0.3 个 token |
| 1 个中文字符 | ≈ 0.6 个 token |

> 实际 token 数量以模型返回的 `usage` 字段为准，不同模型的分词器可能存在差异。

### 3.2 离线计算

官方提供了 tokenizer 代码包，可用于离线计算文本的 Token 用量。

---

## 4. 限速说明

DeepSeek API 会根据负载情况**动态限制用户并发量**。到达并发上限时，将立即收到 **HTTP 429** 返回。

### 4.1 等待期间的行为

请求发出后可能需等待一段时间才能获取响应，期间 HTTP 连接会保持：

- **非流式请求**：持续返回空行
- **流式请求**：持续返回 SSE keep-alive 注释（`: keep-alive`）

这些内容不影响 JSON body 的解析。

### 4.2 超时机制

如果 **10 分钟**后请求仍未开始推理，服务器将关闭连接。

---

## 5. 错误码

| 错误码 | 描述 | 解决方法 |
|--------|------|----------|
| **400** | 格式错误：请求体格式错误 | 根据错误信息提示修改请求体 |
| **401** | 认证失败：API key 错误 | 检查 API key 是否正确，如没有请先[创建](https://platform.deepseek.com/api_keys) |
| **402** | 余额不足 | 确认账户余额并前往[充值](https://platform.deepseek.com/top_up) |
| **422** | 参数错误：请求体参数错误 | 根据错误信息提示修改相关参数 |
| **429** | 请求速率达到上限（TPM 或 RPM） | 合理规划请求速率 |
| **500** | 服务器内部故障 | 等待后重试，若问题持续请联系官方 |
| **503** | 服务器负载过高 | 稍后重试请求 |

---

## 6. 思考模式

DeepSeek 模型支持**思考模式**：在输出最终回答前，模型会先输出一段思维链内容，以提升答案的准确性。

### 6.1 控制参数

| 功能 | OpenAI 格式 | Anthropic 格式 |
|------|-------------|----------------|
| **思考模式开关** | `{"thinking": {"type": "enabled/disabled"}}` | `{"thinking": {"type": "enabled/disabled"}}` |
| **思考强度控制** | `{"reasoning_effort": "high/max"}` | `{"output_config": {"effort": "high/max"}}` |

> **说明：**
> - 默认思考开关为 `enabled`。
> - 思考模式下，普通请求默认 `effort` 为 `high`；复杂 Agent 类请求（如 Claude Code、OpenCode）自动设置为 `max`。
> - 出于兼容考虑，`low`、`medium` 会映射为 `high`，`xhigh` 会映射为 `max`。

### 6.2 重要限制

- 思考模式**不支持** `temperature`、`top_p`、`presence_penalty`、`frequency_penalty` 参数（设置不报错但不生效）。
- 思维链内容通过 `reasoning_content` 返回，与 `content` 同级。

### 6.3 多轮对话中的思维链处理

- **无工具调用时**：中间 assistant 的 `reasoning_content` **无需**参与上下文拼接，传入 API 也会被忽略。
- **有工具调用时**：中间 assistant 的 `reasoning_content` **必须**回传给 API。

### 6.4 示例代码

```python
from openai import OpenAI

client = OpenAI(api_key="", base_url="https://api.deepseek.com")

# 第一轮
messages = [{"role": "user", "content": "9.11 and 9.8, which is greater?"}]
response = client.chat.completions.create(
    model="deepseek-v4-pro",
    messages=messages,
    reasoning_effort="high",
    extra_body={"thinking": {"type": "enabled"}},
)

reasoning_content = response.choices[0].message.reasoning_content
content = response.choices[0].message.content

# 第二轮（无工具调用，reasoning_content 会被忽略）
messages.append(response.choices[0].message)
messages.append({'role': 'user', 'content': "How many Rs are there in the word 'strawberry'?"})
response = client.chat.completions.create(
    model="deepseek-v4-pro",
    messages=messages,
    reasoning_effort="high",
    extra_body={"thinking": {"type": "enabled"}},
)
```

---

## 7. 多轮对话

`/chat/completions` API 是**无状态 API**，服务端不记录上下文，用户需在每次请求时自行拼接所有历史对话。

### 7.1 示例代码

```python
from openai import OpenAI

client = OpenAI(api_key="", base_url="https://api.deepseek.com")

# 第一轮
messages = [{"role": "user", "content": "What's the highest mountain in the world?"}]
response = client.chat.completions.create(
    model="deepseek-v4-pro",
    messages=messages
)
messages.append(response.choices[0].message)

# 第二轮：将上一轮模型输出追加到 messages，再添加新问题
messages.append({"role": "user", "content": "What is the second?"})
response = client.chat.completions.create(
    model="deepseek-v4-pro",
    messages=messages
)
messages.append(response.choices[0].message)
```

### 7.2 messages 拼接过程

**第一轮请求：**
```json
[
  {"role": "user", "content": "What's the highest mountain in the world?"}
]
```

**第二轮请求（拼接后）：**
```json
[
  {"role": "user", "content": "What's the highest mountain in the world?"},
  {"role": "assistant", "content": "The highest mountain in the world is Mount Everest."},
  {"role": "user", "content": "What is the second?"}
]
```

---

## 8. 对话前缀续写（Beta）

通过提供 `assistant` 开头的消息，让模型补全其余内容。使用 Chat Completion API，需设置最后一条消息的 `prefix` 参数为 `True`。

> **注意：**
> - messages 列表最后一条消息的 role 必须为 `assistant`，且设置 `prefix: True`。
> - 需使用 `base_url="https://api.deepseek.com/beta"` 开启 Beta 功能。

### 8.1 示例代码

```python
from openai import OpenAI

client = OpenAI(
    api_key="",
    base_url="https://api.deepseek.com/beta",
)

messages = [
    {"role": "user", "content": "Please write quick sort code"},
    {"role": "assistant", "content": "```python\n", "prefix": True}
]

response = client.chat.completions.create(
    model="deepseek-v4-pro",
    messages=messages,
    stop=["```"],
)

print(response.choices[0].message.content)
```

---

## 9. FIM 补全（Beta）

**FIM (Fill-In-the-Middle)** 补全允许用户提供前缀和后缀（可选），模型补全中间内容。适用于内容续写、代码补全等场景。

> **注意：**
> - 最大补全长度为 **4K**。
> - 需使用 `base_url="https://api.deepseek.com/beta"` 开启 Beta 功能。
> - 仅 **非思考模式** 支持 FIM 补全。

### 9.1 示例代码

```python
from openai import OpenAI

client = OpenAI(
    api_key="",
    base_url="https://api.deepseek.com/beta",
)

response = client.completions.create(
    model="deepseek-v4-pro",
    prompt="def fib(a):",
    suffix="    return fib(a-1) + fib(a-2)",
    max_tokens=128
)

print(response.choices[0].text)
```

---

## 10. JSON 模式

DeepSeek 提供 **JSON Output** 功能，确保模型输出合法的 JSON 字符串，便于后续解析。

### 10.1 使用要求

- 设置 `response_format` 为 `{'type': 'json_object'}`。
- system 或 user prompt 中**必须包含 `json` 字样**，并给出期望的 JSON 格式样例。
- 合理设置 `max_tokens` 参数，防止 JSON 字符串被截断。
- **注意**：使用 JSON Output 时有概率返回空 content，可尝试修改 prompt 缓解。

### 10.2 示例代码

```python
import json
from openai import OpenAI

client = OpenAI(api_key="", base_url="https://api.deepseek.com")

system_prompt = """
The user will provide some exam text. Please parse the "question" and "answer"
and output them in JSON format.

EXAMPLE INPUT:
Which is the highest mountain in the world? Mount Everest.

EXAMPLE JSON OUTPUT:
{
    "question": "Which is the highest mountain in the world?",
    "answer": "Mount Everest"
}
"""

user_prompt = "Which is the longest river in the world? The Nile River."

messages = [
    {"role": "system", "content": system_prompt},
    {"role": "user", "content": user_prompt}
]

response = client.chat.completions.create(
    model="deepseek-v4-pro",
    messages=messages,
    response_format={'type': 'json_object'}
)

print(json.loads(response.choices[0].message.content))
```

**输出示例：**
```json
{
    "question": "Which is the longest river in the world?",
    "answer": "The Nile River"
}
```

---

## 11. 工具调用（Tool Calls）

Tool Calls 允许模型调用外部工具来增强自身能力。

### 11.1 基本用法（非思考模式）

```python
from openai import OpenAI

def send_messages(messages):
    response = client.chat.completions.create(
        model="deepseek-v4-pro",
        messages=messages,
        tools=tools
    )
    return response.choices[0].message

client = OpenAI(api_key="", base_url="https://api.deepseek.com")

tools = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "Get weather of a location, the user should supply a location first.",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "The city and state, e.g. San Francisco, CA"
                    }
                },
                "required": ["location"]
            }
        }
    }
]

messages = [{"role": "user", "content": "How's the weather in Hangzhou, Zhejiang?"}]
message = send_messages(messages)

tool = message.tool_calls[0]
messages.append(message)
messages.append({"role": "tool", "tool_call_id": tool.id, "content": "24℃"})

message = send_messages(messages)
print(f"Model>\t {message.content}")
```

**执行流程：**
1. 用户询问天气
2. 模型返回 function `get_weather({location: 'Hangzhou'})`
3. 用户调用 `get_weather` 并传回结果
4. 模型返回自然语言："The current temperature in Hangzhou is 24°C."

> **注意**：模型不执行具体函数，需由用户提供函数实现。

### 11.2 思考模式下的工具调用

从 DeepSeek-V3.2 开始，API 支持**思考模式下的工具调用**。使用方式参考[思考模式文档](#6-思考模式)。

### 11.3 Strict 模式（Beta）

在 `strict` 模式下，模型输出 Function 调用时会**严格遵循 JSON Schema 格式要求**。

**使用条件：**
- 需设置 `base_url="https://api.deepseek.com/beta"`
- 所有 function 均需设置 `strict: true`
- 服务端会校验 JSON Schema，不符合规范将返回错误

**Strict 模式 tool 定义示例：**
```json
{
    "type": "function",
    "function": {
        "name": "get_weather",
        "strict": true,
        "description": "Get weather of a location, the user should supply a location first.",
        "parameters": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "The city and state, e.g. San Francisco, CA"
                }
            },
            "required": ["location"],
            "additionalProperties": false
        }
    }
}
```

**Strict 模式支持的 JSON Schema 类型：**
- `object`、`string`、`number`、`integer`、`boolean`、`array`、`enum`、`anyOf`
- `object` 类型的所有属性必须设置为 `required`，且 `additionalProperties` 必须为 `false`。

---

## 12. 上下文硬盘缓存

DeepSeek API **默认开启**上下文硬盘缓存技术，用户无需修改代码即可享用。

### 12.1 缓存命中规则

缓存命中的前提是相应前缀已被**落盘**（写入硬盘缓存）。后续请求只有**完整匹配缓存前缀单元**时才能命中缓存。

**缓存前缀落盘时机：**
1. **请求结束位置落盘**：每次请求的用户输入结束位置与模型输出结束位置产生两个缓存前缀单元
2. **公共前缀检测落盘**：系统检测到多次请求间存在公共前缀时，将其作为独立缓存前缀单元落盘
3. **按固定 token 间隔落盘**：长输入/输出中以一定 token 间隔截取缓存前缀单元

### 12.2 缓存命中示例

**例一：多轮对话**

第一次请求：
```json
[
  {"role": "system", "content": "你是一位乐于助人的助手"},
  {"role": "user", "content": "中国的首都是哪里？"}
]
```

第二次请求：
```json
[
  {"role": "system", "content": "你是一位乐于助人的助手"},
  {"role": "user", "content": "中国的首都是哪里？"},
  {"role": "assistant", "content": "中国的首都是北京。"},
  {"role": "user", "content": "美国的首都是哪里？"}
]
```

第二次请求完整复用了第一次请求的缓存前缀单元，这部分计入"缓存命中"。

### 12.3 查看缓存命中情况

在 API 返回的 `usage` 字段中新增了两个字段：

| 字段 | 说明 |
|------|------|
| `prompt_cache_hit_tokens` | 本次请求输入中缓存命中的 tokens 数 |
| `prompt_cache_miss_tokens` | 本次请求输入中缓存未命中的 tokens 数 |

### 12.4 缓存与输出随机性

硬盘缓存只匹配用户输入的前缀部分，输出仍通过计算推理得到，仍然受 `temperature` 等参数影响。

---

## 13. Anthropic API 兼容

DeepSeek API 支持 Anthropic API 格式，Base URL 为 `https://api.deepseek.com/anthropic`。

### 13.1 快速开始

**安装 SDK：**
```bash
pip install anthropic
```

**配置环境变量：**
```bash
export ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
export ANTHROPIC_API_KEY=${YOUR_API_KEY}
```

**调用 API：**
```python
import anthropic

client = anthropic.Anthropic()

message = client.messages.create(
    model="deepseek-v4-pro",
    max_tokens=1000,
    system="You are a helpful assistant.",
    messages=[
        {
            "role": "user",
            "content": [{"type": "text", "text": "Hi, how are you?"}]
        }
    ]
)
print(message.content)
```

> **注意**：传入不支持的模型名时，API 后端会自动映射到 `deepseek-v4-flash` 模型。

### 13.2 兼容性详情

#### HTTP Header

| 字段 | 支持状态 |
|------|----------|
| `anthropic-beta` | 忽略 |
| `anthropic-version` | 忽略 |
| `x-api-key` | 完全支持 |

#### 基础字段

| 字段 | 支持状态 |
|------|----------|
| `model` | 使用 DeepSeek 模型名替代 |
| `max_tokens` | 完全支持 |
| `stop_sequences` | 完全支持 |
| `stream` | 完全支持 |
| `system` | 完全支持 |
| `temperature` | 完全支持（范围 [0.0 ~ 2.0]） |
| `thinking` | 支持（`budget_tokens` 被忽略） |
| `output_config` | 仅 `effort` 支持 |
| `top_p` | 完全支持 |
| `top_k` | 忽略 |

#### Tool 相关字段

| 字段 | 支持状态 |
|------|----------|
| `tools[].name` | 完全支持 |
| `tools[].input_schema` | 完全支持 |
| `tools[].description` | 完全支持 |
| `tools[].cache_control` | 忽略 |
| `tool_choice: none` | 完全支持 |
| `tool_choice: auto` | 支持（`disable_parallel_tool_use` 被忽略） |
| `tool_choice: any` | 支持（`disable_parallel_tool_use` 被忽略） |
| `tool_choice: tool` | 支持（`disable_parallel_tool_use` 被忽略） |

#### Message 字段

| 字段 | 变体 | 子字段 | 支持状态 |
|------|------|--------|----------|
| `content` | string | - | 完全支持 |
| `content` | array, type="text" | `text` | 完全支持 |
| `content` | array, type="text" | `cache_control` | 忽略 |
| `content` | array, type="text" | `citations` | 忽略 |
| `content` | array, type="image" | - | **不支持** |
| `content` | array, type="document" | - | **不支持** |
| `content` | array, type="search_result" | - | **不支持** |
| `content` | array, type="thinking" | - | 支持 |
| `content` | array, type="tool_use" | `id`, `input`, `name` | 完全支持 |
| `content` | array, type="tool_result" | `tool_use_id`, `content` | 完全支持 |

---

## 14. API 参考

### 14.1 对话补全 (Chat Completion)

**端点：** `POST https://api.deepseek.com/chat/completions`

根据输入的上下文，让模型补全对话内容。

#### 请求参数 (Request Body)

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model` | string | **是** | 模型 ID：`deepseek-v4-flash` / `deepseek-v4-pro` |
| `messages` | object[] | **是** | 对话消息列表 |
| `thinking` | object | 否 | 思考模式配置：`{"type": "enabled/disabled"}` |
| `reasoning_effort` | string | 否 | 推理强度：`high` / `max`（默认 `high`） |
| `max_tokens` | integer | 否 | 最大生成 token 数 |
| `temperature` | number | 否 | 采样温度 0~2（默认 1） |
| `top_p` | number | 否 | 核采样参数 0~1（默认 1） |
| `stream` | boolean | 否 | 是否流式输出（SSE 格式，以 `data: [DONE]` 结尾） |
| `stream_options` | object | 否 | 流式输出选项 |
| `stop` | object | 否 | 停止词配置 |
| `response_format` | object | 否 | 输出格式（如 `{'type': 'json_object'}`） |
| `tools` | object[] | 否 | 工具定义列表 |
| `tool_choice` | object | 否 | 工具选择策略 |
| `logprobs` | boolean | 否 | 是否返回输出 token 的对数概率 |
| `top_logprobs` | integer | 否 | 返回 top N 概率 token（0~20，需 `logprobs: true`） |
| `user_id` | string | 否 | 用户标识（字符集 `[a-zA-Z0-9\-_]`，最大长度 512） |
| `frequency_penalty` | deprecated | - | 已弃用，传入不生效 |
| `presence_penalty` | deprecated | - | 已弃用，传入不生效 |

#### 响应格式（非流式 200）

```json
{
  "id": "930c60df-bf64-41c9-a88e-3ec75f81e00e",
  "choices": [
    {
      "finish_reason": "stop",
      "index": 0,
      "message": {
        "content": "Hello! How can I help you today?",
        "reasoning_content": null,
        "tool_calls": null,
        "role": "assistant"
      }
    }
  ],
  "created": 1705651092,
  "model": "deepseek-v4-pro",
  "system_fingerprint": "fp_xxxxxx",
  "object": "chat.completion",
  "usage": {
    "completion_tokens": 10,
    "prompt_tokens": 16,
    "prompt_cache_hit_tokens": 0,
    "prompt_cache_miss_tokens": 16,
    "total_tokens": 26,
    "completion_tokens_details": {
      "reasoning_tokens": 0
    }
  }
}
```

#### 响应格式（流式 200）

流式响应以 SSE 格式返回，每个 chunk 为 `chat.completion.chunk` 对象，最后以 `data: [DONE]` 结束。

```
data: {"id":"...","choices":[{"index":0,"delta":{"role":"assistant","content":""},"finish_reason":null}],"created":...,"model":"deepseek-v4-pro","object":"chat.completion.chunk"}
data: {"id":"...","choices":[{"index":0,"delta":{"content":"Hello"},"finish_reason":null}],"created":...,"model":"deepseek-v4-pro","object":"chat.completion.chunk"}
...
data: {"id":"...","choices":[{"index":0,"delta":{"content":""},"finish_reason":"stop"}],"created":...,"model":"deepseek-v4-pro","object":"chat.completion.chunk","usage":{"completion_tokens":9,"prompt_tokens":17,"total_tokens":26}}
data: [DONE]
```

---

### 14.2 FIM 补全 Completion (Beta)

**端点：** `POST https://api.deepseek.com/beta/completions`

> **注意**：需使用 `base_url="https://api.deepseek.com/beta"` 开启 Beta 功能。

#### 请求参数 (Request Body)

| 参数 | 类型 | 必填 | 说明 |
|------|------|------|------|
| `model` | string | **是** | 模型 ID：`deepseek-v4-pro` |
| `prompt` | string | **是** | 补全提示文本 |
| `suffix` | string | 否 | 被补全内容的后缀 |
| `max_tokens` | integer | 否 | 最大生成 token 数 |
| `temperature` | number | 否 | 采样温度 0~2（默认 1） |
| `top_p` | number | 否 | 核采样参数 0~1（默认 1） |
| `stream` | boolean | 否 | 是否流式输出 |
| `stream_options` | object | 否 | 流式输出选项 |
| `stop` | object | 否 | 停止词配置 |
| `logprobs` | integer | 否 | 返回 top N 最可能 token 的对数概率（0~20） |
| `echo` | boolean | 否 | 是否在输出中原样返回 prompt |
| `frequency_penalty` | deprecated | - | 已弃用 |
| `presence_penalty` | deprecated | - | 已弃用 |

#### 响应格式（200）

```json
{
  "id": "cmpl-xxxxxx",
  "choices": [
    {
      "finish_reason": "stop",
      "index": 0,
      "text": "    if a <= 1:\n        return a\n    else:\n        return fib(a-1) + fib(a-2)",
      "logprobs": null
    }
  ],
  "created": 1705651092,
  "model": "deepseek-v4-pro",
  "system_fingerprint": "fp_xxxxxx",
  "object": "text_completion",
  "usage": {
    "completion_tokens": 25,
    "prompt_tokens": 10,
    "prompt_cache_hit_tokens": 0,
    "prompt_cache_miss_tokens": 10,
    "total_tokens": 35,
    "completion_tokens_details": {
      "reasoning_tokens": 0
    }
  }
}
```

---

### 14.3 列出模型

**端点：** `GET https://api.deepseek.com/models`

列出可用的模型列表及基本信息。

#### 响应格式（200）

```json
{
  "object": "list",
  "data": [
    {
      "id": "deepseek-v4-flash",
      "object": "model",
      "owned_by": "deepseek"
    },
    {
      "id": "deepseek-v4-pro",
      "object": "model",
      "owned_by": "deepseek"
    }
  ]
}
```

---

## 15. 附录：常用信息

### 15.1 认证方式

HTTP Bearer Auth：在请求头中携带 `Authorization: Bearer ${DEEPSEEK_API_KEY}`。

### 15.2 技术支持

- **邮箱**：`api-service@deepseek.com`
- **服务条款**：https://cdn.deepseek.com/policies/zh-CN/deepseek-open-platform-terms-of-service.html

### 15.3 使用提醒

- **Model 弃用计划**：`deepseek-chat` 与 `deepseek-reasoner` 将于 **2026/07/24 弃用**，请提前迁移至 `deepseek-v4-flash` / `deepseek-v4-pro`。
- **价格变动**：产品价格可能发生变动，请定期查看官方定价页面。
- **Beta 功能**：对话前缀续写、FIM 补全、Strict 模式目前为 Beta 功能，需使用 `https://api.deepseek.com/beta` 作为 Base URL。