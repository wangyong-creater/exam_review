# Exam Review

一个基于 Flask 的智能题库复习系统。项目支持上传课程资料或题库文件，自动提取文档文本，并结合 AI 将内容整理为可练习的题目，适合期末复习、章节测验整理和错题回顾。

## 功能特性

- 支持上传 `PDF`、`DOCX`、`PPTX` 和包含这些文档的 `ZIP` 文件
- 自动解析文档内容并生成结构化题目
- 支持选择题、填空题、判断题等题型练习
- 支持本地用户注册、登录和个人题库隔离
- 支持答题判分、错题记录、收藏题目和随机练习
- 支持题目搜索和学习统计
- 支持 AI 批改、题目解析和学习问答
- 支持通过环境变量或设置页面配置 DeepSeek/OpenAI 兼容接口
- 支持本地运行，也可部署到 Vercel Python Runtime

## 技术栈

- Python
- Flask
- SQLite
- PyMuPDF
- python-docx
- python-pptx
- OpenAI Python SDK
- HTML / CSS / JavaScript

## 目录结构

```text
.
├── app.py              # Flask 应用入口和路由
├── ai_service.py       # AI 题目识别、批改、解析和聊天服务
├── config.py           # 应用配置、AI 默认配置和数据库路径
├── database.py         # SQLite 数据表初始化和数据访问逻辑
├── parser.py           # PDF/DOCX/PPTX 文本解析
├── requirements.txt    # Python 依赖
├── vercel.json         # Vercel 部署配置
├── static/             # 前端静态资源
├── templates/          # Flask 页面模板
└── README.md
```

## 本地运行

1. 克隆项目：

```bash
git clone https://github.com/wangyong-creater/exam_review.git
cd exam_review
```

2. 创建并激活虚拟环境：

```bash
python -m venv .venv
```

Windows PowerShell：

```powershell
.\.venv\Scripts\Activate.ps1
```

macOS / Linux：

```bash
source .venv/bin/activate
```

3. 安装依赖：

```bash
pip install -r requirements.txt
```

4. 配置 AI 服务：

```bash
# Windows PowerShell
$env:DEEPSEEK_API_KEY="你的 API Key"
$env:DEEPSEEK_BASE_URL="https://api.deepseek.com/v1"
$env:DEEPSEEK_MODEL="deepseek-chat"
```

```bash
# macOS / Linux
export DEEPSEEK_API_KEY="你的 API Key"
export DEEPSEEK_BASE_URL="https://api.deepseek.com/v1"
export DEEPSEEK_MODEL="deepseek-chat"
```

`DEEPSEEK_BASE_URL` 和 `DEEPSEEK_MODEL` 有默认值，可按需省略。也可以在应用的设置页面中为当前用户保存 AI 配置。

5. 启动项目：

```bash
python app.py
```

默认访问地址：

```text
http://127.0.0.1:5000
```

首次打开时创建本地用户即可开始使用。第一个用户会接管旧版未归属的数据。

## 使用说明

1. 注册或登录本地账号
2. 上传 `PDF`、`DOCX`、`PPTX` 或 `ZIP` 文件
3. 系统解析文档内容，并调用 AI 识别题目
4. 进入题目页面进行练习
5. 使用错题、收藏、随机练习、搜索和统计功能复习
6. 在答题过程中可使用 AI 批改、AI 解析或 AI 问答辅助学习

## 环境变量

| 变量名 | 说明 | 默认值 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | AI 服务 API Key | 空 |
| `DEEPSEEK_BASE_URL` | OpenAI 兼容接口地址 | `https://api.deepseek.com/v1` |
| `DEEPSEEK_MODEL` | 使用的模型名称 | `deepseek-chat` |
| `VERCEL` | Vercel 运行时标识 | Vercel 自动注入 |

## 数据和隐私说明

项目会在本地运行时生成数据库和上传文件目录：

- `questions.db`
- `uploads/`
- `settings.json`
- 日志文件和进程文件

这些文件包含本地运行数据、上传资料、用户记录或配置内容，已经通过 `.gitignore` 排除，不会上传到 GitHub。

## Vercel 部署

项目包含 `vercel.json`，可使用 Vercel 的 Python Runtime 部署。部署时建议在 Vercel 项目环境变量中配置：

- `DEEPSEEK_API_KEY`
- `DEEPSEEK_BASE_URL`
- `DEEPSEEK_MODEL`

注意：Vercel Serverless 环境的本地文件系统不是持久化数据库方案。当前项目适合演示和轻量使用；如果需要长期保存用户数据和题库，建议替换为云数据库。

## Git 忽略规则

仓库不会提交以下本地或敏感内容：

- `.env` 和 `.env.*`
- `node_modules/`
- `dist/`
- `target/`
- `.idea/`
- `.vscode/`
- `.vercel/`
- `__pycache__/`
- `questions.db`
- `uploads/`
- 本地日志、进程文件和课程资源压缩包

## License

当前项目未指定开源许可证。如需公开复用，请先补充许可证文件。
