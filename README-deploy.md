# Ubuntu 生产环境部署指南

本文档说明如何把当前 Flask 题库项目部署到 Ubuntu 云服务器，并通过 Docker Compose、Nginx 和 GitHub Actions 实现生产运行与自动部署。

## 1. 项目技术栈识别

当前项目是 Python Flask 后端项目：

- 后端框架：Flask
- 生产运行：Gunicorn
- 数据存储：SQLite
- 文件上传：本地上传目录
- 文档解析：PyMuPDF、python-docx、python-pptx
- AI 接口：OpenAI Python SDK，兼容 DeepSeek/OpenAI 风格接口
- 前端：Flask templates + static 静态资源

项目不需要 Node.js、MySQL、Redis 或 PostgreSQL 才能运行。生产部署默认继续使用 SQLite，并通过 Docker volume 持久化 `questions.db`、`uploads/` 和 `settings.json`。

## 2. 购买 Ubuntu 云服务器

在任意云厂商购买 Ubuntu 服务器，例如 Ubuntu 22.04 LTS 或 Ubuntu 24.04 LTS。

建议配置：

- CPU：1 核或以上
- 内存：1 GB 或以上
- 磁盘：20 GB 或以上
- 系统：Ubuntu 22.04 LTS / 24.04 LTS

安全组或防火墙需要开放：

- `22`：SSH 登录
- `80`：HTTP 访问
- `443`：HTTPS 访问

## 3. 登录服务器

```bash
ssh root@你的服务器公网IP
```

如果使用普通用户：

```bash
ssh ubuntu@你的服务器公网IP
```

## 4. 安装 Docker

```bash
sudo apt update
sudo apt install -y ca-certificates curl gnupg
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

验证安装：

```bash
docker --version
docker compose version
```

如果使用非 root 用户，加入 docker 用户组：

```bash
sudo usermod -aG docker $USER
newgrp docker
```

## 5. 安装 Nginx

```bash
sudo apt install -y nginx
sudo systemctl enable nginx
sudo systemctl start nginx
```

检查状态：

```bash
sudo systemctl status nginx
```

## 6. 克隆 GitHub 项目到 /opt/myproject

```bash
sudo mkdir -p /opt/myproject
sudo chown -R $USER:$USER /opt/myproject
git clone https://github.com/wangyong-creater/exam_review.git /opt/myproject
cd /opt/myproject
```

如果目录已经存在：

```bash
cd /opt/myproject
git pull
```

## 7. 配置 .env

复制示例环境变量：

```bash
cp .env.example .env
```

编辑 `.env`：

```bash
nano .env
```

推荐至少修改：

```env
PORT=5000
APP_HOST_PORT=5000
SECRET_KEY=请替换为随机长字符串
DATA_DIR=/app/data
DEEPSEEK_API_KEY=你的AI服务APIKey
DEEPSEEK_BASE_URL=https://api.deepseek.com/v1
DEEPSEEK_MODEL=deepseek-chat
```

生成随机 `SECRET_KEY`：

```bash
openssl rand -hex 32
```

不要把真实 `.env` 提交到 GitHub。

## 8. 启动 Docker Compose

```bash
cd /opt/myproject
docker compose up -d --build
```

查看容器状态：

```bash
docker compose ps
```

查看应用日志：

```bash
docker compose logs -f app
```

当前 Compose 配置会把容器的 `5000` 端口映射到服务器本机 `127.0.0.1:5000`，由 Nginx 对外提供 `80/443` 访问。

## 9. 配置 Nginx 反向代理

复制项目里的 Nginx 示例配置：

```bash
sudo cp /opt/myproject/nginx/myproject.conf /etc/nginx/sites-available/myproject.conf
```

编辑配置，把 `example.com` 替换成你的真实域名：

```bash
sudo nano /etc/nginx/sites-available/myproject.conf
```

启用站点：

```bash
sudo ln -sf /etc/nginx/sites-available/myproject.conf /etc/nginx/sites-enabled/myproject.conf
sudo nginx -t
sudo systemctl reload nginx
```

此时可以通过下面地址访问：

```text
http://你的服务器公网IP
http://你的域名
```

## 10. 开放服务器安全组端口

在云服务器控制台的安全组或防火墙中放行：

- `22/tcp`：SSH
- `80/tcp`：HTTP
- `443/tcp`：HTTPS

如果服务器启用了 `ufw`，可以执行：

```bash
sudo ufw allow OpenSSH
sudo ufw allow 'Nginx Full'
sudo ufw enable
sudo ufw status
```

## 11. 配置域名解析

在域名服务商控制台添加 DNS 解析：

```text
类型：A
主机记录：@
记录值：你的服务器公网IP
```

如果需要 `www`：

```text
类型：A
主机记录：www
记录值：你的服务器公网IP
```

等待 DNS 生效后访问：

```text
http://example.com
```

## 12. 使用 Certbot 配置 HTTPS

安装 Certbot：

```bash
sudo apt install -y certbot python3-certbot-nginx
```

申请 HTTPS 证书：

```bash
sudo certbot --nginx -d example.com
```

如果有 `www`：

```bash
sudo certbot --nginx -d example.com -d www.example.com
```

测试自动续期：

```bash
sudo certbot renew --dry-run
```

## 13. 配置 GitHub Secrets

自动部署脚本已在本地生成为 `.github/workflows/deploy.yml`。建议先完成服务器初始化和 GitHub Secrets 配置，再提交并推送这个 workflow 文件。启用后，当 `main` 分支收到 push，GitHub Actions 会通过 SSH 登录服务器并执行：

```bash
cd /opt/myproject
git pull
docker compose down
docker compose up -d --build
```

你需要在 GitHub 仓库中配置 Secrets：

```text
Settings -> Secrets and variables -> Actions -> New repository secret
```

添加以下 Secrets：

```text
SERVER_HOST      服务器公网 IP 或域名
SERVER_USER      SSH 用户名，例如 root 或 ubuntu
SERVER_SSH_KEY   SSH 私钥内容
SERVER_PORT      SSH 端口，通常是 22
```

生成部署密钥示例：

```bash
ssh-keygen -t ed25519 -C "github-actions-deploy" -f ~/.ssh/myproject_deploy
```

把公钥添加到服务器：

```bash
ssh-copy-id -i ~/.ssh/myproject_deploy.pub 用户名@服务器公网IP
```

把私钥内容填入 GitHub Secret `SERVER_SSH_KEY`：

```bash
cat ~/.ssh/myproject_deploy
```

确保服务器上的 `/opt/myproject` 已经能正常 `git pull`。如果仓库是私有仓库，还需要给服务器配置可拉取仓库的 SSH key 或 GitHub token。

## 14. 如何更新项目

本地修改代码后提交并推送：

```bash
git add .
git commit -m "update project"
git push origin main
```

如果已经提交并启用了 `.github/workflows/deploy.yml`，GitHub Actions 会自动登录服务器部署。

也可以在服务器手动更新：

```bash
cd /opt/myproject
git pull
docker compose down
docker compose up -d --build
```

## 15. 如何查看日志

查看应用日志：

```bash
cd /opt/myproject
docker compose logs -f app
```

查看 Nginx 日志：

```bash
sudo tail -f /var/log/nginx/access.log
sudo tail -f /var/log/nginx/error.log
```

查看容器状态：

```bash
docker compose ps
```

## 16. 如何重启项目

重启应用容器：

```bash
cd /opt/myproject
docker compose restart app
```

完全重建并启动：

```bash
cd /opt/myproject
docker compose down
docker compose up -d --build
```

重启 Nginx：

```bash
sudo systemctl restart nginx
```

## 17. 数据持久化说明

`docker-compose.yml` 使用命名卷 `app_data` 挂载到容器内 `/app/data`，用于保存：

- SQLite 数据库：`/app/data/questions.db`
- 上传文件：`/app/data/uploads`
- 本地设置：`/app/data/settings.json`

只要不删除 Docker volume，应用数据就不会因为容器重建而丢失。

查看 volume：

```bash
docker volume ls
```

备份 volume 可使用：

```bash
docker run --rm -v myproject_app_data:/data -v $(pwd):/backup alpine tar czf /backup/app_data_backup.tar.gz -C /data .
```

注意：如果项目目录名不同，Docker volume 名称可能不是 `myproject_app_data`，请以 `docker volume ls` 显示结果为准。

## 18. 常见问题

如果网页打不开：

```bash
docker compose ps
docker compose logs -f app
sudo nginx -t
sudo systemctl status nginx
```

如果端口被占用：

```bash
sudo lsof -i :80
sudo lsof -i :5000
```

如果修改了 `.env`：

```bash
docker compose down
docker compose up -d --build
```
