"""
豆包视频无水印解析服务
基于 GitHub 开源项目 ihmily/doubao-nomark 的解析思路复刻实现。
输入豆包视频分享链接 -> 输出无水印视频直链。
"""
import re
import urllib.parse
from typing import Optional

import httpx
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

app = FastAPI(title="豆包视频无水印解析", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- 解析核心逻辑（复刻 doubao-nomark/video.py） ----------

def get_query_params(url: str, param_name: Optional[str] = None):
    parsed = urllib.parse.urlparse(url)
    query = urllib.parse.parse_qs(parsed.query)
    if param_name is None:
        return query
    return query.get(param_name, [])


async def get_doubao_vid(url: str) -> list:
    """从 /thread/ 链接的 HTML 中提取 vid 列表"""
    headers = {
        "accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "accept-language": "zh-CN,zh;q=0.9",
        "user-agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36 Edg/148.0.0.0",
    }
    async with httpx.AsyncClient(verify=False, follow_redirects=True) as client:
        resp = await client.get(url, headers=headers, timeout=20)
        html = resp.text
    vids = re.findall(r"{\\\\?&quot;vid\\\\?&quot;:\\\\?&quot;(.*?)\\\\?&quot", html)
    if not vids:
        # 兜底：匹配常见 vid 格式
        vids = re.findall(r"v0[0-9a-z]{20,}", html)
    return list(set(vids))


HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36 NetType/WIFI MicroMessenger/7.0.20.1781(0x6700143B) "
    "WindowsWechat(0x63090c33) XWEB/14315 Flue",
    "origin": "https://www.doubao.com",
}

PARAMS = {
    "version_code": "20800",
    "language": "zh-CN",
    "device_platform": "web",
    "aid": "497858",
    "real_aid": "497858",
    "pkg_type": "release_version",
    "device_id": "",
    "pc_version": "2.51.7",
    "region": "",
    "sys_region": "",
    "samantha_web": "1",
    "use-olympus-account": "1",
    "web_tab_id": "",
}


async def doubao_video_parse(url: str) -> list:
    """解析豆包视频分享链接，返回无水印视频信息列表。"""
    # 1. 提取 vid 列表
    try:
        if "/thread/" in url:
            vid_list = await get_doubao_vid(url)
        elif "video_id=" in url:
            vid_list = get_query_params(url, "video_id")
        else:
            raise ValueError("链接格式不正确，请确保使用豆包视频分享链接（含 /thread/ 或 video_id=）")
    except (IndexError, TypeError):
        raise ValueError("链接格式不正确，请确保使用豆包视频分享链接")

    if not vid_list:
        raise ValueError("未能从链接中提取到视频 ID，请确认链接有效")

    results = []
    async with httpx.AsyncClient(verify=False, follow_redirects=True) as client:
        for vid in vid_list:
            try:
                resp = await client.post(
                    "https://www.doubao.com/samantha/media/get_play_info",
                    params=PARAMS,
                    headers=HEADERS,
                    json={"key": vid},
                    timeout=20,
                )
                result = resp.json()
            except httpx.RequestError as e:
                raise ValueError(f"网络请求失败: {e}")
            except Exception as e:
                raise ValueError(f"解析返回异常: {e}")

            if result.get("code") not in (0, None) or "data" not in result:
                msg = result.get("message") or "链接已失效或无权限"
                raise KeyError(f"解析失败（{msg}）")

            data = result["data"]
            media = data.get("original_media_info", {})
            meta = media.get("meta", {})
            url_out = media.get("main_url", "")
            results.append({
                "width": meta.get("width"),
                "height": meta.get("height"),
                "definition": meta.get("definition"),
                "duration": meta.get("duration"),
                "poster_url": data.get("poster_url"),
                "url": url_out,
                # 带水印标识说明：get_play_info 返回的地址带 lr=video_gen_watermark_dyn
                "watermark": "video_gen_watermark_dyn" in url_out,
            })
    return results


# ---------- 真无水印路径：需登录态调 get_download_info ----------

DOWNLOAD_API_PARAMS = (
    "aid=497858&device_platform=web&samantha_web=1&use-olympus-account=1"
    "&version_code=20800&pkg_type=release_version"
)


async def doubao_video_parse_nomark(url: str, cookie: str) -> list:
    """用登录态 cookie 调 get_download_info，拿真无水印下载地址。"""
    vid_list = get_query_params(url, "video_id")
    if not vid_list and "/thread/" in url:
        vid_list = await get_doubao_vid(url)
    if not vid_list:
        raise ValueError("链接中未找到 video_id")
    target_vid = str(vid_list[0])

    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) "
        "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 MicroMessenger/8.0.40",
        "origin": "https://www.doubao.com",
        "Referer": "https://www.doubao.com/",
    }
    if cookie:
        headers["Cookie"] = cookie

    # 递归在节点树里找匹配 vid 的节点 id（node_id）
    def find_node_id(nodes, vid):
        for n in (nodes or []):
            if str(n.get("key")) == vid or str(n.get("id")) == vid:
                return n.get("id")
            # 节点内嵌 video.vid
            if n.get("video", {}).get("vid") and str(n["video"]["vid"]) == vid:
                return n.get("id")
            # 递归子节点
            child = find_node_id(n.get("children"), vid)
            if child:
                return child
        return None

    async with httpx.AsyncClient(verify=False, follow_redirects=True) as client:
        # 1) 创作根节点
        r1 = await client.post(
            f"https://www.doubao.com/samantha/aispace/homepage?{DOWNLOAD_API_PARAMS}",
            headers=headers, json={}, timeout=20)
        h1 = r1.json()
        if h1.get("code") not in (0, None):
            raise KeyError(f"需登录态：{h1.get('message') or '请填入豆包登录 cookie'}")
        root_id = None
        for c in (h1.get("data", {}).get("children") or []):
            if c.get("name") == "我的创作":
                root_id = c.get("id")
        if not root_id:
            raise KeyError("未找到『我的创作』节点，可能 cookie 无效或非创作者账号")

        # 2) 遍历创作列表，用 vid 找 node_id（分页翻找）
        node_id = None
        for size in (50, 100, 200):
            r2 = await client.post(
                f"https://www.doubao.com/samantha/aispace/node_info?{DOWNLOAD_API_PARAMS}",
                headers=headers,
                json={"node_id": root_id, "need_full_path": True, "size": size,
                      "sort_param": {"need_sort_config": True, "sort_order": 1, "sort_type": 0}},
                timeout=20)
            h2 = r2.json()
            node_id = find_node_id(h2.get("data", {}).get("children"), target_vid)
            if node_id:
                break
        if not node_id:
            raise KeyError("未在『我的创作』中找到该视频（仅支持你自己账号生成的视频）")

        # 3) 拿下载信息（真无水印）
        r3 = await client.post(
            f"https://www.doubao.com/samantha/aispace/get_download_info?{DOWNLOAD_API_PARAMS}",
            headers=headers, json={"requests": [{"node_id": node_id}]}, timeout=20)
        h3 = r3.json()
        if h3.get("code") not in (0, None):
            raise KeyError(f"获取下载信息失败：{h3.get('message')}")
        infos = (h3.get("data", {}) or {}).get("download_infos") or []
        if not infos:
            raise KeyError("未返回下载地址（该视频可能不支持无水印下载）")
        url_out = infos[0].get("main_url")
        if not url_out:
            raise KeyError("下载地址为空")

        # 取首帧图作为 poster（若有）
        poster = infos[0].get("poster_url") or infos[0].get("cover_url")
        return [{
            "width": infos[0].get("width"),
            "height": infos[0].get("height"),
            "definition": infos[0].get("definition") or (f"{infos[0].get('width')}p" if infos[0].get('width') else ""),
            "duration": infos[0].get("duration"),
            "poster_url": poster,
            "url": url_out,
            "watermark": "video_gen_watermark_dyn" in url_out,
        }]


# ---------- API 路由 ----------

@app.get("/api/parse")
async def api_parse(url: str = Query(..., description="豆包视频分享链接"),
                    cookie: str = Query("", description="可选：豆包登录 cookie（用于真无水印）")):
    # 优先真无水印路径（需要 cookie）
    if cookie:
        try:
            videos = await doubao_video_parse_nomark(url, cookie)
            return {"success": True, "videos": videos, "mode": "nomark"}
        except Exception as e:
            return {"success": False, "error": f"真无水印失败：{e}（可留空 cookie 用带水印方式）", "mode": "nomark"}
    try:
        videos = await doubao_video_parse(url)
        return {"success": True, "videos": videos, "mode": "watermark"}
    except Exception as e:
        return {"success": False, "error": str(e), "mode": "watermark"}


@app.get("/", response_class=HTMLResponse)
async def index():
    with open("index.html", "r", encoding="utf-8") as f:
        return f.read()


import os
if os.path.isdir("static"):
    app.mount("/static", StaticFiles(directory="static"), name="static")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
