# 豆包视频无水印下载（纯前端版）

手机/电脑浏览器通用。粘贴豆包视频分享链接，获取无水印下载直链。

## 原理
- 带水印：调公开播放接口 `get_play_info`（无需登录，但有水印）。
- 真无水印：带登录 Cookie 调官方下载接口 `get_download_info`，返回 `v*-videoweb-download.doubao.com` 无水印地址（仅支持你自己账号生成的视频）。
- 全部在浏览器本地完成，Cookie 仅存 localStorage，不上传任何服务器。

## 使用
1. 打开首页，粘贴豆包视频分享链接（`?video_id=` 或 `/thread/`）。
2. 想要真无水印：点开 Cookie 折叠项，粘贴豆包登录 Cookie（一次即可，自动记忆）。
3. 点解析下载。

## 部署（GitHub Pages）
推到任意 GitHub 仓库，Settings → Pages → 选 main 分支根目录 → 等待生效，得到 `https://<用户名>.github.io/<仓库名>/`。

## 免责声明
仅供解析本人拥有版权的豆包生成内容，遵守平台条款与法律法规。
