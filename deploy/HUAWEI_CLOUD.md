# 华为云部署指南 (针对 AI MathHelper)

本文档专门讲华为云独有的步骤; 通用部分 (docker compose 命令 / Nginx 配置 /
Let's Encrypt 等) 都在 [`deploy/README.md`](README.md)。

> 阅读这份文档之前先想清楚一个问题: **你需要域名 + 国内备案吗?**
>
> - **国内 ECS + 80/443 端口** → 工信部强制要求 ICP 备案 (周期 3-20 个工作日)。
>   华为云会主动拦截未备案域名的 80/443 流量。
> - **国内 ECS + 非标准端口 (8000/8443/...)** → 不需要备案, 但 iOS Safari
>   调相机会拒绝 (非 HTTPS 或自签证书都不让)。
> - **境外 ECS (香港/新加坡)** → 不需要备案, 缺点是国内访问偏慢 (200ms+ vs 30ms)。

下面给三条路径, 你按自己情况挑一条。

| 路径   | 适合场景                       | 端口        | 备案 | iOS 拍照 |
|--------|--------------------------------|-------------|------|----------|
| **A**  | 个人试用 / 安卓为主            | 8000 (HTTP) | 不需 | ❌       |
| **B**  | 个人 / 小团队, iOS 也要拍照   | 8443 自签   | 不需 | ⚠ 需信任 |
| **C**  | 正式上线对外服务               | 80/443      | 必须 | ✅       |

---

## 〇、华为云资源准备

### 0.1 实名认证 + 充值

- 注册 [华为云](https://www.huaweicloud.com)
- 完成**实名认证** (个人/企业, 个人即可)
- 充值至少 100 元 (按需付费需要预存款)

### 0.2 购买 ECS (弹性云服务器)

控制台 → 计算 → 弹性云服务器 ECS → 购买:

| 项             | 推荐值                                                |
|----------------|-------------------------------------------------------|
| 计费模式       | **按需计费** (试用) / 包月 (长期, 便宜 30-50%)        |
| 区域           | 离用户近的 (华东-上海一 / 华南-广州 / 华北-北京四)   |
| 可用区         | 随机即可                                              |
| 规格           | **通用计算增强型 c7.large.2 (2c4g)** ★ 推荐           |
| 镜像           | **Ubuntu 22.04 LTS server** 64bit                     |
| 系统盘         | 高 IO, **40 GB** (Docker + 镜像 + DB 够用)            |
| 网络           | 默认 VPC (没有就新建)                                 |
| 安全组         | 选**默认**, 后面再改                                  |
| 弹性公网 IP    | **现在购买**, 按流量计费, 带宽 **5 Mbps**             |
| 登录凭证       | **密钥对** (强烈推荐, 没有就新建并下载 .pem)          |
| 云备份         | 不选 (省钱; 后面自己做 SQLite 备份)                   |

费用估算 (北京四 + 5Mbps 按流量 EIP):

- 2c2g 按需: ~0.30 元/小时, 月 ~216 元
- **2c4g 按需: ~0.50 元/小时, 月 ~360 元** ★ 推荐
- 2c4g 包月 1 年: ~120-160 元/月

> 不熟先按需, 跑通了再退按需买包月。

### 0.3 安全组规则

ECS 详情页 → 安全组 → 配置规则 → **入方向规则**:

| 优先级 | 协议端口 | 源地址      | 描述                              |
|--------|----------|-------------|-----------------------------------|
| 100    | TCP 22   | 0.0.0.0/0   | SSH                               |
| 100    | TCP 8000 | 0.0.0.0/0   | AI MathHelper HTTP (路径 A)       |
| 100    | TCP 8443 | 0.0.0.0/0   | AI MathHelper HTTPS 自签 (路径 B) |
| 100    | TCP 80   | 0.0.0.0/0   | (仅路径 C: 备案后)                |
| 100    | TCP 443  | 0.0.0.0/0   | (仅路径 C: 备案后)                |

> **安全提示**: 22 端口 SSH 长期建议改成自定义高端口 (比如 22022) 防扫描。

---

## 一、登录服务器 + 装环境

### 1.1 SSH 登录

```bash
# Windows PowerShell 或 Linux/Mac 终端
chmod 400 ~/Downloads/your-key.pem    # 仅 Linux/Mac
ssh -i ~/Downloads/your-key.pem root@<你的EIP>
```

> Windows 用户也可以用 MobaXterm / FinalShell / WinSCP 等图形工具。

第一次登录后强烈推荐:

```bash
# 更新系统
apt update && apt upgrade -y

# 设置时区为北京
timedatectl set-timezone Asia/Shanghai

# (可选) 新建普通用户, 后面用它操作
adduser app
usermod -aG sudo app
# 把 ssh key 复制过去
mkdir /home/app/.ssh && cp ~/.ssh/authorized_keys /home/app/.ssh/
chown -R app:app /home/app/.ssh && chmod 700 /home/app/.ssh
chmod 600 /home/app/.ssh/authorized_keys
```

### 1.2 装 Docker (用华为云镜像源, 避开 download.docker.com 被墙)

> ⚠ **不要用 `curl -fsSL https://get.docker.com | sh`**: 这个脚本会从
> `download.docker.com` 下载 GPG key, 国内 ECS 出口访问该域名经常 SSL connection
> reset。直接用华为云 apt 镜像源装。

```bash
# 1. 基础工具
apt-get update
apt-get install -y ca-certificates curl gnupg lsb-release

# 2. 用华为云镜像源下载 Docker GPG key
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://mirrors.huaweicloud.com/docker-ce/linux/ubuntu/gpg \
    | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
chmod a+r /etc/apt/keyrings/docker.gpg

# 3. 把 docker-ce 源指向华为云镜像
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://mirrors.huaweicloud.com/docker-ce/linux/ubuntu $(lsb_release -cs) stable" \
| tee /etc/apt/sources.list.d/docker.list > /dev/null

# 4. 装 Docker Engine + Compose plugin
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io \
                   docker-buildx-plugin docker-compose-plugin

# 5. 开机自启 + 给当前用户 docker 组权限
systemctl enable --now docker
usermod -aG docker $(whoami)   # 重新登录一次让组权限生效

# 6. 验证
docker --version
docker compose version
```

如果华为云镜像源访问也异常 (极少见), fallback 到阿里云:

```bash
curl -fsSL https://mirrors.aliyun.com/docker-ce/linux/ubuntu/gpg \
    | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] \
https://mirrors.aliyun.com/docker-ce/linux/ubuntu $(lsb_release -cs) stable" \
| tee /etc/apt/sources.list.d/docker.list > /dev/null
apt-get update && apt-get install -y docker-ce docker-ce-cli containerd.io \
                                     docker-buildx-plugin docker-compose-plugin
```

### 1.2.1 配置镜像加速 (拉 python:3.12-slim 等基础镜像会快很多)

```bash
mkdir -p /etc/docker
cat > /etc/docker/daemon.json <<'EOF'
{
  "registry-mirrors": [
    "https://swr.cn-east-3.myhuaweicloud.com",
    "https://docker.m.daocloud.io",
    "https://dockerproxy.com",
    "https://hub-mirror.c.163.com"
  ],
  "log-driver": "json-file",
  "log-opts": { "max-size": "20m", "max-file": "5" }
}
EOF
systemctl restart docker

# 验证镜像源生效
docker info | grep -A 4 "Registry Mirrors"
```

### 1.3 (可选) 装 Git

```bash
apt install -y git
```

---

## 二、部署应用 (路径 A — 最快, HTTP 8000 直接暴露)

```bash
# 1. 拉代码
cd /opt
git clone <你的仓库> ai-mathhelper
cd ai-mathhelper

# 2. 配 .env
cp backend/.env.example backend/.env
nano backend/.env
# 必填: DEEPSEEK_API_KEY=
# 选填: GLM_API_KEY / QWEN_API_KEY (按你的 OCR_PROVIDER 选择)

# 3. 把端口从 127.0.0.1:8000 改成 0.0.0.0:8000 (直接对外)
nano docker-compose.yml
# 把 ports: 这一行改成:
#   - "0.0.0.0:8000:8000"

# 4. 起容器 (第一次拉镜像 + 装依赖会要 3-5 分钟)
docker compose up -d --build

# 5. 看日志确认成功
docker compose logs -f app
# 看到 "Uvicorn running on http://0.0.0.0:8000" 即成功; Ctrl+C 退出日志
```

浏览器访问: **`http://<你的EIP>:8000`** — 应该能直接看到首页。

> 第一次启动后, 容器会自己跑 `setup_vendor.py` 把前端依赖下到 `data/vendor/`,
> 这一步是国内访问 unpkg/jsdelivr, 通常都没问题, 偶尔失败再 `docker compose restart app`。

---

## 三、路径 B (可选): 自签 HTTPS + 8443 — 让 iOS 也能拍照

iOS Safari **必须 HTTPS** 才允许调相机。没有域名时, 用自签证书 + 8443:

```bash
# 1. 装 nginx
apt install -y nginx

# 2. 生成自签证书 (10 年有效)
mkdir -p /etc/nginx/ssl
openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
  -keyout /etc/nginx/ssl/selfsigned.key \
  -out    /etc/nginx/ssl/selfsigned.crt \
  -subj "/CN=$(curl -s ifconfig.me)"

# 3. 写 nginx 配置 (基于 deploy/nginx.conf 简化版)
cat > /etc/nginx/sites-available/ai-mathhelper.conf <<'EOF'
upstream ai_mathhelper {
    server 127.0.0.1:8000;
    keepalive 32;
}
server {
    listen 8443 ssl http2;
    listen [::]:8443 ssl http2;
    server_name _;

    ssl_certificate     /etc/nginx/ssl/selfsigned.crt;
    ssl_certificate_key /etc/nginx/ssl/selfsigned.key;
    ssl_protocols TLSv1.2 TLSv1.3;

    client_max_body_size 16M;

    # SSE 流式
    location = /api/chat/stream {
        proxy_pass http://ai_mathhelper;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Connection "";
        proxy_buffering off;
        proxy_cache off;
        chunked_transfer_encoding on;
        proxy_read_timeout 600s;
    }
    location / {
        proxy_pass http://ai_mathhelper;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
EOF
ln -s /etc/nginx/sites-available/ai-mathhelper.conf /etc/nginx/sites-enabled/
nginx -t && systemctl restart nginx

# 4. docker-compose.yml 端口改回 127.0.0.1:8000 (只让 nginx 转发)
# 5. 安全组确保 8443 已经放行
```

访问: **`https://<你的EIP>:8443`** → 浏览器会警告"不安全", 点"高级 → 继续访问"即可。
iOS Safari 第一次也会拒绝, 需要在 **设置 → Safari → 高级 → 网站数据**
里手动信任该 IP, 或者更简单 — 接受证书安装到设备的"信任的根证书"中。

> 自签证书对**自己用/小团队**够了; 想对外正式开放就走路径 C。

---

## 四、路径 C (未来): 域名 + ICP 备案 + Let's Encrypt

等你准备正式上线再走这条路:

### 4.1 注册 + 备案

1. 在 [华为云 → 域名](https://www.huaweicloud.com/product/domain.html) 注册一个域名
   (或者从万网/腾讯云转入)
2. 用本次买的 ECS 提交**ICP 备案**: 控制台 → 备案管理
   - 个人备案: 约 3-10 个工作日
   - 企业备案: 约 7-20 个工作日
   - 期间不能用 80/443, 但 SSH 22 / 8000 / 8443 都不受影响
3. 工信部审核通过后会发短信邮件通知

### 4.2 域名解析

控制台 → 域名解析 DNS:

| 类型 | 主机记录 | 解析线路 | 记录值        | TTL |
|------|----------|----------|---------------|-----|
| A    | @        | 默认     | 你的 EIP      | 600 |
| A    | www      | 默认     | 你的 EIP      | 600 |
| A    | math     | 默认     | 你的 EIP      | 600 |

(子域名 math.your.domain 比根域名更合适, 备案以根域名为准)

### 4.3 装 Nginx + Let's Encrypt

```bash
apt install -y nginx certbot python3-certbot-nginx

# 把项目自带的 nginx.conf 拷过去 (已写好 SSE / gzip / 缓存)
cp /opt/ai-mathhelper/deploy/nginx.conf /etc/nginx/sites-available/ai-mathhelper.conf
sed -i 's/your\.domain/math.example.com/g' /etc/nginx/sites-available/ai-mathhelper.conf
ln -sf /etc/nginx/sites-available/ai-mathhelper.conf /etc/nginx/sites-enabled/
# 把默认 site 关掉, 不然会拦截 80
rm -f /etc/nginx/sites-enabled/default

nginx -t && systemctl reload nginx

# 一键申请证书 + 自动改 nginx 配置 + 自动续期
certbot --nginx -d math.example.com
```

证书每 90 天自动续期, 系统 timer 已经装好 (`systemctl status certbot.timer`)。

### 4.4 收紧 CORS

```bash
nano /opt/ai-mathhelper/backend/.env
# 改成:
#   CORS_ALLOW_ORIGINS=https://math.example.com
cd /opt/ai-mathhelper && docker compose restart app
```

---

## 五、上线后必做的事

### 5.1 防火墙 (双层防御)

华为云**安全组**已经是第一层。系统自带 ufw 作为第二层:

```bash
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 8000/tcp    # 路径 A
ufw allow 8443/tcp    # 路径 B
ufw allow 80/tcp      # 路径 C
ufw allow 443/tcp     # 路径 C
ufw enable
ufw status
```

### 5.2 备份 SQLite

```bash
# 一次性手动备份
cd /opt/ai-mathhelper
tar czf backup-$(date +%F).tar.gz data/db/

# 定期备份 (crontab -e)
0 3 * * * cd /opt/ai-mathhelper && tar czf /root/backups/db-$(date +\%F).tar.gz data/db/ && find /root/backups -mtime +30 -delete
```

### 5.3 (可选) 上传到华为云 OBS 做异地备份

```bash
# 装华为云 obsutil
wget https://obs-community.obs.cn-north-1.myhuaweicloud.com/obsutil/current/obsutil_linux_amd64.tar.gz
tar xzf obsutil_linux_amd64.tar.gz && cd obsutil_*
./obsutil config -i=<AK> -k=<SK> -e=obs.cn-north-4.myhuaweicloud.com

# 上传
./obsutil cp /root/backups/db-2026-05-20.tar.gz obs://your-bucket/backups/
```

### 5.4 监控

最简单的"还活着没"探针 (在你自己电脑上):

```bash
# Mac/Linux
*/5 * * * * curl -sf http://<EIP>:8000/api/health > /dev/null || echo "ai-mathhelper down!" | mail -s "alert" you@mail.com
```

---

## 六、常见问题 (华为云特有)

### Q1. `docker pull` 慢得令人发指

确认你装了上面的 `/etc/docker/daemon.json` 里那几个镜像源。重启 docker 后再试:

```bash
systemctl restart docker
docker pull python:3.12-slim   # 现在应该几十秒就好
```

### Q2. `pip install` 慢

写到 `~/.pip/pip.conf`:

```bash
mkdir -p ~/.pip
cat > ~/.pip/pip.conf <<'EOF'
[global]
index-url = https://mirrors.huaweicloud.com/repository/pypi/simple/
trusted-host = mirrors.huaweicloud.com
EOF
```

但其实 Docker 镜像里已经包含编译好的依赖, 你不直接用 pip, 这一条可以忽略。

### Q3. 浏览器访问 EIP 一直转圈

按这个顺序排查:

```bash
# 1. 容器还在跑吗
docker compose ps

# 2. 后端本机直连能通吗
curl -i http://127.0.0.1:8000/api/health

# 3. 在 ECS 上 curl 自己的 EIP 能通吗 (排查 docker port 转发)
curl -i http://<你的EIP>:8000/api/health

# 4. 安全组真的放行 8000 了吗
# 控制台再确认一次入方向规则有 8000

# 5. ufw 是否拦了
ufw status

# 6. 华为云的"主机安全 HSS"会不会拦? 控制台关掉 web 防火墙
```

### Q4. 容器内 setup_vendor.py 一直下载失败

```bash
docker compose exec app sh
python setup_vendor.py --force   # 看哪个 URL 失败
```

如果是 jsdelivr / unpkg 都不通 (个别国内 ECS 出口对这俩有限速), 在容器内手动用
npmmirror:

```bash
# 退出容器, 改 backend/setup_vendor.py 把 npmmirror 放最前面 (我已经做好了 fallback)
# 或者直接在能上网的机器下载 frontend/vendor/, scp 上传
scp -i your.pem -r ./frontend/vendor/ root@<EIP>:/opt/ai-mathhelper/data/vendor/
```

### Q5. 备案中能不能先用?

可以, 但只能用 8000/8443 这种非标端口。备案下来后立刻可以切到 80/443。
备案期间**域名不要解析到这台 ECS** (会被华为云预拦截), 直接用 EIP 访问。

### Q6. 想停掉降费用

```bash
# 临时停 (不释放 EIP, 仍计费 EIP 包月)
docker compose down
# 或更狠: 控制台关机 (ECS 按需计费会停止, 但系统盘 + EIP 还在计费)
# 真要省钱: 控制台释放 ECS + 释放 EIP, 数据先 tar 下来
```

---

## 七、卸载 / 迁移

```bash
# 备份
cd /opt/ai-mathhelper
tar czf ai-mathhelper-all-$(date +%F).tar.gz \
    data/db/ data/uploads/ backend/.env

# 容器和镜像清理
docker compose down -v
docker image rm ai-mathhelper:latest

# 想完全干掉
cd /opt && rm -rf ai-mathhelper
```

迁移到新机: 把 `ai-mathhelper-all-*.tar.gz` 放到新机, 解压到 `/opt/ai-mathhelper`,
跑 `docker compose up -d --build` 即可。
