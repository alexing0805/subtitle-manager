<div align="center">

# Subtitle Manager

**为 NAS、Plex 与媒体服务器设计的中文字幕自动化控制台**

[Docker Hub](https://hub.docker.com/r/alexwjxing/subtitle-manager) · [GitHub](https://github.com/alexing0805/subtitle-manager) · [快速开始](docs/quickstart.md) · [Docker Hub 文案](docs/docker-hub.md)

[![Docker Pulls](https://img.shields.io/docker/pulls/alexwjxing/subtitle-manager)](https://hub.docker.com/r/alexwjxing/subtitle-manager)
[![Docker Image Size](https://img.shields.io/docker/image-size/alexwjxing/subtitle-manager/latest)](https://hub.docker.com/r/alexwjxing/subtitle-manager)
[![CI](https://github.com/alexing0805/subtitle-manager/actions/workflows/ci.yml/badge.svg)](https://github.com/alexing0805/subtitle-manager/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/license-MIT-0f172a.svg)](LICENSE)

</div>

> Subtitle Manager 不是一个“只会抓字幕的脚本”。它更像一个围绕 **字幕搜索、下载、标准化、Plex 刷新、NASTool 联动** 组织起来的完整工作台，适合长期挂在 NAS 或媒体服务器上跑。

## 你会得到什么

| 能力 | 说明 |
|------|------|
| 电影 / 电视剧 / 动漫 | 三类媒体统一管理，不需要拆成多套工具 |
| 多字幕源搜索 | 内置 `SubHD`、`Shooter`、`Assrt`、`OpenSubtitles` |
| 自动下载 | 扫描媒体目录，发现缺失字幕后自动处理 |
| 智能重排 | 结合文件名、NFO、TMDB、季集号做匹配排序 |
| Plex 友好输出 | 下载后自动整理为更适合 Plex 的外挂字幕命名 |
| NASTool 对接 | 支持 Webhook 触发字幕下载 |
| Web 管理界面 | 支持桌面与移动端浏览器访问 |

## 工作流一图看懂

```mermaid
flowchart LR
    A[媒体文件] --> B[Subtitle Manager]
    B --> C[字幕源搜索]
    C --> D[结果重排与筛选]
    D --> E[下载与标准化]
    E --> F[Plex 友好命名]
    E --> G[NASTool / Webhook 联动]
    F --> H[Plex 刷新]
```

## 为什么这个项目更适合长期跑在 NAS 上

- 它不只关心“能不能搜到字幕”，也关心 **结果质量**、**文件命名**、**Plex 是否能直接识别**。
- 它不只支持手动按钮，也支持 **自动扫描** 与 **Webhook 触发**，适合长期无人值守。
- 它不把所有配置都绑死在容器环境变量里，很多需要持久化的设置可以通过 Web 界面管理。

## 一分钟启动

### Docker Compose

```yaml
services:
  subtitle-manager:
    image: alexwjxing/subtitle-manager:latest
    container_name: subtitle-manager
    restart: unless-stopped
    ports:
      - "18080:8080"
    environment:
      MOVIE_DIR: "/movies"
      TV_DIR: "/tvshows"
      ANIME_DIR: "/anime"
      SUBTITLE_SOURCES: "shooter,assrt,opensubtitles,subhd"
      NASTOOL_ENABLED: "false"
    volumes:
      - /path/to/movies:/movies
      - /path/to/tvshows:/tvshows
      - /path/to/anime:/anime
      - ./logs:/app/logs
      - ./data:/app/data
```

启动后访问：

- Web UI: `http://your-server:18080`
- API Docs: `http://your-server:18080/docs`
- Health: `http://your-server:18080/health`

### Docker Run

```bash
docker run -d \
  --name subtitle-manager \
  --restart unless-stopped \
  -p 18080:8080 \
  -e MOVIE_DIR="/movies" \
  -e TV_DIR="/tvshows" \
  -e ANIME_DIR="/anime" \
  -e SUBTITLE_SOURCES="shooter,assrt,opensubtitles,subhd" \
  -v /path/to/movies:/movies \
  -v /path/to/tvshows:/tvshows \
  -v /path/to/anime:/anime \
  -v $(pwd)/logs:/app/logs \
  -v $(pwd)/data:/app/data \
  alexwjxing/subtitle-manager:latest
```

## 首次配置建议

1. 先确认媒体目录挂载正确。
2. 打开设置页，补上 `TMDB_API_KEY`，这样匹配质量会明显更稳。
3. 如果你用 Plex，再补 `PLEX_SERVER_URL`、`PLEX_TOKEN` 和路径映射。
4. 如果你用 NASTool，再开启 Webhook 与安全令牌。
5. 需要持久化的配置优先通过 Web 设置页保存，不建议长期写死在 `docker-compose.yml` 的 `environment` 中。

## 常用环境变量

| 变量名 | 说明 | 默认值 |
|--------|------|--------|
| `MOVIE_DIR` | 电影目录 | `/movies` |
| `TV_DIR` | 电视剧目录 | `/tvshows` |
| `ANIME_DIR` | 动漫目录 | `/anime` |
| `SUBTITLE_SOURCES` | 启用的字幕源 | `shooter,assrt,opensubtitles,subhd` |
| `SCAN_INTERVAL` | 扫描间隔（分钟） | `30` |
| `AUTO_DOWNLOAD` | 自动下载字幕 | `true` |
| `AUTO_DOWNLOAD_DELAY_MIN_SECONDS` | 自动请求最小延迟 | `6` |
| `AUTO_DOWNLOAD_DELAY_MAX_SECONDS` | 自动请求最大延迟 | `14` |
| `NASTOOL_ENABLED` | 启用 NASTool 对接 | `false` |
| `NASTOOL_WEBHOOK_TOKEN` | Webhook 安全令牌 | 空 |
| `TMDB_API_KEY` | TMDB API Key | 空 |
| `OPENSUBTITLES_API_KEY` | OpenSubtitles API Key | 空 |
| `PLEX_SERVER_URL` | Plex 地址 | 空 |
| `PLEX_TOKEN` | Plex Token | 空 |

## NASTool / Plex 集成

### NASTool Webhook

在「设置 → 媒体库」填写容器内的媒体目录，开启「自动下载」和「NASTool 联动」，保存后用真实入库路径检查映射。左侧填写 NASTool 转移完成后的目录，右侧选择对应的字幕容器目录。两端路径相同时无需添加。使用 Link 预设时请先核对目录拼写和大小写。

发送端或通知脚本需要能向下面的地址 POST JSON。推荐转移完成后按文件发送，请求头使用 `Content-Type: application/json` 和 `X-Webhook-Token`（配置令牌时）。路径检查不会向发送端发起请求。

```json
{"type":"transfer.finished","data":{"target_path":"/media/tv/示例/Season 01/示例.S01E01.mkv"}}
```

兼容 NASTool Webhook 插件的 `type` 和 `data` 格式及原有的 `event` 格式。在「检查路径与模拟入库」选择已有视频可只读检查路径。确认模拟入库会真正搜索并写入字幕，已配置令牌时需重新输入。模拟成功只说明字幕端可以处理，仍需让 NASTool 实际转移一个视频，检查是否出现来自 NASTool 的通知。最近 20 条通知与任务只保存在内存，重启后清空。

优先使用目标路径，拒绝媒体库外路径和库根目录。子目录事件只处理直接包含的视频。每隔 3 秒检查文件大小和修改时间，最多等待约 60 秒。运行中的相同路径合并，已有中文字幕则跳过。超时或未匹配可重新发送，结果见最近活动。

如果发送端无法推送或通知易遗漏，可以独立开启「定时检查新增视频」（`WATCH_NEW_MEDIA`，默认关闭，间隔由 `SCAN_INTERVAL` 指定）。需要开启自动下载。巡检按路径发现新增文件，首次、重启、根目录或大小阈值变化时重新建立基线，不回补旧文件。停机期间的新增文件需重新通知或手动扫描。

支持事件：

- `download.completed`
- `media.scraped`
- `subtitle.missing`
- `transfer.completed`

Webhook 地址：

```text
POST /api/webhook/nastool
```

旧版也支持查询参数，可能出现在访问日志中，优先使用请求头。

```text
http://your-server:18080/api/webhook/nastool?token=your_token
```

### Plex 联动

- 下载后可自动刷新媒体项
- 支持路径映射
- 支持更适合 Plex 的外挂字幕命名格式

## 项目结构

```text
subtitle-manager/
├── backend/                 # FastAPI 后端与字幕处理逻辑
├── web/                     # Vue 3 前端
├── docs/                    # 补充文档
├── scripts/                 # 本地启动/部署辅助脚本
├── Dockerfile
├── docker-compose.yml
├── docker-compose.nas.yml
├── docker-compose.unraid.yml
├── requirements.txt
└── .env.example
```

## 文档导航

- [快速开始](docs/quickstart.md)
- [NAS 部署](docs/nas-setup.md)
- [Docker Hub 页面](https://hub.docker.com/r/alexwjxing/subtitle-manager)
- [Docker Hub 发布文案](docs/docker-hub.md)
- [发布检查清单](docs/release-checklist.md)
- [GitHub 发布建议](docs/github-publish.md)
- [贡献指南](CONTRIBUTING.md)
- [安全说明](SECURITY.md)
- [项目记忆文档（历史参考，可能滞后）](docs/project-memory.md)

## 开发与验证

```bash
# 后端语法检查
python -m py_compile backend/api_server.py backend/subtitle_manager.py

# 前端构建
cd web && npm run build

# Docker 构建
cd .. && docker build -t subtitle-manager:latest .
```

## SubHD 微信验证

1. 在电影、电视剧或动漫的搜索结果中选择 SubHD 字幕，点击「下载」。
2. 若弹出微信验证，请在微信中搜索公众号「火星研究社」，确认是 SubHD 原站指定的公众号后，向它发送弹窗里的 6 位数字。数字 5 分钟内有效。
3. 页面每 3 秒检查一次状态。确认通过后自动重试所选字幕一次。关闭弹窗会取消等待。
4. 如还需人机验证，打开「SubHD 原站下载」，完成验证后下载并解压，在搜索框下方选择「上传本地字幕」保存到当前视频。

验证仅用于当前浏览器发起的手动下载。服务端在内存中按浏览器会话保存上游 Cookie，最长保留 30 天，重启后失效。镜像域名变更时可能需要重新验证。可在「设置」中清除此浏览器的验证。自动扫描和 NASTool 遇到验证时继续尝试其他字幕源。

### 接口

手动下载接口在需要验证时返回 HTTP 202，响应包含 `wechatRequired: true` 和临时 `ticket`。以下三个 POST 接口都接收 JSON 请求体 `{"ticket":"<临时票据>"}`。请勿记录或分享验证数字及票据。

| 方法及路径 | 用途 |
| --- | --- |
| `POST /api/subhd/wechat/start` | 获取数字和剩余秒数，重复调用返回同一组数字 |
| `POST /api/subhd/wechat/status` | 查询 `verified`，确认通过时设置 HttpOnly 会话 Cookie。携带该 Cookie 重试原下载请求 |
| `POST /api/subhd/wechat/cancel` | 取消等待 |
| `DELETE /api/subhd/wechat/session` | 清除当前浏览器的本地验证会话 |

票据失效时返回 HTTP 410，请重新发起下载。会话存储适用于默认的单进程部署。

## 许可证

本项目当前使用 [MIT License](LICENSE)。

## 最后说明

- 本项目聚焦 **中文字幕下载与管理**，不负责完整媒体刮削流程。
- 某些字幕源可能会出现验证码、限流或站点波动。
- 图片字幕（如 `SUP`）体积通常明显大于文本字幕。
- 请尊重字幕作者与字幕站点的使用规则。
