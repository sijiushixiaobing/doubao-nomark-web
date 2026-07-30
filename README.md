# 豆包视频无水印下载

手机/电脑浏览器通用。粘贴豆包视频分享链接，获取无水印下载直链。

线上地址（已部署）：https://sijiushixiaobing.github.io/doubao-nomark-web/

## 原理

- **带水印**：调公开播放接口 `get_play_info`（无需登录，但豆包服务器端烧录了水印）。
- **真·无水印**：带登录 Cookie 调官方下载接口 `get_download_info`，返回 `v*-videoweb-download.doubao.com` 无水印地址。**仅支持你自己账号生成的视频**（需在「我的创作」里能找到）。
- 前端只负责发请求，解析逻辑在后端/Worker 里（豆包接口无 CORS 头，浏览器不能直接跨域调）。

## 使用

1. 打开网页，粘贴豆包分享链接（`?video_id=xxx` 或 `doubao.com/thread/xxx`）。
2. 想要真无水印：点开「Cookie」折叠项，粘贴豆包登录 Cookie（仅本机记忆一次）。
3. 点「解析下载」，可直接预览 / 下载 / 复制直链。

> 不填 Cookie → 拿到带水印版本；填 Cookie → 拿官方无水印版本。

## 后端选择（重要）

页面默认填了一个**沙盒临时后端**（预览隧道），会随会话失效。请换成你自己的稳定后端，二选一：

### 方案 A：Cloudflare Worker（推荐，免费且永久）

> 由于部署用的 Cloudflare 令牌限制了 IP，本工具无法自动代部署，需你手动粘贴一次。

1. 打开 https://dash.cloudflare.com/ 登录，进入 **Workers & Pages → Create Worker**。
2. 把本项目 `worker.js` 的全部内容复制粘贴进编辑器，覆盖默认代码，点 **Deploy**。
3. 部署后会得到类似 `https://doubao-nomark.<你的子域>.workers.dev` 的地址。
4. 回到网页，点开「后端设置」，把这个 Worker 地址填进去（自动记忆）。

`worker.js` 同时支持 `/parse`（Worker 模式）与转发 `/api/parse`，前端会自动兼容。

### 方案 B：Python 后端（自托管）

```bash
pip install fastapi uvicorn httpx
python3 app.py        # 见 legacy-backend/app.py，监听 0.0.0.0:8000
```

然后在网页「后端设置」填 `http://<你的服务器>:8000` 即可。

## 关于第三方接口 api.cxzja.cn

该站虽有「豆包系列」免费接口，但其在线测试受极验验证码保护、直接调用 `/api/` 需 token，无法在后端免验证自动化调用，故本工具未依赖它。

## 免责声明

仅供解析你本人拥有版权的豆包生成内容，遵守平台条款与中华人民共和国相关法律法规。
