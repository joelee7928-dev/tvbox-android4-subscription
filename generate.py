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

DOUBAN_CATS = [("hot_movie", "热播电影", "movie", "热门"), ("hot_tv", "热播剧集", "tv", "热门"),
               ("hot_variety", "热播综艺", "tv", "综艺"), ("hot_anime", "热播动漫", "tv", "日本动画"),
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
            home.append({"id": str(it.get("id", "")), "title": it.get("title", ""),
                         "cover": it.get("cover", ""), "rate": rate, "cat": tname})
    return classes, items, home


def live48():
    """央视17+31卫视 from best-fan daily-checked list, verified m3u8."""
    import concurrent.futures
    try:
        text = fetch("https://raw.githubusercontent.com/best-fan/iptv-sources/master/cn_all.m3u8")
    except Exception as e:
        print(f"skip live48: {e}", file=sys.stderr); return
    lines=text.splitlines(); cand={}
    for i,line in enumerate(lines[:-1]):
        if line.startswith("#EXTINF"):
            cand.setdefault(line.rsplit(",",1)[-1].strip(),[]).append(lines[i+1].strip())
    def test(u):
        try:
            req=urllib.request.Request(u,headers={"User-Agent":"Mozilla/5.0"})
            with urllib.request.urlopen(req,timeout=8) as r:
                return b"#EXTM3U" in r.read(800)
        except Exception: return False
    urls=[u for v in cand.values() for u in v]
    with concurrent.futures.ThreadPoolExecutor(30) as ex:
        res=dict(zip(urls,ex.map(test,urls)))
    cctv=[(f"CCTV{i}",n) for i,n in enumerate(["CCTV1综合","CCTV2财经","CCTV3综艺","CCTV4中文国际","CCTV5体育","CCTV6电影","CCTV7国防军事","CCTV8电视剧","CCTV9纪录","CCTV10科教","CCTV11戏曲","CCTV12社会与法","CCTV13新闻","CCTV14少儿","CCTV15音乐","CCTV16奥林匹克","CCTV17农业农村"],1)]
    wei=["北京卫视","江苏卫视","东方卫视","浙江卫视","湖南卫视","湖北卫视","广东卫视","广西卫视","黑龙江卫视","海南卫视","重庆卫视","深圳卫视","四川卫视","河南卫视","东南卫视","贵州卫视","江西卫视","辽宁卫视","安徽卫视","河北卫视","山东卫视","天津卫视","吉林卫视","陕西卫视","宁夏卫视","内蒙古卫视","云南卫视","山西卫视","青海卫视","西藏卫视","新疆卫视"]
    out=["#EXTM3U"]; ok=0
    for key,name in cctv+[(w,w) for w in wei]:
        good=[u for u in cand.get(key,[]) if res.get(u) and "cmsrict.com" not in u]
        if not good: continue
        grp="央视" if key.startswith("CCTV") else "卫视"
        good.sort(key=lambda u: not u.startswith("https://"))
        for u in good[:3]:
            out.append(f'#EXTINF:-1 tvg-name="{name}" group-title="{grp}",{name}')
            out.append(u)
        ok+=1
    if ok>20:
        with open("public/live48.m3u","w",encoding="utf-8") as f: f.write("\n".join(out)+"\n")
        print(f"live48 channels={ok}",file=sys.stderr)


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
