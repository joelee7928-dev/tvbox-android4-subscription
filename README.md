# tvbox-android4-subscription

安卓 4.x 老电视（OLD-TV播放器）精简点播订阅，自动更新。

- 来源：qist/tvbox、joelee7928/tvbox、TVBox4.1+ 内置源（120.46.147.127）
- 筛选：只保留 type0/type1 采集 API（安卓4.x 可播），剔除 type3 spider/drpy、成人源；http 源排前
- `generate.py` 拉上游生成 `tvbox-android4.json`；GitHub Actions 每日 03:17（北京）自动更新提交
- lives/parses/flags 模板在 `base.json`（首组直播为自有 YSP 订阅）

## 订阅地址

- Cloudflare Pages：部署后 `https://sub.tsjy3703.kdns.fr/tvbox-android4.json`（或 pages.dev 域名）
- GitHub raw 兜底：`https://raw.githubusercontent.com/joelee7928/tvbox-android4-subscription/main/tvbox-android4.json`

## Cloudflare 部署

Actions 的 Deploy 步骤需仓库 Secrets：`CLOUDFLARE_API_TOKEN`（Pages Edit 权限）、
`CLOUDFLARE_ACCOUNT_ID`，并设置仓库 Variable `CF_PAGES_ENABLED=true` 后自动部署；
或在 Cloudflare 控制台 Workers & Pages → Create → Pages → Connect to Git 选择本仓库，
构建命令留空、输出目录 `public`，之后 push 自动部署。再绑定自定义域 `sub.tsjy3703.kdns.fr`。
