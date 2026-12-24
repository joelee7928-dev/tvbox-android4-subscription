#!/usr/bin/env python3
"""Generate Android 4.x-compatible TVBox subscription.

Sources: qist/tvbox + joelee7928/tvbox (top-level config files) and
http://120.46.147.127/tvbox/sources.json (TVBox4.1+ built-in sources).
Keeps only type0 (XML collect API) / type1 (JSON collect API) sites;
type3 spider/drpy sites are incompatible with Android 4.x and dropped.
lives/parses/flags come from base.json (curated template).
"""
import base64, json, re, sys, urllib.request
from urllib.parse import quote as _q
from urllib.parse import urlparse, quote

UA = {"User-Agent": "Mozilla/5.0"}
ADULT = re.compile(r"成人|福利|情色|约爱|伦理|9918|porn|\bav\b", re.I)
SKIP_FILES = {"9918.json", "99188.json", "0707.json", "all.json", "tvbox.json", "js.json"}

def fetch(url, timeout=30):
    req = urllib.request.Request(quote(url, safe=":/?&=#%"), headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")

def parse_lenient(text):
    text = text.strip().lstrip("\ufeff")
    # strip // comments outside strings (rough, configs commonly have them)
    try:
        return json.loads(text)
    except Exception:
        pass
    cleaned = re.sub(r"(?m)^\s*//.*$", "", text)
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    try:
        return json.loads(cleaned)
    except Exception:
        return None

def repo_files(repo):
    data = json.loads(fetch(f"https://api.github.com/repos/{repo}/contents/"))
    out = []
    for item in data:
        name = item["name"]
        if item["type"] == "file" and (name.endswith(".json") or name.endswith(".txt")) \
           and name not in SKIP_FILES and item.get("download_url"):
            out.append((name, item["download_url"]))
    return out

def norm_key(api):
    p = urlparse(api)
    path = re.sub(r"/(at/(xml|json)|from/[^/]+)/?$", "/", p.path)
    return (p.hostname or "") + path.rstrip("/")

def clean_name(name):
    name = re.sub(r"[^\u4e00-\u9fffA-Za-z0-9 _\-·()（）]", "", str(name)).strip()
    return name or "未命名"

def collect():
    sites = {}  # norm_key -> site dict
    stats = {"files": 0, "seen": 0}
    def add(name, typ, api, cats=None):
        if typ not in (0, 1) or not isinstance(api, str):
            return
        api = api.strip()
        if not api.startswith(("http://", "https://")) or api.endswith(".js") or "csp_" in api:
            return
        if ADULT.search(name or "") or ADULT.search(api):
            return
        stats["seen"] += 1
        k = norm_key(api)
        cand = {"name": clean_name(name), "type": typ, "api": api}
        if cats:
            cand["categories"] = cats
        old = sites.get(k)
        if old is None:
            sites[k] = cand
        else:
            # prefer type1, then http
            score = lambda s: (s["type"] == 1, s["api"].startswith("http://"))
            if score(cand) > score(old):
                sites[k] = cand
    for repo in ("qist/tvbox", "joelee7928/tvbox"):
        for name, url in repo_files(repo):
            try:
                cfg = parse_lenient(fetch(url))
            except Exception as e:
                print(f"skip {repo}/{name}: {e}", file=sys.stderr); continue
            if not isinstance(cfg, dict) or "sites" not in cfg:
                try:
                    text = fetch(url)
                except Exception:
                    continue
                found = re.findall(r'"name"\s*:\s*"([^"]+)"[^}]*?"type"\s*:\s*([01])\b[^}]*?"api"\s*:\s*"(https?://[^"]+)"', text)
                found += [(n, t, a) for a, t, n in re.findall(r'"api"\s*:\s*"(https?://[^"]+)"[^}]*?"type"\s*:\s*([01])\b[^}]*?"name"\s*:\s*"([^"]+)"', text)]
                if found:
                    stats["files"] += 1
                    for n, t, a in found:
                        add(n, int(t), a)
                continue
            stats["files"] += 1
            for s in cfg.get("sites") or []:
                if isinstance(s, dict):
                    add(s.get("name"), s.get("type"), s.get("api"), s.get("categories"))
    # TVBox4.1+ built-in sources (base64 payload)
    try:
        raw = json.loads(fetch("http://120.46.147.127/tvbox/sources.json"))
        payload = json.loads(base64.b64decode(raw["payload"]).decode("utf-8-sig"))
        for s in payload.get("sources", []):
            for u in s.get("baseUrls", [])[:1]:
                add(s.get("name"), 1, u)
    except Exception as e:
        print(f"skip 120 source: {e}", file=sys.stderr)
    result = sorted(sites.values(), key=lambda s: (s["api"].startswith("https://"), s["name"]))
    out = []
    for i, s in enumerate(result, 1):
        host = re.sub(r"[^a-z0-9]+", "_", (urlparse(s["api"]).hostname or "").lower()).strip("_")
        entry = {"key": f"a4_{i:03d}_{host}", "name": s["name"] + (" (https)" if s["api"].startswith("https://") else ""),
                 "type": s["type"], "api": s["api"], "searchable": 1, "quickSearch": 1, "filterable": 1}
        if s.get("categories"):
            entry["categories"] = s["categories"]
        out.append(entry)
    print(f"files={stats['files']} candidates={stats['seen']} kept={len(out)}", file=sys.stderr)
    return out

DOUBAN_CATS = [("hot_movie", "热门电影", "movie", "热门"), ("hot_tv", "热门电视剧", "tv", "热门"),
               ("top_movie", "高分电影", "movie", "豆瓣高分"), ("cn_tv", "国产剧", "tv", "国产剧")]

def douban():
    """Metadata-only chart (no play urls), refreshed daily with the subscription."""
    classes, items, home = [], [], []
    for tid, tname, typ, tag in DOUBAN_CATS:
        url = ("https://movie.douban.com/j/search_subjects?type=%s&tag=%s&sort=recommend&page_limit=30&page_start=0"
               % (typ, _q(tag)))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/122 Safari/537.36", "Referer": "https://movie.douban.com/"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8", "ignore"))
        except Exception as e:
            print(f"skip douban {tname}: {e}", file=sys.stderr); continue
        subs = data.get("subjects") or []
        if not subs:
            continue
        classes.append({"type_id": tid, "type_name": tname})
        for it in subs:
            rate = it.get("rate") or ""
            items.append({"vod_id": str(it.get("id", "")), "type_id": tid,
                          "vod_name": it.get("title", ""), "vod_pic": it.get("cover", ""),
                          "vod_remarks": ("豆瓣 " + rate) if rate else "",
                          "vod_douban_id": str(it.get("id", "")), "vod_douban_score": rate,
                          "vod_content": "豆瓣榜单推荐，仅供选片参考，无播放地址。可在其它站点搜索片名观看。"})
            if tid in ("hot_movie", "hot_tv"):
                home.append({"id": str(it.get("id", "")), "title": it.get("title", ""),
                             "cover": it.get("cover", ""), "rate": rate})
    return classes, items, home


def live48():
    """央视频48台: CCTV1-17 + 31省级卫视, from own iptv relay playlist."""
    try:
        text = fetch("https://iptv.tsjy3703.kdns.fr/interface.m3u")
    except Exception as e:
        print(f"skip live48: {e}", file=sys.stderr); return
    lines = text.splitlines()
    cctv = {f"CCTV{i}" for i in range(1, 18)}
    # relay/ysp-* 上游CDN常403返回错误文本, 优先同名非relay地址
    alt = {}
    for i, line in enumerate(lines[:-1]):
        if line.startswith("#EXTINF") and "/relay/" not in lines[i+1]:
            alt.setdefault(line.rsplit(",", 1)[-1].strip(), lines[i+1].strip())
    out = ["#EXTM3U"]
    for i, line in enumerate(lines[:-1]):
        if 'group-title="央视频"' not in line:
            continue
        name = line.rsplit(",", 1)[-1].strip()
        is_cctv = any(name.startswith(c) and not name[len(c):len(c)+1].isdigit() and "+" not in name and "4K" not in name and "8K" not in name for c in cctv)
        is_weishi = name.endswith("卫视")
        if is_cctv or is_weishi:
            grp = "央视" if is_cctv else "卫视"
            out.append(line.replace('group-title="央视频"', f'group-title="{grp}"'))
            u = alt.get(name, lines[i+1].strip())
            if is_cctv and u != lines[i+1].strip():
                u = u + "#" + lines[i+1].strip()
            out.append(u)
    if len(out) > 20:
        with open("public/live48.m3u", "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
        print(f"live48 channels={(len(out)-1)//2}", file=sys.stderr)


def main():
    base = json.load(open("base.json", encoding="utf-8"))
    sites = collect()
    if len(sites) < 30:
        print("too few sites, aborting to avoid overwriting good config", file=sys.stderr)
        sys.exit(1)
    classes, ditems, dhome = douban()
    if ditems:
        with open("public/douban.json", "w", encoding="utf-8") as f:
            json.dump({"code": 1, "msg": "豆瓣榜单", "class": classes, "list": ditems}, f, ensure_ascii=False)
        with open("public/douban-home.json", "w", encoding="utf-8") as f:
            json.dump({"data": dhome}, f, ensure_ascii=False)
        sites.insert(0, {"key": "douban_chart", "name": "豆瓣榜单 (https)", "type": 1,
                         "api": "https://sub.tsjy3703.kdns.fr/douban.json",
                         "searchable": 0, "quickSearch": 0, "filterable": 0})
        print(f"douban items={len(ditems)} home={len(dhome)}", file=sys.stderr)
    live48()
    cfg = {"lives": base["lives"], "sites": sites, "parses": base["parses"], "flags": base["flags"]}
    text = json.dumps(cfg, ensure_ascii=False, indent=1) + "\n"
    for path in ("tvbox-android4.json", "public/tvbox-android4.json", "public/index.json"):
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    print(f"wrote {len(sites)} sites")

if __name__ == "__main__":
    main()
