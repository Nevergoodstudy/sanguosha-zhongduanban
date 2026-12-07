# WebSocket TLS (WSS) 配置指南

## 局域网服务端直接启用 TLS

准备 PEM 证书链和私钥。证书须覆盖玩家连接时使用的主机名或 IP 地址，并由玩家端信任。示例通过环境变量启动服务端。

```sh
SANGUOSHA_WS_SSL_CERT=/path/to/fullchain.pem \
SANGUOSHA_WS_SSL_KEY=/path/to/privkey.pem \
sanguosha --server 127.0.0.1:8765 --lan-preview
```

连接时填写完整地址。以下示例要求证书的 Subject Alternative Name 包含 `127.0.0.1`。

```sh
sanguosha --connect wss://127.0.0.1:8765 --name 玩家一
```

服务端须同时收到 `SANGUOSHA_WS_SSL_CERT` 和 `SANGUOSHA_WS_SSL_KEY`。Python 客户端使用其默认信任库和主机名校验。使用私有 CA 时，可为客户端进程设置 `SSL_CERT_FILE=/path/to/ca.pem`，指向包含可信 CA 的 PEM 文件。

## 使用现有 Nginx 终止 TLS

### 架构

```
客户端 ──wss://──> Nginx (:443) ──ws://──> 游戏服务器 (:8765)
                    │
               TLS 终止
               证书管理
```

### 获取 TLS 证书

使用 Let's Encrypt（免费）或商业 CA。以 Certbot 为例：

```bash
sudo apt install certbot
sudo certbot certonly --standalone -d game.example.com
```

证书路径：
- 证书链: `/etc/letsencrypt/live/game.example.com/fullchain.pem`
- 私钥: `/etc/letsencrypt/live/game.example.com/privkey.pem`

### 配置 Nginx

文件: `/etc/nginx/sites-available/sanguosha`

```nginx
upstream sanguosha_ws {
    server 127.0.0.1:8765;
}

server {
    listen 443 ssl;
    server_name game.example.com;

    ssl_certificate     /etc/letsencrypt/live/game.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/game.example.com/privkey.pem;

    # TLS 安全配置
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;

    location / {
        proxy_pass http://sanguosha_ws;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # WebSocket 超时设置
        proxy_read_timeout 86400s;
        proxy_send_timeout 86400s;
    }
}

# HTTP → HTTPS 重定向
server {
    listen 80;
    server_name game.example.com;
    return 301 https://$host$request_uri;
}
```

启用配置：

```bash
sudo ln -s /etc/nginx/sites-available/sanguosha /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### Docker Compose 与宿主机 Nginx

默认 Compose 将容器的 WebSocket 端口发布到宿主机的 `127.0.0.1:8765`，可供宿主机上的 Nginx 访问。经代理连接时，单 IP 连接上限按游戏服务端看到的代理连接来源计算。

### 通过 Nginx 连接

```sh
sanguosha --connect wss://game.example.com --name 玩家一
```

## 安全建议

1. **定期续期证书**: Let's Encrypt 证书 90 天过期，配置 cron 自动续期
   ```bash
   sudo certbot renew --quiet
   ```

2. **限制 WebSocket 端口**: 仅允许 Nginx 访问 8765 端口
   ```bash
   sudo ufw allow 443/tcp
   sudo ufw deny 8765/tcp
   ```

3. **启用 HSTS**: 在 Nginx 中添加
   ```nginx
   add_header Strict-Transport-Security "max-age=31536000" always;
   ```

4. **监控证书过期**: 添加告警或使用 `certbot certificates` 定期检查
