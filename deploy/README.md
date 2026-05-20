# 云服务器部署指南

本目录提供把 AI MathHelper 跑到云服务器 (1c2g 及以上推荐) 的完整方案。

> **特定云厂商**: 华为云用户请看 [HUAWEI_CLOUD.md](HUAWEI_CLOUD.md) (含 ICP 备案 /
> 镜像加速 / 安全组规则 / 自签 HTTPS 兼容 iOS 等华为云特有的坑)。

推荐架构:

```
浏览器 ──HTTPS──> Nginx (443)  ──> Docker 容器 (127.0.0.1:8000)
                  ↑                  └─ FastAPI + uvicorn (workers=2)
                  └─ Let's Encrypt 自动续证
```

数据持久化:

```
data/
├─ db/        SQLite 数据库 (对话历史)
├─ uploads/   用户上传的图片
└─ vendor/    前端依赖 (首次启动自动下载, ~5MB)
```

---

## 一、最小化部署 (docker compose 单机)

### 1. 准备服务器

- Linux (Ubuntu 22.04+ / Debian 12+ 推荐, CentOS/Rocky 也行)
- 公网开放 80 / 443 端口
- 已解析的域名 (如 `math.example.com` 指向服务器 IP)
- 安装 Docker 与 Nginx:

  ```bash
  # Docker
  curl -fsSL https://get.docker.com | sh
  sudo systemctl enable --now docker

  # Nginx + certbot
  sudo apt update
  sudo apt install -y nginx certbot python3-certbot-nginx
  ```

### 2. 拉代码 + 填密钥

```bash
git clone <你的仓库> /opt/ai-mathhelper
cd /opt/ai-mathhelper
cp backend/.env.example backend/.env
nano backend/.env   # 填入 DEEPSEEK_API_KEY / GLM_API_KEY 等
```

### 3. 一键起容器

```bash
docker compose up -d --build
docker compose logs -f app    # 看到 "Uvicorn running on http://0.0.0.0:8000" 即成功
```

第一次启动:
- 镜像构建 ~3 分钟 (国内可能更慢, 因为要装 scipy/numpy)
- 启动后容器会执行 `setup_vendor.py` 把前端依赖下到 `./data/vendor/`,
  之后访问 `http://服务器IP:8000` 应该能看到首页 (但还没 HTTPS)

> 默认 compose 把端口绑在 `127.0.0.1:8000`, 外网访问需要 Nginx 反代 (下一步)。
> 想暂时直接外网访问可改成 `0.0.0.0:8000:8000` 重启容器, 但**不要长期裸跑**。

### 4. 配置 Nginx + HTTPS

```bash
# 复制 nginx 配置, 替换域名
sudo cp deploy/nginx.conf /etc/nginx/sites-available/ai-mathhelper.conf
sudo sed -i 's/your\.domain/math.example.com/g' /etc/nginx/sites-available/ai-mathhelper.conf
sudo ln -s /etc/nginx/sites-available/ai-mathhelper.conf /etc/nginx/sites-enabled/

# 测试配置语法
sudo nginx -t

# 暂时先用 HTTP 跑起来 (certbot 会自动改成 HTTPS)
sudo systemctl reload nginx

# 申请 Let's Encrypt 证书 + 自动改 nginx 配置 + 续证
sudo certbot --nginx -d math.example.com
# 续证由 certbot.timer 自动跑, 不用手动
```

完成后访问 `https://math.example.com` 应该能看到首页。

### 5. (可选, 推荐) 收紧 CORS

```bash
nano backend/.env
# 修改:
#   CORS_ALLOW_ORIGINS=https://math.example.com
docker compose restart app
```

---

## 二、运维常用命令

```bash
# 看实时日志
docker compose logs -f app

# 重启 (改了 .env 后)
docker compose restart app

# 升级代码后重建
git pull
docker compose up -d --build

# 进容器排查
docker compose exec app bash

# 清掉所有对话历史 (谨慎)
docker compose down
rm -rf data/db/app.db*
docker compose up -d
```

备份:

```bash
# 整个 data 目录 (db + uploads + vendor) 备份
tar czf backup-$(date +%F).tar.gz data/
# 只备份关键数据
tar czf backup-$(date +%F).tar.gz data/db/ data/uploads/
```

---

## 三、性能调优

### uvicorn workers

`docker-compose.yml` 默认 `UVICORN_WORKERS=2`。

- 1c2g 机器: 维持 1–2
- 2c4g 机器: 2–3
- 4c8g 机器: 3–4

SSE 长连接占用 worker, **workers 不要等于 CPU 核数**, 否则并发上限受限。

### 上传图片大小

`deploy/nginx.conf` 里 `client_max_body_size 16M;` 与 FastAPI 默认配套。

### LLM 超时

DeepSeek 思考模式有时单次跑 60–90s, `nginx.conf` 里 `proxy_read_timeout 600s`
已经给到 10 分钟, 一般足够。如果你的网络去 DeepSeek 慢,可继续加大。

---

## 四、常见问题

### Q1. 浏览器看到的是 502 Bad Gateway

```bash
docker compose ps           # 容器还在跑吗
curl http://127.0.0.1:8000/api/health   # 后端能直连吗
sudo nginx -t && sudo systemctl status nginx
```

### Q2. SSE 流式只在最后一次性出来, 而不是边出边显示

99% 是 Nginx 的 `proxy_buffering` 没关。检查 `/api/chat/stream` 的 location 块是否
包含 `proxy_buffering off;`。

### Q3. setup_vendor 在容器内下载失败

容器没外网或被防火墙拦了。两种解法:

```bash
# A. 在能上网的开发机上跑一次, 把 frontend/vendor/ 复制到服务器对应位置
docker compose down
rsync -av frontend/vendor/ user@server:/opt/ai-mathhelper/data/vendor/
docker compose up -d

# B. 让 docker compose 用 host 网络代理 (适合公司内网代理)
# 在 docker-compose.yml 的 environment 里加:
#   HTTP_PROXY: http://proxy.company.com:3128
#   HTTPS_PROXY: http://proxy.company.com:3128
```

### Q4. 移动端访问拍照不弹相机

iOS Safari 必须 HTTPS 才允许调相机, 务必走 Let's Encrypt 配 HTTPS。

### Q5. 想做多用户隔离

当前版本没有登录态, 所有对话共享。要做多用户, 至少需要:

1. 加一层 Nginx Basic Auth (最简单, 一行配置)
2. 或者在前端加个 token 参数, 后端 `conversation_id` 加 `user_id` 字段

短期最快的方式: Nginx 加 `auth_basic` (1 分钟搞定, 适合个人 / 小团队):

```nginx
location / {
    auth_basic           "AI MathHelper";
    auth_basic_user_file /etc/nginx/.htpasswd;
    proxy_pass http://ai_mathhelper_upstream;
    # ... 其他代理头
}
```

```bash
sudo apt install -y apache2-utils
sudo htpasswd -c /etc/nginx/.htpasswd youruser
sudo systemctl reload nginx
```

---

## 五、不用 Docker 的方案 (systemd)

如果不想用 Docker, 也可以直接 systemd 起。简要步骤:

```bash
# 1. 安装 Python + 依赖
cd /opt/ai-mathhelper/backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python setup_vendor.py

# 2. 写 systemd unit
sudo tee /etc/systemd/system/ai-mathhelper.service <<'EOF'
[Unit]
Description=AI MathHelper
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/ai-mathhelper/backend
EnvironmentFile=/opt/ai-mathhelper/backend/.env
Environment=APP_ENV=production
ExecStart=/opt/ai-mathhelper/backend/.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2 --proxy-headers
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl daemon-reload
sudo systemctl enable --now ai-mathhelper
sudo systemctl status ai-mathhelper
```

Nginx 部分与 Docker 方案完全一样, 见上面第 4 步。

---

## 六、监控 / 日志

后端 uvicorn 直接打到 stdout, Docker 用 `docker logs` 看。
要长期保存:

```yaml
# 在 docker-compose.yml 里加
services:
  app:
    logging:
      driver: json-file
      options:
        max-size: "20m"
        max-file: "5"
```

或接 Loki / Promtail / Datadog 等, 看你的栈。
