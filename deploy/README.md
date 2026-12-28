# 腾讯云单用户部署 · yang1108.sryze.cc

以下按全新 Ubuntu 22.04/24.04、Python 3.10+、systemd、nginx 直接终止 HTTPS 编写。域名 A 记录指向实例公网 IPv4，示例只监听 IPv4。已有 nginx 站点时先检查域名冲突，确保默认 TLS 站点也只允许 TLS 1.2/1.3。

## 1. 主机与代码

腾讯云安全组和主机防火墙入站只开 TCP 22（限管理 IP）、80、443。确认 SSH 端口及来源规则后再启用防火墙。不要放行 8787。私有仓库需先配置当前用户的只读 Git 访问权限。

```bash
sudo apt update
sudo apt install -y git python3 nginx certbot ufw
sudo ufw default deny incoming
sudo ufw allow from "${SSH_CLIENT%% *}" to any port 22 proto tcp
sudo ufw allow 80/tcp
sudo ufw allow 443/tcp
sudo ufw enable

sudo useradd --system --user-group --home-dir /nonexistent --shell /usr/sbin/nologin paulwei
git clone https://github.com/Young1108/paulwei-crypto-skill.git
sudo mv paulwei-crypto-skill /opt/paulwei
cd /opt/paulwei
sudo install -d -o paulwei -g paulwei -m 0700 /opt/paulwei/data
```

使用已包含本改动的版本。代码由部署用户管理，服务账号需要目录遍历和代码读取权限，持久写权限仅给 data（账本、备份、策略实验室、导师配置及会话）。备份时保护好其中的导师密钥。

## 2. 凭据与服务

在仓库根目录执行 `python3 scripts/paper_auth.py` 可单独生成随机盐 PBKDF2-SHA256 哈希（60 万次）。以下命令从终端隐藏读取强密码并直接写入环境文件。可将示例用户名 trader 换为自己的英数字用户名。

```bash
sudo install -d -m 0700 /etc/paulwei
sudo install -m 0600 /dev/null /etc/paulwei/paper.env
hash=$(python3 scripts/paper_auth.py) && \
  printf 'PAPER_AUTH_USER=trader\nPAPER_AUTH_PASSWORD_HASH=%s\n' "$hash" | sudo tee /etc/paulwei/paper.env >/dev/null
unset hash
sudo stat -c '%U %a' /etc/paulwei/paper.env  # root 600
sudo install -m 0644 deploy/paulwei.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now paulwei
sudo systemctl status paulwei
curl -i http://127.0.0.1:8787/api/health  # 401
```

服务使用 `--behind-nginx` 强制认证及 Secure Cookie，仅信任本机 nginx 覆盖写入的 X-Real-IP。用户名、哈希缺失或格式错误会拒绝启动。修改凭据后运行 `sudo systemctl restart paulwei`，全部内存会话失效。用 `sudo journalctl -u paulwei -n 50` 查看启动日志。仅在本地开发直接运行、监听 127.0.0.1 且两个变量均未设置时免登录。

## 3. 证书和站点

先用临时 HTTP 站点完成 ACME 验证。下列命令从站点模板提取首个 server 块，获得证书后再启用完整配置。

```bash
sudo mkdir -p /var/www/acme
sed -n '/^server {/,/^}/p; /^}/q' deploy/paulwei.conf | sudo tee /etc/nginx/sites-available/paulwei >/dev/null
sudo ln -s /etc/nginx/sites-available/paulwei /etc/nginx/sites-enabled/paulwei
sudo nginx -t && sudo systemctl reload nginx
sudo certbot certonly --webroot -w /var/www/acme -d yang1108.sryze.cc
# 核对 certbot 输出的证书与私钥路径，必要时调整模板中的路径
sudo install -m 0644 deploy/paulwei.conf /etc/nginx/sites-available/paulwei
sudo nginx -t && sudo systemctl reload nginx
sudo install -d /etc/letsencrypt/renewal-hooks/deploy
printf '%s\n' '#!/bin/sh' 'nginx -t && systemctl reload nginx' | sudo tee /etc/letsencrypt/renewal-hooks/deploy/reload-nginx >/dev/null
sudo chmod 0755 /etc/letsencrypt/renewal-hooks/deploy/reload-nginx
sudo systemctl enable --now certbot.timer
sudo certbot renew --dry-run
```

nginx 直接接收客户端连接。若前面再加 CDN 或负载均衡，先按代理商提供的可信来源网段配置真实 IP，否则多个用户会共享限速。CSP 允许页面现有内联样式，脚本仅允许本站。

## 4. 部署后验证

```bash
curl -i http://yang1108.sryze.cc/                 # 301 到 HTTPS
curl -i https://yang1108.sryze.cc/                # 303 到 /login
curl -i https://yang1108.sryze.cc/api/health      # 401 JSON
curl -i https://yang1108.sryze.cc/api/events      # 401
sudo ss -lntp | grep 8787                         # 仅 127.0.0.1
```

- 无痕窗口打开首页，输入错误密码应显示统一失败提示。连续失败 5 次后该 IP 锁定 15 分钟，nginx 也会对短时密集请求返回 429。
- 正确登录后检查 Cookie 的 Secure、HttpOnly、SameSite=Lax 和 Path=/，确认 /api/health 返回 200，/api/events 持续收到心跳。会话固定有效 24 小时。
- 在浏览器开发者工具中保留一次已登录的健康检查请求，退出登录后用原 Cookie 重发，应返回 401。刷新首页应回到登录页。不要把 Cookie 粘贴到日志或工单。

## 可选：Fail2ban

安装 `sudo apt install fail2ban`。创建 `/etc/fail2ban/filter.d/paulwei.conf`，匹配 nginx combined 日志中登录失败与限速响应。

```ini
[Definition]
failregex = ^<HOST> - \S+ \[.*?\] "POST /login(?:\?\S*)? HTTP/[^"]+" (?:401|429)\s
ignoreregex =
```

创建 `/etc/fail2ban/jail.d/paulwei.local`。

```ini
[paulwei]
enabled = true
port = http,https
filter = paulwei
logpath = /var/log/nginx/paulwei.access.log
maxretry = 5
findtime = 900
bantime = 900
```

执行 `sudo fail2ban-client -t && sudo systemctl restart fail2ban`，再用 `sudo fail2ban-client status paulwei` 核对。共享出口可能连带封禁其他人。
