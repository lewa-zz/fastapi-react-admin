# apps/web —— 业务应用（壳 + 路由 + 构建）

> 路由只声明 schema 与守卫，页面由 `TabOutlet` 挂载（根 `CLAUDE.md` 硬纪律 1/3）。
> 这份分册放**只在这一层才有的东西**：构建注入、发版相关、错误页。
> E2E 单独一份：[`e2e/AGENTS.md`](e2e/AGENTS.md)。
>
> 这份文件是根 [`CLAUDE.md`](../../CLAUDE.md) 的**模块分册**，Claude Code 读到本目录下的文件时
> 才把它加载进上下文（惰性加载），所以它可以写得比根文件细。跨模块的硬纪律只在根
> `CLAUDE.md` 里有一份；**新增结论请追加到离代码最近的那一份**。

## 页面入口用查询权限（#323）

只读角色能看到菜单、进入却跳 403，可能是路由 `beforeLoad` 错用了新增、编辑或删除权限。
列表和设置页的 `requirePerm` 应与后端查询接口对齐，写操作仍由页面内的 `Can` / `usePerm` 控制。
超管会跳过守卫，不能拿 admin 的访问结果证明权限配置正确。
实测：`e2e/tests/readonly-routes.spec.ts` 用两套真实普通账号覆盖 10 页，20 条通过：
仅查询权限可进入、查询接口返回 200、写入口隐藏；仅有菜单而无查询权限仍跳 403。
反向验证把操作日志守卫恢复成删除权限后，对应只读用例失败。

## 「服务端发新版了，请刷新」

多页签保活鼓励用户**长时间开着一堆 tab 不刷新**，而 `nginx.conf` 那套缓存防护
（`/assets/` 永久缓存 + `index.html` `no-store`）只保证「**下一次**加载拿到的是
配套的壳子和 chunk」—— 对一个已经开了一天的页面什么都做不了。那个页面上：

- 后端接口做了破坏性变更（哪怕只是加个必填字段），旧前端拿到不认识的结构
- 点到懒加载分片（文件预览那条链是真的 `lazy(() => import('./viewer'))`），
  而那个 hash 文件已被新构建覆盖删除 → `import()` 直接 404

两种都表现成「一个说不清原因的报错」，而用户不知道**刷新一下就好了**。

实现是两条检测、一个出口（`src/lib/app-version.ts`）：

| 路径 | 触发 | 覆盖面 |
|---|---|---|
| `version.json` 轮询 | 切回标签页（60 秒节流）/ 每 10 分钟 | 全部，**包括「旧前端 + 新后端」这种前端根本不报错的情形** |
| 懒加载失败特征串 | 真的取不到分片时 | 精准，但只覆盖动态 import |

🔴 **只做「捕获懒加载失败」是不够的**，尽管它更便宜（不需要新文件/接口）：
这个仓库**几乎没有路由级代码分割** —— `src/lib/page-registry.tsx` 把每个页面都
**静态** import 进主 bundle（隐藏 tab 要能自己解析组件，见硬纪律 1），全仓只有
file-viewer 一条真的懒加载链。所以那个触发点很窄，而更常见的「旧前端配新后端」
不产生任何前端错误，没有轮询就完全检测不到。

三条纪律：

- 🔴 **`version.json` 必须 `no-store`**（`nginx.conf` 里单独一条 `location`）。
  被缓存住的话前端永远比对到那个旧 `buildId`，提示再也不会出现 ——
  而且**看不出坏了**，界面上一切正常
- 🔴 **不自动刷新，只给一个按钮。** 中后台的用户可能正在填一张长表单，
  替他刷新等于把没提交的东西扔了
- ⚠️ **`buildId` 不能用 vite 的产物 hash。** `import.meta.env` 的替换发生在
  转换阶段，而产物 hash 要等 bundle 生成完才知道。现在的值是
  `git sha + 时间戳`（`vite.config.ts` 的 `buildIdPlugin`），生产镜像里没有
  `.git`（Dockerfile 只 COPY 源码），所以真正兜底的是时间戳 —— 每次构建必然不同

- 🔴 **`version.json` 里的 `version` / `commit`（#378）不参与新版检测，`buildId` 才是判据。** 两者回答的不是
  一个问题：`buildId` 每次构建必然不同；`commit` 是「哪份源码」，同一个提交重新构建（换了构建参数 / 基础镜像）
  还是同一个值，拿它做判据就检测不到那次发版。`commit` 来自环境变量 `GIT_SHA`（Dockerfile 的 `ARG`），
  给 `deploy/prod.sh` 和后端对账、给「关于」弹窗（帮助菜单，`shell/about-dialog.tsx`）显示用。
  ⚠️ 那份 JSON 要保持紧凑的一行，原因见 [`deploy` 分册](../../deploy/AGENTS.md)「线上是哪一版」

开发期 `apply: 'build'` 让插件整个不生效，`BUILD_ID` 回落成 `dev`，
`/version.json` 404 → 检测静默跳过（dev 没有「发版」这件事）。
E2E 靠 `page.route` 造一个不同的 `buildId` 来验，见
[`e2e/AGENTS.md`](e2e/AGENTS.md)。

## 错误页分两支（`src/routes/-error.tsx`）

「分片取不到」不是 500，**它是版本不一致**。照旧渲染 `500` + 原始文案的话，
用户读到的是 `Failed to fetch dynamically imported module: …/assets/viewer-D3f1.js`
—— 没人会从这句话想到「刷新一下就好了」。所以 `isStaleAssetError(error)` 单独一支，
说人话 + 一个刷新按钮。

⚠️ 特征串判**过宽**的代价是把普通网络错误说成「发新版了」，所以只认那几条
明确和模块加载相关的文案（Chrome / Firefox / Safari 各不相同，是一组不是一条），
**不要**放宽到 `Failed to fetch`。

## 登录页左栏：现在是四坨会看人的方块（`src/routes/_guest/-sign-in-cast.tsx`）

2026-12 换的主角，原来那枚 3D 榫卯（`-tenon-stage.tsx`）**还在仓库里但没人挂**，
换回只需把 `-sign-in-brand.tsx` 里的 `<SignInCast />` 改回 `<TenonStage />`。
四个 `mood` 由 `sign-in.tsx` 按输入框焦点算：`look`（账号框）/ `guard`（密码框）/
`away`（密码明文）/ `idle`，外加 `alarm` 变了就甩一次头。

🔴 **它是自己写的 rAF 循环，没有 GSAP。** 别为了「更顺」去 `pnpm add gsap`：
`-sign-in-cast.tsx` 用的是每帧指数逼近（`v += (target - v) * (1 - exp(-dt/τ))`），
掉帧只表现为慢一点；换成固定 duration 的补间反而会在低帧率下跳。
另外**别把位移写回 `left` / `top`**：原型（甲方给的 `login.html`）每帧动 8 个元素的 `left`，
等于每帧一次重排；这版只有眼白眨眼用 `height`。

⚠️ **它跟的是全页光标（window 级 mousemove），不是只在左栏里跟。** 光标移到右侧表单上
它们照样转头，那正是「有人在看着你敲密码」的来源；改成只在左栏内跟会把这个效果弄没。

实测（2026-12-07，1440×900，读 DOM 上的 inline transform）：
账号框聚焦 0.4s 后两块的脸是 `translate3d(10px, 25px)` / `translate3d(6px, -20px)`（互相看），
密码框聚焦是 `(-21,-18)` / `(-12,-12)` / `(-60,-18)` / `(-32,-18)`（遮眼），
切成明文是 `(-25,-5)` / `(-16,-4)` / `(-32,-5)` / `(-32,-5)`（躲开）。
甩头用 CDP `Network.setBlockedURLs` 把 `/auth/login` 拦掉造失败验的，采样 9 帧：
translate 在 ±3.4~5.8px、skew 在 ±2~3.4deg 之间来回，约 0.9 秒衰减到 0 ——
**不要**用真账号连点错密码来验，会把自己锁了。

### 还留着的那份：3D 榫卯（`-tenon-stage.tsx`）

纯 CSS 3D：每片零件是 30 层 `clip-path` 薄片沿 Z 轴叠出来的，轮廓和侧边栏那枚
`TenonMark` 共用 `src/components/tenon-outline.ts`。尺寸全走 `cqw`，舞台边长随左栏变。
下面这条结论是它踩出来的，**但它是通用的** —— 任何「JS 关动画 + CSS 兜底」的地方都适用：

🔴 **`prefers-reduced-motion` 的覆盖规则，选择器必须和挂动画的那条一样具体。**
症状：系统开了「减弱动态效果」，榫块照样来回滑，而且截图那一刻停在离卯最远的位置 ——
看起来像两块不相干的方块，不像一枚标记。
根因：动画挂在 `.tenon-piece--t .tenon-slide`（特异性 0,2,0）上，减弱动效里写的是裸
`.tenon-slide { animation: none }`（0,1,0）。`@media` 不加特异性，于是输给了前者，
`animation` 一个字都没被覆盖，`transform` 的静止值也就轮不到。
修法：媒体查询里逐条写成同样的复合选择器（`.tenon-piece--t .tenon-slide, .tenon-piece--m .tenon-slide`）。
**不要靠 `!important` 压**：以后有人给某一片加更具体的动画规则，`!important` 会把它也一起吃掉，
而那正是这里要避免的「改一处、另一处静默跟着变」。
实测：Playwright `reducedMotion: "reduce"` 截图，修前榫块停在 `translateX(-24%)`（动画起点），
修后停在 `translateX(3%)`、光缝半亮，与设计一致。
（`-sign-in-cast.tsx` 走的是另一条路：`matchMedia` 命中就**根本不启动** rAF，只留缩放 ——
不靠 CSS 覆盖，也就没有这个特异性问题。）

⚠️ 换主题、换语言都不用碰左栏：配色是 `.tenon-panel` 上的一组自定义属性（深藏青渐变 + 两团
`filter: blur()` 的蓝光 + 40px 网格，**深浅主题共用一套** —— 这块本来就是深色面），
方块本体在 `.cast-stage` 上，文案在 `-sign-in-brand.tsx`。
⚠️ 那两层光的 div 是**独立元素**（`.decorBlur1/2` 的对应物），别想着用 `radial-gradient`
近似 —— 渐变中段掉得快，边缘会显出一个圆。
验收截图要覆盖 390 / 1024 / 1280 / 1440 / 1920 五档宽度、浅深两套、英文一套、减弱动效一套。

## TLS 在外层终结时，容器的 `$scheme` 仍是 HTTP（#322）

**症状**：HTTPS 站点登录正常，但 refresh / OAuth2 state cookie 不带 `Secure`，不会有报错。
**根因**：外层 LB / 宝塔把 HTTPS 转成 HTTP，`nginx.conf` 原来用 `$scheme` 覆盖了上游协议；
后端 `COOKIE_SECURE=None` 跟着 `request.url.scheme` 走，看到的一直是 HTTP。
**修法**：web 的 API / uploads / ws 代理保留单个 `http` / `https`，缺失、非法协议和逗号列表回退到连接协议。
外层入口必须覆盖客户端传入的协议头，web 端口仅对可信入口开放；Uvicorn 的转发信任范围仍须限到代理网段。
HTTPS 生产配置另外显式设 `COOKIE_SECURE=true`（生产示例已开启），prod 未开启时告警，HTTP 开发保留自动模式。

**实测证据**（2026-11-13）：[`deploy/tests/test_forwarded_proto.py`](../../deploy/tests/test_forwarded_proto.py)
用真实 nginx 容器覆盖 3 条代理路径 × 8 种协议头，共 24 组，URI / 查询串也原样到达后端；恢复旧转发后 6 组失败。
本地使用缓存的 nginx 1.31.3（生产固定镜像拉取超时），CI 默认读取 Dockerfile 中固定的镜像版本。
后端 `test_cookie_transport.py` 用真实 Uvicorn 代理中间件验证 refresh / OAuth2 cookie 的设置与清除，12 条通过：
可信 HTTPS 加 Secure、HTTP 不加、不可信代理头不生效、显式 true / false 优先；移除 prod 告警后对应 2 条测试失败。
