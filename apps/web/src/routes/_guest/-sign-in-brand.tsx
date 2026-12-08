/**
 * 登录页左栏：品牌面板。
 *
 * 主角是 `SignInCast` 那四坨会看人的方块（`-sign-in-cast.tsx`）—— 它们跟着光标转头、
 * 密码框聚焦时遮眼、密码切成明文时扭头躲开、登录失败时甩头。原来的主角是一枚立体榫卯
 * （`-tenon-stage.tsx`，文件留着没挂），换掉的理由是：登录页每天要被人看几十遍，
 * 一块「会注意到你在敲密码」的东西比一块讲架构的摆件更容易让人记住。
 *
 * 再往前这里画的是「用户 → 角色 → 菜单 / 数据范围」授权链路：那是给读 README 的开发者看的，
 * 每天来登录的人不需要被教育 RBAC。
 *
 * 配色照甲方那份 `login.html`：深藏青渐变 + 两团蓝光 + 一层 40px 网格，**深浅主题共用一套**
 * —— 这块本来就是深色面，`.dark` 下唯一要动的是方块本体那坨近黑的（见 `-sign-in-cast.tsx`）。
 * 一整套色走 `.tenon-panel` 上的自定义属性，不把主题状态读进 React。
 *
 * 文件名带 `-` 前缀，TanStack Router 的文件路由会跳过它（同 routes/-404.tsx）。
 */
import * as React from "react"
import { Trans, useTranslation } from "react-i18next"

import { TenonBadge } from "@/components/tenon-mark"
import { BRAND } from "@/lib/brand"
import { SignInCast, type CastMood } from "@/routes/_guest/-sign-in-cast"

const CSS = `
.tenon-panel {
  /* 照 login.html：linear-gradient(145deg, #0f172a, #1e3a8a, #1e40af) */
  --tenon-bg: linear-gradient(145deg, #0f172a 0%, #1e3a8a 50%, #1e40af 100%);
  --tenon-glow: rgb(59 130 246 / 0.25);
  --tenon-glow-2: rgb(30 64 175 / 0.3);
  --tenon-ring: rgb(255 255 255 / 0.12);
  --tenon-ink: #ffffff;
  --tenon-dim: rgb(226 232 240 / 0.74);
  --tenon-accent: #93c5fd;
  --tenon-shine-mid: #60a5fa;
  --tenon-shine-hot: #22d3ee;
  --tenon-chip-bg: rgb(255 255 255 / 0.1);
  --tenon-chip-line: rgb(255 255 255 / 0.22);
  --tenon-grid: rgb(255 255 255 / 0.03);
}
/* 网格：40px 一格、白 3%（login.html 的 .decorGrid），压在渐变之上、内容之下 */
.tenon-grid {
  position: absolute; inset: 0;
  pointer-events: none;
  background-image:
    linear-gradient(var(--tenon-grid) 1px, transparent 1px),
    linear-gradient(90deg, var(--tenon-grid) 1px, transparent 1px);
  background-size: 40px 40px;
}
.tenon-in { animation: tenon-in .62s cubic-bezier(.2,.7,.2,1) both }
@keyframes tenon-in { from { opacity:0; transform: translateY(10px) } to { opacity:1; transform:none } }
/* 标题里「咬合」那两个字的流光 */
.tenon-shine {
  background-image: linear-gradient(90deg, var(--tenon-accent) 0%, var(--tenon-shine-mid) 35%, var(--tenon-shine-hot) 50%, var(--tenon-shine-mid) 65%, var(--tenon-accent) 100%);
  background-size: 200% 100%;
  -webkit-background-clip: text; background-clip: text; color: transparent;
  animation: tenon-shimmer 6s linear infinite;
}
@keyframes tenon-shimmer { from { background-position: 200% 0 } to { background-position: -200% 0 } }
@media (prefers-reduced-motion: reduce) {
  .tenon-in, .tenon-shine { animation: none }
}
`

/** React 19 会按 href 去重并提到 <head>，面板和窄屏条各渲染一次也只会插一份 */
function PanelStyles() {
  return (
    <style href="tenon-panel" precedence="medium">
      {CSS}
    </style>
  )
}

const panelBg: React.CSSProperties = { background: "var(--tenon-bg)" }
/**
 * 两团光用 `filter: blur()` 摊开，不拿 radial-gradient 近似 —— 原型的观感就是一团虚边，
 * 渐变在中段掉得太快，边缘会显出一个圆。静态元素只光栅一次，之后是合成层，不占每帧。
 */
const glow: React.CSSProperties = {
  background: "var(--tenon-glow)",
  borderRadius: "50%",
  filter: "blur(80px)",
}
const glow2: React.CSSProperties = {
  background: "var(--tenon-glow-2)",
  borderRadius: "50%",
  filter: "blur(100px)",
}

export function SignInBrandPanel({
  mood = "idle",
  alarm = null,
}: {
  mood?: CastMood
  alarm?: string | null
}) {
  const { t } = useTranslation()
  return (
    <aside
      className="tenon-panel relative hidden min-h-0 flex-col overflow-hidden text-[var(--tenon-ink)] lg:flex"
      style={panelBg}
    >
      <PanelStyles />
      {/* 两团光 + 网格，位置和 login.html 的 .decorBlur1 / .decorBlur2 / .decorGrid 一一对应 */}
      <div
        aria-hidden
        className="pointer-events-none absolute top-[15%] right-[10%] size-[26rem]"
        style={glow}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute bottom-[10%] left-[5%] size-[34rem]"
        style={glow2}
      />
      <div aria-hidden className="tenon-grid" />

      <header className="tenon-in relative z-10 flex items-center gap-3 px-10 pt-9 xl:px-14 xl:pt-11">
        <TenonBadge className="size-8" />
        {/* 19 个字符，字距不能再拉 0.42em —— 那是给短 wordmark 的 */}
        <span className="font-mono text-sm tracking-[0.04em]">
          {BRAND.wordmark}
        </span>
      </header>

      <SignInCast mood={mood} alarm={alarm} />

      <div className="relative z-10 flex flex-col gap-4 px-10 pb-10 xl:px-14 xl:pb-14">
        <p
          className="tenon-in font-mono text-2xs tracking-[0.32em] text-[var(--tenon-accent)]"
          style={{ animationDelay: "120ms" }}
        >
          DRT + BKK 03
        </p>
        <h2
          className="tenon-in max-w-2xl text-[clamp(2.1rem,3.6vw,3.5rem)] leading-[1.08] font-extrabold tracking-[-0.035em]"
          style={{ animationDelay: "180ms" }}
        >
          <Trans
            t={t}
            i18nKey="中后台底座，<br/>像榫卯一样<shine>咬合</shine>。"
            components={{ br: <br />, shine: <span className="tenon-shine" /> }}
          />
        </h2>
        {/* <p
          className="tenon-in max-w-md text-sm leading-relaxed text-[var(--tenon-dim)] xl:text-[15px]"
          style={{ animationDelay: "240ms" }}
        >
          {t("组织、角色、数据范围各自成件，靠结构咬合，不靠胶水粘。改一处授权，落到每一个菜单、按钮和数据行。")}
        </p> */}
        {/* 同类里没人同时有的三样（见 brand.ts 顶部注释） */}
        <ul
          className="tenon-in mt-1 flex flex-wrap gap-2"
          style={{ animationDelay: "300ms" }}
        >
          {/* {[t("行级数据权限"), t("保状态多页签"), t("原生 SQL Server")].map( */}
          {["DAMAC", "BKK 03", "DRT", "PMX", "C&B"].map((label) => (
            <li
              key={label}
              className="flex h-7 items-center rounded-full border border-[var(--tenon-chip-line)] bg-[var(--tenon-chip-bg)] px-3 text-xs font-medium text-[var(--tenon-accent)]"
            >
              {label}
            </li>
          ))}
        </ul>
      </div>
    </aside>
  )
}

/** 窄屏没有左栏：一条同色的品牌条，把徽章、名字和一句话定位带过去 */
export function SignInBrandStrip() {
  const { t } = useTranslation()
  return (
    <div
      className="tenon-panel relative mb-8 flex items-center gap-3 overflow-hidden rounded-2xl px-4 py-3.5 text-[var(--tenon-ink)] ring-1 ring-[var(--tenon-ring)] ring-inset lg:hidden"
      style={panelBg}
    >
      <PanelStyles />
      <div
        aria-hidden
        className="pointer-events-none absolute -top-16 -right-10 size-48"
        style={glow}
      />
      <TenonBadge className="relative size-9 shrink-0" />
      <span className="relative flex min-w-0 flex-col">
        <span className="font-mono text-xs tracking-[0.04em]">
          {BRAND.wordmark}
        </span>
        <span className="truncate text-xs text-[var(--tenon-dim)]">
          {t(BRAND.tagline)}
        </span>
      </span>
    </div>
  )
}
