/**
 * 登录页左栏的主角：四坨会看人的方块（甲方原型 `login.html` 里那组角色，橙的那坨是 `orangeChar`）。
 *
 * 它接替了原来那枚立体榫卯（`-tenon-stage.tsx` —— 文件留着，一键换回只需改一行；
 * 但**现在没人挂它**，别再照 `apps/web/AGENTS.md` 里那段去调登录页的动效）。
 * 同一个位置只能站一个主角：榫卯说的是「架构怎么咬合」，这四坨说的是「有人在看着这个表单」。
 *
 * 和原型的差别只有两条，都是为了不往生产依赖里塞东西：
 *
 * 1. **不引 GSAP**。原型那套 `quickTo` 是「向目标值补间」，这里换成每帧指数逼近
 *    （`v += (target - v) * (1 - exp(-dt / τ))`）。好处是帧率掉一半只表现为「慢一点点」，
 *    而不是像固定 duration 的补间那样跳帧；代价是到不了精确终点，残留 0.1px 无所谓。
 * 2. **不写 `left` / `top` 这类布局属性**。原型每帧动 8 个元素的 `left`，等于每帧一次重排；
 *    这里位移一律走 `transform`，只有眼白眨眼用 `height`（绝对定位的叶子，重排可忽略）。
 *
 * 🔴 **只做「跟着鼠标看」是不够的**：光标不动的时候，这四坨就是四张静止的色块。
 * 原型的精华在下面这四种反应，全部搬过来了：
 *
 * | mood | 什么时候 | 表现 |
 * |---|---|---|
 * | `idle` | 默认 | 全身朝光标倾斜，眼珠朝光标偏移 |
 * | `look` | 账号框聚焦那 0.9 秒 | 紫、黑两块对看一眼（只在开头 0.9 秒，之后自己回落到 idle）|
 * | `guard` | 密码框聚焦 | 全体遮眼往上缩 —— 最像「有人在场」的一下 |
 * | `away` | 密码切成明文 | 全体扭头躲开，紫色每隔几秒偷看一眼 |
 *
 * 还有一个不是 mood 的：登录失败时全体甩头（`alarm` 变了就甩一次，1.1 秒衰减振荡）。
 *
 * `prefers-reduced-motion: reduce` 时**整个循环不启动**，只留排版（等比缩放），
 * 四坨静止站在那儿 —— 不靠 CSS 覆盖动画（`-tenon-stage.tsx` 那边踩过特异性坑，
 * 见 `apps/web/AGENTS.md`）。
 *
 * 文件名带 `-` 前缀，TanStack Router 的文件路由会跳过它（同 routes/-404.tsx）。
 */
import * as React from "react"

/** 心情。`look` 由父级在账号框聚焦时给，自己会回落成 `idle` */
export type CastMood = "idle" | "look" | "guard" | "away"

/**
 * 设计稿坐标系 550×400（原型里的 `charactersContainer`），整组按可用空间等比缩放。
 * 所有数字都是原型里的原值 —— 要调比例就照原型画一遍再抄过来，别在这里现推。
 */
const DESIGN_W = 550
const DESIGN_H = 400

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))

type Eyes = {
  readonly size: number
  /** 眼珠直径：有眼白的比 `size` 小，裸眼珠的等于 `size` */
  readonly pupil: number
  /** 眼珠离眼睛中心最多走几个设计像素 */
  readonly max: number
  /** 有眼白的那种才会眨眼（紫、黑）；橙黄是裸眼珠 */
  readonly white: boolean
}

type Spec = {
  readonly key: string
  /** CSS 变量名 —— 深浅两套色在样式表里，别在这里写死 */
  readonly color: string
  readonly left: number
  readonly width: number
  readonly height: number
  readonly radius: string
  readonly z: number
  /** 脸（眼睛组）在设计稿里的左上角 */
  readonly face: readonly [number, number]
  readonly gap: number
  readonly eyes: Eyes
  /** 只有黄的那坨有嘴：[left, top, width] */
  readonly mouth?: readonly [number, number, number]
}

const CAST: readonly Spec[] = [
  {
    key: "purple",
    color: "var(--cast-purple)",
    left: 70,
    width: 180,
    height: 400,
    radius: "10px 10px 0 0",
    z: 1,
    face: [45, 40],
    gap: 32,
    eyes: { size: 18, pupil: 7, max: 5, white: true },
  },
  {
    key: "black",
    color: "var(--cast-black)",
    left: 240,
    width: 120,
    height: 310,
    radius: "8px 8px 0 0",
    z: 2,
    face: [26, 32],
    gap: 24,
    eyes: { size: 16, pupil: 6, max: 4, white: true },
  },
  {
    key: "orange",
    color: "var(--cast-orange)",
    left: 0,
    width: 240,
    height: 200,
    radius: "120px 120px 0 0",
    z: 3,
    face: [82, 90],
    gap: 32,
    eyes: { size: 12, pupil: 12, max: 5, white: false },
  },
  {
    key: "yellow",
    color: "var(--cast-yellow)",
    left: 310,
    width: 140,
    height: 230,
    radius: "70px 70px 0 0",
    z: 4,
    face: [52, 40],
    gap: 24,
    eyes: { size: 12, pupil: 12, max: 5, white: false },
    mouth: [40, 88, 80],
  },
]

const CSS = `
/* 面板在深浅两套主题下是同一块深藏青（见 -sign-in-brand.tsx），所以这四坨的配色也不分主题 */
.cast-stage {
  --cast-purple: #6c3ff5;
  --cast-black: #2d2d2d;
  --cast-orange: #ff9b6b;
  --cast-yellow: #e8d754;
  --cast-eyewhite: #ffffff;
  --cast-pupil: #2d2d2d;
  transform-origin: center center;
  will-change: transform;
}
.cast-body {
  position: absolute; bottom: 0;
  transform-origin: bottom center;
  overflow: hidden;
  will-change: transform;
}
.cast-face {
  position: absolute;
  display: flex; align-items: center; justify-content: center;
  will-change: transform;
}
.cast-eye {
  flex: none;
  display: flex; align-items: center; justify-content: center;
  overflow: hidden;
  border-radius: 9999px;
  will-change: height;
}
.cast-pupil { border-radius: 9999px; will-change: transform }
.cast-mouth {
  position: absolute; height: 4px;
  border-radius: 9999px;
  background: var(--cast-pupil);
  will-change: transform;
}
@media (prefers-reduced-motion: reduce) {
  .cast-stage, .cast-body, .cast-face, .cast-eye, .cast-pupil, .cast-mouth { will-change: auto }
}
`

/** React 19 按 href 去重并提到 <head>，渲染多次也只插一份（同 `-sign-in-brand.tsx` 的 PanelStyles） */
function CastStyles() {
  return (
    <style href="signin-cast" precedence="medium">
      {CSS}
    </style>
  )
}

/**
 * 平滑常数（秒）。身体约 0.25s 到位，和原型 `quickTo({ duration: 0.2~0.3 })` 的观感对齐；
 * 脸和眼珠更跟手一点 —— 眼睛慢半拍会显得呆。
 */
const TAU_BODY = 0.085
const TAU_FACE = 0.05

export function SignInCast({
  mood = "idle",
  alarm = null,
}: {
  mood?: CastMood
  /** 非空字符串 = 出错了（登录失败）。同一个值只甩一次头，所以要的是「变没变」不是「有没有」 */
  alarm?: string | null
}) {
  const wrapRef = React.useRef<HTMLDivElement | null>(null)
  const stageRef = React.useRef<HTMLDivElement | null>(null)
  const bodyRefs = React.useRef<Array<HTMLDivElement | null>>([])
  const faceRefs = React.useRef<Array<HTMLDivElement | null>>([])
  const eyeRefs = React.useRef<Array<Array<HTMLDivElement | null>>>([])
  const pupilRefs = React.useRef<Array<Array<HTMLDivElement | null>>>([])
  const mouthRef = React.useRef<HTMLDivElement | null>(null)

  // 循环只跑一次（帧回调用 ref 取值），所以 props 走 ref 递进去，不进依赖数组
  const moodRef = React.useRef(mood)
  const alarmRef = React.useRef(alarm)
  React.useEffect(() => {
    moodRef.current = mood
  }, [mood])
  React.useEffect(() => {
    alarmRef.current = alarm
  }, [alarm])

  React.useEffect(() => {
    const wrap = wrapRef.current
    const stage = stageRef.current
    if (!wrap || !stage) return

    /** 设计像素 → 屏幕像素。由 fit() 维护，帧里用它把设计坐标换成光标距离 */
    let scale = 1

    /**
     * 等比缩放塞进可用区域。左栏宽度从 1024 到 1920 差一倍多，写死 px 的话
     * 宽屏里四坨挤在中间一小块、窄屏里顶到文案上。
     */
    const fit = () => {
      const w = wrap.clientWidth
      const h = wrap.clientHeight
      scale = Math.max(0, Math.min(1.15, w / (DESIGN_W + 40), h / (DESIGN_H + 16)))
      stage.style.transform = `scale(${scale.toFixed(4)})`
    }
    fit()
    const ro = new ResizeObserver(fit)
    ro.observe(wrap)

    // 减弱动效：只排版，不启动循环。静止姿势 = CSS 里的原样，什么都不用写
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      ro.disconnect()
      return
    }

    const mouse = { x: Number.NaN, y: Number.NaN }
    const onMove = (e: MouseEvent) => {
      mouse.x = e.clientX
      mouse.y = e.clientY
    }
    // 跟的是**全页**光标（原型也是 window 级）：光标移到右侧表单上它们照样转头，
    // 那正是「有人在看着你敲密码」的来源。别改成只在左栏里跟。
    window.addEventListener("mousemove", onMove, { passive: true })

    /** 每坨平滑后的值。初值 = 静止姿势，免得第一帧从 0 弹一下 */
    const s = CAST.map((c) => ({ x: 0, skew: 0, fx: 0, fy: 0, px: 0, py: 0, mx: c.face[0], my: c.face[1] }))
    const nextBlink = CAST.map(() => performance.now() + 1600 + Math.random() * 4200)
    const blinkFrom = CAST.map(() => Number.NEGATIVE_INFINITY)

    let raf = 0
    let prev = performance.now()
    let shownMood: CastMood = moodRef.current
    let lookUntil = Number.NEGATIVE_INFINITY
    let seenAlarm = alarmRef.current
    let shakeFrom = Number.NEGATIVE_INFINITY

    const frame = (now: number) => {
      raf = requestAnimationFrame(frame)
      const dt = Math.min((now - prev) / 1000, 0.05)
      prev = now

      // `look` 只维持 0.9 秒（原型里 username 聚焦后 800ms 就撒手），之后自己回落到 idle
      if (moodRef.current !== shownMood) {
        shownMood = moodRef.current
        if (shownMood === "look") lookUntil = now + 900
      }
      const moodNow: CastMood =
        shownMood === "look" && now > lookUntil ? "idle" : shownMood

      if (alarmRef.current !== seenAlarm) {
        seenAlarm = alarmRef.current
        if (seenAlarm) shakeFrom = now
      }
      const shakeAge = now - shakeFrom
      /** 甩头的衰减包络：1.1 秒内从 1 掉到 0，尾巴比正弦本身慢，看起来才像「晃完了站定」 */
      const amp = shakeAge < 1100 ? Math.pow(1 - shakeAge / 1100, 1.5) : 0
      /** 明文密码下紫色每隔 4.2 秒偷看 0.9 秒（原型是随机 2~5 秒，固定周期更安静） */
      const peek = moodNow === "away" && now % 4200 < 900

      const rect = wrap.getBoundingClientRect()
      if (rect.width <= 0) return
      const ox = rect.left + rect.width / 2 - (DESIGN_W / 2) * scale
      const oy = rect.top + rect.height / 2 - (DESIGN_H / 2) * scale
      const kb = 1 - Math.exp(-dt / TAU_BODY)
      const kf = 1 - Math.exp(-dt / TAU_FACE)

      for (let i = 0; i < CAST.length; i++) {
        const c = CAST[i]
        const body = bodyRefs.current[i]
        const face = faceRefs.current[i]
        const st = s[i]
        if (!body || !face || !st) continue

        // 这坨的「胸口」在屏幕上的位置：设计坐标 → 屏幕坐标（不用读每坨的 rect，省一次布局）
        const ex = ox + (c.left + c.width / 2) * scale
        const ey = oy + (DESIGN_H - c.height + c.height / 3) * scale
        const dx = Number.isNaN(mouse.x) ? 0 : mouse.x - ex
        const dy = Number.isNaN(mouse.y) ? 0 : mouse.y - ey
        const skew = clamp(-dx / 120, -6, 6)
        const trackX = clamp(dx / 20, -15, 15)
        const trackY = clamp(dy / 30, -10, 10)

        // 眼珠：朝光标方向偏移，最多走 max 个**设计**像素
        const len = Math.hypot(dx, dy) || 1
        const reach = Math.min(len / scale, c.eyes.max)

        let tx = 0
        let tskew = skew
        let tfx = trackX
        let tfy = trackY
        let tpx = (dx / len) * reach
        let tpy = (dy / len) * reach
        let tmx = tfx
        let tmy = tfy

        if (moodNow === "look") {
          // 紫扭头看右，黑仰头看左 —— 两块交换一个眼神
          if (i === 0) {
            tfx = 10
            tfy = 25
            tpx = 3
            tpy = 4
          } else if (i === 1) {
            tskew = skew * 1.5 + 10
            tx = 20
            tfx = 6
            tfy = -20
            tpx = 0
            tpy = -4
          }
        } else if (moodNow === "guard") {
          // 遮眼：全体往左上缩，像在回避屏幕
          tskew = 0
          tfx = [-21, -12, -60, -32][i]
          tfy = [-18, -12, -18, -18][i]
          tpx = i === 1 ? -4 : -5
          tpy = i === 1 ? -4 : -5
          if (i === 3) {
            tmx = -8
            tmy = -8
          }
        } else if (moodNow === "away") {
          // 明文密码：扭头躲开
          tskew = 0
          tfx = [-25, -16, -32, -32][i]
          tfy = [-5, -4, -5, -5][i]
          tpx = i < 2 ? -4 : -5
          tpy = i < 2 ? -4 : -4
          if (i === 0 && peek) {
            // 偷看：瞳孔回到右边，过 0.9 秒又躲开
            tpx = 4
            tpy = 5
          }
          if (i === 3) {
            tmx = -30
            tmy = 0
          }
        }

        st.x += (tx - st.x) * kb
        st.skew += (tskew - st.skew) * kb
        st.fx += (tfx - st.fx) * kf
        st.fy += (tfy - st.fy) * kf
        st.px += (tpx - st.px) * kf
        st.py += (tpy - st.py) * kf
        st.mx += (tmx - st.mx) * kf
        st.my += (tmy - st.my) * kf

        // 甩头：叠在平滑值之上，各坨错开 0.35 弧度，避免四块像一块板在抖
        const osc = amp === 0 ? 0 : Math.sin((shakeAge / 1000) * Math.PI * 2 * 6 + i * 0.35) * amp

        body.style.transform =
          `translate3d(${(st.x + osc * 6).toFixed(2)}px, 0, 0) ` +
          `skewX(${(st.skew + osc * 3.5).toFixed(2)}deg)`
        face.style.transform =
          `translate3d(${(st.fx + osc * 18).toFixed(2)}px, ${st.fy.toFixed(2)}px, 0)`

        const pupils = pupilRefs.current[i]
        if (pupils) {
          const pt = `translate3d(${st.px.toFixed(2)}px, ${st.py.toFixed(2)}px, 0)`
          for (const p of pupils) if (p) p.style.transform = pt
        }

        if (c.eyes.white) {
          // 眨眼：90ms 合、100ms 开，周期 2.6~6.8 秒随机 —— 四坨同步眨眼会像机器
          if (now > nextBlink[i]) {
            blinkFrom[i] = now
            nextBlink[i] = now + 2600 + Math.random() * 4200
          }
          const age = now - blinkFrom[i]
          const closed = age < 90 ? age / 90 : age < 190 ? 1 - (age - 90) / 100 : 0
          const eyes = eyeRefs.current[i]
          if (eyes) {
            const h = c.eyes.size - closed * (c.eyes.size - 2)
            for (const e of eyes) if (e) e.style.height = `${h.toFixed(2)}px`
          }
        }

        if (i === 3 && mouthRef.current) {
          mouthRef.current.style.transform =
            `translate3d(${(st.mx + osc * 18).toFixed(2)}px, ${st.my.toFixed(2)}px, 0)`
        }
      }
    }

    raf = requestAnimationFrame(frame)

    return () => {
      cancelAnimationFrame(raf)
      ro.disconnect()
      window.removeEventListener("mousemove", onMove)
    }
  }, [])

  return (
    <div ref={wrapRef} aria-hidden className="pointer-events-none relative min-h-0 flex-1">
      <CastStyles />
      <div className="absolute inset-0 flex items-center justify-center">
        <div ref={stageRef} className="cast-stage relative" style={{ width: DESIGN_W, height: DESIGN_H }}>
          {CAST.map((c, i) => (
            <div
              key={c.key}
              ref={(el) => {
                bodyRefs.current[i] = el
              }}
              className="cast-body"
              style={{
                left: c.left,
                width: c.width,
                height: c.height,
                background: c.color,
                borderRadius: c.radius,
                zIndex: c.z,
              }}
            >
              <div
                ref={(el) => {
                  faceRefs.current[i] = el
                }}
                className="cast-face"
                style={{ left: c.face[0], top: c.face[1], gap: c.gap }}
              >
                {[0, 1].map((k) => (
                  <div
                    key={k}
                    ref={(el) => {
                      const row = (eyeRefs.current[i] ??= [])
                      row[k] = el
                    }}
                    className="cast-eye"
                    style={{
                      width: c.eyes.size,
                      height: c.eyes.size,
                      background: c.eyes.white ? "var(--cast-eyewhite)" : "transparent",
                    }}
                  >
                    <div
                      ref={(el) => {
                        const row = (pupilRefs.current[i] ??= [])
                        row[k] = el
                      }}
                      className="cast-pupil"
                      style={{ width: c.eyes.pupil, height: c.eyes.pupil, background: "var(--cast-pupil)" }}
                    />
                  </div>
                ))}
              </div>
              {c.mouth && (
                <div
                  ref={mouthRef}
                  className="cast-mouth"
                  style={{ left: c.mouth[0], top: c.mouth[1], width: c.mouth[2] }}
                />
              )}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
