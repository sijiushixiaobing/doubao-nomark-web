// Cloudflare Worker: 豆包视频解析代理
// 作用：作为前端与豆包接口之间的中转，解决 CORS

const AID = "497858";
const BASE = "https://www.doubao.com";
const DOWNLOAD_API_PARAMS = `aid=${AID}&device_platform=web&samantha_web=1&use-olympus-account=1&version_code=20800&pkg_type=release_version`;
const PLAY_API_PARAMS = `version_code=20800&language=zh-CN&device_platform=web&aid=${AID}&real_aid=${AID}&pkg_type=release_version&pc_version=2.51.7&samantha_web=1&use-olympus-account=1`;

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, X-Cookie",
};

function jsonResp(data, status = 200) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { ...CORS, "Content-Type": "application/json" },
  });
}

function findNodeId(nodes, vid) {
  for (const n of (nodes || [])) {
    if (String(n.key) === vid || String(n.id) === vid) return n.id;
    if (n.video && n.video.vid && String(n.video.vid) === vid) return n.id;
    const c = findNodeId(n.children, vid);
    if (c) return c;
  }
  return null;
}

async function parseNoMark(vid, cookie) {
  const H = { "Content-Type": "application/json", Referer: BASE + "/", Cookie: cookie };
  const homeRes = await fetch(`${BASE}/samantha/aispace/homepage?${DOWNLOAD_API_PARAMS}`, {
    method: "POST", headers: H, body: "{}",
  });
  const home = await homeRes.json();
  if (home.code !== 0 && home.code != null) throw new Error("需登录态：" + (home.message || "cookie 无效"));

  let root = null;
  for (const c of (home.data?.children || [])) if (c.name === "我的创作") root = c.id;
  if (!root) throw new Error("未找到我的创作节点");

  let nodeId = null;
  for (const size of [50, 100, 200]) {
    const nodeRes = await fetch(`${BASE}/samantha/aispace/node_info?${DOWNLOAD_API_PARAMS}`, {
      method: "POST", headers: H,
      body: JSON.stringify({
        node_id: root, need_full_path: true, size,
        sort_param: { need_sort_config: true, sort_order: 1, sort_type: 0 },
      }),
    });
    const node = await nodeRes.json();
    nodeId = findNodeId(node.data?.children, vid);
    if (nodeId) break;
  }
  if (!nodeId) throw new Error("未在『我的创作』中找到该视频（仅支持你自己账号生成的视频）");

  const infoRes = await fetch(`${BASE}/samantha/aispace/get_download_info?${DOWNLOAD_API_PARAMS}`, {
    method: "POST", headers: H,
    body: JSON.stringify({ requests: [{ node_id: nodeId }] }),
  });
  const info = await infoRes.json();
  if (info.code !== 0 && info.code != null) throw new Error("获取下载信息失败：" + info.message);
  const di = info.data?.download_infos || [];
  if (!di.length) throw new Error("未返回下载地址");
  const url = di[0].main_url;
  if (!url) throw new Error("下载地址为空");

  return { url, meta: di[0], watermark: url.includes("video_gen_watermark_dyn") };
}

async function parseWatermark(vid) {
  const H = { "Content-Type": "application/json" };
  const r = await fetch(`${BASE}/samantha/media/get_play_info?${PLAY_API_PARAMS}`, {
    method: "POST", headers: H, body: JSON.stringify({ key: vid }),
  });
  const d = await r.json();
  if (d.code !== 0 && d.code != null) throw new Error(d.message || "解析失败");
  const mi = d.data?.original_media_info || d.data?.media_info?.[0] || {};
  const url = mi.main_url;
  if (!url) throw new Error("未获取到视频地址");
  return { url, meta: mi.meta || {}, watermark: url.includes("video_gen_watermark_dyn") };
}

function extractVid(url) {
  try {
    const u = new URL(url);
    const v = u.searchParams.get("video_id");
    if (v) return v;
  } catch {}
  return null;
}

// 从 /thread/ 页面 HTML 中提取 vid（兜底：豆包页面里嵌的有 vid 字段）
async function extractVidFromThread(url) {
  try {
    const r = await fetch(url, {
      headers: { "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36" },
    });
    const html = await r.text();
    const m = html.match(/vid["'=:\\]+\s*([0-9a-z]{20,})/i)
            || html.match(/v0[0-9a-z]{20,}/i);
    return m ? (m[1] || m[0]) : null;
  } catch { return null; }
}

export default {
  async fetch(request) {
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: CORS });
    }

    const u = new URL(request.url);
    if (!u.pathname.endsWith("/parse")) {
      return jsonResp({ error: "not found" }, 404);
    }

    const url = u.searchParams.get("url");
    const cookie = request.headers.get("X-Cookie") || u.searchParams.get("cookie") || "";
    let vid = extractVid(url || "");
    if (!vid && url && url.includes("/thread/")) {
      vid = await extractVidFromThread(url);
    }
    if (!vid) return jsonResp({ success: false, error: "链接中未找到 video_id" });

    try {
      let res, nomark = false;
      if (cookie) {
        try {
          res = await parseNoMark(vid, cookie);
          nomark = !res.watermark;
        } catch (e) {
          return jsonResp({ success: false, error: "真无水印失败：" + e.message, mode: "nomark" });
        }
      } else {
        res = await parseWatermark(vid);
      }
      return jsonResp({
        success: true,
        mode: cookie ? (nomark ? "nomark" : "watermark") : "watermark",
        videos: [{
          url: res.url,
          width: res.meta.width,
          height: res.meta.height,
          definition: res.meta.definition,
          duration: res.meta.duration,
          poster_url: res.meta.poster_url || res.meta.cover_url,
          watermark: res.watermark,
        }],
      });
    } catch (e) {
      return jsonResp({ success: false, error: e.message }, 400);
    }
  },
};