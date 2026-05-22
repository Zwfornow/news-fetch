# 新闻提取器 (News Extractor)

一个前后端分离的日文新闻提取应用，支持网站聚合和单篇文章解析模式。采用暖色调设计，提供现代化的用户界面。

## 📋 功能特性

- ✅ 两种解析模式
  - **网站聚合模式**：从日文新闻网站首页获取多篇新闻
  - **单篇文章模式**：解析单个新闻文章链接
- ✅ 实时新闻预览和多选勾选
- ✅ 自定义新闻篇幅（1-20 篇）
- ✅ PDF 下载功能（文件名自动从首篇新闻标题生成）
- ✅ 支持 12 个主流日文新闻源
- ✅ 现代化 UI 设计
- ✅ 前后端容器化部署

## 🌐 支持的新闻源

- Yahoo! Japan News (news.yahoo.co.jp)
- NHK News Web (www3.nhk.or.jp/news/)
- 日本经济新闻 Nikkei (nikkei.com)
- 读卖新闻 (yomiuri.co.jp)
- 朝日新闻 (asahi.com)
- 每日新闻 (mainichi.jp)
- 产经新闻 (sankei.com)
- 时事通信社 (jiji.com)
- 日视 NEWS NNN (news.ntv.co.jp)
- TBS NEWS DIG (newsdig.tbs.co.jp)
- FNN Prime Online (fnn.jp)
- テレ朝 news (news.tv-asahi.co.jp)

## 🛠️ 技术栈

**后端**

- Python 3.11+
- FastAPI 框架
- requests + BeautifulSoup4（HTML 解析）
- reportlab（PDF 生成）

**前端**

- React 18
- TypeScript
- Vite（构建工具）
- CSS3（现代 UI）

**部署**

- Docker & Docker Compose
- Nginx（前端服务）
- 多容器编排

## 📦 项目结构

```
news/
├── backend/                    # Python FastAPI 后端
│   ├── app/
│   │   ├── main.py            # FastAPI 入口
│   │   ├── config.py          # 配置管理
│   │   ├── routes/            # API 路由
│   │   │   └── parse.py       # 解析接口
│   │   └── services/
│   │       ├── scraper.py     # HTML 获取
│   │       ├── pdf_generator.py
│   │       └── parsers/       # 网站解析器
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/                   # React 前端
│   ├── src/
│   │   ├── App.tsx
│   │   ├── components/        # React 组件
│   │   └── services/          # API 服务
│   ├── index.html
│   ├── package.json
│   ├── Dockerfile
│   └── nginx.conf
│
├── docker-compose.yml         # 容器编排
└── README.md
```

## 🚀 快速开始

### 前置条件

- Docker & Docker Compose
- 或者 Python 3.11+ 和 Node.js 18+

### 使用 Docker 运行（推荐）

```bash
# 克隆项目
cd news

# 创建持久化数据目录
mkdir -p data

# 构建和启动容器
docker compose up -d --build

# 查看日志
docker compose logs -f

# 访问应用
# 前端：http://localhost:3000
# 后端 API：http://localhost:8000
# API 文档：http://localhost:8000/docs
```

### 本地开发运行

**启动后端**

```bash
cd backend

# 创建虚拟环境
python3 -m venv venv
source venv/bin/activate  # macOS/Linux
# 或
venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt

# 启动 FastAPI 服务
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

**启动前端**

```bash
cd frontend

# 安装依赖
npm install

# 启动开发服务器
npm run dev

# 访问 http://localhost:5173
```

## 📖 API 文档

### 1. 解析网站新闻列表

```
POST /api/parse/websites
Content-Type: application/json

{
  "url": "news.yahoo.co.jp",
  "num_articles": 5
}

Response:
{
  "articles": [
    {
      "name": "新闻标题",
      "time": "发布时间",
      "content": "新闻内容摘要"
    }
  ],
  "source": "Yahoo Japan News",
  "count": 5
}
```

### 2. 解析单篇文章

```
POST /api/parse/article
Content-Type: application/json

{
  "url": "https://news.yahoo.co.jp/articles/..."
}

Response:
{
  "name": "文章标题",
  "time": "发布时间",
  "content": "完整文章内容"
}
```

### 3. 导出 PDF

```
POST /api/export/pdf
Content-Type: application/json

{
  "articles": [
    {
      "name": "新闻1",
      "time": "时间1",
      "content": "内容1"
    }
  ],
  "filename": "news.pdf"  // 可选
}

Response: PDF 二进制文件
```

### 4. 健康检查

```
GET /api/health

Response:
{
  "status": "healthy"
}
```

## 🎨 使用界面

### UI 设计特点

- **暖色调设计**：采用棕色系和暖白色配色，给用户温暖舒适的感受
  - 主色调：棕色梯度 (#a67c52 - #8b6f47)
  - 背景色：暖白色梯度 (#f5ede4 - #e8d4c4)
  - 文本色：棕色字体 (#5a4a42 - #6b5a52)
- **现代化设计**：平滑过渡、投影效果、响应式布局
- **易用性强**：模式切换清晰，表单操作直观

### 前端工作流

1. **选择解析模式**：在「网站聚合」和「单篇文章」之间切换
2. **输入 URL**：输入网站地址或文章链接
3. **设置篇幅**（仅网站模式）：使用滑块选择 1-20 篇
4. **点击解析**：后端处理并返回新闻列表
5. **实时预览**：展示所有新闻，点击「展开」查看完整内容
6. **勾选新闻**：选择需要下载的新闻
7. **生成 PDF**：点击按钮下载，文件名自动为首篇新闻标题

## 🔧 配置管理

### 后端配置 (`backend/app/config.py`)

```python
# 请求超时
REQUEST_TIMEOUT = 10

# 支持的新闻源
SUPPORTED_SOURCES = {
    "yahoo": "news.yahoo.co.jp",
    # ... 其他源
}
```

### 前端环境变量

```bash
# .env（本地开发）
VITE_API_URL=http://localhost:8000/api
```

说明：生产构建默认走相对路径 `/api`，由 [frontend/nginx.conf](frontend/nginx.conf) 反向代理到后端；只有本地前端单独开发时，才需要显式设置 `VITE_API_URL`。

### 后端环境变量

```bash
# SQLite 数据文件路径，默认是 backend/news_tracker.db
NEWS_DB_PATH=/data/news_tracker.db
```

## 🐳 Docker 部署

### 容器配置

```yaml
services:
  backend:
    - 端口：8000
    - 健康检查：/api/health

  frontend:
    - 端口：3000（映射到 nginx 80）
    - Nginx 反向代理 API 请求
```

### 启动命令

```bash
# 创建持久化目录
mkdir -p data

# 构建并启动容器
docker compose up -d --build

# 查看状态
docker compose ps

# 停止容器
docker compose down
```

### Ubuntu 虚拟机 Docker 部署

1. 安装 Docker 与 Compose 插件。

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-plugin git
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
```

2. 重新登录 SSH 后拉取代码。

```bash
git clone <你的仓库地址>
cd news
```

3. 创建持久化目录并启动服务。

```bash
mkdir -p data
docker compose up -d --build
```

4. 验证容器与接口。

```bash
docker compose ps
docker compose logs --tail=100 backend
curl http://127.0.0.1:3000/api/health
```

5. 放行端口后访问前端。

```bash
sudo ufw allow 22/tcp
sudo ufw allow 3000/tcp
sudo ufw enable
```

浏览器访问 `http://<Ubuntu服务器IP>:3000`。

### Ubuntu 直接部署（不用 Docker）

1. 安装系统依赖。

```bash
sudo apt update
sudo apt install -y python3 python3-venv python3-pip nodejs npm nginx git
```

2. 拉取代码并安装后端依赖。

```bash
git clone <你的仓库地址>
cd news/backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

3. 以生产路径启动后端。

```bash
cd ~/news/backend
mkdir -p ~/news/data
export NEWS_DB_PATH=~/news/data/news_tracker.db
. .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

4. 构建前端静态文件。

```bash
cd ~/news/frontend
npm install
npm run build
```

5. 配置 Nginx 托管前端并反代后端。

```nginx
server {
  listen 80;
  server_name _;

  root /home/<你的用户名>/news/frontend/dist;
  index index.html;

  location / {
    try_files $uri $uri/ /index.html;
  }

  location /api/ {
    proxy_pass http://127.0.0.1:8000/api/;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection upgrade;
  }
}
```

保存到 `/etc/nginx/sites-available/news` 后启用：

```bash
sudo ln -s /etc/nginx/sites-available/news /etc/nginx/sites-enabled/news
sudo nginx -t
sudo systemctl restart nginx
```

6. 用 systemd 托管后端，避免 SSH 断开后服务退出。

```ini
[Unit]
Description=News Extractor Backend
After=network.target

[Service]
User=<你的用户名>
WorkingDirectory=/home/<你的用户名>/news/backend
Environment=NEWS_DB_PATH=/home/<你的用户名>/news/data/news_tracker.db
ExecStart=/home/<你的用户名>/news/backend/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

保存到 `/etc/systemd/system/news-backend.service` 后执行：

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now news-backend
sudo systemctl status news-backend
```

7. 放行 Web 端口。

```bash
sudo ufw allow 22/tcp
sudo ufw allow 80/tcp
sudo ufw enable
```

浏览器访问 `http://<Ubuntu服务器IP>`。

## 🔍 故障排除

### 后端无法连接

- 检查后端容器是否运行：`docker compose ps`
- 查看后端日志：`docker compose logs backend`
- 验证 API 可用性：`curl http://localhost:8000/api/health`

### 前端无法加载

- 检查前端容器是否运行：`docker compose ps`
- 查看前端日志：`docker compose logs frontend`
- 验证 nginx 配置：检查 `frontend/nginx.conf`

### 解析失败

- 确认 URL 是否正确
- 检查网络连接
- 查看后端日志中的错误信息
- 某些网站可能需要特定的 User-Agent 或 Cookie

## 📝 后续优化

- [ ] 添加 MCP 工具自动检测和适配新网站
- [ ] 支持 JavaScript 渲染页面（Selenium）
- [ ] Redis 缓存功能
- [ ] 用户认证和收藏功能
- [ ] 搜索和过滤功能
- [ ] 自动化 CI/CD 部署
- [ ] 日志收集和监控

## 📄 许可证

MIT License

## 👥 贡献

欢迎提交 Issue 和 Pull Request！

## 📧 联系方式

有问题或建议？请提交 Issue 或 PR。
