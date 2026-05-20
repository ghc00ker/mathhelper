# AI MathHelper · 数学学习助手

一个帮助用户学习数学的对话工具。手写公式拍照上传 → AI 识别 → 用户确认 → AI 结合 SymPy 工具给出严谨解答。

> **想直接上云?** 见 [deploy/README.md](deploy/README.md) — 一键 `docker compose up -d --build` + Nginx + Let's Encrypt 全套配置已经写好。

## 一、功能

1. **手写/打印公式 OCR**:基于 GLM-4.6V 多模态模型
2. **可编辑确认**:OCR 结果实时 KaTeX 预览,用户可手动修正
3. **AI 数学助教**:DeepSeek-V4-Pro 思考模式 + Function Calling
4. **可靠计算引擎**:SymPy/SciPy 工具集 (求导/积分/解方程/极限/矩阵/级数...) 由 AI 自动调用以验证答案
5. **轻量部署**:FastAPI 同时托管后端 API 与前端静态页面,无 npm 构建

## 二、技术栈

| 层 | 选型 |
|---|---|
| OCR | **GLM-4.6V**(智谱) / **Qwen3.6-Plus**(阿里百炼, 推荐手写草稿) / **SimpleTex** 专用公式识别, 通过 `OCR_PROVIDER` 切换 |
| 对话 LLM | **DeepSeek-V4-Pro** + Tool Calls + 思考模式, SSE 流式响应 |
| 公式编辑 | **MathLive** WYSIWYG (直接改渲染好的公式) + LaTeX 源码工具栏双模式 |
| 数学引擎 | SymPy + SciPy |
| 持久化 | SQLite (`backend/data/app.db`) |
| 后端 | FastAPI + uvicorn |
| 前端 | 原生 HTML/JS + Tailwind / KaTeX / marked / MathLive (**全部本地化**, 首次启动自动下载) |

## 三、对话流程

```
1. 上传手写图片 / 直接输入 LaTeX
2. 后端 GLM-4.6V 识别 → 返回 LaTeX
3. 前端 KaTeX 实时预览,用户可编辑修正
4. 用户写下问题或思路 → 提交
5. DeepSeek 思考 → 涉及计算时调用 SymPy 工具验证 → 返回 Markdown 答案
6. 前端 marked + KaTeX 渲染
```

## 四、快速开始

### 1. 申请 API Key

- **DeepSeek**:<https://platform.deepseek.com/api_keys>
- **智谱 GLM**:<https://open.bigmodel.cn/usercenter/proj-mgmt/apikeys>
- **阿里百炼 Qwen** (可选, 推荐手写草稿):<https://bailian.console.aliyun.com/>
- **SimpleTex** (可选, 公式专用 OCR):<https://simpletex.cn/user/center>

### 2. 配置环境变量

```bash
cd backend
cp .env.example .env
# 编辑 .env, 填入 DEEPSEEK_API_KEY 与对应 OCR 提供商的密钥
```

#### OCR 提供商切换

在 `backend/.env` 中通过 `OCR_PROVIDER` 切换:

```dotenv
# glm               : 智谱 GLM-4.6V 多模态大模型
# qwen              : 阿里通义 Qwen3.6-Plus 多模态大模型 (推荐手写草稿)
# simpletex         : SimpleTex 专用公式识别 (latex_ocr / latex_ocr_turbo)
# simpletex_general : SimpleTex 通用图片识别 (文档/表格/混排, 自动旋转矫正)
OCR_PROVIDER=glm
```

- 选 `glm` 时填写 `GLM_API_KEY` 即可。
- 选 `qwen` 时填写 `QWEN_API_KEY` (DashScope API Key); `QWEN_OCR_MODEL` 默认 `qwen3.6-plus`,
  Qwen3.6 系列默认开启深度思考, OCR 任务建议保持 `QWEN_OCR_THINKING=false`。
- 选 `simpletex` / `simpletex_general` 时, 二选一填写鉴权信息:
  - 生产推荐: `SIMPLETEX_APP_ID` + `SIMPLETEX_APP_SECRET`(MD5 签名鉴权)
  - 开发调试: `SIMPLETEX_UAT`(用户授权令牌)
- `simpletex` 模式可通过 `SIMPLETEX_API_URL` 在轻量 (`/api/latex_ocr`) 与标准 (`/api/latex_ocr_turbo`) 公式模型间切换。
- `simpletex_general` 模式额外支持:
  - `SIMPLETEX_REC_MODE`: `auto` / `document` / `formula`
  - `SIMPLETEX_ENABLE_IMG_ROT=true`: 自动矫正 0°/90°/180°/270° 旋转的拍照图
  - `SIMPLETEX_INLINE_FORMULA_WRAPPER` / `SIMPLETEX_ISOLATED_FORMULA_WRAPPER`: markdown 中公式包裹符 (JSON 数组, 例如 `["$","$"]`)

### 3. 启动

**Windows (PowerShell / CMD):**

```bat
start.bat
```

**Linux / macOS:**

```bash
chmod +x start.sh
./start.sh
```

或手动:

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # Linux/macOS
pip install -r requirements.txt
python setup_vendor.py            # 首次启动: 下载前端依赖到 frontend/vendor/ (~5MB)
python -m uvicorn app.main:app --reload --port 8000
```

打开浏览器访问 <http://localhost:8000> 即可。

> 💡 **完全离线运行**: 所有前端依赖 (MathLive / KaTeX / marked / Tailwind) 都被下载到
> `frontend/vendor/`, 项目跑起来后**不再需要任何外网 CDN**, 内网部署 / 没有网络的局域网中也能用。
> 想重新下载/升级依赖: `python setup_vendor.py --force`

## 五、项目结构

```
AI_MathHelper/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI 入口, 含静态前端托管
│   │   ├── config.py            # 环境变量
│   │   ├── db.py                # SQLite 持久化
│   │   ├── routers/
│   │   │   ├── ocr.py           # POST /api/ocr
│   │   │   ├── chat.py          # POST /api/chat & /api/chat/stream
│   │   │   └── conversations.py # /api/conversations CRUD
│   │   └── services/
│   │       ├── ocr.py           # GLM / Qwen / SimpleTex 多后端 OCR
│   │       ├── math_tools.py    # SymPy 工具 + JSON Schema
│   │       └── llm.py           # DeepSeek + Tool 调用循环 (含 SSE 流式)
│   ├── setup_vendor.py          # 一键下载前端依赖到 frontend/vendor/
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── index.html               # 单页 UI
│   ├── app.js                   # 全部前端逻辑
│   ├── style.css                # 自定义样式
│   └── vendor/                  # setup_vendor.py 下载的本地依赖 (.gitignore)
├── Ref/                         # 第三方 API 文档
├── start.bat / start.sh         # 一键启动
└── README.md
```

## 六、API 速览

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/health` | 检查后端与 API Key 配置状态 |
| POST | `/api/ocr` | 表单上传图片 `file`, 返回 `{latex, model, provider, ...}` |
| POST | `/api/chat` | 一次性 JSON `{latex, question, conversation_id?}`, 返回 `{answer, reasoning, tool_calls, messages, conversation_id, turn_id, title?}` |
| POST | `/api/chat/stream` | **SSE 流式** JSON `{latex, question, conversation_id?}`, 边推送 `reasoning_delta` / `content_delta` / `tool_call_start` / `tool_call_result` / `round_end` / `done` 等事件 |

## 七、已实现的数学工具

供 DeepSeek 通过 Function Calling 自动调用:

| 工具 | 说明 |
|---|---|
| `compute_derivative` | 一阶/高阶求导 |
| `compute_integral` | 不定积分 / 定积分 |
| `solve_equation` | 单方程 / 方程组 |
| `simplify_expr` | 代数化简 |
| `compute_limit` | 极限 (含双侧) |
| `matrix_ops` | det/inv/transpose/rank/rref/eigen/add/mul |
| `compute_series` | 泰勒级数展开 |
| `numeric_eval` | 高精度数值求值 |

后续可继续扩充统计假设检验、ODE 求解等。

## 八、会话持久化

后端用 SQLite 自动落盘：

- 数据库文件: `backend/data/app.db` (首次启动时自动创建, 已在 `.gitignore` 中忽略)
- 表: `conversation` (会话元信息 + 完整 LLM 历史) + `turn` (每一问一答的 UI 快照)
- 前端左侧 sidebar 自动列出所有对话, 支持新建 / 切换 / 重命名 / 删除
- 提交对话时不传 `conversation_id` 则后端自动新建一个; 首次问题前 30 字会自动成为会话标题
- 删除会话: `DELETE /api/conversations/{id}` (会级联删除所有 turn)
- 想清空全部历史: 关闭服务后删除 `backend/data/app.db` 即可

相关 API:

| 方法 | 路径 | 说明 |
|---|---|---|
| GET    | `/api/conversations`        | 列表 (按更新时间倒序) |
| POST   | `/api/conversations`        | 新建空会话, body `{title?}` |
| GET    | `/api/conversations/{id}`   | 详情, 含 `llm_history` 与 `turns` |
| PATCH  | `/api/conversations/{id}`   | 重命名, body `{title}` |
| DELETE | `/api/conversations/{id}`   | 删除 |

## 九、流式响应 (SSE)

前端默认使用流式接口 `/api/chat/stream`, 后端边调用 LLM 边推送事件:

| 事件 | data 字段 | 说明 |
|---|---|---|
| `meta`              | `conversation_id` | 会话 ID, 若为新建会立即返回 |
| `reasoning_delta`   | `text`           | 思考过程增量 (DeepSeek 思考模式) |
| `content_delta`     | `text`           | 回答正文增量 |
| `tool_call_start`   | `id, name, arguments` | 工具调用开始执行 |
| `tool_call_result`  | `id, name, result`    | 工具执行结果 |
| `round_end`         | `{}`             | 一轮 LLM 响应结束 (可能还有下一轮工具调用) |
| `done`              | `conversation_id, turn_id, title?` | 全部完成, 已写入 DB |
| `error`             | `message`        | 任意环节失败 |

前端 (`frontend/app.js`) 用 `fetch` + `ReadableStream` 解析 SSE, 思考实时显示在折叠区, 回答用 marked + KaTeX 节流重渲染(默认 80ms 一次), 工具气泡从"执行中"切换到"已完成"。

## 十、公式编辑器

公式编辑区由 **数学符号工具栏 + 两种编辑模式** 组成, 工具栏在两种模式下共用,
你**永远不需要看到 MathLive 那个铺满屏幕的虚拟键盘**。

### 数学符号工具栏 (移动端友好)

| 分组 | 包含按钮 |
|---|---|
| 结构 | 分式 `\frac{}{}` / 根号 `\sqrt{}` / `\sqrt[n]{}` / 上下标 / `\int` / `\sum` / `\prod` / `\lim` / `d/dx` / `\partial/\partial x` |
| 矩阵 | `\begin{pmatrix}` / `\begin{bmatrix}` / `\begin{vmatrix}` / `\begin{cases}` / `\begin{aligned}` |
| 符号 | `\infty \to \Rightarrow \pm \times \cdot \div \le \ge \neq \approx \partial \nabla \in \subseteq \cup \cap` |
| 希腊 | 24 个小写 + 11 个大写希腊字母, 抽屉式展开 |

- 按钮根据当前模式自动调度: WYSIWYG 模式走 `mathfield.insert()` (插入后光标自动落入第一个占位符);
  源码模式走 textarea (片段 `▮` 标记会被替换并把光标放到该处)。
- 工具栏在窄屏 (手机) 上**横向滚动**而非换行, 不挤占垂直空间; 按钮尺寸 ≥ 36px, 触摸友好。

### 模式 A: ✏️ 公式编辑器 (默认, 推荐)

基于 [MathLive](https://cortexjs.io/mathlive/) 的 WYSIWYG 数学编辑器:

- 直接在**渲染好的公式**上点击/键入修改, **不需要懂 LaTeX**
- 输入 `/` 自动变分式, `^` / `_` 上下标, `sqrt` / `int` / `sum` / `pi` / `alpha` 等英文名自动变符号
- Backspace 智能删除整个分式/根号块, 不会留下半截括号
- **底部巨型虚拟键盘已永久关闭** (`math-virtual-keyboard-policy="manual"` + JS 兜底), 数学符号统一从上方工具栏插入
- 内容会实时同步到 LaTeX 源码模式

### 模式 B: 📐 LaTeX 源码

适合熟悉 LaTeX 的高级用户, 也是查错首选:

- 直接在 textarea 中编辑 LaTeX 源码
- 实时预览基于 `katex.render`, **语法错误时**预览框会显示原始源码 + 红色错误摘要, 同时展开「KaTeX 错误详情」可看完整报错。
- 状态指示器 (`实时预览:` 右侧) 显示「✓ 语法正确」或「✗ 有语法错误」。

## 十一、移动端 / 平板

整个项目针对手机和平板做了特别优化:

- ✅ 所有依赖完全本地化, 内网/没有外网时一样可用 (见上节 "完全离线运行")
- ✅ MathLive 巨型虚拟键盘**永久禁用** — 用 OS 自带的软键盘输入数字字母, 数学符号点紧凑工具栏
- ✅ 工具栏 / 希腊字母按钮按 ≥ 36px tap target 设计, `:active` 有缩放反馈
- ✅ KaTeX 公式溢出时自动横向滚动, 不破坏布局
- ✅ **响应式布局**: 桌面三列 (历史 / 输入 / 对话), 手机自动堆叠为单列
- ✅ **侧栏抽屉**: 手机点左上角汉堡按钮滑出, 点遮罩或选会话自动收起
- ✅ **浮动跳转 FAB**: 提交后浮现 "↓ 跳到回答", 滚到对话区后自动变 "↑ 回到输入"
- ✅ **iOS 安全区适配**: 刘海屏不会遮挡; 表单字段字号 ≥ 16px 防止 Safari 自动缩放

部署建议: 把后端跑在内网/局域网某台机器上, 手机/平板浏览器直接访问其 IP:8000 即可,
无需安装任何 App。

> iOS Safari 调相机要求 HTTPS, 上公网请套 Nginx + Let's Encrypt, 见
> [deploy/README.md](deploy/README.md)。

## 十二、云部署

完整指南: [`deploy/README.md`](deploy/README.md)。摘要:

```bash
git clone <repo> /opt/ai-mathhelper && cd /opt/ai-mathhelper
cp backend/.env.example backend/.env && nano backend/.env   # 填入 API Key
docker compose up -d --build

# Nginx + HTTPS
sudo cp deploy/nginx.conf /etc/nginx/sites-available/ai-mathhelper.conf
sudo sed -i 's/your\.domain/math.example.com/g' /etc/nginx/sites-available/ai-mathhelper.conf
sudo ln -s /etc/nginx/sites-available/ai-mathhelper.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d math.example.com   # 一键证书 + 自动续期
```

部署相关的特殊处理:

- `APP_ENV=production` 时, vendor 资源走 30 天 immutable 长缓存; HTML 永远不缓存
- Nginx 对 `/api/chat/stream` 关闭 `proxy_buffering`, 保证 SSE token 边出边到浏览器
- 上传图片 16MB 上限, LLM 读超时 10 分钟 (思考模式可能要 1–2 分钟)
- SQLite 数据库、用户上传、vendor 全部挂到 `data/` 卷, 升级容器不丢数据
- 默认 `127.0.0.1:8000` 绑定 (只能本机访问), 必须经 Nginx 反代后对外
- 想做单用户/小团队加密访问: Nginx Basic Auth 一行配置搞定 (见 deploy/README.md FAQ)

## 十三、Roadmap (MVP 之后)

- [x] 完全本地化前端依赖
- [x] Docker Compose + Nginx + HTTPS 部署
- [x] 移动端响应式适配
- [x] 多轮对话持久化
- [ ] 手写画板(canvas 直接绘制公式)
- [ ] LaTeX 编辑器全屏模式 (左源码 / 右大图预览)
- [ ] 错题本 / 收藏
- [ ] PWA 离线 App 模式 (手机加到桌面)
- [ ] 多用户登录 + 对话隔离
