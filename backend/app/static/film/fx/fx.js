"use strict";
var StudioFx = (() => {
  var __defProp = Object.defineProperty;
  var __getOwnPropDesc = Object.getOwnPropertyDescriptor;
  var __getOwnPropNames = Object.getOwnPropertyNames;
  var __hasOwnProp = Object.prototype.hasOwnProperty;
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };
  var __copyProps = (to, from, except, desc) => {
    if (from && typeof from === "object" || typeof from === "function") {
      for (let key of __getOwnPropNames(from))
        if (!__hasOwnProp.call(to, key) && key !== except)
          __defProp(to, key, { get: () => from[key], enumerable: !(desc = __getOwnPropDesc(from, key)) || desc.enumerable });
    }
    return to;
  };
  var __toCommonJS = (mod) => __copyProps(__defProp({}, "__esModule", { value: true }), mod);

  // src/studio/fx/index.ts
  var index_exports = {};
  __export(index_exports, {
    BEZIER: () => BEZIER,
    DURATION: () => DURATION,
    EMPHASIZED_PATH: () => EMPHASIZED_PATH,
    FILM_STRETCH: () => FILM_STRETCH,
    FILM_STRETCH_RANGE: () => FILM_STRETCH_RANGE,
    FULL: () => FULL,
    LINE_ICONS: () => LINE_ICONS,
    SETTLE: () => SETTLE,
    STAGGER: () => STAGGER,
    accentWord: () => accentWord,
    avatarNetwork: () => avatarNetwork,
    beatPunch: () => beatPunch,
    binocular: () => binocular,
    blurFocus: () => blurFocus,
    box: () => box,
    buttonPress: () => buttonPress,
    buttonToOrb: () => buttonToOrb,
    cameraAt: () => cameraAt,
    cameraFollow: () => cameraFollow,
    canvas: () => canvas,
    cardsBuild: () => cardsBuild,
    catalog: () => catalog,
    chapter: () => chapter,
    chartDraw: () => chartDraw,
    chatStream: () => chatStream,
    clamp: () => clamp,
    colorBloom: () => colorBloom,
    connectors: () => connectors,
    continuousCamera: () => continuousCamera,
    cornerBrackets: () => cornerBrackets,
    cornerExpand: () => cornerExpand,
    countUp: () => countUp,
    cubicBezier: () => cubicBezier,
    cursorAt: () => cursorAt,
    curveSweep: () => curveSweep,
    cutOnBeat: () => cutOnBeat,
    darkGround: () => darkGround,
    demoPair: () => demoPair,
    demoScene: () => demoScene,
    deviceFrame: () => deviceFrame,
    dotField: () => dotField,
    dur: () => dur,
    ease: () => ease,
    easing: () => easing,
    echoStack: () => echoStack,
    emphasis: () => emphasis,
    fadeThrough: () => fadeThrough,
    fitSize: () => fitSize,
    floatingIcons: () => floatingIcons,
    formatNumber: () => formatNumber,
    frame: () => frame,
    gatherWords: () => gatherWords,
    gauge: () => gauge,
    glitchSlices: () => glitchSlices,
    gradientBlobs: () => gradientBlobs,
    gridCollage: () => gridCollage,
    groundOf: () => groundOf,
    hashString: () => hashString,
    highlightBand: () => highlightBand,
    hudRings: () => hudRings,
    image: () => image,
    iris: () => iris,
    isFlat: () => isFlat,
    isHex: () => isHex,
    labelCase: () => labelCase,
    layer: () => layer,
    lerp: () => lerp,
    letterScatter: () => letterScatter,
    lightFlash: () => lightFlash,
    lineIconMorph: () => lineIconMorph,
    lineIconSvg: () => lineIconSvg,
    lineReveal: () => lineReveal,
    listCollapse: () => listCollapse,
    logoCircle: () => logoCircle,
    logoFromDot: () => logoFromDot,
    luminance: () => luminance,
    macroZoom: () => macroZoom,
    matchCut: () => matchCut,
    media: () => media,
    mixColor: () => mixColor,
    ms: () => ms,
    noise: () => noise,
    onFill: () => onFill,
    outlineToFill: () => outlineToFill,
    panelShadow: () => panelShadow,
    panelTilt: () => panelTilt,
    patternToLogo: () => patternToLogo,
    pointer: () => pointer,
    productObjects: () => productObjects,
    progress: () => progress,
    pushSlide: () => pushSlide,
    px: () => px,
    questionWall: () => questionWall,
    radialTunnel: () => radialTunnel,
    randomReveal: () => randomReveal,
    ready: () => ready,
    remap: () => remap,
    render: () => render,
    retype: () => retype,
    rgb: () => rgb,
    rgba: () => rgba,
    ribbon3d: () => ribbon3d,
    risingBars: () => risingBars,
    rng: () => rng,
    rngFor: () => rngFor,
    scrollList: () => scrollList,
    sequenceFrame: () => sequenceFrame,
    settle: () => settle,
    shapeEffects: () => shapeEffects,
    shapeReveal: () => shapeReveal,
    sharedAxisZ: () => sharedAxisZ,
    shotOnBeat: () => shotOnBeat,
    splitBlocks: () => splitBlocks,
    spring: () => spring,
    stagger: () => stagger,
    staggerAt: () => staggerAt,
    staggerStep: () => staggerStep,
    staticFlash: () => staticFlash,
    svg: () => svg,
    text: () => text,
    textTable: () => textTable,
    textWidth: () => textWidth,
    tf: () => tf,
    thinkingSteps: () => thinkingSteps,
    trackAt: () => trackAt2,
    trackedLabels: () => trackedLabels,
    transitionEffects: () => transitionEffects,
    typeBurst: () => typeBurst,
    typeCaret: () => typeCaret,
    typeEffects: () => typeEffects,
    typeStyle: () => typeStyle,
    typeToUi: () => typeToUi,
    typingTimes: () => typingTimes,
    uiEffects: () => uiEffects,
    uiRoom: () => uiRoom,
    uiToFrame: () => uiToFrame,
    video: () => video,
    videoCallTile: () => videoCallTile,
    whipPan: () => whipPan,
    withoutGround: () => withoutGround,
    wordSwap: () => wordSwap,
    zoomBlur: () => zoomBlur,
    zoomPullBack: () => zoomPullBack,
    zoomThrough: () => zoomThrough
  });

  // src/studio/fx/tokens.ts
  function segment(x0, y0, x1, y1, x2, y2, x3, y3) {
    const cx = 3 * (x1 - x0);
    const bx = 3 * (x2 - x1) - cx;
    const ax = x3 - x0 - cx - bx;
    const cy = 3 * (y1 - y0);
    const by = 3 * (y2 - y1) - cy;
    const ay = y3 - y0 - cy - by;
    const sx = (t) => x0 + ((ax * t + bx) * t + cx) * t;
    const sy = (t) => y0 + ((ay * t + by) * t + cy) * t;
    const dx = (t) => (3 * ax * t + 2 * bx) * t + cx;
    const span = x3 - x0 || 1;
    return (x) => {
      let t = (x - x0) / span;
      for (let i = 0; i < 8; i++) {
        const err = sx(t) - x;
        if (Math.abs(err) < 1e-7) return sy(t);
        const d = dx(t);
        if (Math.abs(d) < 1e-6) break;
        t -= err / d;
        if (t < 0 || t > 1) break;
      }
      let lo = 0;
      let hi = 1;
      t = Math.min(1, Math.max(0, (x - x0) / span));
      for (let i = 0; i < 48; i++) {
        const v = sx(t);
        if (Math.abs(v - x) < 1e-7) break;
        if (v < x) lo = t;
        else hi = t;
        t = (lo + hi) / 2;
      }
      return sy(t);
    };
  }
  function cubicBezier(x1, y1, x2, y2) {
    const f = segment(0, 0, x1, y1, x2, y2, 1, 1);
    return (k) => !(k > 0) ? 0 : k >= 1 ? 1 : f(k);
  }
  var BEZIER = {
    /** Most movement on screen (things that start and end on screen). */
    standard: [0.2, 0, 0, 1],
    /** Things entering: hero cards, headlines, the reveal (fast start, long soft landing). */
    emphasizedDecelerate: [0.05, 0.7, 0.1, 1],
    /** Things leaving (gathers speed, exits at full speed). */
    emphasizedAccelerate: [0.3, 0, 0.8, 0.15]
  };
  var EMPHASIZED_PATH = [[0, 0, 0.05, 0, 0.133333, 0.06, 0.166666, 0.4], [0.166666, 0.4, 0.208333, 0.82, 0.25, 1, 1, 1]];
  var emphasizedA = segment(...EMPHASIZED_PATH[0]);
  var emphasizedB = segment(...EMPHASIZED_PATH[1]);
  var easing = {
    /** cubic-bezier(0.2, 0, 0, 1): most movement. */
    standard: cubicBezier(...BEZIER.standard),
    /** cubic-bezier(0.05, 0.7, 0.1, 1): entering. */
    emphasizedDecelerate: cubicBezier(...BEZIER.emphasizedDecelerate),
    /** cubic-bezier(0.3, 0, 0.8, 0.15): leaving. */
    emphasizedAccelerate: cubicBezier(...BEZIER.emphasizedAccelerate),
    /** Material's emphasized path: container transforms (a card, field or screen becoming the frame). */
    emphasized: (k) => !(k > 0) ? 0 : k >= 1 ? 1 : k < EMPHASIZED_PATH[1][0] ? emphasizedA(k) : emphasizedB(k)
  };
  var DURATION = {
    /** 50 ms: a colour or opacity flick. */
    short1: 50,
    /** 100 ms: a tiny state change. */
    short2: 100,
    /** 150 ms: a press. */
    short3: 150,
    /** 200 ms: a small fade. */
    short4: 200,
    /** 250 ms: a small UI move. */
    medium1: 250,
    /** 300 ms: small UI (a chip, a check, a card's rise): the default for UI pieces. */
    medium2: 300,
    /** 350 ms: a larger UI move. */
    medium3: 350,
    /** 400 ms: a panel or list change. */
    medium4: 400,
    /** 450 ms: a scene-level move. */
    long1: 450,
    /** 500 ms: container transforms, a headline line rising. */
    long2: 500,
    /** 550 ms: container transforms. */
    long3: 550,
    /** 600 ms: the reveal, a container filling the frame (650 ms with emphasized easing is the high-emphasis example). */
    long4: 600,
    /** 700 ms: a long camera move. */
    extraLong1: 700,
    /** 800 ms: a long camera move. */
    extraLong2: 800,
    /** 900 ms: a slow, deliberate move. */
    extraLong3: 900,
    /** 1000 ms: the slowest move. */
    extraLong4: 1e3
  };
  var FILM_STRETCH = 1.3;
  var FILM_STRETCH_RANGE = [1.2, 1.5];
  var stretchOf = (stretch) => Math.min(FILM_STRETCH_RANGE[1], Math.max(FILM_STRETCH_RANGE[0], stretch));
  var dur = (name, stretch = FILM_STRETCH) => DURATION[name] / 1e3 * stretchOf(stretch);
  var ms = (value, stretch = FILM_STRETCH) => value / 1e3 * stretchOf(stretch);
  var STAGGER = 0.04;
  var staggerStep = (stretch = FILM_STRETCH) => STAGGER * stretchOf(stretch);
  var staggerAt = (i, start = 0, stretch = FILM_STRETCH) => start + i * staggerStep(stretch);
  var SETTLE = { frequency: 1.6, damping: 0.95 };
  function settle(t, { frequency = SETTLE.frequency, damping = SETTLE.damping } = {}) {
    if (t <= 0) return 0;
    const w = 2 * Math.PI * frequency;
    if (damping >= 1) return 1 - (1 + w * t) * Math.exp(-w * t);
    const wd = w * Math.sqrt(1 - damping * damping);
    return 1 - Math.exp(-damping * w * t) * (Math.cos(wd * t) + damping * w / wd * Math.sin(wd * t));
  }

  // src/studio/fx/core.ts
  var clamp = (v, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
  var lerp = (a, b, k) => a + (b - a) * k;
  var progress = (t, start, duration) => duration <= 0 ? t >= start ? 1 : 0 : clamp((t - start) / duration);
  var remap = (v, a, b, c, d) => lerp(c, d, clamp((v - a) / (b - a || 1)));
  var ease = {
    linear: (k) => k,
    inCubic: (k) => k * k * k,
    outCubic: (k) => 1 - Math.pow(1 - k, 3),
    inOutCubic: (k) => k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2,
    outExpo: (k) => k >= 1 ? 1 : 1 - Math.pow(2, -10 * k),
    inExpo: (k) => k <= 0 ? 0 : Math.pow(2, 10 * k - 10),
    inOutExpo: (k) => k <= 0 ? 0 : k >= 1 ? 1 : k < 0.5 ? Math.pow(2, 20 * k - 10) / 2 : (2 - Math.pow(2, -20 * k + 10)) / 2,
    /** Slight overshoot, then settle (an entrance with life). */
    outBack: (k, s = 1.4) => 1 + (s + 1) * Math.pow(k - 1, 3) + s * Math.pow(k - 1, 2),
    /** Motion tokens (tokens.ts): cubic-bezier(0.2, 0, 0, 1), most movement. */
    standard: easing.standard,
    /** Motion tokens: cubic-bezier(0.05, 0.7, 0.1, 1), things entering (hero cards, the reveal). */
    emphasizedDecelerate: easing.emphasizedDecelerate,
    /** Motion tokens: cubic-bezier(0.3, 0, 0.8, 0.15), things leaving. */
    emphasizedAccelerate: easing.emphasizedAccelerate,
    /** Motion tokens: Material's emphasized path, container transforms (a card or screen growing to fill the frame). */
    emphasized: easing.emphasized
  };
  function spring(t, { frequency = 2.2, damping = 0.72 } = {}) {
    if (t <= 0) return 0;
    const w = 2 * Math.PI * frequency;
    if (damping >= 1) return 1 - (1 + w * t) * Math.exp(-w * t);
    const wd = w * Math.sqrt(1 - damping * damping);
    return 1 - Math.exp(-damping * w * t) * (Math.cos(wd * t) + damping * w / wd * Math.sin(wd * t));
  }
  var stagger = (i, n, span, start = 0) => start + (n <= 1 ? 0 : span * i / (n - 1));
  function rng(seed) {
    let a = seed >>> 0 || 1;
    return () => {
      a = a + 1831565813 >>> 0;
      let t = a;
      t = Math.imul(t ^ t >>> 15, t | 1);
      t ^= t + Math.imul(t ^ t >>> 7, t | 61);
      return ((t ^ t >>> 14) >>> 0) / 4294967296;
    };
  }
  var rngFor = (...parts) => rng(hashString(parts.join("|")));
  function noise(x, seed = 1) {
    const i = Math.floor(x);
    const f = x - i;
    const hash = (n) => {
      const r = rng(n * 7919 + seed * 104729);
      return r() * 2 - 1;
    };
    const u = f * f * (3 - 2 * f);
    return lerp(hash(i), hash(i + 1), u);
  }
  function hashString(s) {
    let h = 2166136261;
    for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
    return h >>> 0;
  }
  function rgb(hex) {
    let h = hex.replace("#", "").trim();
    if (h.length === 3) h = h.split("").map((c) => c + c).join("");
    const n = parseInt(h.slice(0, 6), 16);
    return [n >> 16 & 255, n >> 8 & 255, n & 255];
  }
  var rgba = (hex, alpha) => {
    const [r, g, b] = rgb(hex);
    return `rgba(${r}, ${g}, ${b}, ${clamp(alpha)})`;
  };
  function mixColor(a, b, k) {
    const [r1, g1, b1] = rgb(a);
    const [r2, g2, b2] = rgb(b);
    const c = (x, y) => Math.round(lerp(x, y, clamp(k))).toString(16).padStart(2, "0");
    return `#${c(r1, r2)}${c(g1, g2)}${c(b1, b2)}`;
  }
  function luminance(hex) {
    const ch = rgb(hex).map((v) => {
      const s = v / 255;
      return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
    });
    return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  }
  var onFill = (brand, fill) => luminance(fill) > 0.4 ? brand.ink : brand.surface;
  var isFlat = (brand) => brand.effects?.gradients === false;
  var emphasis = (brand, brandMoment = false) => brand.effects?.accent === "brand-only" && !brandMoment ? brand.primary : brand.accent || brand.primary;
  var darkGround = (brand) => brand.effects?.dark_ground || brand.dark_ground || mixColor(brand.deep || brand.primary, "#000000", 0.55);
  var labelCase = (brand, s) => brand.effects?.label_case === "upper" ? s.toUpperCase() : s;
  function panelShadow(brand, level = "card") {
    const s = brand.effects?.shadows || "soft";
    if (s === "none" || s === "dialogs" && level !== "dialog") return void 0;
    const a = s === "rich" ? 0.28 : 0.16;
    return `0 24px 60px ${rgba(brand.deep || brand.ink, a)}`;
  }
  var FULL = { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%" };
  var px = (v) => `${Math.round(v * 100) / 100}px`;
  function tf(p) {
    const out = [];
    if (p.perspective) out.push(`perspective(${px(p.perspective)})`);
    if (p.x || p.y || p.z) out.push(`translate3d(${px(p.x || 0)}, ${px(p.y || 0)}, ${px(p.z || 0)})`);
    if (p.rx) out.push(`rotateX(${p.rx}deg)`);
    if (p.ry) out.push(`rotateY(${p.ry}deg)`);
    if (p.r) out.push(`rotate(${p.r}deg)`);
    if (p.skewX) out.push(`skewX(${p.skewX}deg)`);
    const sx = (p.s ?? 1) * (p.sx ?? 1);
    const sy = (p.s ?? 1) * (p.sy ?? 1);
    if (sx !== 1 || sy !== 1) out.push(`scale(${sx}, ${sy})`);
    return out.join(" ");
  }
  var box = (key, style, children) => ({ key, style, children });
  var text = (key, value, style) => ({ key, tag: "span", text: value, style });
  var layer = (key, children, style = {}) => ({ key, style: { ...FULL, ...style }, children });
  var image = (key, src, style) => ({ key, tag: "img", src, style: { objectFit: "cover", ...style } });
  var video = (key, src, time, style) => ({ key, tag: "video", src, time, style: { objectFit: "cover", ...style } });
  var canvas = (key, draw, style = FULL) => ({ key, tag: "canvas", draw, style });
  var svg = (key, markup, style) => ({ key, tag: "svg", svg: markup, style });
  var media = (key, src, time, style) => /\.(mp4|webm|mov)$/i.test(src) ? video(key, src, time, style) : image(key, src, style);
  function typeStyle(brand, size, opts = {}) {
    return {
      fontFamily: `${opts.body ? brand.body : brand.display}, system-ui, sans-serif`,
      fontSize: px(Math.max(32, size)),
      fontWeight: opts.weight ?? 600,
      color: opts.color ?? brand.ink,
      lineHeight: 1.1,
      letterSpacing: opts.tracking ? `${opts.tracking}em` : void 0,
      whiteSpace: "pre"
    };
  }
  function demoScene(key, env, label, tone = "light") {
    const b = env.brand;
    const bg = tone === "dark" ? darkGround(b) : tone === "brand" ? b.primary : b.background;
    const fg = tone === "light" ? b.ink : b.surface;
    return layer(key, [
      box("card", {
        position: "absolute",
        left: px(env.w * 0.18),
        top: px(env.h * 0.26),
        width: px(env.w * 0.64),
        height: px(env.h * 0.48),
        background: tone === "light" ? b.surface : "transparent",
        border: `2px solid ${tone === "light" ? b.line || b.soft2 || b.muted : rgba(fg, 0.4)}`,
        borderRadius: px(b.radius * 2),
        boxShadow: tone === "light" ? panelShadow(b) : void 0
      }),
      text("label", label, { ...typeStyle(b, 96, { color: fg }), position: "absolute", left: "0px", width: "100%", top: px(env.h * 0.44), textAlign: "center" })
    ], { background: bg, overflow: "hidden" });
  }
  var frame = (key, child, style = {}) => ({ key, style: { ...FULL, overflow: "hidden", ...style }, children: [child] });
  function groundOf(scene) {
    const v = scene.style?.background ?? scene.style?.backgroundColor;
    return typeof v === "string" && v.trim() ? v : void 0;
  }
  var withoutGround = (scene) => ({ ...scene, style: { ...scene.style || {}, background: void 0, backgroundColor: void 0 } });
  var isHex = (v) => !!v && /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.test(v.trim());
  function sequenceFrame(pattern, fps, count, t, loop = false) {
    const raw = Math.floor(Math.max(0, t) * fps);
    const n = (loop ? raw % Math.max(1, count) : Math.min(count - 1, raw)) + 1;
    return pattern.replace(/%0(\d)d/, (_, d) => String(n).padStart(Number(d), "0"));
  }

  // src/studio/fx/transitions.ts
  function demoPair(t, env, dur2 = 0.8, start = 0.4) {
    return { from: demoScene("from", env, "Before", "light"), to: demoScene("to", env, "After", "brand"), p: progress(t, start, dur2) };
  }
  var inOutQuart = (k) => k < 0.5 ? 8 * k * k * k * k : 1 - Math.pow(-2 * k + 2, 4) / 2;
  var inOutQuint = (k) => k < 0.5 ? 16 * Math.pow(k, 5) : 1 - Math.pow(-2 * k + 2, 5) / 2;
  function speedOf(fn, k, peak) {
    const e = 4e-3;
    return clamp((fn(clamp(k + e)) - fn(clamp(k - e))) / (2 * e) / peak);
  }
  var rectStyle = (r) => ({ position: "absolute", left: px(r.x), top: px(r.y), width: px(r.w), height: px(r.h) });
  var lerpRect = (a, b, k) => ({ x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k), w: lerp(a.w, b.w, k), h: lerp(a.h, b.h, k) });
  var fullRect = (env) => ({ x: 0, y: 0, w: env.w, h: env.h });
  var halfDiag = (env, cx, cy) => Math.hypot(Math.max(cx, env.w - cx), Math.max(cy, env.h - cy));
  var o3 = (v) => Math.round(clamp(v) * 1e3) / 1e3;
  var n2 = (v) => (Math.round(v * 10) / 10).toString();
  function fitInto(key, scene, r, env, radius = 0, style = {}) {
    const s = Math.max(r.w / env.w, r.h / env.h);
    const ox = (r.w - env.w * s) / 2;
    const oy = (r.h - env.h * s) / 2;
    return box(key, { ...rectStyle(r), overflow: "hidden", borderRadius: px(radius), ...style }, [
      box("fit", {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: px(env.w),
        height: px(env.h),
        transform: `translate(${px(ox)}, ${px(oy)}) scale(${s.toFixed(4)})`,
        transformOrigin: "0 0"
      }, [scene])
    ]);
  }
  function windowOn(key, scene, r, env, radius = 0, style = {}) {
    return box(key, { ...rectStyle(r), overflow: "hidden", borderRadius: typeof radius === "number" ? px(radius) : radius, ...style }, [
      box("still", { position: "absolute", left: px(-r.x), top: px(-r.y), width: px(env.w), height: px(env.h) }, [scene])
    ]);
  }
  var footageScene = (key, src, time = 0, style = {}) => layer(key, [media("m", src, time, { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", ...style })], { overflow: "hidden" });
  function unitShape(shape, rot = 0) {
    const pts = [];
    const a0 = rot * Math.PI / 180;
    const polar = (a, r) => pts.push({ x: Math.cos(a + a0) * r, y: Math.sin(a + a0) * r });
    if (shape === "star4") {
      const tips = [0, 1, 2, 3].map((i) => i * Math.PI / 2 - Math.PI / 2);
      for (let i = 0; i < 4; i++) {
        const a = tips[i];
        const b = tips[(i + 1) % 4] + (i === 3 ? 2 * Math.PI : 0);
        const A = { x: Math.cos(a), y: Math.sin(a) };
        const B = { x: Math.cos(b), y: Math.sin(b) };
        const m = (a + b) / 2;
        const C = { x: Math.cos(m) * 0.2, y: Math.sin(m) * 0.2 };
        for (let j = 0; j < 14; j++) {
          const t = j / 14;
          const x = (1 - t) * (1 - t) * A.x + 2 * (1 - t) * t * C.x + t * t * B.x;
          const y = (1 - t) * (1 - t) * A.y + 2 * (1 - t) * t * C.y + t * t * B.y;
          polar(Math.atan2(y, x), Math.hypot(x, y));
        }
      }
    } else if (shape === "star5" || shape === "starburst") {
      const n = shape === "star5" ? 5 : 14;
      const inner = shape === "star5" ? 0.46 : 0.8;
      for (let i = 0; i < n * 2; i++) polar(i * Math.PI / n - Math.PI / 2, i % 2 ? inner : 1);
    } else if (shape === "square") {
      for (let i = 0; i < 4; i++) polar(i * Math.PI / 2 + Math.PI / 4, 1);
    } else if (shape === "tile") {
      for (let i = 0; i < 72; i++) {
        const a = i / 72 * 2 * Math.PI;
        const c = Math.cos(a);
        const s = Math.sin(a);
        const r = Math.pow(Math.pow(Math.abs(c), 5) + Math.pow(Math.abs(s), 5), -1 / 5) * 0.78;
        polar(a, r);
      }
    } else {
      for (let i = 0; i < 72; i++) polar(i / 72 * 2 * Math.PI, 1);
    }
    return pts;
  }
  var innerRadius = (shape) => Math.min(...unitShape(shape).map((q) => Math.hypot(q.x, q.y))) * (shape === "square" ? 0.7072 / 1 : 1);
  var placed = (pts, cx, cy, r) => pts.map((q) => ({ x: cx + q.x * r, y: cy + q.y * r }));
  var polygonClip = (pts) => `polygon(${pts.map((q) => `${n2(q.x)}px ${n2(q.y)}px`).join(", ")})`;
  var pathOf = (pts) => `M${pts.map((q) => `${n2(q.x)} ${n2(q.y)}`).join(" L")} Z`;
  var svgDoc = (env, body) => `<svg xmlns="http://www.w3.org/2000/svg" width="${env.w}" height="${env.h}" viewBox="0 0 ${env.w} ${env.h}" style="position:absolute;left:0;top:0;overflow:visible">${body}</svg>`;
  var svgColour = (hex) => {
    const [r, g, b] = rgb(hex);
    return `rgb(${r},${g},${b})`;
  };
  function smoothPath(pts) {
    const n = pts.length;
    let d = `M${n2(pts[0].x)} ${n2(pts[0].y)}`;
    for (let i = 0; i < n; i++) {
      const p0 = pts[(i - 1 + n) % n];
      const p1 = pts[i];
      const p2 = pts[(i + 1) % n];
      const p3 = pts[(i + 2) % n];
      const c1 = { x: p1.x + (p2.x - p0.x) / 6, y: p1.y + (p2.y - p0.y) / 6 };
      const c2 = { x: p2.x - (p3.x - p1.x) / 6, y: p2.y - (p3.y - p1.y) / 6 };
      d += ` C${n2(c1.x)} ${n2(c1.y)} ${n2(c2.x)} ${n2(c2.y)} ${n2(p2.x)} ${n2(p2.y)}`;
    }
    return d + " Z";
  }
  var lightTone = (b) => b.soft2 || b.line || mixColor(b.primary, b.surface, 0.6);
  function shotOnBeat(beats, t) {
    const sorted = [...beats].sort((a, b) => a - b);
    let index = 0;
    let beat = null;
    for (const b of sorted) {
      if (b <= t + 1e-6) {
        index += 1;
        beat = b;
      }
    }
    return { index, since: beat === null ? t : t - beat, beat };
  }
  function beatPunch(since, amount = 0.06, hold = 2 / 30, settle2 = 0.12) {
    if (since < 0) return 1;
    if (since <= hold) return 1 + amount;
    return 1 + amount * (1 - ease.outCubic(progress(since, hold, settle2)));
  }
  function cutOnBeat({ from, to, p, at = 0.5, punch = 0, span = 0.12 }) {
    if (p < at) return layer("cut", [frame("from", from)]);
    const k = progress(p, at, span);
    const s = punch ? 1 + punch * (1 - ease.standard(k)) : 1;
    return layer("cut", [frame("to", to, { transform: tf({ s }), transformOrigin: "50% 50%" })]);
  }
  function glitchSlices({ from, to, p, env, seed = 7, intensity = 1 }) {
    const b = env.brand;
    if (p <= 0.1) return layer("glitch", [frame("base", from)]);
    if (p >= 0.9) return layer("glitch", [frame("base", to)]);
    const env1 = Math.sin(Math.PI * remap(p, 0.1, 0.9, 0, 1));
    const amp = clamp(env1 * 1.3) * intensity;
    const tick = Math.floor(p * 28);
    const r = rng(seed * 1009 + tick * 7);
    const mixK = remap(p, 0.3, 0.7, 0, 1);
    const flicker = Math.abs(p - 0.5) < 0.14 && r() < 0.45;
    const baseIsTo = p >= 0.5 !== flicker;
    const base = baseIsTo ? to : from;
    const c1 = b.primary;
    const c2 = emphasis(b) !== b.primary ? emphasis(b) : lightTone(b);
    const jitter = (r() * 2 - 1) * 24 * amp;
    const children = [frame("base", base, { transform: tf({ x: jitter }) })];
    let y = 0;
    let torn = 0;
    let i = 0;
    while (y < env.h) {
      const bh = Math.min(env.h - y, env.h * (0.03 + r() * 0.13));
      const tear = torn < 6 && r() < 0.25 + 0.5 * amp;
      if (tear) {
        torn += 1;
        const scene = r() < mixK ? to : from;
        const dx = (r() < 0.5 ? -1 : 1) * env.w * (0.02 + r() * 0.12) * amp;
        const f = (8 + 26 * r()) * amp;
        const copy = (key, x, tint2, mode) => box(
          key,
          {
            position: "absolute",
            left: px(x),
            top: px(-y),
            width: px(env.w),
            height: px(env.h),
            ...tint2 ? { mixBlendMode: mode === "multiply" ? "lighten" : "darken", isolation: "isolate" } : {}
          },
          tint2 ? [scene, box("tint", { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", background: tint2, mixBlendMode: mode })] : [scene]
        );
        children.push(box(`band${i}`, { position: "absolute", left: "0px", top: px(y), width: px(env.w), height: px(bh), overflow: "hidden", isolation: "isolate" }, [
          copy("main", dx),
          copy("fringeA", dx + f, c2, "multiply"),
          copy("fringeB", dx - f, c1, "screen")
        ]));
      }
      y += bh;
      i += 1;
    }
    if (amp > 0.55) {
      const n = 2 + Math.floor(r() * 3);
      for (let j = 0; j < n; j++) {
        const bw = env.w * (0.04 + r() * 0.18);
        const bh = env.h * (8e-3 + r() * 0.03);
        children.push(box(`block${j}`, {
          position: "absolute",
          left: px(r() * (env.w - bw)),
          top: px(r() * (env.h - bh)),
          width: px(bw),
          height: px(bh),
          background: j % 2 ? c2 : c1
        }));
      }
    }
    return layer("glitch", children, { overflow: "hidden" });
  }
  function staticFlash({ from, to, p, env, flash = "white", seed = 3 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const noiseIn = ease.outCubic(progress(p, 0.04, 0.3));
    const flashK = p < 0.5 ? 0 : p < 0.6 ? 1 : 1 - ease.outCubic(progress(p, 0.6, 0.3));
    const tick = Math.floor(p * 30);
    const inkC = rgb(b.ink);
    const surfC = rgb(b.surface);
    const primC = rgb(b.primary);
    const draw = (ctx, w, h) => {
      const r = rng(seed * 7919 + tick * 31);
      if (flat) {
        const cell = Math.round(w / 64);
        const palette = [b.ink, b.deep, b.muted, b.surface, b.primary, lightTone(b)];
        for (let y = 0; y < h; y += cell) {
          for (let x = 0; x < w; x += cell) {
            const v = r();
            ctx.fillStyle = palette[v < 0.3 ? 0 : v < 0.45 ? 1 : v < 0.6 ? 2 : v < 0.85 ? 3 : v < 0.95 ? 4 : 5];
            ctx.fillRect(x, y, cell, cell);
          }
        }
        return;
      }
      const img = ctx.createImageData(w, h);
      const d = img.data;
      const roll = tick * 97 % h;
      for (let y = 0; y < h; y += 2) {
        const band = Math.abs(y - roll) < h * 0.06 ? 0.25 : 0;
        for (let x = 0; x < w; x += 2) {
          const v = clamp(r() * 1.1 - 0.05 + band);
          const tint2 = r() < 0.04 ? 0.6 : 0;
          const cr = lerp(lerp(inkC[0], surfC[0], v), primC[0], tint2);
          const cg = lerp(lerp(inkC[1], surfC[1], v), primC[1], tint2);
          const cb = lerp(lerp(inkC[2], surfC[2], v), primC[2], tint2);
          for (let yy = 0; yy < 2 && y + yy < h; yy++) {
            for (let xx = 0; xx < 2 && x + xx < w; xx++) {
              const o = ((y + yy) * w + (x + xx)) * 4;
              d[o] = cr;
              d[o + 1] = cg;
              d[o + 2] = cb;
              d[o + 3] = 255;
            }
          }
        }
      }
      ctx.putImageData(img, 0, 0);
    };
    const toScale = 1 + 0.05 * (1 - ease.outCubic(progress(p, 0.5, 0.4)));
    return layer("static", [
      p < 0.5 ? frame("from", from, { transform: tf({ y: noiseIn > 0.5 ? (tick * 37 % 9 - 4) * 3 : 0 }) }) : frame("to", to, { transform: tf({ s: toScale }) }),
      ...p < 0.5 && noiseIn > 0 ? [canvas("noise", draw, { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h), opacity: noiseIn })] : [],
      ...flashK > 0 ? [box("flash", {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        opacity: flashK,
        background: flash === "brand" ? b.primary : b.surface
      })] : []
    ], { overflow: "hidden", background: b.ink });
  }
  var axis = (d, env) => {
    const horizontal = d === "left" || d === "right";
    const sign = d === "left" || d === "up" ? -1 : 1;
    return { horizontal, sign, D: horizontal ? env.w : env.h };
  };
  function whipPan({ from, to, p, env, direction = "left" }) {
    const { horizontal, sign, D } = axis(direction, env);
    const k = inOutQuint(clamp(p));
    const v = speedOf(inOutQuint, clamp(p), 5);
    const off = sign * k * D;
    const at = (o) => horizontal ? { x: o } : { y: o };
    const strip = (key, o, style = {}) => box(key, { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h), transform: tf(at(o)), ...style }, [
      frame("a", from),
      frame("b", to, { transform: tf(at(-sign * D)) })
    ]);
    const children = [strip("main", off, { filter: v > 0.02 ? `blur(${(v * 14).toFixed(1)}px)` : void 0 })];
    if (v > 0.08) {
      for (let i = 1; i <= 4; i++) children.push(strip(`ghost${i}`, off - sign * v * D * 0.045 * i, { opacity: o3(0.42 / i * v), filter: `blur(${(v * 18).toFixed(1)}px)` }));
    }
    return layer("whip", children, { overflow: "hidden", background: env.brand.ink });
  }
  function zoomBlur({ from, to, p, env, pieces = [] }) {
    const out = ease.inCubic(progress(p, 0.06, 0.48));
    const inn = ease.outCubic(progress(p, 0.48, 0.5));
    const children = [];
    if (out < 1) {
      children.push(frame("from", from, {
        transform: tf({ s: 1 + 0.45 * out }),
        filter: out > 0.01 ? `blur(${(22 * out).toFixed(1)}px)` : void 0,
        opacity: o3(1 - ease.inCubic(progress(p, 0.2, 0.32)))
      }));
      pieces.forEach((r, i) => {
        const k = ease.inCubic(progress(p, 0.02 + i * 0.05, 0.36));
        if (k >= 1) return;
        const cx = r.x + r.w / 2;
        const cy = r.y + r.h / 2;
        const drift = { x: (cx - env.w / 2) * 0.9 * k, y: (cy - env.h / 2) * 0.9 * k };
        children.push(frame(`piece${i}`, from, {
          clipPath: `inset(${px(r.y)} ${px(env.w - r.x - r.w)} ${px(env.h - r.y - r.h)} ${px(r.x)} round ${px(env.brand.radius * 2)})`,
          transform: `translate(${px(drift.x)}, ${px(drift.y)}) scale(${(1 + 1.5 * k).toFixed(3)})`,
          transformOrigin: `${px(cx)} ${px(cy)}`,
          filter: k > 0.01 ? `blur(${(18 * k).toFixed(1)}px)` : void 0,
          opacity: o3(1 - k * k)
        }));
      });
    }
    if (inn > 0) {
      children.push(frame("to", to, {
        transform: tf({ s: 1.12 - 0.12 * inn }),
        filter: inn < 0.99 ? `blur(${(16 * (1 - inn)).toFixed(1)}px)` : void 0,
        opacity: o3(inn)
      }));
    }
    return layer("zoomblur", children, { overflow: "hidden", background: env.brand.background });
  }
  function zoomThrough({ from, to, p, env, shape = "star4", at, size, color }) {
    const b = env.brand;
    const cx = at?.x ?? env.w / 2;
    const cy = at?.y ?? env.h / 2;
    const R0 = size ?? env.h * 0.3;
    const hole = shape === "circle" || shape === "tile" ? 0.74 : 0.62;
    const appear2 = ease.outBack(progress(p, 0, 0.22), 1.6);
    const k = ease.inCubic(progress(p, 0.1, 0.7));
    const cover = halfDiag(env, cx, cy) / (R0 * hole * innerRadius(shape)) * 1.12;
    const S = Math.exp(Math.log(cover) * k);
    const rot = (shape === "circle" ? 0 : 18) * k + (1 - appear2) * -30;
    const unit = unitShape(shape, rot);
    const R = R0 * S * appear2;
    const outer = placed(unit, cx, cy, R);
    const inner = placed(unit, cx, cy, R * hole);
    const window = placed(unit, cx, cy, R * hole * 1.03);
    const v = speedOf((q) => Math.exp(Math.log(cover) * ease.inCubic(progress(q, 0.1, 0.7))) / cover, p, 1);
    const fill = svgColour(color || b.primary);
    const done = k >= 1;
    const toScale = 1.35 - 0.35 * ease.outCubic(progress(p, 0.1, 0.9));
    return layer("zoomthrough", done ? [frame("to", to, { transform: tf({ s: toScale }) })] : [
      frame("from", from, { transform: tf({ s: S }), transformOrigin: `${px(cx)} ${px(cy)}`, filter: v > 0.02 ? `blur(${Math.min(16, v * 40).toFixed(1)}px)` : void 0 }),
      ...appear2 > 0 ? [
        frame("to", to, { clipPath: polygonClip(window), transform: tf({ s: toScale }), transformOrigin: `${px(cx)} ${px(cy)}` }),
        svg(
          "object",
          svgDoc(env, `<path d="${pathOf(outer)} ${pathOf([...inner].reverse())}" fill="${fill}" fill-rule="evenodd"/><path d="${pathOf(inner)}" fill="none" stroke="${svgColour(b.surface)}" stroke-width="${n2(Math.max(3, R * 0.025))}" stroke-linejoin="round"/>`),
          { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h) }
        )
      ] : []
    ], { overflow: "hidden", background: b.background });
  }
  function shapeReveal({ from, to, p, env, shape = "star4", at, turn = 45, color }) {
    const cx = at?.x ?? env.w / 2;
    const cy = at?.y ?? env.h / 2;
    const cover = halfDiag(env, cx, cy) / innerRadius(shape) * 1.04;
    const kLead = ease.standard(progress(p, 0, 0.86));
    const kTo = ease.standard(progress(p, 0.1, 0.9));
    const unitLead = unitShape(shape, turn * kLead);
    const unitTo = unitShape(shape, turn * kTo);
    return layer("shapereveal", [
      frame("from", from),
      ...kLead > 0 ? [box("lead", {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        background: color || env.brand.primary,
        clipPath: polygonClip(placed(unitLead, cx, cy, cover * kLead))
      })] : [],
      ...kTo > 0 ? [frame("to", to, { clipPath: polygonClip(placed(unitTo, cx, cy, cover * kTo)) })] : []
    ], { overflow: "hidden" });
  }
  function binocular({ p, env, src, to, word = "Focus", circles = 2, time = 0 }) {
    const b = env.brand;
    const ground2 = darkGround(b);
    const size = Math.round(env.h * 0.27);
    const rows = [];
    for (let r = 0; r < 4; r++) {
      const dir = r % 2 ? 1 : -1;
      const x = -env.w * 0.4 + dir * p * env.w * 0.12 - r % 2 * size * 0.9;
      const outline2 = r % 2 === 1;
      rows.push(text(`row${r}`, `${word}   ${word}   ${word}   ${word}   ${word}`, {
        ...typeStyle(b, size, { weight: 800, color: outline2 ? "transparent" : b.primary, tracking: -0.02 }),
        position: "absolute",
        left: px(x),
        top: px(r * size * 0.98 - size * 0.12),
        lineHeight: 1,
        WebkitTextStroke: outline2 ? `3px ${b.primary}` : void 0
      }));
    }
    const content = to ?? (src || env.footage ? footageScene("footage", src || env.footage, time, { transform: tf({ s: 1.12 - 0.08 * p }) }) : demoScene("footage", env, "After", "brand"));
    const n = Math.max(1, Math.round(circles));
    const grow = ease.inOutCubic(progress(p, 0.72, 0.28));
    const holes = [];
    for (let i = 0; i < n; i++) {
      const open = ease.outBack(progress(p, 0.04 + i * 0.06, 0.32), 1.3);
      const cx = env.w * (i + 1) / (n + 1) + noise(p * 2 + i * 3, 11) * env.w * 0.015;
      const cy = env.h / 2 + noise(p * 2 + i * 5, 17) * env.h * 0.03;
      const rr = Math.max(0, env.h * (n > 2 ? 0.22 : 0.3) * open + grow * env.w * 0.75);
      holes.push(frame(`hole${i}`, content, { clipPath: `circle(${px(rr)} at ${px(cx)} ${px(cy)})` }));
      if (grow < 0.98 && open > 0.05) {
        holes.push(box(`ring${i}`, {
          position: "absolute",
          left: px(cx - rr - 10),
          top: px(cy - rr - 10),
          width: px(2 * rr + 20),
          height: px(2 * rr + 20),
          borderRadius: "50%",
          border: `4px solid ${b.surface}`,
          boxSizing: "border-box",
          opacity: Math.round((1 - grow) * 1e3) / 1e3
        }));
      }
    }
    return layer("binocular", [layer("type", rows, { background: ground2, overflow: "hidden" }), ...holes], { overflow: "hidden" });
  }
  function iris({ from, to, p, env, at, ring = true }) {
    const k = ease.standard(clamp(p));
    const cx = at?.x ?? env.w / 2;
    const cy = at?.y ?? env.h / 2;
    const far = Math.hypot(Math.max(cx, env.w - cx), Math.max(cy, env.h - cy));
    const r = far * k;
    const width = Math.max(6, env.h * 0.012);
    return layer("iris", [
      frame("from", from),
      frame("to", to, { clipPath: `circle(${r.toFixed(1)}px at ${cx}px ${cy}px)` }),
      ...ring && p > 0 && p < 1 ? [{ key: "ring", style: {
        position: "absolute",
        left: `${cx - r}px`,
        top: `${cy - r}px`,
        width: `${2 * r}px`,
        height: `${2 * r}px`,
        borderRadius: "50%",
        border: `${width}px solid ${env.brand.primary}`,
        boxSizing: "border-box",
        opacity: isFlat(env.brand) ? 1 : 0.9
      } }] : []
    ]);
  }
  function colorBloom({ from, to, p, env, at, color, seed = 5 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const cx = at?.x ?? env.w * 0.5;
    const cy = at?.y ?? env.h * 0.55;
    const fill = color || b.primary;
    const k = ease.standard(progress(p, 0, 0.62));
    const R = halfDiag(env, cx, cy) / 0.82 * 1.06 * k;
    const blob = (r, wobble, phase) => {
      const pts = [];
      for (let i = 0; i < 9; i++) {
        const a = i / 9 * 2 * Math.PI + phase;
        const rr = r * (1 + wobble * noise(i * 1.7 + p * 3, seed));
        pts.push({ x: cx + Math.cos(a) * rr * 1.08, y: cy + Math.sin(a) * rr });
      }
      return smoothPath(pts);
    };
    const children = [frame("from", from)];
    if (k > 0 && k < 1) {
      if (flat) {
        children.push(svg(
          "blob",
          svgDoc(env, `<path d="${blob(R * 0.82, 0.16, p)}" fill="${svgColour(fill)}"/>`),
          { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h) }
        ));
      } else {
        const soft = Math.min(60, 12 + R * 0.06);
        children.push(svg(
          "blob",
          svgDoc(env, `<path d="${blob(R * 0.86, 0.16, p)}" fill="${svgColour(fill)}"/>`),
          { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h), filter: `blur(${soft.toFixed(1)}px)` }
        ));
        children.push(svg(
          "core",
          svgDoc(env, `<path d="${blob(R * 0.5, 0.22, p + 1)}" fill="${svgColour(mixColor(fill, b.surface, 0.28))}"/>`),
          { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h), filter: `blur(${(soft * 1.6).toFixed(1)}px)`, opacity: Math.round((1 - k) * 900) / 1e3 }
        ));
      }
    }
    if (k >= 1) children.push(box("fill", { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", background: fill }));
    const rise = ease.emphasizedDecelerate(progress(p, 0.56, 0.44));
    if (rise > 0) children.push(frame("to", to, { opacity: Math.round(rise * 1e3) / 1e3, transform: tf({ y: (1 - rise) * 48, s: 1 + 0.03 * (1 - rise) }) }));
    return layer("bloom", children, { overflow: "hidden" });
  }
  function curveSweep({ from, to, p, env, direction = "right", bulge = 0.22 }) {
    const b = env.brand;
    const horizontal = direction === "left" || direction === "right";
    const L = horizontal ? env.h : env.w;
    const D = horizontal ? env.w : env.h;
    const B = D * bulge;
    const region = (lead) => {
      const pts = [];
      const back = -D * 2;
      const steps = 28;
      for (let i = 0; i <= steps; i++) {
        const v = i / steps * L * 1.1 - L * 0.05;
        const q = v / L * 2 - 1;
        pts.push({ x: lead + B * (1 - q * q) - B * 0.15 * q, y: v });
      }
      pts.push({ x: back, y: L * 1.05 }, { x: back, y: -L * 0.05 });
      return pts.map((q) => {
        const u = direction === "left" || direction === "up" ? D - q.x : q.x;
        return horizontal ? { x: u, y: q.y } : { x: q.y, y: u };
      });
    };
    const leadAt = (start) => lerp(-B * 1.2, D + B * 0.7, ease.standard(progress(p, start, 0.72)));
    const band = (key, start, fill) => box(key, { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", background: fill, clipPath: polygonClip(region(leadAt(start))) });
    return layer("curvesweep", [
      frame("from", from),
      band("band1", 0, lightTone(b)),
      band("band2", 0.1, b.primary),
      p >= 1 ? frame("to", to) : frame("to", to, { clipPath: polygonClip(region(leadAt(0.2))) })
    ], { overflow: "hidden" });
  }
  function pushSlide({ from, to, p, env, direction = "left", blur: withBlur = false }) {
    if (!(p > 0)) return layer("push", [frame("from", from)], { overflow: "hidden" });
    if (p >= 1) return layer("push", [frame("to", to)], { overflow: "hidden" });
    const { horizontal, sign, D } = axis(direction, env);
    const k = ease.standard(p);
    const v = withBlur ? speedOf(ease.standard, p, 4) : 0;
    const at = (o) => horizontal ? { x: o } : { y: o };
    const blur = v > 0.05 ? `blur(${(v * 6).toFixed(1)}px)` : void 0;
    const outAt = Math.round(k * D * 1.02);
    const inAt = Math.round((k - 1) * D);
    const kids = [];
    if (outAt < D) kids.push(frame("from", from, { transform: tf(at(sign * outAt)), filter: blur }));
    kids.push(frame("to", to, { transform: tf(at(sign * inAt)), filter: blur }));
    return layer("push", kids, { overflow: "hidden", background: groundOf(to) ?? env.brand.background });
  }
  function sharedAxisZ({ from, to, p, env, direction = "in", ground: ground2 }) {
    const k = clamp(p);
    const split = 0.35;
    const kOut = ease.emphasizedAccelerate(progress(k, 0, split));
    const kIn = ease.emphasizedDecelerate(progress(k, split, 1 - split));
    const oFrom = k < split ? 1 - kOut : 0;
    const oTo = k > split ? kIn : 0;
    if (oFrom > 0 && oTo > 0) throw new Error("sharedAxisZ: both scenes visible at once");
    const fallback = ground2 ?? env.brand.background;
    const g0 = groundOf(from) ?? fallback;
    const g1 = groundOf(to) ?? fallback;
    const gk = ease.standard(k);
    const grounds = g0 === g1 || gk <= 0 ? [box("g0", { ...FULL_BOX, background: g0 })] : gk >= 1 ? [box("g1", { ...FULL_BOX, background: g1 })] : isHex(g0) && isHex(g1) ? [box("g0", { ...FULL_BOX, background: mixColor(g0, g1, gk) })] : [box("g0", { ...FULL_BOX, background: g0 }), box("g1", { ...FULL_BOX, background: g1, opacity: o3(gk) })];
    const sFrom = direction === "in" ? lerp(1, 1.06, kOut) : lerp(1, 0.92, kOut);
    const sTo = direction === "in" ? lerp(0.92, 1, kIn) : lerp(1.06, 1, kIn);
    const kids = [...grounds];
    if (oFrom > 0) kids.push(frame("from", withoutGround(from), { opacity: o3(oFrom), transform: tf({ s: sFrom }), transformOrigin: "50% 50%", overflow: "visible" }));
    if (oTo > 0) kids.push(frame("to", withoutGround(to), { opacity: o3(oTo), transform: tf({ s: sTo }), transformOrigin: "50% 50%", overflow: "visible" }));
    return layer("sharedz", kids, { overflow: "hidden", background: fallback });
  }
  var FULL_BOX = { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%" };
  function fadeThrough({ from, to, p, env, ground: ground2 }) {
    const k = clamp(p);
    const split = 0.4;
    const kOut = ease.emphasizedAccelerate(progress(k, 0, split));
    const kIn = ease.emphasizedDecelerate(progress(k, split, 1 - split));
    const oFrom = k < split ? 1 - kOut : 0;
    const oTo = k > split ? kIn : 0;
    if (oFrom > 0 && oTo > 0) throw new Error("fadeThrough: both scenes visible at once");
    const kids = [];
    if (oFrom > 0) kids.push(frame("from", from, { opacity: o3(oFrom) }));
    if (oTo > 0) kids.push(frame("to", to, { opacity: o3(oTo), transform: tf({ s: lerp(0.92, 1, kIn) }), transformOrigin: "50% 50%" }));
    return layer("fadethrough", kids, { overflow: "hidden", background: ground2 ?? env.brand.background });
  }
  function cornerExpand({ from, to, p, env, corner = "bl", color }) {
    const b = env.brand;
    const right = corner === "tr" || corner === "br";
    const bottom = corner === "bl" || corner === "br";
    const panel2 = (k) => {
      const W = env.w * 1.3 * k;
      const H = env.h * 1.3 * k;
      const R = px(Math.min(W, H) * 0.42);
      const radius = corner === "tl" ? `0 0 ${R} 0` : corner === "tr" ? `0 0 0 ${R}` : corner === "bl" ? `0 ${R} 0 0` : `${R} 0 0 0`;
      return { r: { x: right ? env.w - W : 0, y: bottom ? env.h - H : 0, w: W, h: H }, radius };
    };
    const k1 = inOutQuart(progress(p, 0, 0.62));
    const k2 = inOutQuart(progress(p, 0.3, 0.7));
    const a = panel2(k1);
    const c = panel2(k2);
    return layer("corner", [
      frame("from", from, { transform: tf({ s: 1 - 0.04 * k1 }), transformOrigin: `${right ? "0%" : "100%"} ${bottom ? "0%" : "100%"}` }),
      ...k1 > 0 && k2 < 1 ? [box("panel", { ...rectStyle(a.r), background: color || b.primary, borderRadius: a.radius })] : [],
      ...k2 > 0 ? [windowOn("to", to, c.r, env, c.radius)] : []
    ], { overflow: "hidden" });
  }
  function splitBlocks({ from, to, p, env, src, time = 0 }) {
    const b = env.brand;
    const g = 10;
    const R = (x, y, w, h) => ({ x: x * env.w + g, y: y * env.h + g, w: w * env.w - 2 * g, h: h * env.h - 2 * g });
    const keys = [0, 0.32, 0.62, 1];
    const tracks = {
      foot: [R(-0.55, 0, 0.5, 1), R(0, 0, 0.5, 1), R(0.4, 0, 0.6, 0.62), R(0.4, 0, 0.6, 0.62)],
      b1: [R(1.05, 0, 0.5, 0.56), R(0.5, 0, 0.5, 0.56), R(0, 0, 0.4, 1), R(0, 0, 0.4, 1)],
      b2: [R(1.05, 0.56, 0.5, 0.44), R(0.5, 0.56, 0.5, 0.44), R(0.4, 0.62, 0.6, 0.38), R(0.4, 0.62, 0.6, 0.38)]
    };
    const at = (track, delay) => {
      const q = clamp(p - delay);
      for (let i = 0; i < keys.length - 1; i++) {
        if (q <= keys[i + 1]) return lerpRect(track[i], track[i + 1], inOutQuart(progress(q, keys[i], keys[i + 1] - keys[i])));
      }
      return track[track.length - 1];
    };
    const radius = b.radius * 1.5;
    const footSrc = src || env.footage;
    const foot = at(tracks.foot, 0);
    const b1 = at(tracks.b1, 0.03);
    const b2 = at(tracks.b2, 0.06);
    const grow = inOutQuart(progress(p, 0.66, 0.34));
    const children = [
      frame("from", from, { transform: tf({ s: 1 - 0.06 * ease.outCubic(progress(p, 0, 0.32)) }) }),
      box("b1", { ...rectStyle(b1), background: b.primary, borderRadius: px(radius) }),
      footSrc ? box("foot", { ...rectStyle(foot), overflow: "hidden", borderRadius: px(radius) }, [media("m", footSrc, time, { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%" })]) : box("foot", { ...rectStyle(foot), background: b.deep, borderRadius: px(radius) }),
      box("b2", { ...rectStyle(b2), background: darkGround(b), borderRadius: px(radius) })
    ];
    if (grow > 0) children.push(fitInto("to", to, lerpRect(b2, fullRect(env), grow), env, radius * (1 - grow)));
    return layer("split", children, { overflow: "hidden", background: b.background });
  }
  function gridCollage({ from, to, p, env, sources, time = 0, seed = 2 }) {
    const b = env.brand;
    const srcs = sources && sources.length ? sources : [env.footage, env.footage2].filter(Boolean);
    const g = 14;
    const cols = 4;
    const rowsN = 3;
    const pitchX = (env.w - g) / cols;
    const pitchY = (env.h - g) / rowsN;
    const tw = pitchX - g;
    const th = pitchY - g;
    const radius = b.radius;
    const gather = inOutQuart(progress(p, 0, 0.34));
    const slideK = (row2) => inOutQuart(progress(p, 0.34 + row2 * 0.04, 0.3));
    const shift = [0.5, -1, 0.5];
    const cell = (row2, i) => ({ x: g + (i + shift[row2] * slideK(row2)) * pitchX, y: g + row2 * pitchY, w: tw, h: th });
    const children = [];
    const r = rng(seed * 101);
    const crops = Array.from({ length: rowsN * 7 }, () => ({ x: Math.round(r() * 100), y: Math.round(r() * 100), s: 1.15 + r() * 0.7 }));
    for (let row2 = 0; row2 < rowsN; row2++) {
      for (let i = -2; i <= cols; i++) {
        if (row2 === 1 && i === 1) continue;
        const idx = row2 * 7 + i + 2;
        const c = crops[idx];
        const pop = ease.outBack(progress(p, 0.06 + Math.hypot(i - 1, row2 - 1) * 0.035, 0.22), 1.2);
        if (pop <= 0) continue;
        const rect = cell(row2, i);
        const src = srcs.length ? srcs[(idx + row2) % srcs.length] : void 0;
        children.push(box(`t${row2}_${i}`, {
          ...rectStyle(rect),
          overflow: "hidden",
          borderRadius: px(radius),
          transform: tf({ s: 0.6 + 0.4 * pop }),
          opacity: Math.round(clamp(pop * 1.6) * 1e3) / 1e3,
          background: idx % 3 ? b.primary : lightTone(b)
        }, src ? [
          media("m", src, time, {
            position: "absolute",
            left: "0px",
            top: "0px",
            width: "100%",
            height: "100%",
            objectPosition: `${c.x}% ${c.y}%`,
            transform: `scale(${c.s.toFixed(3)})`,
            transformOrigin: `${c.x}% ${c.y}%`
          })
        ] : []));
      }
    }
    children.push(fitInto("from", from, lerpRect(fullRect(env), cell(1, 1), gather), env, radius * gather));
    const grow = inOutQuart(progress(p, 0.68, 0.32));
    if (grow > 0) children.push(fitInto("to", to, lerpRect(cell(1, 2), fullRect(env), grow), env, radius * (1 - grow)));
    return layer("grid", children, { overflow: "hidden", background: darkGround(b) });
  }
  function matchCut({ from, to, p, env, rect, toRect, color, toColor, radius, toRadius, swap = "push" }) {
    const b = env.brand;
    const target = toRect ?? rect;
    const m = ease.emphasized(progress(p, 0.25, 0.55));
    const pulse = 1 + 0.03 * Math.sin(Math.PI * progress(p, 0.25, 0.55));
    const r = lerpRect(rect, target, m);
    const c0 = color || b.primary;
    const c1 = toColor || emphasis(b);
    const rad = lerp(radius ?? Math.min(rect.w, rect.h) / 2, toRadius ?? b.radius * 2, m);
    const k = ease.standard(progress(p, 0.3, 0.4));
    const scenes = swap === "cut" ? [p < 0.5 ? frame("from", from) : frame("to", to)] : [frame("from", from, { transform: tf({ y: -k * env.h }) }), frame("to", to, { transform: tf({ y: (1 - k) * env.h }) })];
    return layer("matchcut", [
      ...scenes,
      box("shape", { ...rectStyle(r), background: mixColor(c0, c1, m), borderRadius: px(rad), transform: tf({ s: pulse }), boxShadow: panelShadow(b, "dialog") })
    ], { overflow: "hidden" });
  }
  function lightFlash({ from, to, p, env, flare = true, color = "white", at }) {
    const b = env.brand;
    const flat = isFlat(b);
    const fill = color === "brand" ? b.primary : b.surface;
    const f = p < 0.44 ? ease.inCubic(progress(p, 0.1, 0.34)) : p < 0.56 ? 1 : 1 - ease.outCubic(progress(p, 0.56, 0.4));
    const scene = p < 0.5 ? frame("from", from, flat ? {} : { filter: `brightness(${(1 + 1.6 * f).toFixed(3)}) saturate(${(1 - 0.4 * f).toFixed(3)})` }) : frame("to", to, { filter: flat ? void 0 : `brightness(${(1 + 1.6 * f).toFixed(3)})`, transform: tf({ s: 1 + 0.04 * f }) });
    if (flat) {
      return layer("flash", [scene, box("solid", {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        background: fill,
        opacity: Math.round(clamp(f * 1.15) * 1e3) / 1e3
      })], { overflow: "hidden" });
    }
    const cx = at?.x ?? lerp(env.w * 0.35, env.w * 0.62, p);
    const cy = at?.y ?? env.h * 0.42;
    const tint2 = mixColor(b.primary, b.surface, 0.45);
    const children = [
      scene,
      box("bloom", {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        opacity: Math.round(f * 1e3) / 1e3,
        background: `radial-gradient(circle at ${px(cx)} ${px(cy)}, ${rgba(fill, 1)} 0%, ${rgba(fill, 0.95)} ${Math.round(20 + 40 * f)}%, ${rgba(fill, 0)} ${Math.round(55 + 60 * f)}%)`
      }),
      box("solid", { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", background: fill, opacity: Math.round(Math.pow(f, 3) * 1e3) / 1e3 })
    ];
    if (flare && f > 0.02) {
      const sw = env.w * (0.6 + 1.2 * f);
      children.push(box("streak", {
        position: "absolute",
        left: px(cx - sw / 2),
        top: px(cy - env.h * 0.012),
        width: px(sw),
        height: px(env.h * 0.024),
        borderRadius: "50%",
        background: `linear-gradient(90deg, ${rgba(tint2, 0)}, ${rgba(tint2, 0.85)} 30%, ${rgba(b.surface, 1)} 50%, ${rgba(tint2, 0.85)} 70%, ${rgba(tint2, 0)})`,
        filter: "blur(3px)",
        opacity: Math.round(clamp(f * 1.4) * 1e3) / 1e3
      }));
      [0.5, 1.25, 1.7].forEach((d, i) => {
        const gx = lerp(cx, env.w - cx, d);
        const gy = lerp(cy, env.h - cy, d);
        const gr = env.h * [0.05, 0.11, 0.035][i];
        children.push(box(`ghost${i}`, {
          position: "absolute",
          left: px(gx - gr),
          top: px(gy - gr),
          width: px(2 * gr),
          height: px(2 * gr),
          borderRadius: "50%",
          background: `radial-gradient(circle, ${rgba(tint2, 0)} 30%, ${rgba(tint2, 0.35)} 70%, ${rgba(tint2, 0)} 100%)`,
          opacity: o3(4.4 * f * (1 - f))
        }));
      });
    }
    return layer("flash", children, { overflow: "hidden" });
  }
  function radialTunnel({ from, to, p, env, at, count = 170, seed = 9 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const cx = at?.x ?? env.w / 2;
    const cy = at?.y ?? env.h / 2;
    const ground2 = darkGround(b);
    const ein = ease.inCubic(progress(p, 0, 0.5));
    const eout = ease.outExpo(progress(p, 0.46, 0.54));
    const dens = Math.sin(Math.PI * remap(p, 0.04, 0.92, 0, 1));
    const lineC = b.surface;
    const accC = emphasis(b) !== b.primary ? emphasis(b) : lightTone(b);
    const draw = (ctx, w, h) => {
      const r = rng(seed * 4093);
      const sx = w / env.w;
      const ox = cx * sx;
      const oy = cy * (h / env.h);
      const far = Math.hypot(w, h) * 0.6;
      ctx.lineCap = flat ? "butt" : "round";
      for (let i = 0; i < count; i++) {
        const a = r() * Math.PI * 2;
        const z0 = r();
        const sp = 0.8 + r() * 1.4;
        const accent = r() < 0.18;
        const z = (z0 + p * sp * 2.2) % 1;
        const rad = 30 * sx + far * z * z;
        const len = (40 + 520 * z) * sx * dens;
        if (len < 2) continue;
        const x1 = ox + Math.cos(a) * rad;
        const y1 = oy + Math.sin(a) * rad;
        const x2 = ox + Math.cos(a) * (rad + len);
        const y2 = oy + Math.sin(a) * (rad + len);
        const alpha = clamp(dens * (0.25 + z));
        const colour = accent ? accC : lineC;
        ctx.lineWidth = (1.5 + 5 * z) * sx;
        if (flat) {
          ctx.strokeStyle = colour;
          ctx.globalAlpha = alpha > 0.3 ? 1 : 0;
        } else {
          const grad = ctx.createLinearGradient(x1, y1, x2, y2);
          grad.addColorStop(0, rgba(colour, 0));
          grad.addColorStop(1, rgba(colour, alpha));
          ctx.strokeStyle = grad;
          ctx.globalAlpha = 1;
        }
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      }
      ctx.globalAlpha = 1;
    };
    const children = [];
    if (!flat) {
      children.push(box("glow", {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        opacity: Math.round(dens * 1e3) / 1e3,
        background: `radial-gradient(circle at ${px(cx)} ${px(cy)}, ${rgba(b.primary, 0.75)} 0%, ${rgba(b.primary, 0.2)} 30%, ${rgba(ground2, 0)} 60%)`
      }));
    }
    if (ein < 1) {
      children.push(frame("from", from, {
        transform: tf({ s: 1 + 2.6 * ein }),
        transformOrigin: `${px(cx)} ${px(cy)}`,
        filter: ein > 0.01 ? `blur(${(14 * ein).toFixed(1)}px) brightness(${(1 - 0.75 * ease.outCubic(progress(p, 0.08, 0.3))).toFixed(3)})` : void 0,
        opacity: o3(1 - ease.inCubic(progress(p, 0.22, 0.24)))
      }));
    }
    if (dens > 0.01) children.push(canvas("lines", draw, { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h) }));
    if (eout > 0) {
      const s = 0.08 + 0.92 * eout;
      children.push(frame("to", to, {
        transform: tf({ s }),
        transformOrigin: `${px(cx)} ${px(cy)}`,
        borderRadius: px(60 * (1 - eout)),
        filter: eout < 0.99 ? `blur(${(10 * (1 - eout)).toFixed(1)}px)` : void 0
      }));
    }
    return layer("tunnel", children, { overflow: "hidden", background: ground2 });
  }
  function uiToFrame({ from, to, p, env, rect, radius, color, label }) {
    const b = env.brand;
    const lift = ease.emphasizedDecelerate(progress(p, 0, 0.16)) * (1 - ease.emphasizedAccelerate(progress(p, 0.14, 0.1)));
    const k = ease.emphasized(progress(p, 0.12, 0.62));
    const r = lerpRect(rect, fullRect(env), k);
    const rad = lerp(radius ?? rect.h / 2, 0, k);
    const surface = color || b.surface;
    const cover = 1 - ease.standard(progress(p, 0.4, 0.3));
    const labelK = 1 - ease.emphasizedAccelerate(progress(p, 0.2, 0.2));
    const s = 1 + 0.035 * lift;
    const content = [
      box("still", { position: "absolute", left: px(-r.x), top: px(-r.y), width: px(env.w), height: px(env.h) }, [to]),
      ...cover > 0 ? [box("surface", { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", background: surface, opacity: Math.round(cover * 1e3) / 1e3 })] : [],
      ...label && labelK > 0 ? [text("label", label, {
        ...typeStyle(b, Math.max(32, rect.h * 0.34), { weight: 500, color: b.muted, body: true }),
        position: "absolute",
        left: px(rect.h * 0.42),
        top: px(rect.h / 2),
        transform: "translateY(-50%)",
        opacity: Math.round(labelK * 1e3) / 1e3
      })] : []
    ];
    return layer("uiframe", [
      frame("from", from, { transform: tf({ s: 1 - 0.05 * k }), transformOrigin: `${px(rect.x + rect.w / 2)} ${px(rect.y + rect.h / 2)}` }),
      box("dim", { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", background: b.deep, opacity: o3(0.22 * k) }),
      box("element", {
        ...rectStyle(r),
        overflow: "hidden",
        borderRadius: px(rad),
        transform: tf({ s }),
        boxShadow: k < 0.95 ? panelShadow(b, "dialog") : void 0,
        border: k < 0.3 ? `2px solid ${b.line || b.soft2 || b.muted}` : void 0,
        boxSizing: "border-box"
      }, content)
    ], { overflow: "hidden" });
  }
  function cameraAt(waypoints, t, env) {
    const w = [...waypoints].sort((a, c) => a.t - c.t);
    let x = w[0].x;
    let y = w[0].y;
    let scale = w[0].scale;
    let speed = 0;
    if (t >= w[w.length - 1].t) {
      const last = w[w.length - 1];
      x = last.x;
      y = last.y;
      scale = last.scale;
    } else if (t > w[0].t) {
      for (let i = 0; i < w.length - 1; i++) {
        const a = w[i];
        const c = w[i + 1];
        if (t >= a.t && t <= c.t) {
          const q = progress(t, a.t, c.t - a.t);
          const k = ease.standard(q);
          x = lerp(a.x, c.x, k);
          y = lerp(a.y, c.y, k);
          scale = Math.exp(lerp(Math.log(a.scale), Math.log(c.scale), k)) * (1 - (c.dip ?? 0) * Math.sin(Math.PI * k));
          speed = speedOf(ease.standard, q, 4) * (Math.hypot(c.x - a.x, c.y - a.y) > 1 ? 1 : 0);
          break;
        }
      }
    }
    return { x, y, scale, speed, transform: `translate(${px(env.w / 2)}, ${px(env.h / 2)}) scale(${scale.toFixed(4)}) translate(${px(-x)}, ${px(-y)})` };
  }
  function continuousCamera({ scene, size, waypoints, t, env, blur = true }) {
    const cam = cameraAt(waypoints, t, env);
    return layer("camera", [
      box("canvas", {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: px(size.w),
        height: px(size.h),
        transformOrigin: "0 0",
        transform: cam.transform,
        filter: blur && cam.speed > 0.15 ? `blur(${(cam.speed * 3).toFixed(1)}px)` : void 0
      }, [scene])
    ], { overflow: "hidden", background: env.brand.background });
  }
  function cardsScene(key, env, title) {
    const b = env.brand;
    const cw = env.w * 0.24;
    const ch = env.h * 0.42;
    const gap = env.w * 0.04;
    const x0 = (env.w - 3 * cw - 2 * gap) / 2;
    const rects = [0, 1, 2].map((i) => ({ x: x0 + i * (cw + gap), y: env.h * 0.4, w: cw, h: ch }));
    const cards = rects.map((r, i) => box(`card${i}`, {
      ...rectStyle(r),
      background: b.surface,
      borderRadius: px(b.radius * 2),
      border: `2px solid ${b.line || b.soft2 || b.muted}`,
      boxSizing: "border-box",
      boxShadow: panelShadow(b)
    }, [
      box("dot", {
        position: "absolute",
        left: px(r.w * 0.1),
        top: px(r.w * 0.1),
        width: px(r.w * 0.18),
        height: px(r.w * 0.18),
        borderRadius: "50%",
        background: i === 1 ? b.primary : b.soft2 || b.soft || b.line || b.muted
      }),
      box("bar1", { position: "absolute", left: px(r.w * 0.1), top: px(r.h * 0.5), width: px(r.w * 0.8), height: px(r.h * 0.07), borderRadius: px(r.h * 0.035), background: b.soft || b.background }),
      box("bar2", { position: "absolute", left: px(r.w * 0.1), top: px(r.h * 0.66), width: px(r.w * 0.55), height: px(r.h * 0.07), borderRadius: px(r.h * 0.035), background: b.soft || b.background }),
      box("bar3", {
        position: "absolute",
        left: px(r.w * 0.1),
        top: px(r.h * 0.82),
        width: px(r.w * (0.3 + 0.15 * i)),
        height: px(r.h * 0.07),
        borderRadius: px(r.h * 0.035),
        background: i === 1 ? b.primary : b.soft2 || b.line || b.muted
      })
    ]));
    return { node: layer(key, [
      text("title", title, { ...typeStyle(b, 88, { weight: 700 }), position: "absolute", left: "0px", width: "100%", top: px(env.h * 0.17), textAlign: "center" }),
      ...cards
    ], { background: b.background, overflow: "hidden" }), rects };
  }
  function searchScene(key, env, placeholder) {
    const b = env.brand;
    const rect = { x: env.w * 0.24, y: env.h * 0.47, w: env.w * 0.52, h: env.h * 0.12 };
    return { node: layer(key, [
      text("title", "Find it fast", { ...typeStyle(b, 88, { weight: 700 }), position: "absolute", left: "0px", width: "100%", top: px(env.h * 0.27), textAlign: "center" }),
      box("field", { ...rectStyle(rect), background: b.surface, borderRadius: px(rect.h / 2), border: `2px solid ${b.line || b.soft2 || b.muted}`, boxSizing: "border-box" }, [
        text("ph", placeholder, {
          ...typeStyle(b, Math.max(32, rect.h * 0.34), { weight: 500, color: b.muted, body: true }),
          position: "absolute",
          left: px(rect.h * 0.42),
          top: px(rect.h / 2 - 2),
          transform: "translateY(-50%)"
        }),
        box("go", { position: "absolute", right: px(rect.h * 0.16), top: px(rect.h * 0.16), width: px(rect.h * 0.68 - 4), height: px(rect.h * 0.68 - 4), borderRadius: "50%", background: b.primary })
      ])
    ], { background: b.background, overflow: "hidden" }), rect };
  }
  function besideScene(key, env, title, tone) {
    const b = env.brand;
    const fg = tone === "light" ? b.ink : b.surface;
    return layer(key, [
      text("title", title, { ...typeStyle(b, 120, { weight: 700, color: fg }), position: "absolute", left: px(env.w * 0.47), top: px(env.h * 0.42) }),
      box("line", { position: "absolute", left: px(env.w * 0.47), top: px(env.h * 0.6), width: px(env.w * 0.3), height: px(14), borderRadius: px(7), background: rgba(fg, 0.18) })
    ], { background: tone === "light" ? b.background : darkGround(b), overflow: "hidden" });
  }
  var footOr = (env, which, fallback) => {
    const src = which === 2 ? env.footage2 || env.footage : env.footage;
    return src ? footageScene(which === 2 ? "foot2" : "foot", src) : fallback;
  };
  function cameraCanvas(env) {
    const b = env.brand;
    const step = env.w * 1.1;
    const size = { w: step * 2 + env.w, h: env.h };
    const words2 = ["Plan", "Build", "Ship"];
    const centres = words2.map((_, i) => ({ x: i * step + env.w / 2, y: env.h / 2 }));
    const panels = words2.map((word, i) => {
      const tone = i === 1 ? b.primary : b.surface;
      const fg = i === 1 ? b.surface : b.ink;
      return box(`panel${i}`, {
        position: "absolute",
        left: px(i * step + env.w * 0.12),
        top: px(env.h * 0.16),
        width: px(env.w * 0.76),
        height: px(env.h * 0.68),
        background: tone,
        borderRadius: px(b.radius * 3),
        border: i === 1 ? void 0 : `2px solid ${b.line || b.soft2 || b.muted}`,
        boxSizing: "border-box",
        boxShadow: panelShadow(b)
      }, [
        text("n", `0${i + 1}`, { ...typeStyle(b, 44, { weight: 600, color: i === 1 ? rgba(b.surface, 0.75) : b.muted, body: true }), position: "absolute", left: px(env.w * 0.06), top: px(env.h * 0.08) }),
        text("w", word, { ...typeStyle(b, 160, { weight: 800, color: fg, tracking: -0.02 }), position: "absolute", left: px(env.w * 0.06), top: px(env.h * 0.26) }),
        box("bar", {
          position: "absolute",
          left: px(env.w * 0.06),
          top: px(env.h * 0.52),
          width: px(env.w * (0.22 + i * 0.12)),
          height: px(18),
          borderRadius: px(9),
          background: i === 1 ? rgba(b.surface, 0.5) : b.primary
        })
      ]);
    });
    const links = [0, 1].map((i) => box(`link${i}`, {
      position: "absolute",
      left: px(i * step + env.w * 0.88),
      top: px(env.h / 2 - 4),
      width: px(step - env.w * 0.76),
      height: px(8),
      borderRadius: px(4),
      background: b.line || b.soft2 || b.muted
    }));
    return { node: box("canvas", { position: "absolute", left: "0px", top: "0px", width: px(size.w), height: px(size.h) }, [...links, ...panels]), size, centres };
  }
  var transitionEffects = [
    {
      id: "cut-on-beat",
      n: 1,
      name: "Hard cut on the beat",
      group: "transition",
      what: "Plain hard cuts that land on the music's beats, with no punch-in by default (the next point within an act). `shotOnBeat(beats, t)` says which shot shows; `punch` (or `beatPunch(since)`) adds an optional short punch-in.",
      call: "cutOnBeat({from, to, p, env, at?: 0.5, punch?: 0, span?: 0.12}); shotOnBeat(beats, t) -> {index, since, beat}; beatPunch(since, amount?: 0.06) -> scale",
      flat: "Same (a cut has no style).",
      seconds: 1.8,
      demo: (t, env) => {
        const shots = [demoScene("s0", env, "Before", "light"), footOr(env, 1, demoScene("s1", env, "Now", "dark")), demoScene("s2", env, "After", "brand"), footOr(env, 2, demoScene("s3", env, "Next", "dark"))];
        const { index } = shotOnBeat([0.4, 0.8, 1.2], t);
        return layer("cutdemo", [frame(`shot${index}`, shots[index])]);
      }
    },
    {
      id: "glitch-slices",
      n: 2,
      name: "Glitch / RGB split",
      group: "transition",
      what: "The frame tears into horizontal slices that jump sideways with colour fringes; slices of the next shot flicker through, then it snaps clean onto the next shot.",
      call: "glitchSlices({from, to, p, env, seed?: 7, intensity?: 1})",
      flat: "Same: the fringes are offset copies tinted in the brand's primary and light tone, and the digital blocks are hard-edged; no scanline glow.",
      seconds: 1.4,
      demo: (t, env) => glitchSlices({ ...demoPair(t, env, 0.9, 0.25), env })
    },
    {
      id: "static-flash",
      n: 3,
      name: "TV static flash",
      group: "transition",
      what: "Static fills the frame, flashes to a solid white (or the brand colour), and the next shot lands under the flash.",
      call: 'staticFlash({from, to, p, env, flash?: "white" | "brand", seed?: 3})',
      flat: "The static is hard square blocks in the brand's colours (no fine grain); the flash is a solid colour.",
      seconds: 1.4,
      demo: (t, env) => staticFlash({ ...demoPair(t, env, 1, 0.2), from: footOr(env, 1, demoScene("from", env, "Before", "light")), env })
    },
    {
      id: "whip-pan",
      n: 4,
      name: "Whip with motion blur",
      group: "transition",
      what: "Both shots on one strip whip past with a directional motion-blur trail at full speed and land sharp on the next shot.",
      call: 'whipPan({from, to, p, env, direction?: "left" | "right" | "up" | "down"})',
      flat: "Same (motion blur is motion, not decoration).",
      seconds: 1.2,
      demo: (t, env) => whipPan({ ...demoPair(t, env, 0.7, 0.25), env, direction: "left" })
    },
    {
      id: "zoom-blur",
      n: 5,
      name: "Zoom blur dissolve",
      group: "transition",
      what: "The outgoing scene's cards rush toward the viewer in a stagger with a zoom blur, the scene clears, and the next one comes in from behind, sharpening. Old out, then new in.",
      call: "zoomBlur({from, to, p, env, pieces?: [{x, y, w, h}]})",
      flat: "Same (blur is motion).",
      seconds: 1.4,
      demo: (t, env) => {
        const c = cardsScene("from", env, "Before");
        return zoomBlur({ from: c.node, to: demoScene("to", env, "After", "brand"), p: progress(t, 0.2, 1), env, pieces: c.rects });
      }
    },
    {
      id: "zoom-through",
      n: 6,
      name: "Zoom-through into an object",
      group: "transition",
      what: "A brand-coloured object (a sparkle star by default) pops into the shot with a window in it; the camera flies into it and comes out in the next scene.",
      call: 'zoomThrough({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "tile" | "circle", at?: {x, y}, size?, color?})',
      flat: "Same: a solid, hard-edged object.",
      seconds: 1.5,
      demo: (t, env) => zoomThrough({ ...demoPair(t, env, 1.2, 0.15), to: footOr(env, 2, demoScene("to", env, "After", "brand")), env, shape: "star4" })
    },
    {
      id: "shape-reveal",
      n: 7,
      name: "Shape mask reveal",
      group: "transition",
      what: 'The next shot appears through a growing, turning shape (4-point star by default), a brand-coloured band of the same shape leading its edge; grows on the standard easing. For a launch reveal use `shape: "circle"`.',
      call: 'shapeReveal({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "circle" | "square" | "tile", at?: {x, y}, turn?: 45, color?})',
      flat: "Same: hard edges and a solid band.",
      seconds: 1.3,
      demo: (t, env) => shapeReveal({ ...demoPair(t, env, 1, 0.15), to: footOr(env, 2, demoScene("to", env, "After", "brand")), env })
    },
    {
      id: "binocular",
      n: 8,
      name: "Binocular / circle mask",
      group: "transition",
      footage: true,
      what: "Footage seen through two circles over a wall of big repeated type; the circles open and drift, then grow until the footage fills the frame.",
      call: 'binocular({p, env, src?, to?, word?: "Focus", circles?: 2, time?})',
      flat: "Same: solid and outlined type, hard circles with a solid ring.",
      seconds: 2.4,
      demo: (t, env) => binocular({ p: progress(t, 0, 2.4), env, word: "Focus" })
    },
    {
      id: "iris",
      n: 9,
      name: "Iris / circle expand",
      group: "transition",
      what: "A circle grows from a point until it fills the frame and opens the next scene, a brand-coloured ring leading its edge (standard easing: quick open, soft landing at the corners).",
      call: "iris({from, to, p, env, at?: {x, y}, ring?: true})",
      flat: "Same: a hard-edged circle and a solid ring (no glow).",
      seconds: 1.6,
      demo: (t, env) => iris({ ...demoPair(t, env), env, at: { x: env.w * 0.5, y: env.h * 0.5 } })
    },
    {
      id: "color-bloom",
      n: 10,
      name: "Colour bloom wipe",
      group: "transition",
      what: "A blob of brand colour blooms from a point until it fills the frame (standard easing), then the next scene's content rises onto it (emphasized decelerate).",
      call: "colorBloom({from, to, p, env, at?: {x, y}, color?, seed?})",
      flat: "A hard-edged organic blob in a solid colour (no blur or glowing core).",
      seconds: 1.5,
      demo: (t, env) => colorBloom({ ...demoPair(t, env, 1.2, 0.15), env })
    },
    {
      id: "curve-sweep",
      n: 11,
      name: "Curved-shape sweep",
      group: "transition",
      what: "Large curved bands sweep across (a light brand tint, then the primary) on the standard easing, and the last carries the next scene in behind its curved edge.",
      call: 'curveSweep({from, to, p, env, direction?: "right" | "left" | "up" | "down", bulge?: 0.22})',
      flat: "Same: solid, hard-edged bands.",
      seconds: 1.4,
      demo: (t, env) => curveSweep({ ...demoPair(t, env, 1.1, 0.15), env })
    },
    {
      id: "push-slide",
      n: 12,
      name: "Push / slide",
      group: "transition",
      what: "Shared axis X/Y: the whole layout slides out as the next slides in on the standard easing (a sequence of steps or proof points). The outgoing scene clears the edge (102%) so no sliver lingers; whole-pixel positions; the last frame is the next scene alone. No blur by default; `blur: true` adds a light motion blur at full speed.",
      call: 'pushSlide({from, to, p, env, direction?: "left" | "right" | "up" | "down", blur?: false})  // about dur("long2")',
      flat: "Same (no blur by default on any brand).",
      seconds: 1.2,
      demo: (t, env) => pushSlide({ ...demoPair(t, env, dur("long2"), 0.15), env, direction: "left" })
    },
    {
      id: "corner-expand",
      n: 13,
      name: "Corner panel expand",
      group: "transition",
      what: "A brand-coloured panel with a big rounded leading corner grows from one corner to cover the frame; the next scene follows it out of the same corner.",
      call: 'cornerExpand({from, to, p, env, corner?: "bl" | "br" | "tl" | "tr", color?})',
      flat: "Same: a solid panel.",
      seconds: 1.4,
      demo: (t, env) => cornerExpand({ ...demoPair(t, env, 1.1, 0.15), to: footOr(env, 2, demoScene("to", env, "After", "brand")), env, corner: "bl" })
    },
    {
      id: "split-blocks",
      n: 14,
      name: "Split screen / colour blocks",
      group: "transition",
      footage: true,
      what: "The frame divides into a footage panel and brand-colour blocks that slide in, rearrange once, and the next scene grows out of the last block.",
      call: "splitBlocks({from, to, p, env, src?, time?})",
      flat: "Same: solid blocks.",
      seconds: 2.4,
      demo: (t, env) => splitBlocks({ ...demoPair(t, env, 2.1, 0.15), env })
    },
    {
      id: "grid-collage",
      n: 15,
      name: "Grid collage",
      group: "transition",
      footage: true,
      what: "The outgoing shot shrinks into one tile of a grid of footage tiles, the rows slide past each other, and the next scene grows out of a tile.",
      call: "gridCollage({from, to, p, env, sources?: [src, ...], time?, seed?})",
      flat: "Same: solid tile gaps on the brand's dark ground.",
      seconds: 2.6,
      demo: (t, env) => gridCollage({ ...demoPair(t, env, 2.3, 0.15), env })
    },
    {
      id: "match-cut",
      n: 16,
      name: "Match cut on position",
      group: "transition",
      what: "Container transform: the outgoing shot's main shape stays in place while the scenes swap around it (standard easing), morphing to the next shot's shape, size and colour on the emphasized path; the plain-cut swap has no punch-in.",
      call: 'matchCut({from, to, p, env, rect: {x, y, w, h}, toRect?, color?, toColor?, radius?, toRadius?, swap?: "push" | "cut"})',
      flat: "Same: solid shape (a shadow only where the brand allows dialog shadows).",
      seconds: 1.5,
      demo: (t, env) => {
        const s = env.h * 0.34;
        const rect = { x: env.w * 0.27 - s / 2, y: env.h / 2 - s / 2, w: s, h: s };
        const s2 = env.h * 0.42;
        return matchCut({
          from: besideScene("from", env, "Before", "light"),
          to: besideScene("to", env, "After", "dark"),
          p: progress(t, 0.15, 1.2),
          env,
          rect,
          toRect: { x: env.w * 0.27 - s2 / 2, y: env.h / 2 - s2 / 2, w: s2, h: s2 },
          toRadius: env.brand.radius * 3,
          toColor: emphasis(env.brand, true)
        });
      }
    },
    {
      id: "light-flash",
      n: 17,
      name: "Light flash / flare",
      group: "transition",
      what: "The outgoing shot overexposes into a white bloom crossed by an anamorphic flare, and the next shot comes out of the light.",
      call: 'lightFlash({from, to, p, env, flare?: true, color?: "white" | "brand", at?: {x, y}})',
      flat: "A solid white (or brand) flash covers the cut: no flare, bloom or overexposure.",
      seconds: 1.3,
      demo: (t, env) => lightFlash({ ...demoPair(t, env, 0.9, 0.2), from: footOr(env, 1, demoScene("from", env, "Before", "light")), env })
    },
    {
      id: "radial-tunnel",
      n: 18,
      name: "Radial streak tunnel",
      group: "transition",
      what: "The outgoing shot rushes into the centre as speed lines radiate outward, and the next shot bursts out of the vanishing point.",
      call: "radialTunnel({from, to, p, env, at?: {x, y}, count?: 170, seed?})",
      flat: "Solid hard lines on the brand's dark ground, no fading tails or centre glow.",
      seconds: 1.4,
      demo: (t, env) => radialTunnel({ ...demoPair(t, env, 1.1, 0.15), env })
    },
    {
      id: "ui-to-frame",
      n: 19,
      name: "UI element becomes the frame",
      group: "transition",
      what: "Container transform: a UI element (here a search field) lifts, grows to fill the frame on the emphasized easing and becomes the next scene.",
      call: "uiToFrame({from, to, p, env, rect: {x, y, w, h}, radius?, color?, label?})",
      flat: "Same (the lift shadow only where the brand allows dialog shadows).",
      seconds: 1.5,
      demo: (t, env) => {
        const s = searchScene("from", env, "Ask anything");
        return uiToFrame({ from: s.node, to: demoScene("to", env, "After", "brand"), p: progress(t, 0.15, 1.2), env, rect: s.rect, label: "Ask anything" });
      }
    },
    {
      id: "continuous-camera",
      n: 20,
      name: "No cut: continuous camera",
      group: "transition",
      what: "One large canvas filmed by a camera that glides between stops (standard easing, zooming out mid-move), with no cuts.",
      call: "continuousCamera({scene, size: {w, h}, waypoints: [{t, x, y, scale, dip?}], t, env}); cameraAt(waypoints, t, env) -> {x, y, scale, transform}",
      flat: "Same.",
      seconds: 3,
      demo: (t, env) => {
        const c = cameraCanvas(env);
        const [a, b2, c3] = c.centres;
        return continuousCamera({ scene: c.node, size: c.size, env, t, waypoints: [
          { t: 0, ...a, scale: 1 },
          { t: 0.3, ...a, scale: 1 },
          { t: 1.3, ...b2, scale: 1, dip: 0.35 },
          { t: 1.7, ...b2, scale: 1 },
          { t: 2.7, ...c3, scale: 1, dip: 0.35 }
        ] });
      }
    },
    {
      id: "shared-axis-z",
      n: 68,
      name: "Shared axis Z (deeper / back out)",
      group: "transition",
      what: `Going deeper into something or coming back out: scale and fade together. A scene's ground comes from its root node's background (else the brand's): it stays full-frame (crossfading when the two differ) and only the content scales, so nothing reads as a card. "in": the old content grows to 1.06 as it fades out over the first 35%, the new content grows from 0.92 as it fades in; "out" mirrors it. The two scenes' contents are never on screen together.`,
      call: 'sharedAxisZ({from, to, p, env, direction?: "in" | "out", ground?})  // about dur("long2") to dur("long4")',
      flat: "Same: a plain fade and scale over the brand's solid ground (no blur, no glow).",
      seconds: 2.6,
      demo: (t, env) => {
        const deep = demoScene("deep", env, "Details", "brand");
        const top = demoScene("top", env, "Overview", "light");
        return t < 1.3 ? sharedAxisZ({ from: top, to: deep, p: progress(t, 0.25, dur("long4")), env, direction: "in" }) : sharedAxisZ({ from: deep, to: top, p: progress(t, 1.55, dur("long4")), env, direction: "out" });
      }
    },
    {
      id: "fade-through",
      n: 69,
      name: "Fade through",
      group: "transition",
      what: "Changing topic with no shared element: the old scene fades out fully (emphasized accelerate, gone by 40%), then the new one fades in while growing from 0.92 to full size (emphasized decelerate). No ghosting: the two never overlap.",
      call: 'fadeThrough({from, to, p, env, ground?})  // about dur("long2")',
      flat: "Same: a plain fade over the brand's solid ground.",
      seconds: 1.5,
      demo: (t, env) => fadeThrough({ ...demoPair(t, env, dur("long4"), 0.3), env })
    }
  ];

  // src/studio/fx/type.ts
  var chars = (s) => Array.from(s);
  var tfj = (p) => {
    const v = tf(p);
    return v === "none" ? "" : v;
  };
  var LOWER = [0.533, 0.596, 0.546, 0.595, 0.554, 0.393, 0.601, 0.57, 0.262, 0.291, 0.538, 0.246, 0.872, 0.568, 0.581, 0.601, 0.592, 0.379, 0.466, 0.402, 0.568, 0.556, 0.835, 0.536, 0.576, 0.477];
  var UPPER = [0.714, 0.612, 0.725, 0.7, 0.589, 0.554, 0.743, 0.75, 0.289, 0.552, 0.666, 0.537, 0.857, 0.773, 0.787, 0.603, 0.789, 0.645, 0.607, 0.584, 0.704, 0.722, 0.985, 0.679, 0.647, 0.632];
  var DIGIT = [0.648, 0.422, 0.579, 0.556, 0.633, 0.581, 0.58, 0.556, 0.612, 0.58];
  var PUNCT = { " ": 0.238, ".": 0.248, ",": 0.257, ":": 0.301, ";": 0.305, "!": 0.312, "?": 0.513, "'": 0.245, "-": 0.408, "(": 0.382, ")": 0.382, "\xB7": 0.26, "|": 0.256 };
  function advance(ch) {
    const c = ch.charCodeAt(0);
    const base = c >= 97 && c <= 122 ? LOWER[c - 97] : c >= 65 && c <= 90 ? UPPER[c - 65] : c >= 48 && c <= 57 ? DIGIT[c - 48] : PUNCT[ch] ?? 0.6;
    return base * 1.03;
  }
  var textWidth = (s, size) => chars(s).reduce((sum, ch) => sum + advance(ch), 0) * size;
  var fitSize = (s, size, maxWidth) => Math.max(32, Math.min(size, maxWidth / Math.max(0.01, textWidth(s, 1))));
  function placeX(env, o) {
    const align = o.align || "center";
    return o.x ?? (align === "left" ? env.w * 0.1 : align === "right" ? env.w * 0.9 : env.w / 2);
  }
  function anchor(env, o, extra = "") {
    const align = o.align || "center";
    const tx = align === "left" ? "0%" : align === "right" ? "-100%" : "-50%";
    return {
      position: "absolute",
      left: px(placeX(env, o)),
      top: px(o.y ?? env.h / 2),
      width: "max-content",
      transform: `translate(${tx}, -50%)${extra ? ` ${extra}` : ""}`,
      transformOrigin: align === "left" ? "0% 50%" : align === "right" ? "100% 50%" : "50% 50%"
    };
  }
  function sizeFor(text2, o, fallback) {
    const align = o.align || "center";
    const x = placeX(o.env, o);
    const room = align === "center" ? Math.min(x, o.env.w - x) * 2 : align === "left" ? o.env.w - x : x;
    return fitSize(text2, o.size ?? fallback, o.maxWidth ?? Math.min(room - o.env.w * 0.06, o.env.w * 0.88));
  }
  var glyph = (key, ch, style = {}) => ({ key, tag: "span", text: ch, style: { position: "relative", display: "inline-block", whiteSpace: "pre", ...style } });
  var row = (key, children, style = {}) => ({ key, style: { display: "flex", alignItems: "baseline", whiteSpace: "pre", ...style }, children });
  function ground(key, env, tone, children) {
    const b = env.brand;
    const bg = tone === "dark" ? darkGround(b) : tone === "soft" ? b.soft || mixColor(b.primary, b.background, 0.92) : b.background;
    return layer(key, children, { background: bg, overflow: "hidden" });
  }
  function fillStyle(brand, color, gradient, angle = 100, shift = 0, end = brand.accent || brand.primary) {
    if (!gradient || isFlat(brand)) return { color };
    return {
      backgroundImage: `linear-gradient(${angle}deg, ${brand.primary} ${-20 + shift * 40}%, ${end} ${60 + shift * 40}%, ${brand.primary} ${140 + shift * 40}%)`,
      WebkitBackgroundClip: "text",
      backgroundClip: "text",
      color: "transparent",
      WebkitTextFillColor: "transparent"
    };
  }
  var outline = (color, size, alpha = 1) => ({
    color: "transparent",
    WebkitTextFillColor: "transparent",
    WebkitTextStroke: `${Math.max(1.5, size / 48).toFixed(1)}px ${rgba(color, alpha)}`
  });
  var contrast = (a, c) => {
    const [hi, lo] = [luminance(a), luminance(c)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };
  var visibleOn = (color, ground2, fallback) => contrast(color, ground2) >= 3 ? color : fallback;
  function readable(b, color, ground2) {
    const toward = luminance(ground2) > 0.3 ? b.ink : b.surface;
    let c = color;
    for (let i = 1; i <= 10 && contrast(c, ground2) < 3; i++) c = mixColor(color, toward, i * 0.1);
    return c;
  }
  var accentText = (o, brandMoment = false) => readable(o.env.brand, emphasis(o.env.brand, brandMoment), o.ground ?? o.env.brand.background);
  var tint = (b, amount = 0.78) => mixColor(b.primary, b.background, amount);
  function typingTimes(text2, { start = 0, cps = 15, seed = 21 } = {}) {
    const cs = chars(text2);
    const r = rng(seed * 31 + hashString(text2));
    const out = [];
    let at = start;
    cs.forEach((ch, i) => {
      if (i > 0) {
        const prev = cs[i - 1];
        let gap = 1 / cps * (0.55 + r() * 0.9);
        if (/[.,;:!?]/.test(prev)) gap += 0.2 + r() * 0.2;
        else if (prev === " " && r() < 0.3) gap += 0.05 + r() * 0.12;
        at += gap;
      }
      out.push(at);
    });
    return out;
  }
  function caretNode(key, t, lastKey, color, size, visible = true, hold = Infinity) {
    const since = t - lastKey;
    const gone = Number.isFinite(hold) ? 1 - ease.emphasizedAccelerate(progress(since, hold, dur("short4"))) : 1;
    const phase = Math.max(0, since - 0.45) % 1;
    const on = since < 0.45 ? 1 : phase < 0.5 ? 1 - progress(phase, 0.42, 0.08) : progress(phase, 0.92, 0.08);
    return { key, tag: "span", style: { position: "relative", display: "inline-block", width: "0px", height: "0px" }, children: [
      box("bar", {
        left: px(size * 0.035),
        bottom: px(-size * 0.17),
        width: px(Math.max(3, size * 0.06)),
        height: px(size * 1.02),
        background: color,
        borderRadius: px(Math.max(1, size * 0.02)),
        opacity: visible ? on * gone : 0
      })
    ] };
  }
  function typedStyle(t, at, size) {
    if (t < at) return { opacity: 0 };
    const k = ease.emphasizedDecelerate(progress(t, at, 0.09));
    return { opacity: k, transform: k < 1 ? tf({ y: (1 - k) * size * 0.08 }) : void 0 };
  }
  function typeCaret(o) {
    const { text: value, t, env, start = 0, cps = 15, seed = 21, caret = true, caretHold = Infinity } = o;
    const b = env.brand;
    const size = sizeFor(value, o, 110);
    const times = typingTimes(value, { start, cps, seed });
    const typed = times.filter((at) => at <= t).length;
    const last = typed ? times[typed - 1] : start;
    const kids = [];
    chars(value).forEach((ch, i) => {
      if (caret && i === typed) kids.push(caretNode("caret", t, last, o.caretColor ?? b.primary, size, true, typed >= times.length ? caretHold : Infinity));
      kids.push(glyph(`g${i}`, ch, typedStyle(t, times[i], size)));
    });
    if (caret && typed >= times.length) kids.push(caretNode("caret", t, last, o.caretColor ?? b.primary, size, true, caretHold));
    return row("type-caret", kids, { ...typeStyle(b, size, { weight: o.weight ?? 650, color: o.color ?? b.ink, body: o.body }), ...anchor(env, o) });
  }
  function retype(o) {
    const { from, to, prefix = "", suffix = "", t, env, start = 0.6, cps = 13, seed = 22, mode = "backspace", highlight = true, caretHold = 0.9 } = o;
    const b = env.brand;
    const size = sizeFor(prefix + (from.length > to.length ? from : to) + suffix, o, 110);
    const r = rng(seed);
    const fromCs = chars(from);
    const del = [];
    let at = start;
    let typeStart;
    if (mode === "backspace") {
      fromCs.forEach((_, j) => {
        del.push(at);
        at += j === 0 ? 0.16 : 0.045 + r() * 0.025;
      });
      typeStart = at + 0.14;
    } else typeStart = start + 0.55;
    const times = typingTimes(to, { start: typeStart, cps, seed });
    const typed = times.filter((x) => x <= t).length;
    const kept = mode === "backspace" ? fromCs.length - del.filter((x) => x <= t).length : t < typeStart ? fromCs.length : 0;
    const last = typed ? times[typed - 1] : mode === "backspace" ? del.filter((x) => x <= t).pop() ?? 0 : start;
    const ink = o.color ?? b.ink;
    const word = highlight ? accentText(o) : ink;
    const kids = chars(prefix).map((ch, i) => glyph(`p${i}`, ch));
    const fromGlyphs = fromCs.slice(0, kept).map((ch, i) => glyph(`f${i}`, ch));
    const selK = mode === "select" ? ease.outCubic(progress(t, start, 0.28)) : 0;
    if (mode === "select" && kept && selK > 0) {
      kids.push({ key: "sel", tag: "span", style: { position: "relative", display: "inline-flex", alignItems: "baseline" }, children: [
        box("band", { right: "0px", top: px(size * 0.02), height: px(size * 1.08), width: `${(selK * 100).toFixed(1)}%`, background: tint(b, 0.72), borderRadius: px(size * 0.06) }),
        ...fromGlyphs
      ] });
    } else kids.push(...fromGlyphs);
    chars(to).slice(0, typed).forEach((ch, i) => kids.push(glyph(`t${i}`, ch, { ...typedStyle(t, times[i], size), color: word })));
    kids.push(caretNode("caret", t, last, b.primary, size, !(mode === "select" && selK > 0 && t < typeStart), typed >= times.length ? caretHold : Infinity));
    chars(suffix).forEach((ch, i) => kids.push(glyph(`s${i}`, ch)));
    const ghost = glyph("ghost", prefix + to + suffix, { visibility: "hidden", gridArea: "1 / 1" });
    const line = row("line", kids, { position: "relative", gridArea: "1 / 1", justifySelf: "start" });
    return { key: "retype", style: { display: "grid", alignItems: "baseline", ...typeStyle(b, size, { weight: o.weight ?? 650, color: ink }), ...anchor(env, o) }, children: [ghost, line] };
  }
  function wordSwap(o) {
    const { words: words2, rest = "", t, env, start = 0, interval = 0.42, position = "start", loop = false } = o;
    const b = env.brand;
    const longest = words2.reduce((a, w) => textWidth(w, 1) > textWidth(a, 1) ? w : a, "");
    const size = sizeFor(position === "start" ? `${longest} ${rest}` : `${rest} ${longest}`, o, 120);
    const n = Math.max(1, words2.length);
    const dur2 = Math.min(0.32, interval * 0.8);
    const raw = Math.floor((t - start) / interval);
    const step = t < start ? -1 : loop ? raw : Math.min(n - 1, raw);
    const at = start + Math.max(0, step) * interval;
    const k = ease.outExpo(progress(t, at, dur2));
    const kw = ease.inOutCubic(progress(t, at, dur2));
    const cur = words2[(step % n + n) % n] ?? "";
    const prev = step > 0 ? words2[((step - 1) % n + n) % n] : "";
    const lift = size * 1.08;
    const width = lerp(step > 0 ? textWidth(prev, size) : textWidth(cur, size), textWidth(cur, size), kw);
    const colour = o.wordColor ?? accentText(o);
    const side = position === "start" ? { right: "0px" } : { left: "0px" };
    const slotKids = [glyph("base", "H", { width: "0px", visibility: "hidden" })];
    if (step > 0 && k < 1) slotKids.push(glyph(`w${step - 1}`, prev, { position: "absolute", top: "0px", ...side, transform: tf({ y: -k * lift }), color: colour }));
    if (step >= 0) slotKids.push(glyph(`w${step}`, cur, { position: "absolute", top: "0px", ...side, transform: tf({ y: (1 - k) * lift }), color: colour }));
    const slot = { key: "slot", style: { position: "relative", display: "inline-block", width: px(width), clipPath: `inset(-${px(size * 0.02)} -2000px -${px(size * 0.2)} -2000px)` }, children: slotKids };
    const enter = ease.outCubic(progress(t, start, 0.4));
    const restNode = glyph("rest", rest, { opacity: enter, transform: tf({ y: (1 - enter) * size * 0.2 }) });
    const gap = glyph("gap", " ");
    return row(
      "word-swap",
      position === "start" ? [slot, gap, restNode] : [restNode, gap, slot],
      { ...typeStyle(b, size, { weight: o.weight ?? 700, color: o.color ?? b.ink }), ...anchor(env, o) }
    );
  }
  function scrollList(o) {
    const { items, prefix, t, env, start = 0, step = 0.62, move = 0.42, visible = 2, loop = true, band = true } = o;
    const b = env.brand;
    const n = Math.max(1, items.length);
    const longest = items.reduce((a, w) => textWidth(w, 1) > textWidth(a, 1) ? w : a, "");
    const size = sizeFor(`${prefix ? `${prefix} ` : ""}${longest}`, o, 96);
    const moves = t < start + step ? 0 : Math.floor((t - start) / step);
    const k = moves ? ease.inOutCubic(progress(t, start + moves * step, move)) : 0;
    let pos = moves ? moves - 1 + k : 0;
    if (!loop) pos = Math.min(n - 1, pos);
    const rowH = size * 1.32;
    const ink = o.color ?? b.ink;
    const hi = o.activeColor ?? readable(b, emphasis(b), band ? tint(b, 0.86) : o.ground ?? b.background);
    const colW = textWidth(longest, size);
    const kids = [];
    const curI = Math.floor(pos);
    const frac = pos - curI;
    const wrap = (i) => (i % n + n) % n;
    if (band) {
      const bw = lerp(textWidth(items[wrap(curI)], size), textWidth(items[wrap(curI + 1)], size), frac) + size * 0.6;
      kids.push(box("band", { left: px(prefix ? -size * 0.3 : colW / 2 - bw / 2), top: "0px", width: px(bw), height: px(rowH), background: tint(b, 0.86), borderRadius: px(Math.min(rowH / 2, b.radius * 1.5)) }));
    }
    for (let i = 0; i < n; i++) {
      let d = i - pos;
      if (loop) d = ((d + n / 2) % n + n) % n - n / 2;
      const a = Math.abs(d);
      if (a > visible + 0.7) continue;
      const near = clamp(1 - a);
      const sc = 1 - Math.min(a, 3) * 0.09;
      kids.push(glyph(`i${i}`, items[i], {
        position: "absolute",
        left: prefix ? "0px" : "50%",
        top: px(d * rowH),
        height: px(rowH),
        lineHeight: px(rowH),
        opacity: clamp(1 - a * 0.36) * clamp(visible + 0.7 - a),
        transform: prefix ? tf({ s: sc }) : `translateX(-50%) scale(${sc.toFixed(4)})`,
        transformOrigin: prefix ? "0% 50%" : "50% 50%",
        color: mixColor(ink, hi, near),
        fontWeight: a < 0.5 ? o.weight ?? 700 : 600
      }));
    }
    const list = { key: "list", style: { position: "relative", display: "inline-block", width: px(colW), height: px(rowH) }, children: kids };
    const parts = prefix ? [glyph("prefix", prefix + " ", { lineHeight: px(rowH), marginRight: px(size * 0.22) }), list] : [list];
    return row("scroll-list", parts, { ...typeStyle(b, size, { weight: o.weight ?? 700, color: ink }), alignItems: "center", ...anchor(env, o) });
  }
  function questionWall(o) {
    const { lines, t, env, speed = 120, seed = 25, tone = "soft" } = o;
    const b = env.brand;
    const size = Math.max(36, o.size ?? 50);
    const rowH = size * 2.5;
    const offset = t * speed;
    const first = Math.floor(offset / rowH) - 1;
    const count = Math.ceil(env.h / rowH) + 3;
    const pics = [env.footage, env.footage2].filter(Boolean);
    const kids = [];
    const dark = tone === "dark";
    for (let k = first; k < first + count; k++) {
      const r = rng(hashString(`wall:${seed}:${k}`));
      const line = lines[(k % lines.length + lines.length) % lines.length];
      const y = env.h * 0.1 + k * rowH - offset;
      const mid = y + rowH / 2;
      const fromCentre = Math.abs(mid - env.h / 2) / (env.h / 2);
      const enter = clamp((env.h - mid) / (rowH * 1.4));
      const pop = ease.outBack(clamp(enter), 1.6);
      const opacity = clamp(1.25 - fromCentre * 0.95) * clamp(enter * 1.5);
      if (opacity <= 0.01) continue;
      const cx = env.w / 2 + (r() * 2 - 1) * env.w * 0.16;
      const avatar = pics.length ? image("av", pics[(k % pics.length + pics.length) % pics.length], {
        position: "relative",
        width: px(size * 1.6),
        height: px(size * 1.6),
        borderRadius: "50%",
        objectPosition: `${Math.round(30 + r() * 50)}% ${Math.round(25 + r() * 50)}%`,
        flexShrink: 0
      }) : { key: "av", style: { position: "relative", width: px(size * 1.6), height: px(size * 1.6), borderRadius: "50%", background: tint(b, 0.7), flexShrink: 0 } };
      const typing = r() < 0.34;
      const dots = typing ? [0, 1, 2].map((i) => box(`d${i}`, {
        position: "relative",
        width: px(size * 0.28),
        height: px(size * 0.28),
        borderRadius: "50%",
        background: dark ? b.surface : b.muted,
        opacity: 0.35 + 0.65 * clamp(0.5 + 0.5 * Math.sin(t * 7 - i * 0.9))
      })) : [box("d0", { position: "relative", width: px(size * 0.3), height: px(size * 0.3), borderRadius: "50%", background: [b.primary, b.success || b.primary, b.accent || b.primary][Math.floor(r() * 3)] })];
      kids.push({ key: `q${k}`, style: {
        position: "absolute",
        left: px(cx),
        top: px(y + rowH * 0.12),
        height: px(rowH * 0.76),
        width: "max-content",
        transform: `translateX(-50%) ${tfj({ s: 0.86 + 0.14 * pop })}`,
        opacity,
        display: "flex",
        alignItems: "center",
        gap: px(size * 0.5),
        padding: `0px ${px(size * 0.9)} 0px ${px(size * 0.3)}`,
        background: dark ? mixColor(darkGround(b), b.surface, 0.1) : b.surface,
        border: `2px solid ${dark ? mixColor(darkGround(b), b.surface, 0.2) : b.line || b.soft2 || b.muted}`,
        borderRadius: px(rowH),
        boxShadow: panelShadow(b)
      }, children: [
        avatar,
        glyph("q", line, { ...typeStyle(b, size, { weight: 550, color: dark ? b.surface : b.ink, body: true }) }),
        { key: "dots", style: { position: "relative", display: "flex", gap: px(size * 0.16), alignItems: "center" }, children: dots }
      ] });
    }
    return ground("question-wall", env, tone, kids);
  }
  function gatherWords(o) {
    const { words: words2, t, env, start = 0, seed = 26 } = o;
    const b = env.brand;
    const n = Math.max(1, words2.length);
    const popSpan = o.popSpan ?? Math.min(1, 0.22 * n);
    const gatherAt = o.gatherAt ?? start + popSpan + 0.55;
    const size = sizeFor(words2.join(" "), o, 120);
    const gapW = size * 0.28;
    const widths = words2.map((w) => textWidth(w, size));
    const total = widths.reduce((s, w) => s + w, 0) + gapW * (n - 1);
    const r = rng(seed);
    const cx0 = placeX(env, o) - env.w / 2;
    let cum = -total / 2;
    const kids = words2.map((word, i) => {
      const slot = cx0 + cum + widths[i] / 2;
      cum += widths[i] + gapW;
      const col = n === 1 ? 0 : -0.34 + 0.68 * i / (n - 1);
      const sx = (col + (r() * 2 - 1) * 0.05) * env.w;
      const sy = ((i % 2 ? 1 : -1) * (0.16 + r() * 0.14) + (r() * 2 - 1) * 0.04) * env.h;
      const sc = 0.7 + r() * 0.55;
      const rot = (r() * 2 - 1) * 12;
      const popK = progress(t, start + stagger(i, n, popSpan), 0.45);
      const pop = popK <= 0 ? 0 : ease.outBack(popK, 1.7);
      const g = clamp(spring(t - gatherAt - i * 0.05, { frequency: 1.7, damping: 0.8 }), 0, 1.08);
      const drift = (1 - clamp(g)) * size * 0.08;
      const dx = (sx - slot) * (1 - g) + noise(t * 0.8, seed + i) * drift;
      const dy = sy * (1 - g) + noise(t * 0.8 + 9, seed + i) * drift;
      const colour = i === o.accent ? accentText(o) : o.color ?? b.ink;
      return glyph(`w${i}`, word, {
        color: colour,
        opacity: clamp(popK * 3),
        transform: tf({ x: dx, y: dy, r: rot * (1 - g), s: lerp(sc, 1, clamp(g)) * pop }),
        marginRight: i < n - 1 ? px(gapW) : void 0
      });
    });
    return row("gather", kids, { ...typeStyle(b, size, { weight: o.weight ?? 700, color: o.color ?? b.ink }), ...anchor(env, o) });
  }
  function blurFocus(o) {
    const { text: value, t, env, start = 0, dur: dur2 = 0.9, from = 3.4 } = o;
    const b = env.brand;
    const flat = isFlat(b);
    const size = sizeFor(value, o, 150);
    const cs = chars(value);
    const n = cs.length;
    const span = o.span ?? Math.min(1.1, n * 0.07);
    const colour = o.color ?? b.ink;
    const kids = cs.map((ch, i) => {
      const at = start + stagger(i, n, span);
      const p = progress(t, at, dur2);
      const k = ease.outExpo(p);
      const op = ease.outCubic(progress(t, at, dur2 * 0.4));
      const spread = (i - (n - 1) / 2) * size * 0.45 * (1 - k);
      const style = { opacity: op, transform: tf({ x: spread, y: -(1 - k) * size * 0.15, s: lerp(from, 1, k) }) };
      if (flat) {
        const fill = clamp((k - 0.55) / 0.4);
        return glyph(`g${i}`, ch, {
          ...style,
          ...outline(b.primary, size * Math.max(1, lerp(from, 1, k)) * 0.6, 1 - fill),
          color: void 0,
          WebkitTextFillColor: fill > 0 ? rgba(colour, fill) : "transparent"
        });
      }
      const blur = (1 - k) * size * 0.2;
      return glyph(`g${i}`, ch, { ...style, color: colour, filter: blur > 0.3 ? `blur(${blur.toFixed(1)}px)` : void 0 });
    });
    return row("blur-focus", kids, { ...typeStyle(b, size, { weight: o.weight ?? 700, color: colour }), ...anchor(env, o) });
  }
  function letterScatter(o) {
    const { text: value, t, env, mode = "in", direction = "random", start = 0, dur: dur2 = 1.1, seed = 28 } = o;
    const b = env.brand;
    const size = sizeFor(value, o, 140);
    const cs = chars(value);
    const n = cs.length;
    const r = rng(seed);
    const kids = cs.map((ch, i) => {
      const rx = r(), ry = r(), rr = r(), rs = r(), rd = r();
      const c = n > 1 ? (i - (n - 1) / 2) / ((n - 1) / 2) : 0;
      let dx = 0, dy = 0;
      if (direction === "random") {
        dx = (rx * 2 - 1) * env.w * 0.42;
        dy = (ry * 2 - 1) * env.h * 0.42;
      } else if (direction === "explode") {
        dx = c * env.w * (0.35 + rx * 0.3);
        dy = (ry * 2 - 1) * env.h * 0.45;
      } else if (direction === "up" || direction === "down") {
        dx = (rx * 2 - 1) * size * 0.8;
        dy = (direction === "up" ? -1 : 1) * env.h * (0.45 + ry * 0.3);
      } else {
        dx = (direction === "left" ? -1 : 1) * env.w * (0.4 + rx * 0.4);
        dy = (ry * 2 - 1) * size * 1.2;
      }
      const rot = (rr * 2 - 1) * 220;
      const sc = 0.35 + rs * 1.4;
      const delay = rd * 0.3;
      const p = progress(t, start + delay, dur2);
      const away = mode === "in" ? 1 - ease.outExpo(p) : ease.inCubic(p);
      const op = mode === "in" ? ease.outCubic(clamp(p * 3)) : 1 - ease.inCubic(clamp((p - 0.4) / 0.6));
      return glyph(`g${i}`, ch, { opacity: op, transform: tf({ x: dx * away, y: dy * away, r: rot * away, s: lerp(1, sc, away) }) });
    });
    return row("letter-scatter", kids, { ...typeStyle(b, size, { weight: o.weight ?? 700, color: o.color ?? b.ink }), ...anchor(env, o) });
  }
  function typeBurst(o) {
    const { text: value, t, env, start = 0, seed = 29 } = o;
    const b = env.brand;
    const flat = isFlat(b);
    const src = o.footage ?? env.footage;
    const burstAt = o.burstAt ?? start + 1.2;
    const size = sizeFor(value, o, 280);
    const lineH = size * 1.1;
    const cy = o.y ?? env.h / 2;
    const top = cy - lineH / 2;
    const fill = !flat && src ? { backgroundImage: `linear-gradient(${rgba(b.deep, 0.3)}, ${rgba(b.deep, 0.3)}), url("${src}")`, backgroundSize: "cover", backgroundPosition: "50% 45%", WebkitBackgroundClip: "text", backgroundClip: "text", color: "transparent", WebkitTextFillColor: "transparent" } : { color: o.color ?? b.primary };
    const base = { ...typeStyle(b, size, { weight: o.weight ?? 800 }), position: "absolute", left: "0px", top: px(top), width: px(env.w), height: px(lineH), textAlign: "center", ...fill };
    const enter = ease.outCubic(progress(t, start, 0.5));
    if (t < burstAt) {
      const s = lerp(1.08, 1, enter) * (1 + 0.025 * ease.inCubic(progress(t, burstAt - 0.35, 0.35)));
      return layer("type-burst", [{ key: "word", tag: "span", text: value, style: { ...base, opacity: enter, transform: tf({ s }), transformOrigin: `50% 50%` } }]);
    }
    const wordW = Math.min(env.w * 0.96, textWidth(value, size));
    const tile = size * 0.24;
    const rows = 4;
    const y0 = size * 0.08;
    const cols = Math.ceil(wordW / tile);
    const x0 = env.w / 2 - cols * tile / 2;
    const r = rng(seed);
    const colours = [b.primary, b.accent || b.primary, b.deep, b.soft2 || b.primary, b.primary];
    const kids = [];
    for (let j = 0; j < rows; j++) {
      for (let i = 0; i < cols; i++) {
        const tx = x0 + i * tile;
        const ty = y0 + j * tile;
        const cxr = tx + tile / 2 - env.w / 2;
        const cyr = ty + tile / 2 - lineH / 2;
        const dist = Math.hypot(cxr / (wordW / 2), cyr / (lineH / 2));
        const ang = Math.atan2(cyr * 2.2 + (r() * 2 - 1) * tile * 2, cxr) + (r() * 2 - 1) * 0.35;
        const reach = env.w * (0.12 + r() * 0.4) * (0.6 + 0.4 * clamp(dist));
        const delay = dist * 0.07 + r() * 0.05;
        const p = progress(t, burstAt + delay, 1.4);
        const k = ease.outCubic(p);
        const z = (r() * 2 - 1.2) * 450;
        const rxv = (r() * 2 - 1) * 200, ryv = (r() * 2 - 1) * 200, rzv = (r() * 2 - 1) * 90;
        const colour = colours[Math.floor(r() * colours.length)];
        const card = clamp((p - 0.1) / 0.25);
        const fade = 1 - ease.inCubic(progress(t, burstAt + 1 + delay, 0.5));
        if (fade <= 0) continue;
        kids.push({
          key: `t${j}-${i}`,
          style: {
            position: "absolute",
            left: px(tx),
            top: px(top + ty),
            width: px(tile),
            height: px(tile),
            overflow: "hidden",
            borderRadius: px(lerp(0, tile * 0.28, k)),
            opacity: fade,
            transformOrigin: "50% 50%",
            transform: `translate3d(${px(Math.cos(ang) * reach * k)}, ${px(Math.sin(ang) * reach * 0.8 * k)}, ${px(z * k)}) rotateX(${(rxv * k).toFixed(1)}deg) rotateY(${(ryv * k).toFixed(1)}deg) rotate(${(rzv * k).toFixed(1)}deg) scale(${(1 - 0.2 * k).toFixed(3)})`
          },
          children: [
            box("card", { left: "0px", top: "0px", width: "100%", height: "100%", background: colour, opacity: card }),
            { key: "w", tag: "span", text: value, style: { ...base, left: px(-tx), top: px(-ty), ...flat || !src ? { opacity: 1 - card * 0.8 } : {} } }
          ]
        });
      }
    }
    return layer("type-burst", [{ key: "tiles", style: { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", perspective: "1600px", transformStyle: "preserve-3d" }, children: kids }]);
  }
  function textTable(o) {
    const { text: value, t, env, rows = 7, start = 0, cells, status = "Done" } = o;
    const b = env.brand;
    const size = Math.max(34, o.size ?? 44);
    const times = typingTimes(value, { start, cps: 16, seed: 30 });
    const typedEnd = times[times.length - 1] ?? start;
    const dupAt = o.dupAt ?? typedEnd + 0.35;
    const tiltAt = o.tiltAt ?? dupAt + rows * 0.1 + 0.6;
    const rowH = size * 2;
    const numW = size * 2.2;
    const textW = Math.max(textWidth(value, size), ...(cells || []).map((c) => textWidth(c, size))) + size * 1.4;
    const statusW = Math.max(textWidth(status, size) + size * 2.2, size * 5);
    const tableW = numW + textW + statusW;
    const header = o.header ?? ["#", labelCase(b, "Prompt"), labelCase(b, "Status")];
    const line = b.line || b.soft2 || b.muted;
    const tilt = ease.inOutCubic(progress(t, tiltAt, 1.1));
    const body = typeStyle(b, size, { weight: 500, body: true });
    const cell = (key, w, kids, style = {}) => ({ key, style: {
      position: "relative",
      flexShrink: 0,
      width: px(w),
      height: px(rowH),
      display: "flex",
      alignItems: "center",
      padding: `0px ${px(size * 0.55)}`,
      boxSizing: "border-box",
      borderRight: `2px solid ${line}`,
      ...style
    }, children: kids });
    const grow = (at) => ease.inOutCubic(progress(t, at, 0.32));
    const headK = grow(dupAt);
    const rowK = Array.from({ length: rows }, (_, i) => i === 0 ? 1 : grow(dupAt + 0.08 + i * 0.1));
    const height = rowH * (headK + rowK.reduce((sum, k) => sum + k, 0));
    const fold = (key, k, inner, bg) => ({ key, style: { position: "relative", height: px(rowH * k), overflow: "hidden", background: bg, flexShrink: 0 }, children: [
      { ...inner, style: { ...inner.style, position: "absolute", left: "0px", bottom: "0px", borderBottom: `2px solid ${line}`, boxSizing: "border-box", width: px(tableW) } }
    ] });
    const rowNodes = [];
    if (headK > 0) rowNodes.push(fold("head", headK, { key: "in", style: { display: "flex", height: px(rowH) }, children: [
      cell("n", numW, [glyph("v", header[0], { ...body, color: b.muted, fontWeight: 600 })]),
      cell("t", textW, [glyph("v", header[1], { ...body, color: b.muted, fontWeight: 600 })]),
      cell("s", statusW, [glyph("v", header[2], { ...body, color: b.muted, fontWeight: 600 })], { borderRight: "none" })
    ] }, b.soft || tint(b, 0.92)));
    for (let i = 0; i < rows; i++) {
      const k = rowK[i];
      if (k <= 0) continue;
      const content = i === 0 ? chars(value).map((ch, c) => glyph(`g${c}`, ch, typedStyle(t, times[c], size))) : [glyph("v", cells?.[i] ?? value)];
      if (i === 0 && t < dupAt + 0.25) content.push(caretNode("caret", t, typedEnd, b.primary, size, t >= start));
      const doneK = progress(t, dupAt + 0.45 + i * 0.12, 0.35);
      const chip = { key: "chip", style: {
        position: "relative",
        display: "flex",
        alignItems: "center",
        gap: px(size * 0.3),
        opacity: clamp(doneK * 2.5),
        transform: tf({ s: doneK <= 0 ? 0.6 : lerp(0.6, 1, ease.outBack(doneK, 1.8)) }),
        transformOrigin: "0% 50%"
      }, children: [
        box("dot", { position: "relative", width: px(size * 0.4), height: px(size * 0.4), borderRadius: "50%", background: b.success || b.primary }),
        glyph("v", status, { ...body, fontWeight: 600, color: b.success || b.primary })
      ] };
      rowNodes.push(fold(`r${i}`, k, { key: "in", style: { display: "flex", height: px(rowH) }, children: [
        cell("n", numW, [glyph("v", String(i + 1), { ...body, color: b.muted })]),
        cell("t", textW, [row("line", content, { position: "relative", ...body })]),
        cell("s", statusW, [chip], { borderRight: "none" })
      ] }, b.surface));
    }
    const table = { key: "table", style: {
      position: "absolute",
      left: px(env.w / 2 - tableW / 2),
      top: px(env.h / 2 - height / 2),
      width: px(tableW),
      display: "flex",
      flexDirection: "column",
      background: b.surface,
      border: `2px solid ${line}`,
      borderRadius: px(b.radius),
      overflow: "hidden",
      boxShadow: panelShadow(b),
      transformOrigin: "50% 50%",
      transform: `perspective(2200px) ${tfj({ rx: 46 * tilt, r: -24 * tilt, s: 1 + 0.06 * tilt })}`
    }, children: rowNodes };
    return layer("text-table", [table]);
  }
  function echoStack(o) {
    const { text: value, t, env, copies = 3, dir = "both", start = 0, skew = 0 } = o;
    const b = env.brand;
    const size = sizeFor(value, o, 170);
    const colour = o.color ?? b.ink;
    const lineC = o.outlineColor ?? colour;
    const gap = size * 0.92;
    const enter = ease.outCubic(progress(t, start, 0.45));
    const kids = [];
    const sides = dir === "both" ? [-1, 1] : dir === "up" ? [-1] : [1];
    for (const side of sides) {
      for (let j = copies; j >= 1; j--) {
        const k = clamp(spring(t - start - 0.3 - j * 0.07, { frequency: 1.6, damping: 0.75 }), 0, 1.1);
        const wave = Math.sin(t * 2.4 - j * 0.7) * size * 0.06 * clamp(k);
        kids.push(glyph(`e${side}${j}`, value, {
          gridArea: "1 / 1",
          ...outline(lineC, size, 1 - j / (copies + 1.2)),
          transform: tf({ x: (skew * j * side * size + wave * side) * clamp(k), y: side * j * gap * k }),
          opacity: clamp(k * 2)
        }));
      }
    }
    kids.push(glyph("solid", value, { gridArea: "1 / 1", color: colour, opacity: enter, transform: tf({ s: lerp(0.92, 1, enter) }) }));
    return { key: "echo-stack", style: { display: "grid", justifyItems: "center", ...typeStyle(b, size, { weight: o.weight ?? 800, color: colour }), ...anchor(env, o) }, children: kids };
  }
  function outlineToFill(o) {
    const { text: value, t, env, rows = 5, start = 0 } = o;
    const b = env.brand;
    const resolveAt = o.resolveAt ?? start + 1.4;
    const size = Math.max(32, Math.min(o.size ?? 150, env.w * 0.86 / Math.max(0.01, textWidth(value, 1))));
    const colour = o.color ?? b.ink;
    const fillC = o.fillColor ?? colour;
    const inst = textWidth(value, size) + size * 0.6;
    const reps = 2 * Math.ceil(env.w / inst / 2) + 3;
    const mid = Math.floor(reps / 2);
    const glide = 1 - ease.outCubic(progress(t, start, resolveAt - start + 0.2));
    const fold = ease.inOutCubic(progress(t, resolveAt, 0.6));
    const wipe = ease.inOutCubic(progress(t, resolveAt + 0.25, 0.55));
    const settle2 = ease.outCubic(progress(t, resolveAt + 0.6, 0.6));
    const centre = Math.floor(rows / 2);
    const gap = size * 1.08;
    const kids = [];
    for (let j = 0; j < rows; j++) {
      const d = j - centre;
      const dirn = j % 2 ? -1 : 1;
      const x = dirn * inst * 1.5 * glide;
      const y = d * gap * (1 - fold);
      const rowOp = d === 0 ? 1 : (1 - fold) * clamp(1 - Math.abs(d) * 0.18);
      if (rowOp <= 0.01) continue;
      const items = [];
      for (let i = 0; i < reps; i++) {
        const isMid = d === 0 && i === mid;
        const op = d === 0 && !isMid ? 1 - fold : 1;
        const kidsI = isMid ? [glyph("fill", value, { position: "absolute", left: "0px", top: "0px", color: fillC, clipPath: `inset(0px ${((1 - wipe) * 100).toFixed(2)}% 0px 0px)` })] : [];
        items.push({ key: `i${i}`, style: { position: "relative", display: "inline-block", marginRight: i < reps - 1 ? px(size * 0.6) : void 0, opacity: op }, children: [
          glyph("o", value, outline(colour, size, isMid ? 1 - wipe : 0.85)),
          ...kidsI
        ] });
      }
      kids.push({ key: `row${j}`, style: {
        position: "absolute",
        left: px(env.w / 2),
        top: px(env.h / 2 + y),
        width: "max-content",
        display: "flex",
        opacity: rowOp,
        transform: `translate(-50%, -50%) ${tfj({ x, s: d === 0 ? 1 + 0.06 * settle2 : 1 })}`
      }, children: items });
    }
    return layer("outline-to-fill", kids, { ...typeStyle(b, size, { weight: o.weight ?? 800, color: colour }), overflow: "hidden" });
  }
  function randomReveal(o) {
    const { text: value, t, env, start = 0, seed = 33, style = "pop", flash = true } = o;
    const b = env.brand;
    const size = sizeFor(value, o, 130);
    const cs = chars(value);
    const idx = cs.map((_, i) => i).filter((i) => cs[i] !== " ");
    const r = rng(seed);
    for (let i = idx.length - 1; i > 0; i--) {
      const j = Math.floor(r() * (i + 1));
      [idx[i], idx[j]] = [idx[j], idx[i]];
    }
    const span = o.span ?? Math.min(1.4, idx.length * 0.06);
    const when = new Map(idx.map((ci, rank) => [ci, start + stagger(rank, idx.length, span)]));
    const colour = o.color ?? b.ink;
    const hi = accentText(o);
    const kids = cs.map((ch, i) => {
      const at = when.get(i);
      if (at === void 0) return glyph(`g${i}`, ch);
      const k = progress(t, at, 0.4);
      const c = flash ? mixColor(hi, colour, ease.outCubic(progress(t, at + 0.12, 0.45))) : colour;
      if (style === "fade") return glyph(`g${i}`, ch, { opacity: ease.outCubic(k), color: c });
      return glyph(`g${i}`, ch, { opacity: ease.outCubic(clamp(k * 2.5)), color: c, transform: tf({ s: k <= 0 ? 0.3 : lerp(0.3, 1, ease.outBack(k, 2)), y: (1 - ease.outCubic(k)) * size * 0.12 }) });
    });
    return row("random-reveal", kids, { ...typeStyle(b, size, { weight: o.weight ?? 700, color: colour }), ...anchor(env, o) });
  }
  function lineReveal(o) {
    const { lines, t, env, start = 0, stagger: step = ms(120), riseDur = dur("long2"), out, outDur = dur("medium4") } = o;
    const b = env.brand;
    const align = o.align || "center";
    const longest = lines.reduce((m, l) => textWidth(l, 1) > textWidth(m, 1) ? l : m, "");
    const size = sizeFor(longest || " ", o, 120);
    const padTop = size * 0.08;
    const padBottom = size * 0.16;
    const slot = size * 1.1 + padTop + padBottom;
    const kids = lines.map((line, i) => {
      const kIn = ease.emphasizedDecelerate(progress(t, start + i * step, riseDur));
      const kOut = out === void 0 ? 0 : ease.emphasizedAccelerate(progress(t, out + i * step, outDur));
      const y = (1 - kIn) * slot - kOut * slot;
      const shown = kIn > 0 && kOut < 1;
      return {
        key: `l${i}`,
        style: {
          position: "relative",
          display: "block",
          overflow: "hidden",
          paddingTop: px(padTop),
          paddingBottom: px(padBottom),
          marginTop: i ? px(-size * 0.12) : void 0,
          textAlign: align
        },
        children: [glyph("t", line, { transform: tf({ y }), visibility: shown ? void 0 : "hidden" })]
      };
    });
    return { key: "line-reveal", style: {
      ...typeStyle(b, size, { weight: o.weight ?? 700, color: o.color ?? b.ink, body: o.body, tracking: -0.01 }),
      ...anchor(env, o),
      display: "flex",
      flexDirection: "column",
      alignItems: align === "left" ? "flex-start" : align === "right" ? "flex-end" : "center"
    }, children: kids };
  }
  function accentWord(o) {
    const { text: value, t, env, start = 0, brandMoment = false, underline = true } = o;
    const b = env.brand;
    const size = sizeFor(value, o, 110);
    const words2 = value.split(" ");
    const ai = typeof o.accent === "number" ? o.accent : Math.max(0, words2.findIndex((w) => w.replace(/[^\p{L}\p{N}-]/gu, "") === o.accent || w === o.accent));
    const colour = o.color ?? b.ink;
    const acc = accentText(o, brandMoment);
    const n = words2.length;
    const kids = words2.map((word, i) => {
      const isA = i === ai;
      const at = isA ? start + stagger(n - 1, n, 0.08 * n) + 0.18 : start + stagger(i, n, 0.08 * n);
      const k = ease.emphasizedDecelerate(progress(t, at, dur("long2")));
      const inner = [];
      const sheen = ease.standard(progress(t, at + 0.1, 1.4));
      inner.push(glyph("w", word, {
        transform: tf({ y: (1 - k) * size * 1.15, s: isA ? 1 + 0.03 * Math.sin(Math.PI * clamp(progress(t, at + 0.25, 0.45))) : 1 }),
        ...isA ? fillStyle(b, acc, true, 100, 1 - sheen, readable(b, b.accent || b.primary, o.ground ?? b.background)) : { color: colour }
      }));
      if (isA && underline) {
        const u = ease.standard(progress(t, at + 0.35, dur("medium4")));
        inner.push(box("u", {
          left: "0px",
          bottom: px(size * 0.02),
          height: px(Math.max(6, size * 0.07)),
          width: "100%",
          background: acc,
          borderRadius: px(size * 0.04),
          transform: `scaleX(${u.toFixed(3)})`,
          transformOrigin: "0% 50%"
        }));
      }
      return { key: `w${i}`, style: {
        position: "relative",
        display: "inline-block",
        paddingBottom: px(size * 0.14),
        clipPath: `inset(-${px(size * 0.1)} -${px(size * 0.4)} 0px -${px(size * 0.4)})`,
        marginRight: i < n - 1 ? px(size * 0.26) : void 0
      }, children: inner };
    });
    return row("accent-word", kids, { ...typeStyle(b, size, { weight: o.weight ?? 700, color: colour }), ...anchor(env, o) });
  }
  function highlightBand(o) {
    const { text: value, highlight, t, env, start = 0.3, dur: dur2 = 0.55, style = "block", brandMoment = false } = o;
    const b = env.brand;
    const size = sizeFor(value, o, 100);
    const at = Math.max(0, value.indexOf(highlight));
    const before = value.slice(0, at);
    const phrase = value.indexOf(highlight) >= 0 ? highlight : "";
    const after = value.slice(at + phrase.length);
    const colour = o.color ?? b.ink;
    const band = o.bandColor ?? (style === "marker" ? tint(b, 0.72) : emphasis(b, brandMoment));
    const k = ease.standard(progress(t, start, dur2));
    const pad = size * 0.14;
    const enter = ease.emphasizedDecelerate(progress(t, 0, 0.35));
    const kids = [];
    if (before) kids.push(glyph("a", before));
    if (phrase) {
      const bandBox = style === "marker" ? { left: px(-pad * 0.5), right: px(-pad * 0.5), top: px(size * 0.58), height: px(size * 0.42) } : { left: px(-pad), right: px(-pad), top: px(size * 0), height: px(size * 1.18) };
      const inner = [
        box("band", { ...bandBox, background: band, borderRadius: px(Math.min(b.radius, size * 0.12)), transform: `scaleX(${k.toFixed(4)})`, transformOrigin: "0% 50%" }),
        glyph("base", phrase)
      ];
      if (style === "block") {
        inner.push(glyph("on", phrase, {
          position: "absolute",
          left: px(-pad),
          top: "0px",
          paddingLeft: px(pad),
          paddingRight: px(pad),
          color: onFill(b, band),
          clipPath: `inset(-20px ${((1 - k) * 100).toFixed(3)}% -20px 0px)`
        }));
      }
      kids.push({ key: "hl", tag: "span", style: { position: "relative", display: "inline-block", marginLeft: before ? px(pad * 0.9) : void 0, marginRight: after ? px(pad * 0.9) : void 0 }, children: inner });
    }
    if (after) kids.push(glyph("c", after));
    return row("highlight-band", kids, { ...typeStyle(b, size, { weight: o.weight ?? 700, color: colour }), opacity: enter, ...anchor(env, o, tfj({ y: (1 - enter) * size * 0.2 })) });
  }
  function chapter(o) {
    const { n, title, t, env, start = 0, from, fromTitle, tone = "light" } = o;
    const b = env.brand;
    const size = o.size ?? Math.min(env.h * 0.5, env.w * 0.28);
    const ink = tone === "dark" ? b.surface : b.ink;
    const digits = String(n).padStart(2, "0");
    const prevDigits = from !== void 0 ? String(from).padStart(2, "0") : void 0;
    const numeralFill = fillStyle(b, b.primary, true, 180, 0, readable(b, b.accent || b.primary, tone === "dark" ? darkGround(b) : b.background));
    const cols = chars(digits).map((dch, i) => {
      const target = Number(dch);
      const origin = prevDigits ? Number(prevDigits[i]) : -1.1;
      const k = ease.emphasizedDecelerate(progress(t, start + i * 0.09, 0.9));
      const pos = lerp(origin, target, k);
      const items = Array.from({ length: 10 }, (_, v) => ({ key: `v${v}`, tag: "span", text: String(v), style: { position: "relative", display: "block", height: "1em", lineHeight: 1, ...numeralFill } }));
      return { key: `c${i}`, style: { position: "relative", display: "inline-block", height: "1em", overflow: "hidden", fontVariantNumeric: "tabular-nums" }, children: [
        { key: "col", style: { position: "relative", transform: `translateY(${(-pos).toFixed(4)}em)` }, children: items }
      ] };
    });
    const dotK = settle(t - start - 0.35);
    const groundC = tone === "dark" ? darkGround(b) : b.background;
    cols.push(glyph("dot", ".", { lineHeight: 1, height: "1em", color: visibleOn(emphasis(b, true), groundC, tone === "dark" ? b.surface : b.ink), transform: tf({ s: from !== void 0 ? 1 : dotK }), transformOrigin: "50% 85%" }));
    const numeral = row("numeral", cols, { position: "relative", alignItems: "flex-start", ...typeStyle(b, size, { weight: 800 }), lineHeight: 1, letterSpacing: "-0.04em" });
    const titleSize = Math.max(56, Math.min(size * 0.22, env.w * 0.5 / Math.max(0.01, textWidth(title, 1))));
    const tk = ease.emphasizedDecelerate(progress(t, start + 0.35, 0.8));
    const oldK = fromTitle ? ease.emphasizedAccelerate(progress(t, start, 0.3)) : 1;
    const rule = ease.standard(progress(t, start + (from !== void 0 ? 0 : 0.2), 0.6));
    const kick = ease.emphasizedDecelerate(progress(t, start + 0.25, 0.5));
    const label = o.kicker ?? `${labelCase(b, "Chapter")} ${digits}`;
    const titleKids = [];
    if (fromTitle && oldK < 1) titleKids.push(glyph("old", fromTitle, { gridArea: "1 / 1", transform: tf({ y: -oldK * titleSize * 1.2 }) }));
    titleKids.push(glyph(`new${n}`, title, { gridArea: "1 / 1", transform: tf({ y: (1 - tk) * titleSize * 1.2 }) }));
    const textCol = { key: "text", style: { position: "relative", display: "flex", flexDirection: "column", gap: px(titleSize * 0.3), paddingTop: px(size * 0.1) }, children: [
      glyph("kicker", label, { ...typeStyle(b, 40, { weight: 600, color: tone === "dark" ? mixColor(b.surface, darkGround(b), 0.3) : b.muted, body: true }), opacity: kick, transform: tf({ y: (1 - kick) * 20 }) }),
      box("rule", { position: "relative", width: px(Math.max(220, titleSize * 4)), height: px(Math.max(4, titleSize * 0.06)), background: b.primary, transform: `scaleX(${rule.toFixed(3)})`, transformOrigin: "0% 50%" }),
      { key: "title", style: { position: "relative", display: "grid", clipPath: `inset(-${px(titleSize * 0.1)} -2000px -${px(titleSize * 0.25)} -10px)`, ...typeStyle(b, titleSize, { weight: 700, color: ink }) }, children: titleKids }
    ] };
    return row("chapter", [numeral, textCol], {
      alignItems: "center",
      gap: px(size * 0.14),
      position: "absolute",
      left: px(o.x ?? env.w * 0.1),
      top: px(o.y ?? env.h / 2),
      transform: "translateY(-50%)",
      width: "max-content"
    });
  }
  function trackAt(l, t) {
    const keys = l.keys && l.keys.length ? l.keys : [{ t: 0, ...l.at ?? { x: 0, y: 0 } }];
    if (t <= keys[0].t) return keys[0];
    for (let i = 1; i < keys.length; i++) {
      if (t <= keys[i].t) {
        const k = ease.inOutCubic(progress(t, keys[i - 1].t, keys[i].t - keys[i - 1].t));
        return { x: lerp(keys[i - 1].x, keys[i].x, k), y: lerp(keys[i - 1].y, keys[i].y, k) };
      }
    }
    return keys[keys.length - 1];
  }
  function trackedLabels(o) {
    const { labels, t, env, push = 0.08, seconds = 4 } = o;
    const b = env.brand;
    const src = o.footage ?? env.footage;
    const size = Math.max(36, o.size ?? 52);
    const fx = o.focus?.x ?? env.w / 2;
    const fy = o.focus?.y ?? env.h / 2;
    const s = 1 + push * ease.inOutCubic(clamp(t / seconds));
    const map = (p) => ({ x: fx + (p.x - fx) * s, y: fy + (p.y - fy) * s });
    const kids = [];
    if (src) kids.push(media("footage", src, o.time ?? t, { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", transformOrigin: `${px(fx)} ${px(fy)}`, transform: tf({ s }) }));
    else kids.push(box("footage", { left: "0px", top: "0px", width: "100%", height: "100%", background: darkGround(b) }));
    if (o.dim) kids.push(box("dim", { left: "0px", top: "0px", width: "100%", height: "100%", background: rgba(darkGround(b), o.dim) }));
    labels.forEach((l, i) => {
      const at = l.start ?? 0.3 + i * 0.35;
      const p = map(trackAt(l, t));
      const dotK = ease.outBack(progress(t, at, 0.35), 2);
      const stemK = ease.outCubic(progress(t, at + 0.12, 0.35));
      const pillK = progress(t, at + 0.3, 0.45);
      if (dotK <= 0) return;
      const side = l.side ?? "up";
      const stem = size * 2.6;
      const dir = side === "up" ? { x: 0, y: -1 } : side === "down" ? { x: 0, y: 1 } : side === "left" ? { x: -1, y: 0 } : { x: 1, y: 0 };
      const fill = l.strong ? b.primary : b.surface;
      const ink = onFill(b, fill);
      const ring = size * 0.6;
      const pulse = (t - at) % 1.6;
      const pulseK = ease.outCubic(clamp(pulse / 1.2));
      const pill = {
        position: "absolute",
        width: "max-content",
        ...typeStyle(b, size, { weight: 700, color: ink }),
        padding: `${px(size * 0.32)} ${px(size * 0.6)}`,
        background: fill,
        borderRadius: px(Math.max(b.radius, size * 0.25)),
        boxShadow: panelShadow(b, "dialog"),
        opacity: ease.outCubic(clamp(pillK * 2.5)),
        transformOrigin: side === "up" ? "50% 100%" : side === "down" ? "50% 0%" : side === "left" ? "100% 50%" : "0% 50%"
      };
      const end = { x: p.x + dir.x * stem, y: p.y + dir.y * stem };
      const sc = pillK <= 0 ? 0.6 : lerp(0.6, 1, ease.outBack(pillK, 1.8));
      const place = side === "up" ? `translate(-50%, -100%) scale(${sc.toFixed(3)})` : side === "down" ? `translate(-50%, 0%) scale(${sc.toFixed(3)})` : side === "left" ? `translate(-100%, -50%) scale(${sc.toFixed(3)})` : `translate(0%, -50%) scale(${sc.toFixed(3)})`;
      kids.push({ key: `l${i}`, style: { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%" }, children: [
        box("pulse", {
          left: px(p.x - ring * (1 + pulseK)),
          top: px(p.y - ring * (1 + pulseK)),
          width: px(ring * 2 * (1 + pulseK)),
          height: px(ring * 2 * (1 + pulseK)),
          borderRadius: "50%",
          border: `3px solid ${b.surface}`,
          boxSizing: "border-box",
          opacity: (1 - pulseK) * 0.9
        }),
        box("stem", {
          left: px(Math.min(p.x, end.x) - (dir.x ? 0 : 2)),
          top: px(Math.min(p.y, end.y) - (dir.y ? 0 : 2)),
          width: px(dir.x ? stem : 4),
          height: px(dir.y ? stem : 4),
          background: b.surface,
          transformOrigin: side === "up" ? "50% 100%" : side === "down" ? "50% 0%" : side === "left" ? "100% 50%" : "0% 50%",
          transform: dir.x ? `scaleX(${stemK.toFixed(3)})` : `scaleY(${stemK.toFixed(3)})`
        }),
        box("dot", {
          left: px(p.x - ring / 2),
          top: px(p.y - ring / 2),
          width: px(ring),
          height: px(ring),
          borderRadius: "50%",
          background: b.primary,
          border: `${px(ring * 0.18)} solid ${b.surface}`,
          boxSizing: "border-box",
          transform: tf({ s: dotK })
        }),
        { key: "pill", tag: "span", text: l.text, style: { ...pill, left: px(end.x), top: px(end.y), transform: place } }
      ] });
    });
    return layer("tracked-labels", kids, { overflow: "hidden", background: darkGround(b) });
  }
  function ribbon3d(o) {
    const { text: value, t, env, shape = "cylinder", spin = 32, tilt = -14, separator = "  \xB7  ", band = true, start = 0 } = o;
    const b = env.brand;
    const size = Math.max(40, o.size ?? 72);
    const bandC = b.primary;
    const ink = o.color ?? onFill(b, bandC);
    const bandH = size * 1.55;
    const enter = ease.outCubic(progress(t, start, 0.6));
    const kids = [];
    const glyphStyle = (w) => ({
      ...typeStyle(b, size, { weight: o.weight ?? 700, color: ink }),
      position: "absolute",
      left: "0px",
      top: "0px",
      width: px(w),
      height: px(bandH),
      lineHeight: px(bandH),
      textAlign: "center",
      backfaceVisibility: "hidden",
      WebkitBackfaceVisibility: "hidden"
    });
    if (shape === "cylinder") {
      const R = o.radius ?? Math.min(env.w * 0.3, 560);
      const circ = 2 * Math.PI * R;
      const unit = value + separator;
      const reps = Math.max(1, Math.round(circ / textWidth(unit, size)));
      const all = chars(unit.repeat(reps));
      const widths = all.map((ch) => advance(ch) * size);
      const stretch = circ / widths.reduce((s, w) => s + w, 0);
      const rot = -spin * t + lerp(60, 0, enter);
      if (band) {
        const N = Math.max(24, Math.ceil(circ / 44));
        const segW = circ / N;
        for (let i = 0; i < N; i++) {
          const a = i / N * 360 + rot;
          const facing = Math.cos(a * Math.PI / 180);
          kids.push(box(`f${i}`, {
            left: px(-segW / 2 - 0.75),
            top: px(-bandH / 2),
            width: px(segW + 1.5),
            height: px(bandH),
            background: isFlat(b) ? mixColor(bandC, b.deep, clamp(0.38 - facing * 0.38)) : mixColor(mixColor(bandC, b.deep, clamp(0.38 - facing * 0.38)), b.surface, Math.pow(Math.max(0, Math.cos((a + 25) * Math.PI / 180)), 14) * 0.35),
            backfaceVisibility: "hidden",
            WebkitBackfaceVisibility: "hidden",
            transform: `rotateY(${a.toFixed(2)}deg) translateZ(${px(R)})`
          }));
          kids.push(box(`b${i}`, {
            left: px(-segW / 2 - 0.75),
            top: px(-bandH / 2),
            width: px(segW + 1.5),
            height: px(bandH),
            background: mixColor(b.deep, darkGround(b), 0.4),
            backfaceVisibility: "hidden",
            WebkitBackfaceVisibility: "hidden",
            transform: `rotateY(${(a + 180).toFixed(2)}deg) translateZ(${px(-R)})`
          }));
        }
      }
      let cum = 0;
      all.forEach((ch, i) => {
        const w = widths[i] * stretch;
        const a = (cum + w / 2) / R * (180 / Math.PI) + rot;
        cum += w;
        if (ch === " ") return;
        kids.push({ key: `g${i}`, tag: "span", text: ch, style: { ...glyphStyle(w), left: px(-w / 2), top: px(-bandH / 2), transform: `rotateY(${a.toFixed(2)}deg) translateZ(${px(R + 2)})` } });
      });
    } else {
      const unit = chars(value + separator);
      const unitW = unit.reduce((sum, ch) => sum + advance(ch) * size, 0);
      const amp = size * 1.9;
      const kx = 2 * Math.PI / (env.w * 0.6);
      const om = spin / 360 * 2 * Math.PI * 2;
      const zAt = (x2) => amp * Math.sin(kx * x2 - om * t);
      const slopeRad = (x2) => Math.atan(amp * kx * Math.cos(kx * x2 - om * t));
      const half = env.w * 0.85;
      if (band) {
        const segW = 36;
        const N = Math.ceil(2 * half / segW);
        for (let i2 = 0; i2 < N; i2++) {
          const x2 = -half + i2 * segW + segW / 2;
          const sl = slopeRad(x2);
          kids.push(box(`f${i2}`, {
            left: px(x2 - segW / Math.cos(sl) / 2 - 0.75),
            top: px(-bandH / 2),
            width: px(segW / Math.cos(sl) + 1.5),
            height: px(bandH),
            background: mixColor(bandC, b.deep, clamp(Math.abs(sl) / 1.6)),
            transform: `translateZ(${px(zAt(x2))}) rotateY(${(-sl * 180 / Math.PI).toFixed(2)}deg)`
          }));
        }
      }
      const scroll = (t * size * 1.6 % unitW + unitW) % unitW;
      let x = -half - unitW + scroll;
      let i = 0;
      while (x < half) {
        const ch = unit[i % unit.length];
        const w = advance(ch) * size;
        const step = w * Math.cos(slopeRad(x + w / 2));
        const cx = x + step / 2;
        x += step;
        i += 1;
        if (ch === " " || cx < -half) continue;
        const sl = slopeRad(cx);
        kids.push({ key: `g${i - 1}`, tag: "span", text: ch, style: { ...glyphStyle(w), left: px(cx - w / 2), top: px(-bandH / 2), transform: `translateZ(${px(zAt(cx) + 2)}) rotateY(${(-sl * 180 / Math.PI).toFixed(2)}deg)` } });
      }
    }
    const stage = { key: "stage", style: {
      position: "absolute",
      left: px(placeX(env, o)),
      top: px(o.y ?? env.h / 2),
      width: "0px",
      height: "0px",
      transformStyle: "preserve-3d",
      transform: `rotateX(${tilt}deg) ${shape === "cylinder" ? "rotate(-6deg)" : "rotateY(-24deg)"} scale(${lerp(0.85, 1, enter).toFixed(3)})`
    }, children: kids };
    return layer("ribbon-3d", [stage], { perspective: "1800px", opacity: enter });
  }
  var QUESTIONS = ["How do I reset my plan?", "Can I export last month?", "Where is the latest invoice?", "Who joined the call?", "What changed this week?", "Is this deal at risk?", "Why did usage drop?"];
  var typeEffects = [
    {
      id: "type-caret",
      n: 21,
      name: "Typing with a caret",
      group: "type",
      what: "Letters appear one by one behind a blinking caret, with uneven keystroke timing and short pauses after punctuation. The line keeps its final layout, so nothing shifts while it types. `typingTimes` gives each keystroke's second for sound sync.",
      call: "typeCaret({text, t, env, start?: 0, cps?: 15, seed?, caret?: true, caretColor?, size?, color?, weight?, x?, y?, align?}); typingTimes(text, {start, cps, seed}) -> seconds[]",
      flat: "Same: solid caret bar, crisp letter entrances (emphasized decelerate; the caret leaves on emphasized accelerate).",
      seconds: 3.2,
      demo: (t, env) => ground("bg", env, "light", [typeCaret({ text: "Ask anything. Get answers.", t, env, start: 0.2, size: 112 })])
    },
    {
      id: "retype",
      n: 22,
      name: "Delete and retype",
      group: "type",
      what: 'A word is backspaced letter by letter at key-repeat speed and a new word is typed in its place, like a live edit; the rest of the line stays. `mode: "select"` selects the word and types over it.',
      call: 'retype({from, to, t, env, prefix?, suffix?, start?: 0.6, cps?: 13, mode?: "backspace" | "select", highlight?: true, size?, x?, y?, align?})',
      flat: "Same: solid caret and a solid selection tint.",
      seconds: 3,
      demo: (t, env) => ground("bg", env, "light", [retype({ prefix: "Build ", from: "slower", to: "faster", suffix: " together.", t, env, start: 0.6, size: 120 })])
    },
    {
      id: "word-swap",
      n: 23,
      name: "One-word swap",
      group: "type",
      what: "One word cycles every 0.3-0.5 s, each new word rolling up into a clipped slot whose width eases to fit, while the rest of the line stays and re-centres smoothly.",
      call: 'wordSwap({words, rest?, t, env, start?: 0, interval?: 0.42, position?: "start" | "end", loop?: false, wordColor?, size?, x?, y?, align?})',
      flat: "Same: solid emphasis colour for the changing word.",
      seconds: 2.4,
      demo: (t, env) => ground("bg", env, "light", [wordSwap({ words: ["Search", "Sort", "Share", "Ask"], rest: "your data.", t, env, start: 0.15, interval: 0.45, size: 140 })])
    },
    {
      id: "scroll-list",
      n: 24,
      name: "Vertical scrolling list",
      group: "type",
      what: "A list rolls through a highlighted centre line one item at a time; neighbours shrink and fade with distance, and an optional fixed prefix completes the sentence.",
      call: "scrollList({items, t, env, prefix?, start?: 0, step?: 0.62, move?: 0.42, visible?: 2, loop?: true, band?: true, size?, x?, y?, align?})",
      flat: "Same: a solid tinted band behind the centre item.",
      seconds: 3.2,
      demo: (t, env) => ground("bg", env, "light", [scrollList({ prefix: "Ask about", items: ["pricing", "renewals", "objections", "next steps", "churn risk", "follow-ups"], t, env, step: 0.6, size: 96 })])
    },
    {
      id: "question-wall",
      n: 25,
      name: "Scrolling question wall",
      group: "type",
      footage: true,
      what: "Chat-like questions scroll up the frame in staggered pills, each with a tiny round avatar cut from the footage and inline dots (a typing indicator on some rows); rows pop in at the bottom and fade near the edges.",
      call: 'questionWall({lines, t, env, speed?: 120, size?: 50, seed?, tone?: "soft" | "light" | "dark"})',
      flat: "Same: solid pills and dots (card shadows only when the brand allows them).",
      seconds: 4,
      demo: (t, env) => questionWall({ lines: QUESTIONS, t, env })
    },
    {
      id: "gather-words",
      n: 26,
      name: "Scattered words that gather",
      group: "type",
      what: "Words pop up one by one at scattered spots, tilted and sized differently and drifting, then spring together into one line.",
      call: "gatherWords({words, t, env, start?: 0, popSpan?, gatherAt?, accent?: index, seed?, size?, x?, y?, align?})",
      flat: "Same (solid colours only).",
      seconds: 2.8,
      demo: (t, env) => ground("bg", env, "light", [gatherWords({ words: ["Every", "answer", "in", "one", "place."], accent: 1, t, env, start: 0.1, size: 120 })])
    },
    {
      id: "blur-focus",
      n: 27,
      name: "Blur-to-focus type",
      group: "type",
      what: "Huge blurred letters sharpen and shrink into the line one after another, spread apart while large so they never smear together.",
      call: "blurFocus({text, t, env, start?: 0, span?, dur?: 0.9, from?: 3.4, size?, color?, x?, y?, align?})",
      flat: "No blur: each huge letter arrives as a primary outline and fills solid as it lands.",
      seconds: 2.4,
      demo: (t, env) => ground("bg", env, "dark", [blurFocus({ text: "Built for focus.", t, env, start: 0.1, color: env.brand.surface, size: 160 })])
    },
    {
      id: "letter-scatter",
      n: 28,
      name: "Letter scatter",
      group: "type",
      what: "Letters fly in from scattered positions, spinning and scaling, and land in the line; or fly apart from it. Directions: random, explode, up, down, left, right.",
      call: 'letterScatter({text, t, env, mode?: "in" | "out", direction?: "random" | "explode" | "up" | "down" | "left" | "right", start?, dur?: 1.1, seed?, size?, x?, y?, align?})',
      flat: "Same (solid letters).",
      seconds: 3,
      demo: (t, env) => ground("bg", env, "light", [t < 1.9 ? letterScatter({ text: "Build faster", t, env, mode: "in", start: 0.05, size: 170 }) : letterScatter({ text: "Build faster", t, env, mode: "out", direction: "explode", start: 1.9, size: 170 })])
    },
    {
      id: "type-burst",
      n: 29,
      name: "Type bursts into objects",
      group: "type",
      footage: true,
      what: "A big word filled with footage bursts into many small tiles that fly apart in 3D, spinning and rounding into little cards in the brand's colours.",
      call: "typeBurst({text, t, env, start?: 0, burstAt?: start + 1.2, footage?, seed?, size?, y?})",
      flat: "Letters in solid primary instead of footage; tiles stay hard-edged solid pieces in primary, accent and deep.",
      seconds: 3,
      demo: (t, env) => ground("bg", env, "light", [typeBurst({ text: "Break it down", t, env, start: 0.1, burstAt: 1.3 })])
    },
    {
      id: "text-table",
      n: 30,
      name: "Text multiplies into a table",
      group: "type",
      what: "Typed text in one row duplicates down into spreadsheet rows (row numbers, grid lines, status chips filling in), then the table tilts back into perspective.",
      call: 'textTable({text, t, env, rows?: 7, start?: 0, dupAt?, tiltAt?, cells?: string[], status?: "Done", header?: [a, b, c], size?: 44})',
      flat: "Same: solid grid and chips (dialog shadow only when the brand allows it).",
      seconds: 4.2,
      demo: (t, env) => ground("bg", env, "soft", [textTable({ text: "Summarise this call", t, env, start: 0.15, rows: 6, size: 54 })])
    },
    {
      id: "echo-stack",
      n: 31,
      name: "Repeated echo stack",
      group: "type",
      what: "The same word repeated in stacked lines: one solid copy in the middle, outline copies sliding out above and below, each fainter, with a gentle wave.",
      call: 'echoStack({text, t, env, copies?: 3, dir?: "both" | "up" | "down", skew?: 0, start?, outlineColor?, size?, color?, x?, y?, align?})',
      flat: "Same: outlines are hard strokes.",
      seconds: 2.6,
      demo: (t, env) => ground("bg", env, "dark", [echoStack({ text: "Ship faster", t, env, start: 0.1, color: env.brand.surface, outlineColor: env.brand.surface, size: 170 })])
    },
    {
      id: "outline-to-fill",
      n: 32,
      name: "Outline to filled type",
      group: "type",
      what: "Rows of the word repeated as outlines glide sideways in alternate directions and line up; the other rows fold into the middle and the centre word fills solid with a wipe.",
      call: "outlineToFill({text, t, env, rows?: 5, start?: 0, resolveAt?: start + 1.4, fillColor?, size?, color?})",
      flat: "Same: hard outlines and a solid fill wipe.",
      seconds: 3,
      demo: (t, env) => ground("bg", env, "light", [outlineToFill({ text: "Build faster", t, env, resolveAt: 1.3, fillColor: env.brand.primary, size: 150 })])
    },
    {
      id: "random-reveal",
      n: 33,
      name: "Random letter reveal",
      group: "type",
      what: "Letters pop in one at a time in a seeded random order, each with a small scale pop and a flash of the emphasis colour that settles to the text colour.",
      call: 'randomReveal({text, t, env, start?: 0, span?, seed?, style?: "pop" | "fade", flash?: true, size?, x?, y?, align?})',
      flat: "Same (solid colours).",
      seconds: 2.4,
      demo: (t, env) => ground("bg", env, "light", [randomReveal({ text: "Your data, answered.", t, env, start: 0.1, size: 130 })])
    },
    {
      id: "accent-word",
      n: 34,
      name: "Accent word",
      group: "type",
      what: "The words rise into place behind a mask (emphasized decelerate); one word arrives last in a different colour (a brand gradient sliding across it), with a very small pop and an underline drawing in on the standard easing.",
      call: "accentWord({text, accent: index | word, t, env, start?: 0, brandMoment?: false, underline?: true, size?, x?, y?, align?})",
      flat: "The accent word is the solid emphasis colour (no gradient); the underline stays a solid bar.",
      seconds: 2.6,
      demo: (t, env) => ground("bg", env, "light", [accentWord({ text: "Answers in seconds, not days.", accent: "seconds", t, env, start: 0.1, size: 112 })])
    },
    {
      id: "highlight-band",
      n: 35,
      name: "Highlight band sweep",
      group: "type",
      what: 'A colour band slides in under a phrase (standard easing) and the phrase turns to the band\'s readable colour exactly where the band has passed; `style: "marker"` draws a lower highlighter stroke instead.',
      call: 'highlightBand({text, highlight, t, env, start?: 0.3, dur?: 0.55, style?: "block" | "marker", bandColor?, brandMoment?, size?, x?, y?, align?})',
      flat: "Same: a hard-edged solid band.",
      seconds: 2.2,
      demo: (t, env) => ground("bg", env, "light", [highlightBand({ text: "Know what every customer needs.", highlight: "every customer", t, env, start: 0.5, size: 100 })])
    },
    {
      id: "chapter",
      n: 36,
      name: "Big numbered chapters",
      group: "type",
      what: 'A huge numeral ("01.") rolls up digit by digit like an odometer (emphasized decelerate), its dot settles in without a bounce, a rule draws in and the chapter title rises beside it; the next chapter rolls the digits on and swaps the title. Only for films with 3 or more proof points.',
      call: 'chapter({n, title, t, env, start?: 0, from?, fromTitle?, kicker?, size?, x?, y?, tone?: "light" | "dark"})',
      flat: "Numerals in solid primary instead of a gradient.",
      seconds: 3.4,
      demo: (t, env) => ground("bg", env, "light", [t < 1.9 ? chapter({ n: 1, title: "The problem", t, env, start: 0.1 }) : chapter({ n: 2, from: 1, title: "The fix", fromTitle: "The problem", t, env, start: 1.9 })])
    },
    {
      id: "tracked-labels",
      n: 37,
      name: "Labels over footage",
      group: "type",
      footage: true,
      what: "Footage with a slow push-in and bold labels pinned to people or objects in it: a ringed dot, a stem growing out and a pill popping in; pins follow keyframes and the camera move.",
      call: 'trackedLabels({labels: [{text, at?: {x, y}, keys?: [{t, x, y}], side?: "up" | "down" | "left" | "right", start?, strong?}], t, env, footage?, time?, push?: 0.08, focus?, seconds?: 4, size?: 52, dim?})',
      flat: "Same: solid dots, stems and pills; the pulse is a hard ring.",
      seconds: 3.6,
      demo: (t, env) => trackedLabels({ t, env, seconds: 3.6, focus: { x: env.w * 0.6, y: env.h * 0.55 }, labels: [
        { text: "On a live call", at: { x: env.w * 0.6, y: env.h * 0.62 }, side: "right", strong: true, start: 0.3 },
        { text: "Customer history", at: { x: env.w * 0.24, y: env.h * 0.3 }, side: "down", start: 0.8 }
      ] })
    },
    {
      id: "ribbon-3d",
      n: 38,
      name: "Text on a 3D surface",
      group: "type",
      what: 'Text runs around a turning 3D ribbon: each glyph rotated and pushed out onto a spinning cylinder (shaded faces, a darker inside), or along a ribbon that rolls in depth (`shape: "wave"`).',
      call: 'ribbon3d({text, t, env, shape?: "cylinder" | "wave", radius?, spin?: 32, tilt?: -14, separator?: "  \xB7  ", band?: true, start?, size?: 72, color?, x?, y?})',
      flat: "Same: the band's faces are solid shades (hard facets), no gloss.",
      seconds: 4,
      demo: (t, env) => ground("bg", env, "light", [ribbon3d({ text: "Build faster", t, env, size: 72 })])
    },
    {
      id: "line-reveal",
      n: 70,
      name: "Masked line reveal",
      group: "type",
      what: "The main headline move: each line rises from behind a mask, one after another (emphasized decelerate, about 120 ms apart), and can rise out again the same way. Lines of 6 words or fewer read best.",
      call: 'lineReveal({lines: string[], t, env, start?: 0, stagger?: ms(120), riseDur?: dur("long2"), out?: seconds, outDur?: dur("medium4"), size?, color?, weight?: 700, body?, x?, y?, align?})',
      flat: "Same: solid type in the brand's display font, a hard mask edge.",
      seconds: 3.2,
      demo: (t, env) => ground("bg", env, "light", [lineReveal({ lines: ["Every call reviewed.", "Every answer found.", "In one place."], t, env, start: 0.15, out: 2.4, size: 112 })])
    }
  ];

  // src/studio/fx/ui.ts
  var lineColour = (b) => b.line || b.soft2 || mixColor(b.muted, b.surface, 0.7);
  var softColour = (b) => b.soft || mixColor(b.primary, b.surface, 0.92);
  var soft2Colour = (b) => b.soft2 || mixColor(b.primary, b.surface, 0.8);
  var successColour = (b) => b.success || b.primary;
  var dangerColour = (b) => b.danger || b.primary;
  var panelRadius = (b, m = 2) => px(b.radius * m);
  var textWidth2 = (s, size) => s.length * size * 0.54;
  var hstack = (key, children, style = {}) => box(key, { position: "relative", display: "flex", flexDirection: "row", alignItems: "center", ...style }, children);
  var vstack = (key, children, style = {}) => box(key, { position: "relative", display: "flex", flexDirection: "column", ...style }, children);
  var words = (key, b, value, size, opts = {}, style = {}) => text(key, value, { ...typeStyle(b, size, opts), position: "relative", ...style });
  function panel(key, b, style, children = [], level = "card") {
    return box(key, {
      background: b.surface,
      border: `2px solid ${lineColour(b)}`,
      borderRadius: panelRadius(b),
      boxShadow: panelShadow(b, level),
      boxSizing: "border-box",
      overflow: "hidden",
      ...style
    }, children);
  }
  function appear(t, start, frequency = 2.3, damping = 0.62) {
    return { k: spring(t - start, { frequency, damping }), o: clamp((t - start) / 0.18), on: t >= start };
  }
  function arrive(t, start) {
    return { k: settle(t - start), o: ease.emphasizedDecelerate(progress(t, start, dur("short4"))), on: t >= start };
  }
  var svgId = (...parts) => `fx${hashString(parts.join(":")).toString(36)}`;
  var GLYPHS = {
    chat: '<path d="M4 5h16v11H10l-5 4v-4H4z"/>',
    mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 6.5 12 13l8.5-6.5"/>',
    calendar: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    chart: '<path d="M5 20V11M12 20V5M19 20v-7"/>',
    doc: '<path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4M9 12h6M9 16h6"/>',
    video: '<rect x="3" y="7" width="12" height="10" rx="2"/><path d="m15 11 6-3v8l-6-3"/>',
    bell: '<path d="M6 16v-5a6 6 0 0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/>',
    folder: '<path d="M3 6h6l2 2h10v11H3z"/>',
    check: '<circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/>',
    users: '<circle cx="9" cy="9" r="3.5"/><path d="M3 20a6 6 0 0 1 12 0"/><circle cx="17" cy="10" r="2.5"/><path d="M16 15.5a4.5 4.5 0 0 1 5 4.5"/>',
    search: '<circle cx="11" cy="11" r="6"/><path d="m16 16 5 5"/>',
    star: '<path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>',
    link: '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    phone: '<path d="M5 4h4l2 5-2.5 1.5a11 11 0 0 0 5 5L15 13l5 2v4a2 2 0 0 1-2 2A16 16 0 0 1 3 6a2 2 0 0 1 2-2"/>',
    grid: '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    send: '<path d="M12 19V5M5.5 11.5 12 5l6.5 6.5"/>',
    sparkle: '<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 16v4M17 18h4"/>',
    mic: '<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3"/>',
    home: '<path d="M4 11 12 4l8 7v9H4z"/><path d="M10 20v-5h4v5"/>',
    inbox: '<path d="M3 13h5l1.5 3h5l1.5-3h5"/><path d="M5 5h14l2 8v6H3v-6z"/>',
    plus: '<path d="M12 5v14M5 12h14"/>'
  };
  function glyphMarkup(name, colour, width = 2) {
    const body = GLYPHS[name] || GLYPHS.grid;
    return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="100%" height="100%" fill="none" stroke="${colour}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round" style="display:block">${body}</svg>`;
  }
  var glyph2 = (key, name, colour, size, style = {}) => svg(key, glyphMarkup(name, colour), { position: "relative", width: px(size), height: px(size), flexShrink: 0, ...style });
  function checkMark(key, colour, size, k, style = {}) {
    const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="100%" height="100%" fill="none" style="display:block"><path d="M5 12.5 10 17.5 19 7" pathLength="1" stroke="${colour}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="1 1" stroke-dashoffset="${(1 - clamp(k)).toFixed(3)}"/></svg>`;
    return svg(key, markup, { position: "relative", width: px(size), height: px(size), flexShrink: 0, ...style });
  }
  function formatNumber(v, { decimals = 0, prefix = "", suffix = "", separator = ",", point = "." } = {}) {
    const neg = v < 0;
    const [whole, frac] = Math.abs(v).toFixed(decimals).split(".");
    const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, separator);
    return `${neg ? "-" : ""}${prefix}${grouped}${frac ? point + frac : ""}${suffix}`;
  }
  function cursorAt(path, t, hold = 0.26) {
    const out = { x: 0, y: 0, press: 0, ripple: -1, rippleAt: { x: 0, y: 0 }, vx: 0, vy: 0 };
    if (!path.length) return out;
    const pos = (time) => {
      if (time <= path[0].t) return [path[0].x, path[0].y];
      const last = path[path.length - 1];
      if (time >= last.t) return [last.x, last.y];
      for (let i = 0; i < path.length - 1; i++) {
        const a = path[i];
        const b = path[i + 1];
        if (time < a.t || time >= b.t) continue;
        const h = a.click ? Math.min(hold, (b.t - a.t) * 0.4) : 0;
        const k = ease.standard(progress(time, a.t + h, b.t - a.t - h));
        const dx = b.x - a.x;
        const dy = b.y - a.y;
        const side = i % 2 ? -1 : 1;
        const cx = (a.x + b.x) / 2 - dy * 0.22 * side;
        const cy = (a.y + b.y) / 2 + dx * 0.22 * side;
        const u = 1 - k;
        return [u * u * a.x + 2 * u * k * cx + k * k * b.x, u * u * a.y + 2 * u * k * cy + k * k * b.y];
      }
      return [last.x, last.y];
    };
    const [x, y] = pos(t);
    const [x0, y0] = pos(t - 1 / 30);
    out.x = x;
    out.y = y;
    out.vx = (x - x0) * 30;
    out.vy = (y - y0) * 30;
    for (const c of path) {
      if (!c.click || t < c.t) continue;
      if (t < c.t + 0.26) out.press = Math.sin(Math.PI * progress(t, c.t, 0.22));
      if (t < c.t + 0.6) {
        out.ripple = progress(t, c.t, 0.6);
        out.rippleAt = { x: c.x, y: c.y };
      }
    }
    return out;
  }
  function arrowCursor(key, b, x, y, press, size = 64) {
    const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 32" width="100%" height="100%" style="display:block;overflow:visible"><path d="M2 2v24l6.4-6.2 4.4 10.2 4.2-1.8-4.4-10H21z" fill="${b.ink}" stroke="${b.surface}" stroke-width="2" stroke-linejoin="round"/></svg>`;
    const s = size / 32;
    return svg(key, markup, {
      left: px(x - 2 * s),
      top: px(y - 2 * s),
      width: px(size * 0.75),
      height: px(size),
      zIndex: 50,
      transform: tf({ s: 1 - 0.16 * press }),
      transformOrigin: `${px(2 * s)} ${px(2 * s)}`
    });
  }
  function clickRipple(key, b, x, y, p, colour = b.primary, max = 90) {
    if (p < 0 || p >= 1) return null;
    const r = lerp(14, max, ease.standard(p));
    const flat = isFlat(b);
    return box(key, {
      left: px(x - r),
      top: px(y - r),
      width: px(2 * r),
      height: px(2 * r),
      borderRadius: "50%",
      boxSizing: "border-box",
      zIndex: 49,
      border: `${flat ? 5 : 4}px solid ${flat ? colour : rgba(colour, 0.7)}`,
      background: flat ? void 0 : rgba(colour, 0.18 * (1 - p)),
      opacity: 1 - p
    });
  }
  function fitDemo(env, node) {
    if (env.w === 1920 && env.h === 1080) return node;
    const s = Math.min(env.w / 1920, env.h / 1080);
    return layer("fit", [box("stage", {
      left: px((env.w - 1920 * s) / 2),
      top: px((env.h - 1080 * s) / 2),
      width: "1920px",
      height: "1080px",
      transform: `scale(${s})`,
      transformOrigin: "0px 0px",
      overflow: "hidden"
    }, [node])], { background: env.brand.background, overflow: "hidden" });
  }
  var demoEnv = (env) => ({ ...env, w: 1920, h: 1080 });
  function chatStream({
    t,
    env,
    question,
    answer,
    history = [],
    title,
    placeholder = "Ask anything",
    start = 0.3,
    cps = 24,
    wps = 7,
    x,
    y,
    w,
    h
  }) {
    const b = env.brand;
    const W = w ?? Math.min(env.w * 0.7, 1340);
    const H = h ?? Math.min(env.h * 0.86, 940);
    const X = x ?? (env.w - W) / 2;
    const Y = y ?? (env.h - H) / 2;
    const typedEnd = start + question.length / cps;
    const sendAt = typedEnd + 0.25;
    const sentAt = sendAt + 0.12;
    const answerAt = sentAt + 0.95;
    const typed = t < sentAt ? question.slice(0, Math.floor(clamp((t - start) * cps, 0, question.length))) : "";
    const answerWords = answer.split(/\s+/).filter(Boolean);
    const shown = Math.max(0, (t - answerAt) * wps);
    const n = Math.min(answerWords.length, Math.floor(shown));
    const streaming = t >= answerAt && n < answerWords.length;
    const userFill = b.primary;
    const bubble = (key, from, children, a2) => box(key, {
      position: "relative",
      alignSelf: from === "user" ? "flex-end" : "flex-start",
      maxWidth: "80%",
      padding: "22px 32px",
      background: from === "user" ? userFill : softColour(b),
      color: from === "user" ? onFill(b, userFill) : b.ink,
      borderRadius: from === "user" ? `${panelRadius(b, 2.2)} ${panelRadius(b, 2.2)} ${px(b.radius * 0.5)} ${panelRadius(b, 2.2)}` : `${panelRadius(b, 2.2)} ${panelRadius(b, 2.2)} ${panelRadius(b, 2.2)} ${px(b.radius * 0.5)}`,
      opacity: a2.o,
      transform: tf({ y: (1 - a2.k) * 40, s: 0.9 + 0.1 * a2.k }),
      transformOrigin: from === "user" ? "100% 100%" : "0% 100%",
      ...typeStyle(b, 40, { body: true, weight: 500, color: from === "user" ? onFill(b, userFill) : b.ink }),
      lineHeight: 1.32,
      whiteSpace: "normal"
    }, children);
    const inline = (key, value, style = {}) => text(key, value, { position: "relative", whiteSpace: "normal", ...style });
    const messages = history.map((m, i) => bubble(`h${i}`, m.from, [inline("t", m.text)], { k: 1, o: 1 }));
    if (t >= sentAt) messages.push(bubble("q", "user", [inline("t", question)], arrive(t, sentAt)));
    if (t >= sentAt + 0.3 && t < answerAt + 0.05) {
      const dots = [0, 1, 2].map((i) => {
        const bounce = Math.max(0, Math.sin((t * 2.4 - i * 0.18) * Math.PI * 2));
        return box(`d${i}`, {
          position: "relative",
          width: "16px",
          height: "16px",
          borderRadius: "50%",
          background: b.muted,
          margin: "0 6px",
          transform: tf({ y: -bounce * 10 }),
          opacity: 0.5 + 0.5 * bounce
        });
      });
      messages.push(box("think", {
        position: "relative",
        alignSelf: "flex-start",
        display: "flex",
        alignItems: "center",
        padding: "30px 30px",
        background: softColour(b),
        borderRadius: panelRadius(b, 2.2),
        opacity: arrive(t, sentAt + 0.3).o
      }, dots));
    }
    if (t >= answerAt) {
      const partial = shown - n;
      const kids = [inline("done", answerWords.slice(0, n).join(" ") + (n && n < answerWords.length ? " " : ""))];
      if (n < answerWords.length) kids.push(inline("next", answerWords[n], { opacity: clamp(partial * 1.4) }));
      if (streaming) kids.push(box("caret", {
        position: "relative",
        display: "inline-block",
        width: "14px",
        height: "38px",
        marginLeft: "8px",
        verticalAlign: "-4px",
        background: b.primary,
        borderRadius: "3px"
      }));
      messages.push(bubble("a", "assistant", kids, arrive(t, answerAt)));
    }
    const caretOn = t < sentAt && (t < typedEnd ? true : Math.floor(t * 2.2) % 2 === 0);
    const press = Math.sin(Math.PI * progress(t, sendAt, 0.2));
    const ready2 = typed.length > 0;
    const header = hstack("head", [
      box("mark", {
        position: "relative",
        width: "56px",
        height: "56px",
        borderRadius: panelRadius(b, 1),
        background: b.primary,
        display: "flex",
        alignItems: "center",
        justifyContent: "center"
      }, [glyph2("g", "sparkle", onFill(b, b.primary), 34)]),
      ...title ? [words("title", b, title, 38, { weight: 600 }, { marginLeft: "22px" })] : []
    ], { height: "108px", padding: "0 36px", borderBottom: `2px solid ${lineColour(b)}`, flexShrink: 0 });
    const input = hstack("input", [
      box("field", { position: "relative", flex: 1, display: "flex", alignItems: "center", overflow: "hidden" }, [
        words("txt", b, typed || placeholder, 40, { body: true, weight: 500, color: typed ? b.ink : b.muted }),
        ...caretOn ? [box("caret", {
          position: "relative",
          width: "4px",
          height: "48px",
          marginLeft: typed ? "4px" : "0px",
          background: b.primary,
          order: typed ? 0 : -1,
          marginRight: typed ? "0px" : "6px"
        })] : []
      ]),
      box(
        "send",
        {
          position: "relative",
          width: "84px",
          height: "84px",
          borderRadius: "50%",
          background: ready2 ? b.primary : soft2Colour(b),
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          flexShrink: 0,
          transform: tf({ s: 1 - 0.12 * press })
        },
        [glyph2("g", "send", ready2 ? onFill(b, b.primary) : b.surface, 44)]
      )
    ], {
      margin: "0 32px 32px",
      height: "120px",
      padding: "0 18px 0 36px",
      border: `2px solid ${ready2 ? b.primary : lineColour(b)}`,
      borderRadius: px(Math.min(60, b.radius * 3)),
      flexShrink: 0,
      background: b.surface,
      boxSizing: "border-box"
    });
    const area = vstack("msgs", messages, { flex: 1, justifyContent: "flex-end", gap: "24px", padding: "32px 40px", overflow: "hidden" });
    const a = arrive(t, 0);
    return layer("chat", [
      panel("window", b, {
        left: px(X),
        top: px(Y),
        width: px(W),
        height: px(H),
        display: "flex",
        flexDirection: "column",
        opacity: a.o,
        transform: tf({ y: (1 - a.k) * 60, s: 0.96 + 0.04 * a.k })
      }, [header, area, input], "dialog")
    ]);
  }
  function thinkingSteps({ t, env, steps, start = 0.2, each = 0.9, title, x, y, w }) {
    const b = env.brand;
    const flat = isFlat(b);
    const W = w ?? Math.min(env.w * 0.6, 1160);
    const rowH = 104;
    const H = steps.length * rowH + 80 + (title ? 90 : 0);
    const X = x ?? (env.w - W) / 2;
    const Y = y ?? (env.h - H) / 2;
    const rows = [];
    steps.forEach((s, i) => {
      const at = start + i * each;
      if (t < at) return;
      const doneAt = at + each;
      const done = t >= doneAt && (i < steps.length - 1 || t >= doneAt);
      const a = arrive(t, at);
      const icon = done ? box(
        "ok",
        {
          position: "relative",
          width: "56px",
          height: "56px",
          borderRadius: "50%",
          background: successColour(b),
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          flexShrink: 0,
          transform: tf({ s: 0.6 + 0.4 * settle(t - doneAt) })
        },
        [checkMark("c", onFill(b, successColour(b)), 38, ease.standard(progress(t, doneAt + 0.05, dur("medium2"))))]
      ) : svg(
        "spin",
        `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 56 56" width="100%" height="100%" style="display:block"><circle cx="28" cy="28" r="22" fill="none" stroke="${soft2Colour(b)}" stroke-width="6"/><circle cx="28" cy="28" r="22" fill="none" stroke="${b.primary}" stroke-width="6" stroke-linecap="round" stroke-dasharray="40 200"/></svg>`,
        { position: "relative", width: "56px", height: "56px", flexShrink: 0, transform: `rotate(${(t - at) * 400 % 360}deg)` }
      );
      const ts = typeStyle(b, 40, { body: true, weight: 500, color: done ? b.ink : b.muted });
      let label;
      if (done) label = words("l", b, s, 40, { body: true, weight: 500, color: b.ink });
      else if (flat) {
        const c = (t - at) / 1.1 % 1;
        const lo = clamp(c * 1.4 - 0.3, 0, 1) * 100;
        const hi = clamp(c * 1.4, 0, 1) * 100;
        label = box("l", { position: "relative" }, [
          text("base", s, { ...ts, position: "relative" }),
          text("band", s, { ...ts, color: b.primary, position: "absolute", left: "0px", top: "0px", clipPath: `inset(-10% ${(100 - hi).toFixed(1)}% -10% ${lo.toFixed(1)}%)` })
        ]);
      } else {
        const pos = 100 - (t - at) / 1.1 % 1 * 100;
        label = text("l", s, {
          ...ts,
          position: "relative",
          color: "transparent",
          backgroundImage: `linear-gradient(100deg, ${b.muted} 0%, ${b.muted} 38%, ${b.primary} 50%, ${b.muted} 62%, ${b.muted} 100%)`,
          backgroundSize: "260% 100%",
          backgroundPosition: `${pos.toFixed(1)}% 0%`,
          WebkitBackgroundClip: "text",
          backgroundClip: "text"
        });
      }
      rows.push(hstack(
        `r${i}`,
        [icon, box("gap", { position: "relative", width: "30px", flexShrink: 0 }), label],
        { height: px(rowH), opacity: a.o, transform: tf({ y: (1 - a.k) * 30 }) }
      ));
    });
    const head = title ? [hstack(
      "title",
      [glyph2("g", "sparkle", b.primary, 44), words("t", b, title, 40, { weight: 600 }, { marginLeft: "18px" })],
      { height: "90px" }
    )] : [];
    const shownRows = steps.reduce((m, _s, i) => m + settle(t - (start + i * each)) * (t >= start + i * each ? 1 : 0), 0);
    const Hnow = 80 + (title ? 90 : 0) + Math.max(0.6, shownRows) * rowH;
    return layer("thinking", [
      panel(
        "card",
        b,
        { left: px(X), top: px(Y), width: px(W), height: px(Hnow), padding: "40px 48px", display: "flex", flexDirection: "column" },
        [...head, ...rows]
      )
    ]);
  }
  function cardsBuild({ t, env, items, start = 0.2, span, columns = 1, x, y, w, cardH = 150, gap = 24 }) {
    const b = env.brand;
    const W = w ?? Math.min(env.w * (columns > 1 ? 0.8 : 0.6), columns > 1 ? 1500 : 1160);
    const rowsN = Math.ceil(items.length / columns);
    const H = rowsN * cardH + (rowsN - 1) * gap;
    const X = x ?? (env.w - W) / 2;
    const Y = y ?? (env.h - H) / 2;
    const cw = (W - (columns - 1) * gap) / columns;
    const cards = items.map((it, i) => {
      const at = start + (span === void 0 ? i * staggerStep() : items.length <= 1 ? 0 : span * i / (items.length - 1));
      const a = arrive(t, at);
      const col = i % columns;
      const row2 = Math.floor(i / columns);
      const iconFill = i % 3 === 1 ? b.primary : softColour(b);
      return panel(`c${i}`, b, {
        left: px(col * (cw + gap)),
        top: px(row2 * (cardH + gap)),
        width: px(cw),
        height: px(cardH),
        display: "flex",
        flexDirection: "row",
        alignItems: "center",
        padding: "0 36px",
        gap: "28px",
        opacity: a.o,
        transform: tf({ y: (1 - a.k) * 56, s: 0.96 + 0.04 * a.k }),
        transformOrigin: "50% 100%"
      }, [
        box("icon", {
          position: "relative",
          width: px(cardH * 0.56),
          height: px(cardH * 0.56),
          borderRadius: panelRadius(b, 1.4),
          background: iconFill,
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          flexShrink: 0
        }, [glyph2("g", it.icon || "doc", iconFill === b.primary ? onFill(b, b.primary) : b.primary, cardH * 0.3)]),
        vstack("txt", [
          words("t", b, it.title, 40, { weight: 600 }, { overflow: "hidden", textOverflow: "ellipsis" }),
          ...it.detail ? [words("d", b, it.detail, 32, { body: true, weight: 500, color: b.muted }, { marginTop: "8px", overflow: "hidden", textOverflow: "ellipsis" })] : []
        ], { flex: 1, minWidth: "0px" }),
        ...it.value ? [words("v", b, it.value, 44, { weight: 700, color: b.primary }, { flexShrink: 0 })] : []
      ]);
    });
    return layer("cards", [box("grid", { left: px(X), top: px(Y), width: px(W), height: px(H) }, cards)]);
  }
  function buttonFaces(b, label, done, s, size, colour) {
    const k = ease.standard(clamp(s));
    return [
      hstack("f1", [words("l", b, label, size, { weight: 600, color: colour })], {
        position: "absolute",
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        justifyContent: "center",
        opacity: 1 - k,
        transform: tf({ y: -40 * k })
      }),
      hstack(
        "f2",
        [checkMark("c", colour, size * 1.05, progress(s, 0.25, 0.6)), words("l", b, done, size, { weight: 600, color: colour }, { marginLeft: "14px" })],
        { position: "absolute", left: "0px", top: "0px", width: "100%", height: "100%", justifyContent: "center", opacity: k, transform: tf({ y: 40 * (1 - k) }) }
      )
    ];
  }
  function listCollapse({ t, env, items, action, done, start = 0.2, collapseAt, pressAt, cursor = true, x, y, w }) {
    const b = env.brand;
    const cx = x ?? env.w / 2;
    const cy = y ?? env.h / 2;
    const W0 = w ?? Math.min(env.w * 0.6, 1100);
    const rowH = 112;
    const pad = 24;
    const H0 = items.length * rowH + pad * 2;
    const cAt = collapseAt ?? start + items.length * 0.12 + 1;
    const pAt = pressAt ?? cAt + 1.3;
    const H1 = 124;
    const W1 = textWidth2(action, 44) + 140;
    const W2 = textWidth2(done, 44) + 200;
    const kc = ease.inOutCubic(progress(t, cAt, 0.55));
    const ks = clamp(spring(t - cAt, { frequency: 1.7, damping: 0.68 }), 0, 1.08);
    const doneAt = pAt + 0.12;
    const kd = spring(t - doneAt, { frequency: 1.9, damping: 0.66 });
    const W = t < doneAt ? lerp(W0, W1, ks) : lerp(W1, W2, kd);
    const H = lerp(H0, H1, Math.min(1, ks));
    const press = Math.sin(Math.PI * progress(t, pAt, 0.22));
    const fill = t < doneAt ? mixColor(b.surface, b.primary, clamp(kc * 1.3)) : mixColor(b.primary, successColour(b), progress(t, doneAt, 0.3));
    const radius = lerp(b.radius * 2, Math.min(H1 / 2, b.radius * 2.5), kc);
    const rows = items.map((it, i) => {
      const a = appear(t, start + i * 0.12);
      const top = lerp(pad + i * rowH, (H - rowH) / 2, kc);
      return hstack(`r${i}`, [
        box("box", {
          position: "relative",
          width: "48px",
          height: "48px",
          borderRadius: px(Math.max(6, b.radius * 0.6)),
          border: `4px solid ${b.primary}`,
          boxSizing: "border-box",
          flexShrink: 0
        }),
        words("t", b, it, 40, { body: true, weight: 500 }, { marginLeft: "28px", overflow: "hidden", textOverflow: "ellipsis" })
      ], {
        position: "absolute",
        left: px((W - (W0 - pad * 2)) / 2 + 24),
        top: px(top),
        width: px(W0 - pad * 2 - 48),
        height: px(rowH),
        borderBottom: i < items.length - 1 ? `2px solid ${rgba(lineColour(b), 1 - kc)}` : void 0,
        boxSizing: "border-box",
        opacity: a.o * (1 - clamp(kc * 1.8)),
        transform: tf({ y: (1 - a.k) * 40, s: 1 - 0.2 * kc })
      });
    });
    const faces = kc > 0.4 ? [box(
      "faces",
      { left: "0px", top: "0px", width: "100%", height: "100%", opacity: clamp((kc - 0.5) * 2.5) },
      buttonFaces(b, action, done, progress(t, doneAt, 0.4), 44, onFill(b, t < doneAt ? b.primary : successColour(b)))
    )] : [];
    const root = [
      box("btn", {
        left: px(cx - W / 2),
        top: px(cy - H / 2),
        width: px(W),
        height: px(H),
        background: fill,
        borderRadius: px(radius),
        overflow: "hidden",
        border: `2px solid ${mixColor(lineColour(b), fill, kc)}`,
        boxSizing: "border-box",
        boxShadow: panelShadow(b),
        transform: tf({ s: 1 - 0.06 * press })
      }, [...rows, ...faces])
    ];
    if (cursor) {
      const path = [{ t: cAt + 0.4, x: cx + W0 * 0.45, y: cy + H0 * 0.5 + 80 }, { t: pAt, x: cx + 20, y: cy + 16, click: true }, { t: pAt + 1.2, x: cx + 60, y: cy + 90 }];
      const c = cursorAt(path, t);
      const r = clickRipple("rip", b, c.rippleAt.x, c.rippleAt.y, c.ripple, b.surface);
      if (r) root.push(r);
      if (t >= cAt + 0.3) root.push({ ...arrowCursor("cursor", b, c.x, c.y, c.press), style: { ...arrowCursor("cursor", b, c.x, c.y, c.press).style, opacity: progress(t, cAt + 0.3, 0.2) } });
    }
    return layer("collapse", root);
  }
  function buttonPress({ t, env, label, doneLabel, at = 1, x, y, size = 44, cursor = true, from, doneColour }) {
    const b = env.brand;
    const cx = x ?? env.w / 2;
    const cy = y ?? env.h / 2;
    const H = size * 2.7;
    const W1 = textWidth2(label, size) + size * 3.2;
    const W2 = textWidth2(doneLabel, size) + size * 4.4;
    const doneAt = at + 0.14;
    const kd = settle(t - doneAt);
    const W = t < doneAt ? W1 : lerp(W1, W2, kd);
    const target = doneColour || successColour(b);
    const fill = mixColor(b.primary, target, progress(t, doneAt, 0.3));
    const press = Math.sin(Math.PI * progress(t, at, 0.22));
    const flat = isFlat(b);
    const hover = cursor ? clamp((t - (at - 0.25)) / 0.25) * (1 - progress(t, at, 0.1)) : 0;
    const kids = buttonFaces(b, label, doneLabel, progress(t, doneAt, 0.42), size, onFill(b, t < doneAt ? b.primary : target));
    const rp = progress(t, at, 0.55);
    if (t >= at && rp < 1) {
      const r = lerp(10, W * 0.8, ease.standard(rp));
      kids.unshift(box("ripple", {
        left: px(W / 2 - r),
        top: px(H / 2 - r),
        width: px(2 * r),
        height: px(2 * r),
        borderRadius: "50%",
        background: flat ? mixColor(b.primary, b.surface, 0.18) : rgba(b.surface, 0.3),
        opacity: 1 - rp
      }));
    }
    const root = [
      box("btn", {
        left: px(cx - W / 2),
        top: px(cy - H / 2),
        width: px(W),
        height: px(H),
        background: hover > 0 && t < at ? mixColor(fill, b.deep, 0.12 * hover) : fill,
        borderRadius: px(Math.min(H / 2, b.radius * 2)),
        overflow: "hidden",
        boxShadow: panelShadow(b),
        transform: tf({ s: 1 - 0.07 * press })
      }, kids)
    ];
    if (cursor) {
      const s0 = from ?? { x: cx + W1 * 0.9, y: cy + H * 2.2 };
      const c = cursorAt([
        { t: Math.max(0, at - 0.9), x: s0.x, y: s0.y },
        { t: at, x: cx + W1 * 0.18, y: cy + H * 0.12, click: true },
        { t: at + 1.3, x: cx + W1 * 0.4, y: cy + H * 1.1 }
      ], t);
      root.push(arrowCursor("cursor", b, c.x, c.y, c.press));
    }
    return layer("button", root);
  }
  function countUp({ key = "count", t, env, value, from = 0, start = 0.2, dur: dur2 = 1.6, format = {}, size = 120, label, x, y, align = "center", colour }) {
    const b = env.brand;
    const k = ease.emphasizedDecelerate(progress(t, start, dur2));
    const v = lerp(from, value, k);
    const a = arrive(t, start - 0.15);
    return vstack(key, [
      words("n", b, formatNumber(v, format), size, { weight: 700, color: colour ?? b.ink }, { fontVariantNumeric: "tabular-nums", lineHeight: 1 }),
      ...label ? [words("l", b, labelCase(b, label), 34, { body: true, weight: 500, color: b.muted }, { marginTop: "14px" })] : []
    ], {
      position: "absolute",
      left: px(x ?? env.w / 2),
      top: px(y ?? env.h / 2),
      alignItems: align === "center" ? "center" : "flex-start",
      transform: `${align === "center" ? "translate(-50%, -50%) " : "translateY(-50%) "}${tf({ y: (1 - a.k) * 30 })}`,
      opacity: a.o
    });
  }
  function gauge({ key = "gauge", t, env, value, max = 100, start = 0.2, dur: dur2 = 1.6, format = {}, label, x, y, size = 560 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const cx = x ?? env.w / 2;
    const cy = y ?? env.h / 2;
    const k = ease.emphasizedDecelerate(progress(t, start, dur2));
    const frac = clamp(value / max) * k;
    const S = size;
    const r = S * 0.4;
    const sw = S * 0.075;
    const a0 = 150;
    const sweep = 240;
    const pt = (deg, rad) => {
      const a2 = deg * Math.PI / 180;
      return [S / 2 + rad * Math.cos(a2), S / 2 + rad * Math.sin(a2)];
    };
    const [sx, sy] = pt(a0, r);
    const [ex, ey] = pt(a0 + sweep, r);
    const arc = `M${sx.toFixed(1)} ${sy.toFixed(1)} A${r} ${r} 0 1 1 ${ex.toFixed(1)} ${ey.toFixed(1)}`;
    const gid = svgId("gauge", b.primary, S);
    const strokeV = flat ? b.primary : `url(#${gid})`;
    const ticks = [];
    const nT = 25;
    for (let i = 0; i < nT; i++) {
      const f = i / (nT - 1);
      const [x1, y1] = pt(a0 + sweep * f, r + sw * 0.95);
      const [x2, y2] = pt(a0 + sweep * f, r + sw * (i % 4 === 0 ? 1.6 : 1.35));
      ticks.push(`<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="${f <= frac + 1e-6 && frac > 0 ? b.primary : lineColour(b)}" stroke-width="${S * 8e-3}" stroke-linecap="round"/>`);
    }
    const [hx, hy] = pt(a0 + sweep * frac, r);
    const head = frac > 3e-3 ? (flat ? "" : `<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="${sw * 0.95}" fill="${rgba(emphasis(b), 0.22)}"/>`) + `<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="${sw * 0.36}" fill="${b.surface}" stroke="${flat ? b.primary : emphasis(b)}" stroke-width="${sw * 0.14}"/>` : "";
    const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${S} ${S}" width="100%" height="100%" style="display:block;overflow:visible">` + (flat ? "" : `<defs><linearGradient id="${gid}" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="${b.primary}"/><stop offset="1" stop-color="${emphasis(b)}"/></linearGradient></defs>`) + `<path d="${arc}" fill="none" stroke="${soft2Colour(b)}" stroke-width="${sw}" stroke-linecap="round"/>` + (frac > 3e-3 ? `<path d="${arc}" pathLength="1" fill="none" stroke="${strokeV}" stroke-width="${sw}" stroke-linecap="round" stroke-dasharray="${frac.toFixed(4)} 2"/>` : "") + ticks.join("") + head + "</svg>";
    const a = arrive(t, 0);
    return layer(key, [
      box("dial", { left: px(cx - S / 2), top: px(cy - S / 2), width: px(S), height: px(S), opacity: a.o, transform: tf({ s: 0.9 + 0.1 * a.k }) }, [
        svg("arc", markup, { left: "0px", top: "0px", width: "100%", height: "100%" }),
        vstack("mid", [
          words("n", b, formatNumber(lerp(0, value, k), format), S * 0.22, { weight: 700 }, { fontVariantNumeric: "tabular-nums", lineHeight: 1 }),
          ...label ? [words("l", b, labelCase(b, label), Math.max(32, S * 0.06), { body: true, weight: 500, color: b.muted }, { marginTop: px(S * 0.03) })] : []
        ], { left: "0px", top: "0px", width: "100%", height: "100%", alignItems: "center", justifyContent: "center", position: "absolute" })
      ])
    ]);
  }
  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    for (const m of [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]) if (m * p >= v) return m * p;
    return 10 * p;
  }
  function smoothSamples(pts, steps = 20) {
    if (pts.length < 2) return pts.slice();
    const out = [];
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[i + 2] || p2;
      for (let s = 0; s < steps; s++) {
        const u = s / steps;
        const u2 = u * u;
        const u3 = u2 * u;
        const f = (a, b0, c, d) => 0.5 * (2 * b0 + (-a + c) * u + (2 * a - 5 * b0 + 4 * c - d) * u2 + (-a + 3 * b0 - 3 * c + d) * u3);
        out.push([f(p0[0], p1[0], p2[0], p3[0]), f(p0[1], p1[1], p2[1], p3[1])]);
      }
    }
    out.push(pts[pts.length - 1]);
    return out;
  }
  function partialLine(samples, k) {
    if (k <= 0) return [samples[0]];
    const idx = clamp(k) * (samples.length - 1);
    const i = Math.floor(idx);
    const out = samples.slice(0, i + 1);
    if (i < samples.length - 1) {
      const f = idx - i;
      out.push([lerp(samples[i][0], samples[i + 1][0], f), lerp(samples[i][1], samples[i + 1][1], f)]);
    }
    return out;
  }
  var pathOf2 = (pts) => pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("");
  function chartDraw({ t, env, series, labels = [], kind = "area", start = 0.2, dur: dur2 = 1.8, title, format = {}, x, y, w, h, min, max, panelStyle = {} }) {
    const b = env.brand;
    const flat = isFlat(b);
    const W = w ?? Math.min(env.w * 0.72, 1400);
    const H = h ?? Math.min(env.h * 0.74, 800);
    const X = x ?? (env.w - W) / 2;
    const Y = y ?? (env.h - H) / 2;
    const all = series.flatMap((s) => s.values);
    const lo = min ?? Math.min(0, ...all);
    const hi = max ?? niceMax(Math.max(...all));
    const padX = 44;
    const headH = title || series.some((s) => s.label) ? 96 : 30;
    const yLabelW = 40 + Math.max(...[hi, (hi + lo) / 2, lo].map((v) => textWidth2(formatNumber(v, { ...format, decimals: 0 }), 32)));
    const plot = { x: padX + yLabelW, y: headH + 24, w: W - padX * 2 - yLabelW, h: H - headH - 24 - 40 - 64 };
    const colours = [b.primary, b.deep === b.ink ? mixColor(b.muted, b.surface, 0.25) : b.deep, emphasis(b)];
    const kids = [];
    if (title || series.some((s) => s.label)) {
      kids.push(hstack("head", [
        ...title ? [words("title", b, title, 40, { weight: 600 }, { flex: 1 })] : [box("sp", { position: "relative", flex: 1 })],
        ...series.filter((s) => s.label).flatMap((s, i) => [
          box(`dot${i}`, { position: "relative", width: "22px", height: "22px", borderRadius: "50%", background: s.colour || colours[i % colours.length], marginLeft: i ? "30px" : "0px" }),
          words(`lg${i}`, b, s.label, 32, { body: true, weight: 500, color: b.muted }, { marginLeft: "12px" })
        ])
      ], { position: "absolute", left: px(padX), top: "34px", width: px(W - padX * 2) }));
    }
    const grid = [];
    const yVals = [lo, (lo + hi) / 2, hi];
    for (let i = 0; i <= 4; i++) {
      const gy = plot.h * (1 - i / 4);
      grid.push(`<line x1="0" y1="${gy.toFixed(1)}" x2="${plot.w}" y2="${gy.toFixed(1)}" stroke="${i === 0 ? lineColour(b) : softColour(b)}" stroke-width="${i === 0 ? 3 : 2}"/>`);
    }
    yVals.forEach((v, i) => kids.push(words(
      `y${i}`,
      b,
      formatNumber(v, { ...format, decimals: 0 }),
      32,
      { body: true, weight: 500, color: b.muted },
      { position: "absolute", left: px(padX), top: px(plot.y + plot.h * (1 - (v - lo) / (hi - lo || 1)) - 18), width: px(yLabelW - 24), textAlign: "right" }
    )));
    const n = Math.max(...series.map((s) => s.values.length));
    const xAt = (i) => n <= 1 ? plot.w / 2 : plot.w * i / (n - 1);
    const yAt = (v) => plot.h * (1 - (v - lo) / (hi - lo || 1));
    const maxLabels = Math.max(2, Math.floor(plot.w / (Math.max(...labels.map((l) => textWidth2(l, 32)), 40) + 30)));
    const every = Math.max(1, Math.ceil(labels.length / maxLabels));
    labels.forEach((l, i) => {
      if (i % every) return;
      kids.push(words(`x${i}`, b, l, 32, { body: true, weight: 500, color: b.muted }, {
        position: "absolute",
        left: px(plot.x + xAt(i) - 100),
        top: px(plot.y + plot.h + 20),
        width: "200px",
        textAlign: "center"
      }));
    });
    const body = [];
    const gid = svgId("area", b.primary, W, H);
    let headPt = null;
    let headVal = 0;
    series.forEach((s, si) => {
      const pts = s.values.map((v, i) => [xAt(i), yAt(v)]);
      const samples = smoothSamples(pts);
      const k = ease.standard(progress(t, start + si * 0.25, dur2));
      if (k <= 0) return;
      const part = partialLine(samples, k);
      const col = s.colour || colours[si % colours.length];
      if (si === 0 && kind === "area" && part.length > 1) {
        const last = part[part.length - 1];
        body.push(`<path d="${pathOf2(part)}L${last[0].toFixed(1)} ${plot.h}L${part[0][0].toFixed(1)} ${plot.h}Z" fill="${flat ? mixColor(col, b.surface, 0.86) : `url(#${gid})`}"/>`);
      }
      body.push(`<path d="${pathOf2(part)}" fill="none" stroke="${col}" stroke-width="${si === 0 ? 7 : 5}" stroke-linecap="round" stroke-linejoin="round"${si > 0 ? ' stroke-dasharray="2 14"' : ""}/>`);
      if (si === 0) {
        headPt = part[part.length - 1];
        const fi = clamp(headPt[0] / plot.w) * (s.values.length - 1);
        const i0 = Math.floor(fi);
        headVal = lerp(s.values[i0], s.values[Math.min(s.values.length - 1, i0 + 1)], fi - i0);
      }
    });
    if (headPt) {
      const [hx, hy] = headPt;
      if (!flat) body.push(`<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="22" fill="${rgba(b.primary, 0.18)}"/>`);
      body.push(`<circle cx="${hx.toFixed(1)}" cy="${hy.toFixed(1)}" r="12" fill="${b.surface}" stroke="${b.primary}" stroke-width="6"/>`);
    }
    const defs = flat ? "" : `<defs><linearGradient id="${gid}" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${rgba(b.primary, 0.32)}"/><stop offset="1" stop-color="${rgba(b.primary, 0)}"/></linearGradient></defs>`;
    kids.push(svg(
      "plot",
      `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${plot.w.toFixed(1)} ${plot.h.toFixed(1)}" width="100%" height="100%" style="display:block;overflow:visible">${defs}${grid.join("")}${body.join("")}</svg>`,
      { left: px(plot.x), top: px(plot.y), width: px(plot.w), height: px(plot.h), overflow: "visible" }
    ));
    if (headPt) {
      const [hx, hy] = headPt;
      const tag = formatNumber(headVal, format);
      const tw = textWidth2(tag, 34) + 44;
      const tagX = clamp(plot.x + hx - tw / 2, 10, W - tw - 10);
      const above = plot.y + hy - 104;
      kids.push(box("tag", {
        left: px(tagX),
        top: px(above < headH - 10 ? plot.y + hy + 36 : above),
        height: "66px",
        padding: "0 22px",
        boxSizing: "border-box",
        minWidth: px(tw),
        background: b.deep,
        borderRadius: panelRadius(b, 1),
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        opacity: ease.emphasizedDecelerate(progress(t, start, dur("short4")))
      }, [words("v", b, tag, 34, { weight: 600, color: onFill(b, b.deep) }, { fontVariantNumeric: "tabular-nums" })]));
    }
    return panel("chart", b, { left: px(X), top: px(Y), width: px(W), height: px(H), overflow: "visible", ...panelStyle }, kids);
  }
  function viewTransform(env, rect, fill, k) {
    const sT = Math.max(1, Math.min(env.w * fill / rect.w, env.h * fill / rect.h));
    const s = Math.pow(sT, clamp(k, -0.2, 1.2));
    const wgt = sT === 1 ? k : (s - 1) / (sT - 1);
    const fx = lerp(env.w / 2, rect.x + rect.w / 2, wgt);
    const fy = lerp(env.h / 2, rect.y + rect.h / 2, wgt);
    const tx = env.w / 2 - fx * s;
    const ty = env.h / 2 - fy * s;
    return { transform: `translate(${px(tx)}, ${px(ty)}) scale(${s.toFixed(4)})`, s, tx, ty };
  }
  function focusRing(key, b, r, s, k) {
    const width = 6 / s;
    const m = 14 / s;
    return box(key, {
      left: px(r.x - m),
      top: px(r.y - m),
      width: px(r.w + 2 * m),
      height: px(r.h + 2 * m),
      boxSizing: "border-box",
      border: `${width.toFixed(2)}px solid ${b.primary}`,
      borderRadius: px(b.radius * 2 + m),
      opacity: clamp(k * 2),
      transform: tf({ s: lerp(1.12, 1, ease.emphasizedDecelerate(clamp(k))) })
    });
  }
  function macroZoom({ t, env, scene, rect, start = 0.3, dur: dur2 = 1.4, fill = 0.62, ring = true }) {
    const k = ease.emphasized(progress(t, start, dur2));
    const drift = 0.03 * progress(t, start + dur2, 3);
    const v = viewTransform(env, rect, fill, k + drift);
    const inner = [scene];
    if (ring) inner.push(focusRing("ring", env.brand, rect, v.s, progress(t, start + dur2 * 0.85, 0.4)));
    return layer(
      "macro",
      [box("cam", { left: "0px", top: "0px", width: px(env.w), height: px(env.h), transformOrigin: "0px 0px", transform: v.transform }, inner)],
      { overflow: "hidden", background: env.brand.background }
    );
  }
  function zoomPullBack({ t, env, scene, rect, start = 0, hold = 0.9, dur: dur2 = 1.3, fill = 0.7 }) {
    const out = ease.standard(progress(t, start + hold, dur2));
    const push = 0.06 * ease.standard(progress(t, start, hold + dur2 * 0.3));
    const k = (1 + push) * (1 - out);
    const v = viewTransform(env, rect, fill, k);
    return layer(
      "pullback",
      [box("cam", { left: "0px", top: "0px", width: px(env.w), height: px(env.h), transformOrigin: "0px 0px", transform: v.transform }, [scene])],
      { overflow: "hidden", background: env.brand.background }
    );
  }
  function panelTilt({ t, env, panel: content, w, h, start = 0, dur: dur2 = 2.2, from = { rx: 30, ry: -38, r: 6 }, to = { rx: 8, ry: 12, r: -1 }, dolly = 380, x, y }) {
    const b = env.brand;
    const k = ease.inOutCubic(progress(t, start, dur2));
    const sp = spring(t - start, { frequency: 0.55, damping: 0.8 });
    const kk = clamp(lerp(k, sp, 0.4), 0, 1.05);
    const rx = lerp(from.rx, to.rx, kk) + noise(t * 0.4, 3) * 1.5;
    const ry = lerp(from.ry, to.ry, kk) + noise(t * 0.35, 7) * 2;
    const rz = lerp(from.r ?? 0, to.r ?? 0, kk);
    const z = lerp(-dolly, 0, ease.outCubic(progress(t, start, dur2 * 1.2))) + 40 * progress(t, start + dur2, 4);
    const cx = x ?? env.w / 2;
    const cy = y ?? env.h / 2;
    const tilt = (key, extra = "") => `translate3d(0px, 0px, ${px(z)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) rotate(${rz.toFixed(2)}deg)${extra}`;
    const kids = [];
    if (!isFlat(b)) {
      kids.push(box("reflect", {
        left: px(cx - w / 2),
        top: px(cy + h / 2 + 24),
        width: px(w),
        height: px(h),
        transformOrigin: `50% ${px(-h / 2 - 24)}`,
        transform: tilt("r", " scaleY(-1)"),
        opacity: 0.18,
        maskImage: "linear-gradient(to top, rgba(0,0,0,0.9), rgba(0,0,0,0) 55%)",
        WebkitMaskImage: "linear-gradient(to top, rgba(0,0,0,0.9), rgba(0,0,0,0) 55%)",
        pointerEvents: "none"
      }, [content]));
    }
    kids.push(box("panel", {
      left: px(cx - w / 2),
      top: px(cy - h / 2),
      width: px(w),
      height: px(h),
      transformOrigin: "50% 50%",
      transform: tilt("p"),
      opacity: progress(t, start, 0.3)
    }, [content]));
    return layer(
      "tilt",
      [box("persp", { left: "0px", top: "0px", width: "100%", height: "100%", perspective: "2200px", perspectiveOrigin: "50% 45%" }, kids)],
      { overflow: "hidden" }
    );
  }
  function cameraFollow({ t, env, scene, path, zoom = 1.7, lag = 0.3 }) {
    const b = env.brand;
    const c = cursorAt(path, t);
    let fx = 0;
    let fy = 0;
    const N = 8;
    for (let i = 0; i < N; i++) {
      const p = cursorAt(path, t - lag * i / (N - 1));
      fx += p.x / N;
      fy += p.y / N;
    }
    const t0 = path.length ? path[0].t : 0;
    const t1 = path.length ? path[path.length - 1].t : 1;
    const kz = ease.standard(progress(t, t0 - 0.2, Math.max(0.6, (t1 - t0) * 0.55)));
    const s = lerp(1, zoom, kz);
    const wgt = zoom === 1 ? 0 : (s - 1) / (zoom - 1);
    const vx = lerp(env.w / 2, fx, wgt);
    const vy = lerp(env.h / 2, fy, wgt);
    const tx = clamp(env.w / 2 - vx * s, env.w - env.w * s, 0);
    const ty = clamp(env.h / 2 - vy * s, env.h - env.h * s, 0);
    const node = typeof scene === "function" ? scene(t) : scene;
    const kids = [box("cam", {
      left: "0px",
      top: "0px",
      width: px(env.w),
      height: px(env.h),
      transformOrigin: "0px 0px",
      transform: `translate(${px(tx)}, ${px(ty)}) scale(${s.toFixed(4)})`
    }, [node])];
    const r = clickRipple("rip", b, tx + c.rippleAt.x * s, ty + c.rippleAt.y * s, c.ripple);
    if (r) kids.push(r);
    kids.push(arrowCursor("cursor", b, tx + c.x * s, ty + c.y * s, c.press, 64));
    return layer("follow", kids, { overflow: "hidden", background: b.background });
  }
  function pointer({ t, env, path, label, size = 64, colour }) {
    const b = env.brand;
    const fill = colour ?? b.primary;
    const c = cursorAt(path, t);
    const lean = clamp(c.vx / 1600, -1, 1) * 14;
    const s = size / 32;
    const markup = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32" width="100%" height="100%" style="display:block;overflow:visible"><path d="M4 3.5 28.5 13.2c1.2.5 1.1 2.2-.1 2.6l-10 3.1-3.2 9.9c-.4 1.2-2.1 1.3-2.6.1L3 4.6c-.3-.7.3-1.4 1-1.1z" fill="${fill}" stroke="${b.surface}" stroke-width="2.4" stroke-linejoin="round"/></svg>`;
    const kids = [];
    const r = clickRipple("rip", b, c.rippleAt.x, c.rippleAt.y, c.ripple, fill, 70);
    if (r) kids.push(r);
    kids.push(box("ptr", {
      left: px(c.x - 4 * s),
      top: px(c.y - 3.5 * s),
      width: px(size),
      height: px(size),
      transformOrigin: `${px(4 * s)} ${px(3.5 * s)}`,
      transform: tf({ r: lean, s: 1 - 0.18 * c.press }),
      zIndex: 50
    }, [
      svg("shape", markup, { left: "0px", top: "0px", width: "100%", height: "100%" }),
      ...label ? [box("tag", {
        left: px(size * 0.7),
        top: px(size * 0.82),
        height: "58px",
        padding: "0 22px",
        background: fill,
        borderRadius: px(Math.min(29, b.radius * 1.5)),
        display: "flex",
        alignItems: "center",
        boxSizing: "border-box",
        transform: tf({ r: -lean })
      }, [words("l", b, label, 32, { weight: 600, color: onFill(b, fill) })])] : []
    ]));
    return layer("pointer", kids);
  }
  function connectors({ t, env, nodes, links, start = 0.2, nodeSpan = 0.6, linkDur = 0.55, linkGap = 0.25, vertical = false }) {
    const b = env.brand;
    const at = new Map(nodes.map((n, i) => [n.id, start + (nodes.length <= 1 ? 0 : nodeSpan * i / (nodes.length - 1))]));
    const pos = new Map(nodes.map((n) => [n.id, n]));
    const linksStart = start + nodeSpan + 0.3;
    const paths = [];
    links.forEach((l, i) => {
      const a = pos.get(l.from);
      const c = pos.get(l.to);
      if (!a || !c) return;
      const s0 = Math.max(linksStart + i * linkGap, (at.get(l.to) ?? 0) + 0.2);
      const k = ease.inOutCubic(progress(t, s0, linkDur));
      if (k <= 0) return;
      const horiz = vertical ? false : Math.abs(c.x - a.x) >= Math.abs(c.y - a.y) * 0.6;
      const c1 = horiz ? [a.x + (c.x - a.x) * 0.5, a.y] : [a.x, a.y + (c.y - a.y) * 0.5];
      const c2 = horiz ? [c.x - (c.x - a.x) * 0.5, c.y] : [c.x, c.y - (c.y - a.y) * 0.5];
      const d = `M${a.x} ${a.y}C${c1[0]} ${c1[1]} ${c2[0]} ${c2[1]} ${c.x} ${c.y}`;
      paths.push(`<path d="${d}" pathLength="1" fill="none" stroke="${b.primary}" stroke-width="6" stroke-linecap="round" stroke-dasharray="1 1" stroke-dashoffset="${(1 - k).toFixed(4)}"/>`);
      if (k >= 1) {
        const u = ((t - s0 - linkDur) * 0.7 + i * 0.13) % 1;
        const bez = (p0, p1, p2, p3) => {
          const v = 1 - u;
          return v * v * v * p0 + 3 * v * v * u * p1 + 3 * v * u * u * p2 + u * u * u * p3;
        };
        const px0 = bez(a.x, c1[0], c2[0], c.x);
        const py0 = bez(a.y, c1[1], c2[1], c.y);
        paths.push(`<circle cx="${px0.toFixed(1)}" cy="${py0.toFixed(1)}" r="11" fill="${b.surface}" stroke="${b.primary}" stroke-width="5"/>`);
      }
    });
    const tags = nodes.map((n, i) => {
      const a = appear(t, at.get(n.id) ?? 0, 2.4, 0.58);
      const tone = [b.primary, b.deep, emphasis(b)][i % 3];
      const lead = n.icon || !n.initials ? box("lead", {
        position: "relative",
        width: "72px",
        height: "72px",
        borderRadius: panelRadius(b, 1.2),
        background: softColour(b),
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0
      }, [glyph2("g", n.icon || "grid", b.primary, 38)]) : box("lead", {
        position: "relative",
        width: "72px",
        height: "72px",
        borderRadius: "50%",
        background: tone,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        flexShrink: 0
      }, [words("i", b, n.initials.slice(0, 2), 32, { weight: 700, color: onFill(b, tone) })]);
      return box(`n${i}`, {
        left: px(n.x),
        top: px(n.y),
        display: "flex",
        flexDirection: "row",
        alignItems: "center",
        gap: "20px",
        padding: "18px 32px 18px 18px",
        background: b.surface,
        border: `2px solid ${lineColour(b)}`,
        borderRadius: panelRadius(b, 2),
        boxShadow: panelShadow(b),
        whiteSpace: "nowrap",
        transform: `translate(-50%, -50%) ${tf({ s: 0.6 + 0.4 * a.k })}`,
        opacity: a.o
      }, [lead, words("l", b, n.label, 38, { weight: 600 })]);
    });
    return layer("connectors", [
      svg(
        "lines",
        `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${env.w} ${env.h}" width="100%" height="100%" style="display:block">${paths.join("")}</svg>`,
        { left: "0px", top: "0px", width: "100%", height: "100%" }
      ),
      ...tags
    ]);
  }
  function avatarNetwork({ t, env, people, logo, start = 0.2, span = 1, seed = 7 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const cx = env.w / 2;
    const cy = env.h / 2;
    const R = rng(seed);
    const pid = svgId("dots", env.w, env.h, b.primary);
    const pan = t * 12 % 48;
    const kids = [
      svg(
        "grid",
        `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" style="display:block"><defs><pattern id="${pid}" width="48" height="48" patternUnits="userSpaceOnUse" x="${pan.toFixed(1)}" y="${(pan * 0.5).toFixed(1)}"><circle cx="24" cy="24" r="3" fill="${lineColour(b)}"/></pattern></defs><rect width="100%" height="100%" fill="url(#${pid})"/></svg>`,
        { left: "0px", top: "0px", width: "100%", height: "100%" }
      )
    ];
    const rings = [];
    if (flat) {
      [260, 400, 540].forEach((r, i) => rings.push(`<circle cx="${cx}" cy="${cy}" r="${r}" fill="none" stroke="${lineColour(b)}" stroke-width="3" stroke-dasharray="${i === 1 ? "14 14" : "none"}" transform="rotate(${(t * 8 * (i % 2 ? -1 : 1)).toFixed(2)} ${cx} ${cy})"/>`));
    } else {
      for (let i = 0; i < 3; i++) {
        const p = (t * 0.45 + i / 3) % 1;
        rings.push(`<circle cx="${cx}" cy="${cy}" r="${(220 + p * 420).toFixed(1)}" fill="${rgba(b.primary, 0.05 * (1 - p))}" stroke="${rgba(b.primary, 0.35 * (1 - p))}" stroke-width="3"/>`);
      }
    }
    const spots = people.map((p, i) => {
      const ang = i / people.length * Math.PI * 2 + (R() - 0.5) * 0.22 - Math.PI / 2 + t * 0.05;
      const rr = (i % 2 ? 0.8 : 1) + (R() - 0.5) * 0.08;
      const size = 140 + R() * 60;
      const x = cx + Math.cos(ang) * env.w * 0.33 * rr + noise(t * 0.5 + i * 3.1, seed + i) * 22;
      const y = cy + Math.sin(ang) * env.h * 0.36 * rr + noise(t * 0.5 + i * 5.3, seed + i + 50) * 22;
      return { p, x, y, size, at: start + (people.length <= 1 ? 0 : span * i / (people.length - 1)), cropX: 0.3 + R() * 0.4, cropY: 0.3 + R() * 0.4, zoom: 1.1 + R() * 0.4 };
    });
    const lines = spots.map((s, i) => {
      const k = ease.outCubic(progress(t, s.at + 0.15, 0.5));
      if (k <= 0) return "";
      const ex = lerp(cx, s.x, k);
      const ey = lerp(cy, s.y, k);
      return `<line x1="${cx}" y1="${cy}" x2="${ex.toFixed(1)}" y2="${ey.toFixed(1)}" stroke="${mixColor(b.primary, b.surface, 0.55)}" stroke-width="4" stroke-dasharray="4 14" stroke-linecap="round" stroke-dashoffset="${(-t * 30 - i * 7).toFixed(1)}"/>`;
    });
    kids.push(svg(
      "net",
      `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${env.w} ${env.h}" width="100%" height="100%" style="display:block">${rings.join("")}${lines.join("")}</svg>`,
      { left: "0px", top: "0px", width: "100%", height: "100%" }
    ));
    spots.forEach((s, i) => {
      const a = appear(t, s.at, 2.2, 0.55);
      if (!a.on) return;
      const tone = [b.primary, b.deep, emphasis(b)][i % 3];
      const crop = s.p.crop ?? { x: s.cropX, y: s.cropY, zoom: s.zoom };
      const iw = s.size * crop.zoom * (16 / 9);
      const ih = s.size * crop.zoom;
      const inner = s.p.src ? image("img", s.p.src, { left: px(-(iw - s.size) * crop.x), top: px(-(ih - s.size) * crop.y), width: px(iw), height: px(ih) }) : box(
        "ini",
        { left: "0px", top: "0px", width: "100%", height: "100%", background: tone, display: "flex", alignItems: "center", justifyContent: "center" },
        [words("t", b, (s.p.initials || "?").slice(0, 2), s.size * 0.36, { weight: 700, color: onFill(b, tone) })]
      );
      const avatar = [box("clip", {
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        borderRadius: "50%",
        overflow: "hidden",
        border: `6px solid ${b.surface}`,
        boxSizing: "border-box",
        background: softColour(b),
        boxShadow: panelShadow(b)
      }, [inner])];
      if (s.p.online) avatar.push(box("on", {
        right: "4px",
        bottom: "4px",
        width: px(s.size * 0.22),
        height: px(s.size * 0.22),
        borderRadius: "50%",
        background: successColour(b),
        border: `5px solid ${b.surface}`,
        boxSizing: "border-box"
      }));
      kids.push(box(`p${i}`, {
        left: px(s.x - s.size / 2),
        top: px(s.y - s.size / 2),
        width: px(s.size),
        height: px(s.size),
        opacity: a.o,
        transform: tf({ s: a.k })
      }, avatar));
    });
    const la = appear(t, start - 0.1, 2, 0.6);
    const lw = logo ? 560 : 220;
    kids.push(panel("logo", b, {
      left: px(cx - lw / 2),
      top: px(cy - 110),
      width: px(lw),
      height: "220px",
      borderRadius: logo ? panelRadius(b, 2.5) : "50%",
      display: "flex",
      alignItems: "center",
      justifyContent: "center",
      padding: "0 56px",
      opacity: la.o,
      transform: tf({ s: 0.8 + 0.2 * la.k }),
      boxShadow: panelShadow(b, "dialog")
    }, logo ? [image("img", logo, { position: "relative", width: "100%", height: "120px", objectFit: "contain" })] : [glyph2("g", "users", b.primary, 110)], "dialog"));
    return layer("network", kids, { background: b.background, overflow: "hidden" });
  }
  function floatingIcons({ t, env, icons, start = 0.1, x, y, spread, seed = 11 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const cx = x ?? env.w / 2;
    const cy = y ?? env.h / 2;
    const R = spread ?? Math.min(env.w, env.h) * 0.34;
    const rnd = rng(seed);
    const fills = [b.primary, b.surface, b.deep, softColour(b), emphasis(b)];
    const placed2 = [];
    const tiles = icons.map((name, i) => {
      let best = { x: 0, y: 0 };
      let bestD = -1;
      for (let c = 0; c < 40; c++) {
        const a = rnd() * Math.PI * 2;
        const rr = R * Math.sqrt(rnd());
        const cand = { x: Math.cos(a) * rr * 1.75, y: Math.sin(a) * rr * 0.9 };
        const d = placed2.length ? Math.min(...placed2.map((p) => Math.hypot((p.x - cand.x) / 1.2, p.y - cand.y))) : 1e9 - Math.hypot(cand.x, cand.y);
        if (d > bestD) {
          bestD = d;
          best = cand;
        }
      }
      placed2.push(best);
      const z = (rnd() - 0.5) * 420;
      const size = 170 + rnd() * 60;
      return { name, i, x: best.x, y: best.y, z, size, fill: fills[i % fills.length], ph: rnd() * 10, at: start + i * 0.07 };
    }).sort((a, c) => a.z - c.z);
    const nodes = tiles.map((tile) => {
      const k = spring(t - tile.at, { frequency: 1.1, damping: 0.62 });
      const o = clamp((t - tile.at) / 0.25);
      const bob = Math.sin((t + tile.ph) * 1.6) * 18;
      const rx = noise(t * 0.5 + tile.ph, seed + tile.i) * 18 + (1 - k) * 70;
      const ry = noise(t * 0.45 + tile.ph * 2, seed + tile.i + 9) * 22 + (1 - k) * -90;
      const rz = noise(t * 0.3 + tile.ph * 3, seed + tile.i + 19) * 10;
      const zz = lerp(-1400, tile.z, k);
      const glyphColour = tile.fill === b.surface || tile.fill === softColour(b) ? b.primary : onFill(b, tile.fill);
      const radius = px(tile.size * 0.24);
      const face = [];
      if (flat) {
        face.push(box("edge", {
          left: "0px",
          top: "0px",
          width: "100%",
          height: "100%",
          borderRadius: radius,
          background: mixColor(tile.fill === b.surface ? lineColour(b) : tile.fill, b.ink, 0.28),
          transform: "translate3d(0px, 0px, -18px)"
        }));
      }
      face.push(box("face", {
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        borderRadius: radius,
        background: tile.fill,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        overflow: "hidden",
        border: tile.fill === b.surface ? `2px solid ${lineColour(b)}` : void 0,
        boxSizing: "border-box",
        boxShadow: flat || !panelShadow(b) ? void 0 : `0 14px 26px ${rgba(b.deep || b.ink, 0.2)}`
      }, [
        ...flat ? [] : [box("sheen", { left: "0px", top: "0px", width: "100%", height: "100%", background: `linear-gradient(150deg, ${rgba("#ffffff", 0.34)} 0%, ${rgba("#ffffff", 0)} 55%)` })],
        glyph2("g", tile.name, glyphColour, tile.size * 0.46)
      ]));
      return box(`i${tile.i}`, {
        left: px(cx + tile.x - tile.size / 2),
        top: px(cy + tile.y - tile.size / 2),
        width: px(tile.size),
        height: px(tile.size),
        transformStyle: "preserve-3d",
        opacity: o,
        transform: `translate3d(0px, ${px(bob)}, ${px(zz)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg) rotate(${rz.toFixed(2)}deg)`
      }, face);
    });
    return layer("icons", [box(
      "persp",
      { left: "0px", top: "0px", width: "100%", height: "100%", perspective: "1600px", transformStyle: "preserve-3d" },
      [box("world", {
        left: "0px",
        top: "0px",
        width: "100%",
        height: "100%",
        transformStyle: "preserve-3d",
        transform: `rotateY(${(noise(t * 0.2, seed) * 8).toFixed(2)}deg) rotateX(${(noise(t * 0.18, seed + 3) * 5).toFixed(2)}deg)`
      }, nodes)]
    )]);
  }
  function videoCallTile({ t, env, src, name, title, notes, notesTitle = "Notes", start = 0.3, each = 1, clockStart = 754, x, y, w, h }) {
    const b = env.brand;
    const flat = isFlat(b);
    const W = w ?? Math.min(env.w * 0.9, 1760);
    const H = h ?? Math.min(env.h * 0.86, 940);
    const X = x ?? (env.w - W) / 2;
    const Y = y ?? (env.h - H) / 2;
    const clip = src ?? env.footage;
    const secs = Math.floor(clockStart + t);
    const clock = `${String(Math.floor(secs / 60)).padStart(2, "0")}:${String(secs % 60).padStart(2, "0")}`;
    const live = flat ? Math.floor(t * 1.6) % 2 === 0 ? 1 : 0.35 : 0.55 + 0.45 * Math.cos(t * Math.PI * 1.6);
    const header = hstack("head", [
      ...title ? [words("title", b, title, 38, { weight: 600 }, { flex: 1 })] : [box("sp", { position: "relative", flex: 1 })],
      hstack(
        "live",
        [
          box("dot", { position: "relative", width: "18px", height: "18px", borderRadius: "50%", background: dangerColour(b), opacity: live }),
          words("l", b, labelCase(b, "Live"), 32, { weight: 600, color: dangerColour(b) }, { marginLeft: "12px" })
        ],
        { padding: "0 22px", height: "60px", borderRadius: "30px", background: mixColor(dangerColour(b), b.surface, 0.9) }
      ),
      words("clock", b, clock, 34, { weight: 600, color: b.muted }, { marginLeft: "24px", fontVariantNumeric: "tabular-nums" })
    ], { height: "104px", padding: "0 40px", borderBottom: `2px solid ${lineColour(b)}`, flexShrink: 0 });
    const bars = [0, 1, 2, 3].map((i) => box(`b${i}`, {
      position: "relative",
      width: "8px",
      marginLeft: i ? "6px" : "0px",
      borderRadius: "4px",
      background: successColour(b),
      height: px(10 + 26 * Math.abs(noise(t * 6 + i * 1.7, 31 + i)))
    }));
    const videoKids = [
      clip ? media("clip", clip, t, { left: "0px", top: "0px", width: "100%", height: "100%" }) : box("empty", { left: "0px", top: "0px", width: "100%", height: "100%", background: darkGround(b) }),
      hstack(
        "tag",
        [
          glyph2("mic", "mic", b.surface, 36),
          words("n", b, name, 34, { weight: 600, color: b.surface }, { margin: "0 18px 0 12px" }),
          hstack("bars", bars, { height: "40px", alignItems: "center" })
        ],
        {
          position: "absolute",
          left: "28px",
          bottom: "28px",
          height: "72px",
          padding: "0 26px",
          borderRadius: panelRadius(b, 1.5),
          background: flat ? b.deep : rgba(b.deep, 0.72)
        }
      )
    ];
    const noteRows = notes.map((n, i) => {
      const at = start + 0.5 + i * each;
      if (t < at) return null;
      const typed = n.slice(0, Math.floor(clamp((t - at) * 40, 0, n.length)));
      const done = typed.length === n.length;
      const a2 = appear(t, at, 2.4, 0.65);
      const tick = done ? progress(t, at + n.length / 40, 0.3) : 0;
      return hstack(`n${i}`, [
        box(
          "mark",
          {
            position: "relative",
            width: "44px",
            height: "44px",
            borderRadius: "50%",
            flexShrink: 0,
            alignSelf: "flex-start",
            marginTop: "2px",
            background: tick > 0 ? b.primary : softColour(b),
            display: "flex",
            alignItems: "center",
            justifyContent: "center"
          },
          [checkMark("c", onFill(b, b.primary), 30, tick)]
        ),
        text("t", typed + (!done ? "" : ""), {
          ...typeStyle(b, 34, { body: true, weight: 500 }),
          position: "relative",
          whiteSpace: "normal",
          lineHeight: 1.3,
          marginLeft: "20px",
          flex: 1
        })
      ], { alignItems: "flex-start", opacity: a2.o, transform: tf({ y: (1 - a2.k) * 24 }), marginBottom: "28px" });
    }).filter(Boolean);
    const a = appear(t, 0, 2, 0.75);
    const body = hstack("body", [
      box("video", { position: "relative", flex: "0 0 60%", alignSelf: "stretch", borderRadius: panelRadius(b, 1.6), overflow: "hidden", background: darkGround(b) }, videoKids),
      vstack("notes", [
        hstack("nh", [glyph2("g", "sparkle", b.primary, 40), words("t", b, notesTitle, 38, { weight: 600 }, { marginLeft: "14px" })], { marginBottom: "30px" }),
        ...noteRows
      ], { flex: 1, alignSelf: "stretch", marginLeft: "36px", padding: "30px 34px", background: softColour(b), borderRadius: panelRadius(b, 1.6), overflow: "hidden" })
    ], { flex: 1, alignItems: "stretch", padding: "32px 36px 36px", minHeight: "0px" });
    return layer("call", [panel("screen", b, {
      left: px(X),
      top: px(Y),
      width: px(W),
      height: px(H),
      display: "flex",
      flexDirection: "column",
      opacity: a.o,
      transform: tf({ y: (1 - a.k) * 50, s: 0.97 + 0.03 * a.k })
    }, [header, body], "dialog")]);
  }
  function windowFrame(key, b, content, w, h, i) {
    const bar = 48;
    const inner = typeof content === "string" ? image("img", content, { left: "0px", top: px(bar), width: px(w), height: px(h - bar), objectFit: "cover", objectPosition: "50% 0%" }) : box("node", { left: "0px", top: px(bar), width: px(w), height: px(h - bar), overflow: "hidden", background: b.background }, [content]);
    return box(key, {
      left: "0px",
      top: "0px",
      width: px(w),
      height: px(h),
      background: b.surface,
      borderRadius: panelRadius(b, 1.5),
      overflow: "hidden",
      border: `2px solid ${lineColour(b)}`,
      boxSizing: "border-box",
      boxShadow: panelShadow(b, "dialog")
    }, [
      box("bar", { left: "0px", top: "0px", width: "100%", height: px(bar), borderBottom: `2px solid ${lineColour(b)}`, background: b.surface }, [0, 1, 2].map((d) => box(`d${d}`, { left: px(22 + d * 28), top: px(bar / 2 - 8), width: "16px", height: "16px", borderRadius: "50%", background: d === i % 3 ? soft2Colour(b) : lineColour(b) }))),
      inner
    ]);
  }
  function uiRoom({ t, env, windows, start = 0.1, ww = 900, wh = 580, step = 34, radius = 1900, pan = 9, wrap = false }) {
    const b = env.brand;
    const flat = isFlat(b);
    const ground2 = darkGround(b);
    const mid = (windows.length - 1) / 2;
    const cam = ease.inOutCubic(progress(t, 0, 6));
    const rotY = lerp(pan, -pan, cam);
    const dolly = wrap ? lerp(-900, -560, ease.outCubic(progress(t, 0, 5))) : lerp(-620, -240, ease.outCubic(progress(t, 0, 5)));
    const pivot = wrap ? radius : -radius;
    const gid = svgId("floor", b.primary, flat ? 1 : 0);
    const gridLine = flat ? rgba(b.surface, 0.14) : rgba(b.primary, 0.5);
    const floor = box("floor", {
      left: px(-3e3),
      top: px(wh / 2 + 140 - 3e3),
      width: "6000px",
      height: "6000px",
      transform: "rotateX(90deg)",
      ...flat ? {} : { maskImage: "radial-gradient(circle at 50% 50%, rgba(0,0,0,1) 0%, rgba(0,0,0,0) 45%)", WebkitMaskImage: "radial-gradient(circle at 50% 50%, rgba(0,0,0,1) 0%, rgba(0,0,0,0) 45%)" }
    }, [
      svg(
        "lines",
        `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" style="display:block"><defs><pattern id="${gid}" width="160" height="160" patternUnits="userSpaceOnUse"><path d="M160 0H0V160" fill="none" stroke="${gridLine}" stroke-width="3"/></pattern></defs><rect width="100%" height="100%" fill="url(#${gid})"/></svg>`,
        { left: "0px", top: "0px", width: "100%", height: "100%" }
      )
    ]);
    const wins = windows.map((content, i) => {
      const a = spring(t - (start + Math.abs(i - mid) * 0.18), { frequency: 1.2, damping: 0.7 });
      const o = clamp((t - (start + Math.abs(i - mid) * 0.18)) / 0.3);
      const theta = (i - mid) * step;
      const bob = Math.sin(t * 1.1 + i * 1.3) * 14;
      return box(
        `w${i}`,
        {
          left: px(-ww / 2),
          top: px(-wh / 2),
          width: px(ww),
          height: px(wh),
          transformStyle: "preserve-3d",
          opacity: o,
          transform: `translateZ(${px(pivot)}) rotateY(${(wrap ? -theta : theta).toFixed(2)}deg) translateZ(${px(-pivot)}) translate3d(0px, ${px(bob + (1 - a) * 260)}, 0px) rotateX(${((1 - a) * -20).toFixed(2)}deg)`
        },
        [windowFrame("frame", b, content, ww, wh, i)]
      );
    });
    const kids = [];
    if (!flat) kids.push(box("light", { left: "0px", top: "0px", width: "100%", height: "100%", background: `radial-gradient(ellipse 60% 55% at 50% 42%, ${rgba(b.primary, 0.35)} 0%, ${rgba(b.primary, 0)} 70%)` }));
    kids.push(box("persp", { left: "0px", top: "0px", width: "100%", height: "100%", perspective: "1500px", perspectiveOrigin: "50% 40%" }, [
      box("world", {
        left: px(env.w / 2),
        top: px(env.h / 2),
        width: "0px",
        height: "0px",
        transformStyle: "preserve-3d",
        transform: `translateZ(${px(dolly)}) rotateX(-4deg) rotateY(${rotY.toFixed(2)}deg)`
      }, [floor, ...wins])
    ]));
    return layer("room", kids, { background: ground2, overflow: "hidden" });
  }
  function aspectRect(r, aspect, bounds) {
    let w = r.w;
    let h = r.h;
    if (w / h > aspect) h = w / aspect;
    else w = h * aspect;
    const fit = Math.min(1, bounds.w / w, bounds.h / h);
    w *= fit;
    h *= fit;
    const x = clamp(r.x + r.w / 2 - w / 2, bounds.x, bounds.x + bounds.w - w);
    const y = clamp(r.y + r.h / 2 - h / 2, bounds.y, bounds.y + bounds.h - h);
    return { x, y, w, h };
  }
  function fitIn(w, h, r) {
    const s = Math.min(r.w / w, r.h / h);
    return { s, rect: { x: r.x + (r.w - w * s) / 2, y: r.y + (r.h - h * s) / 2, w: w * s, h: h * s } };
  }
  function deviceFrame({
    t,
    env,
    screen,
    start = 0,
    enterDur = dur("long4"),
    becomeAt,
    becomeDur = dur("long4"),
    x,
    y,
    w,
    ground: ground2,
    device = "auto",
    layout,
    crop,
    cropPad,
    screenSize,
    fill
  }) {
    const b = env.brand;
    const flat = isFlat(b);
    const bg = ground2 ?? b.background;
    const aspect = env.w / env.h;
    const lay = layout ?? (screenSize && screenSize.h > screenSize.w ? "mobile" : "desktop");
    const long = Math.max(env.w, env.h);
    const short = Math.min(env.w, env.h);
    const kind = device !== "auto" ? device : aspect > 1.05 ? "laptop" : aspect < 0.95 && lay === "mobile" ? "phone" : "card";
    const phoneAspect = clamp(aspect, 9 / 19.5, 9 / 16);
    const canvas2 = kind === "phone" ? { w: env.w, h: env.w / phoneAspect } : { w: env.w, h: env.h };
    let content;
    let screenGround;
    if (typeof screen === "function") {
      content = screen({ w: canvas2.w, h: canvas2.h });
      screenGround = groundOf(content) ?? b.surface;
    } else {
      const natural = screenSize ?? (lay === "mobile" ? env.h > env.w ? { w: env.w, h: env.h } : { w: short, h: short * 16 / 9 } : env.w > env.h ? { w: env.w, h: env.h } : { w: long, h: long * 9 / 16 });
      const src = typeof screen === "string" ? image("img", screen, { position: "absolute", left: "0px", top: "0px", width: px(natural.w), height: px(natural.h), objectFit: "contain", objectPosition: "50% 0%" }) : screen;
      screenGround = fill ?? (typeof screen === "string" ? void 0 : groundOf(screen)) ?? b.surface;
      const R = crop ? (() => {
        const x0 = clamp(crop.x * natural.w, 0, natural.w);
        const y0 = clamp(crop.y * natural.h, 0, natural.h);
        const x1 = clamp((crop.x + crop.w) * natural.w, 0, natural.w);
        const y1 = clamp((crop.y + crop.h) * natural.h, 0, natural.h);
        return { x: x0, y: y0, w: Math.max(1, x1 - x0), h: Math.max(1, y1 - y0) };
      })() : { x: 0, y: 0, w: natural.w, h: natural.h };
      const pad = crop ? cropPad ?? Math.max(natural.w, natural.h) * 0.02 : 0;
      const fit = fitIn(R.w + 2 * pad, R.h + 2 * pad, { x: 0, y: 0, w: canvas2.w, h: canvas2.h });
      const shown = { x: fit.rect.x + pad * fit.s, y: fit.rect.y + pad * fit.s, w: R.w * fit.s, h: R.h * fit.s };
      content = box("content", { left: "0px", top: "0px", width: px(canvas2.w), height: px(canvas2.h), overflow: "hidden", background: screenGround }, [
        box("region", { left: px(shown.x), top: px(shown.y), width: px(shown.w), height: px(shown.h), overflow: "hidden" }, [
          box("src", {
            left: px(-R.x * fit.s),
            top: px(-R.y * fit.s),
            width: px(natural.w),
            height: px(natural.h),
            transformOrigin: "0px 0px",
            transform: `scale(${fit.s.toFixed(5)})`
          }, [src])
        ])
      ]);
    }
    const whole = { x: 0, y: 0, w: canvas2.w, h: canvas2.h };
    const region = aspectRect(whole, aspect, whole);
    const endScale = env.w / region.w;
    const kb = becomeAt === void 0 ? 0 : ease.emphasized(progress(t, becomeAt, becomeDur));
    if (kb >= 1) {
      return layer("device", [box("end", {
        left: "0px",
        top: "0px",
        width: px(canvas2.w),
        height: px(canvas2.h),
        transformOrigin: "0px 0px",
        transform: `translate(${px(-region.x * endScale)}, ${px(-region.y * endScale)}) scale(${endScale.toFixed(5)})`
      }, [content])], { background: screenGround, overflow: "hidden" });
    }
    if (t < start) return layer("device", [], { background: bg });
    const enter = ease.emphasizedDecelerate(progress(t, start, enterDur));
    const drift = 1 + 0.02 * ease.standard(progress(t, start + enterDur, 4));
    const cx = x ?? env.w / 2;
    const cy = (y ?? env.h * (kind === "laptop" ? 0.52 : 0.5)) + (1 - enter) * env.h * 0.42;
    const deep = b.deep || b.ink;
    const bezel = mixColor(deep, "#000000", 0.15);
    const rim = mixColor(deep, b.surface, 0.22);
    const rimW = Math.max(2, short * 2e-3);
    const softShadow = panelShadow(b, "card");
    const parts = [];
    let screenRect;
    let screenR;
    let place;
    if (kind === "laptop") {
      const W = (w ?? env.w * (aspect > 1.05 ? 0.6 : 0.9)) * drift;
      const side = W * 0.02;
      const top = W * 0.026;
      const bottom = W * 0.03;
      const sw = W - 2 * side;
      const sh = sw * 10 / 16;
      const lidH = top + sh + bottom;
      const baseW = W * 1.14;
      const baseH = Math.max(10, W * 0.024);
      const lid = { x: cx - W / 2, y: cy - (lidH + baseH) / 2, w: W, h: lidH };
      screenRect = { x: lid.x + side, y: lid.y + top, w: sw, h: sh };
      screenR = W * 4e-3;
      place = fitIn(canvas2.w, canvas2.h, screenRect);
      const baseTop = mixColor(deep, b.surface, 0.78);
      const baseLip = mixColor(deep, b.surface, 0.58);
      const lidR = W * 0.022;
      parts.push(box("lid", {
        left: px(lid.x),
        top: px(lid.y),
        width: px(lid.w),
        height: px(lid.h),
        background: bezel,
        borderRadius: `${px(lidR)} ${px(lidR)} 0px 0px`,
        boxShadow: [`inset 0 0 0 ${px(rimW)} ${rim}`, flat ? void 0 : softShadow].filter(Boolean).join(", ")
      }, [
        box("cam", { left: px(W / 2 - W * 4e-3), top: px(top / 2 - W * 4e-3), width: px(W * 8e-3), height: px(W * 8e-3), borderRadius: "50%", background: rim })
      ]));
      parts.push(box("base", {
        left: px(cx - baseW / 2),
        top: px(lid.y + lidH),
        width: px(baseW),
        height: px(baseH),
        borderRadius: `0px 0px ${px(baseH * 0.9)} ${px(baseH * 0.9)}`,
        background: flat ? baseTop : `linear-gradient(180deg, ${baseTop} 0%, ${baseTop} 45%, ${baseLip} 100%)`,
        boxShadow: flat ? `inset 0 ${px(-baseH * 0.35)} 0 ${baseLip}` : softShadow
      }, [
        box("notch", {
          left: px(baseW / 2 - W * 0.075),
          top: "0px",
          width: px(W * 0.15),
          height: px(baseH * 0.42),
          background: mixColor(deep, b.surface, 0.5),
          borderRadius: `0px 0px ${px(baseH * 0.4)} ${px(baseH * 0.4)}`
        })
      ]));
    } else if (kind === "phone") {
      const screenAspect = phoneAspect;
      const sh0 = env.h * 0.76;
      const W = (w ?? sh0 * screenAspect * 1.09) * drift;
      const sw = W / 1.09;
      const sh = sw / screenAspect;
      const bez = (W - sw) / 2;
      const body = { x: cx - W / 2, y: cy - (sh + 2 * bez) / 2, w: W, h: sh + 2 * bez };
      screenRect = { x: body.x + bez, y: body.y + bez, w: sw, h: sh };
      const bodyR = W * 0.14;
      screenR = bodyR - bez;
      place = fitIn(canvas2.w, canvas2.h, screenRect);
      const btn = (key, left, top, h) => box(key, {
        left: px(left),
        top: px(top),
        width: px(bez * 0.55),
        height: px(h),
        background: rim,
        borderRadius: px(bez * 0.2)
      });
      parts.push(
        btn("vol1", body.x - bez * 0.45, body.y + body.h * 0.2, body.h * 0.07),
        btn("vol2", body.x - bez * 0.45, body.y + body.h * 0.29, body.h * 0.07),
        btn("power", body.x + body.w - bez * 0.1, body.y + body.h * 0.25, body.h * 0.11)
      );
      parts.push(box("body", {
        left: px(body.x),
        top: px(body.y),
        width: px(body.w),
        height: px(body.h),
        background: bezel,
        borderRadius: px(bodyR),
        boxShadow: [`inset 0 0 0 ${px(rimW)} ${rim}`, flat ? void 0 : softShadow].filter(Boolean).join(", ")
      }));
    } else {
      const W = (w ?? env.w * (aspect < 0.95 ? 0.8 : 0.66)) * drift;
      screenRect = { x: cx - W / 2, y: cy - W / aspect / 2, w: W, h: W / aspect };
      screenR = Math.max(b.radius * 2, W * 0.04);
      place = fitIn(canvas2.w, canvas2.h, screenRect);
      const edge = Math.max(2, W * 3e-3);
      parts.push(box("edge", {
        left: px(screenRect.x - edge),
        top: px(screenRect.y - edge),
        width: px(screenRect.w + 2 * edge),
        height: px(screenRect.h + 2 * edge),
        borderRadius: px(screenR + edge),
        background: lineColour(b),
        boxShadow: softShadow
      }));
    }
    const r = screenR * (1 - kb);
    const screenKids = [
      box("fit", {
        left: px(place.rect.x - screenRect.x),
        top: px(place.rect.y - screenRect.y),
        width: px(canvas2.w),
        height: px(canvas2.h),
        transformOrigin: "0px 0px",
        transform: `scale(${place.s.toFixed(5)})`
      }, [content])
    ];
    if (kind === "phone") {
      const island = 1 - ease.standard(progress(kb, 0, 0.5));
      if (island > 0) screenKids.push(box("island", {
        left: px(screenRect.w * 0.35),
        top: px(screenRect.w * 0.035),
        width: px(screenRect.w * 0.3),
        height: px(screenRect.w * 0.085),
        borderRadius: px(screenRect.w * 0.05),
        background: bezel,
        opacity: Math.round(island * 1e3) / 1e3
      }));
    }
    parts.push(box("screen", {
      left: px(screenRect.x),
      top: px(screenRect.y),
      width: px(screenRect.w),
      height: px(screenRect.h),
      overflow: "hidden",
      borderRadius: px(r),
      background: screenGround
    }, screenKids));
    const target = { x: place.rect.x + region.x * place.s, y: place.rect.y + region.y * place.s, w: region.w * place.s, h: region.h * place.s };
    const sEnd = env.w / target.w;
    const S = Math.pow(sEnd, kb);
    const wgt = Math.abs(sEnd - 1) < 1e-6 ? kb : (S - 1) / (sEnd - 1);
    const fx = lerp(env.w / 2, target.x + target.w / 2, wgt);
    const fy = lerp(env.h / 2, target.y + target.h / 2, wgt);
    return layer("device", [
      box("cam", {
        left: "0px",
        top: "0px",
        width: px(env.w),
        height: px(env.h),
        transformOrigin: "0px 0px",
        transform: kb > 0 ? `translate(${px(env.w / 2 - fx * S)}, ${px(env.h / 2 - fy * S)}) scale(${S.toFixed(5)})` : void 0,
        opacity: Math.round(ease.emphasizedDecelerate(progress(t, start, enterDur * 0.4)) * 1e3) / 1e3
      }, parts)
    ], { overflow: "hidden", background: bg });
  }
  function demoDashboard(env, t = 99, selected = -1) {
    const b = env.brand;
    const button = { x: 1500, y: 54, w: 360, h: 100 };
    const cards = [0, 1, 2].map((i) => ({ x: 440 + i * 483, y: 196, w: 453, h: 214 }));
    const rows = [0, 1, 2, 3].map((i) => ({ x: 1374, y: 560 + i * 104, w: 462, h: 90 }));
    const nav = ["Overview", "Reports", "Team", "Inbox"];
    const icons = ["home", "chart", "users", "inbox"];
    const stats = [["Revenue", "$48.2k", "+12%"], ["Orders", "1,284", "+8%"], ["Growth", "18%", "+3%"]];
    const region = [["North", "42%"], ["South", "31%"], ["East", "18%"], ["West", "9%"]];
    const kids = [
      box("side", { left: "0px", top: "0px", width: "380px", height: "1080px", background: b.surface, borderRight: `2px solid ${lineColour(b)}`, boxSizing: "border-box" }, [
        box("mark", { left: "48px", top: "52px", width: "64px", height: "64px", borderRadius: panelRadius(b, 1.2), background: b.primary }),
        ...nav.map((n, i) => hstack(`n${i}`, [glyph2("g", icons[i], i === 0 ? b.primary : b.muted, 40), words("t", b, n, 34, {
          body: true,
          weight: i === 0 ? 600 : 500,
          color: i === 0 ? b.primary : b.muted
        }, { marginLeft: "22px" })], {
          position: "absolute",
          left: "28px",
          top: px(172 + i * 100),
          width: "324px",
          height: "80px",
          padding: "0 22px",
          boxSizing: "border-box",
          borderRadius: panelRadius(b, 1.2),
          background: i === 0 ? softColour(b) : void 0
        }))
      ]),
      words("title", b, "Overview", 64, { weight: 700 }, { position: "absolute", left: "440px", top: "66px" }),
      hstack(
        "btn",
        [glyph2("g", "plus", onFill(b, b.primary), 40), words("t", b, "New report", 36, { weight: 600, color: onFill(b, b.primary) }, { marginLeft: "14px" })],
        {
          position: "absolute",
          left: px(button.x),
          top: px(button.y),
          width: px(button.w),
          height: px(button.h),
          justifyContent: "center",
          background: b.primary,
          borderRadius: px(Math.min(50, b.radius * 2)),
          boxShadow: panelShadow(b)
        }
      ),
      ...cards.map((r, i) => panel(`s${i}`, b, {
        left: px(r.x),
        top: px(r.y),
        width: px(r.w),
        height: px(r.h),
        padding: "34px 38px",
        border: selected === i ? `4px solid ${b.primary}` : `2px solid ${lineColour(b)}`
      }, [
        words("l", b, stats[i][0], 34, { body: true, weight: 500, color: b.muted }),
        hstack(
          "v",
          [words("n", b, stats[i][1], 68, { weight: 700 }), words("d", b, stats[i][2], 32, { weight: 600, color: successColour(b) }, { marginLeft: "20px" })],
          { marginTop: "24px", alignItems: "baseline" }
        )
      ])),
      chartDraw({
        t,
        env,
        series: [{ values: [18, 24, 21, 30, 34, 31, 42, 48] }],
        labels: ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"],
        title: "Revenue by month",
        format: { prefix: "$", suffix: "k" },
        x: 440,
        y: 440,
        w: 880,
        h: 600,
        start: 0,
        dur: 0.01
      }),
      panel("list", b, { left: "1350px", top: "440px", width: "510px", height: "600px", padding: "34px 24px" }, [
        words("t", b, "Top regions", 40, { weight: 600 }, { marginLeft: "14px" })
      ]),
      ...rows.map((r, i) => hstack(`r${i}`, [
        words("n", b, region[i][0], 36, { body: true, weight: 500 }, { flex: 1 }),
        box("bar", { position: "relative", width: px(180 * parseFloat(region[i][1]) / 42), height: "16px", borderRadius: "8px", background: i === 0 ? b.primary : soft2Colour(b), marginRight: "24px" }),
        words("v", b, region[i][1], 36, { weight: 600 })
      ], {
        position: "absolute",
        left: px(r.x),
        top: px(r.y),
        width: px(r.w),
        height: px(r.h),
        padding: "0 18px",
        boxSizing: "border-box",
        borderRadius: panelRadius(b, 1),
        background: selected === 10 + i ? softColour(b) : void 0
      }))
    ];
    return { node: layer("dash", kids, { background: b.background }), button, cards, rows };
  }
  var DEMO_SERIES = [{ values: [12, 18, 15, 24, 29, 26, 38, 44], label: "This year" }, { values: [10, 13, 14, 16, 19, 21, 22, 25], label: "Last year" }];
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug"];
  function demoBackdrop(env, kids) {
    return layer("demo", kids, { background: env.brand.background, overflow: "hidden" });
  }
  var uiEffects = [
    {
      id: "chat-stream",
      n: 39,
      name: "Chat typing and streaming",
      group: "ui",
      what: "A chat window: the question is typed into the input with a caret, sent with a button dip, lands as a bubble, three dots think, then the answer streams in word by word.",
      call: "chatStream({t, env, question, answer, history?: [{from, text}], title?, placeholder?, start?: 0.3, cps?: 24, wps?: 7, x?, y?, w?, h?})",
      flat: "Same: solid bubbles and a solid caret; no glows. Bubbles and the window settle in without a bounce.",
      seconds: 6,
      demo: (t, env) => demoBackdrop(env, [chatStream({
        t,
        env,
        title: "Assistant",
        question: "Which region grew fastest last month?",
        answer: "North grew fastest: revenue rose 18% on more repeat orders, while South held steady.",
        start: 0.4
      })])
    },
    {
      id: "thinking-steps",
      n: 40,
      name: "Thinking states",
      group: "ui",
      what: "Status lines appear one after another (settle spring, no bounce); the working line shimmers beside a spinner and turns into a check as the next begins.",
      call: "thinkingSteps({t, env, steps: string[], start?: 0.2, each?: 0.9, title?, x?, y?, w?})",
      flat: "The shimmer is a hard-edged band of the primary colour sweeping through the letters (clip, no gradient).",
      seconds: 4.4,
      demo: (t, env) => demoBackdrop(env, [thinkingSteps({ t, env, title: "Working on it", steps: ["Reading the question", "Gathering information", "Comparing results", "Writing the answer"] })])
    },
    {
      id: "cards-build",
      n: 41,
      name: "Cards build in with stagger",
      group: "ui",
      what: "List items or cards build in one after another with a small stagger (40 ms stretched, from the motion tokens): they rise and fade in on the settle spring, almost no overshoot, in a list or a grid.",
      call: "cardsBuild({t, env, items: [{title, detail?, value?, icon?}], start?: 0.2, span?: seconds over which to spread them (default: staggerStep() apart), columns?: 1, x?, y?, w?, cardH?: 150, gap?: 24})",
      flat: "Same: solid cards; shadows only where the brand allows.",
      seconds: 2.4,
      demo: (t, env) => demoBackdrop(env, [cardsBuild({ t, env, items: [
        { title: "North", detail: "12 new leads", value: "+18%", icon: "chart" },
        { title: "South", detail: "9 new leads", value: "+11%", icon: "users" },
        { title: "East", detail: "7 new leads", value: "+6%", icon: "mail" },
        { title: "West", detail: "4 new leads", value: "+2%", icon: "calendar" }
      ] })])
    },
    {
      id: "list-collapse",
      n: 42,
      name: "List collapses into an action",
      group: "ui",
      what: "A list of items folds into one button showing the action; the cursor presses it and it turns into a check with the done label.",
      call: "listCollapse({t, env, items: string[], action, done, start?: 0.2, collapseAt?, pressAt?, cursor?: true, x?, y?, w?})",
      flat: "Same: solid fills, a hard ripple ring.",
      seconds: 4.4,
      demo: (t, env) => demoBackdrop(env, [listCollapse({
        t,
        env,
        items: ["Follow up with North", "Send pricing to South", "Book a review with East"],
        action: "Create 3 tasks",
        done: "3 tasks created"
      })])
    },
    {
      id: "button-press",
      n: 43,
      name: "Button press and state change",
      group: "ui",
      what: "The cursor glides in (standard easing) and presses a button (scale dip, ripple inside); the button turns to the success colour and widens on the settle spring as its label changes to a check and the new state.",
      call: "buttonPress({t, env, label, doneLabel, at?: 1.0, x?, y?, size?: 44, cursor?: true, from?: {x, y}, doneColour?})",
      flat: "The ripple is a solid tint circle; no glow.",
      seconds: 2.8,
      demo: (t, env) => {
        const b = env.brand;
        return demoBackdrop(env, [
          panel("card", b, { left: px(env.w / 2 - 520), top: px(env.h / 2 - 260), width: "1040px", height: "520px", padding: "60px 64px", display: "flex", flexDirection: "column" }, [
            words("t", b, "Weekly summary", 56, { weight: 700 }),
            words("d", b, "Ready to send to the team", 36, { body: true, weight: 500, color: b.muted }, { marginTop: "18px" })
          ]),
          buttonPress({ t, env, label: "Send", doneLabel: "Sent", at: 1.1, x: env.w / 2, y: env.h / 2 + 110 })
        ]);
      }
    },
    {
      id: "gauge-count",
      n: 44,
      name: "Gauge and number count-up",
      group: "ui",
      what: "A dial sweeps round while the number in its middle counts up (emphasized decelerate: fast, then a long settle); plain count-up figures (prefix, suffix, decimals, separators) for stat rows.",
      call: "gauge({t, env, value, max?: 100, start?, dur?: 1.6, format?: {prefix, suffix, decimals, separator, point}, label?, x?, y?, size?: 560}); countUp({t, env, value, key?, from?, start?, dur?, format?, size?, label?, x?, y?, align?})",
      flat: "The arc is solid primary with a hard head dot (no gradient, no halo).",
      seconds: 2.6,
      demo: (t, env) => demoBackdrop(env, [
        gauge({ t, env, value: 87, label: "Quality score", x: env.w * 0.33, y: env.h * 0.5, size: 600 }),
        countUp({ key: "calls", t, env, value: 1284, label: "Calls reviewed", x: env.w * 0.6, y: env.h * 0.36, align: "left", start: 0.35 }),
        countUp({ key: "revenue", t, env, value: 48.2, format: { prefix: "$", suffix: "k", decimals: 1 }, label: "Revenue", x: env.w * 0.6, y: env.h * 0.64, align: "left", start: 0.5, colour: env.brand.primary })
      ])
    },
    {
      id: "chart-draw",
      n: 45,
      name: "Charts drawing on",
      group: "ui",
      what: "A chart panel whose lines draw left to right on the standard easing, the main series as a filled area with a dot and a value tag riding its head.",
      call: "chartDraw({t, env, series: [{values, label?, colour?}], labels?, kind?: 'area'|'line', start?, dur?: 1.8, title?, format?, x?, y?, w?, h?, min?, max?})",
      flat: "The area is a solid tint (no fade), the head dot has no halo.",
      seconds: 2.8,
      demo: (t, env) => demoBackdrop(env, [chartDraw({ t, env, series: DEMO_SERIES, labels: MONTHS, title: "Revenue by month", format: { prefix: "$", suffix: "k" } })])
    },
    {
      id: "macro-zoom",
      n: 46,
      name: "Macro zoom on one control",
      group: "ui",
      what: "The camera pushes into one control of a screen on the emphasized path until it fills the frame, and a focus ring settles around it without a bounce.",
      call: "macroZoom({t, env, scene: Node, rect: {x, y, w, h}, start?: 0.3, dur?: 1.4, fill?: 0.62, ring?: true})",
      flat: "Same: a solid ring.",
      seconds: 2.8,
      demo: (t, env) => {
        const d = demoDashboard(demoEnv(env));
        return fitDemo(env, macroZoom({ t, env: demoEnv(env), scene: d.node, rect: d.button }));
      }
    },
    {
      id: "zoom-pull-back",
      n: 47,
      name: "Zoom in, then pull back",
      group: "ui",
      what: "Starts close on a detail, drifting in, then pulls back on the standard easing to reveal the whole screen.",
      call: "zoomPullBack({t, env, scene: Node, rect: {x, y, w, h}, start?: 0, hold?: 0.9, dur?: 1.3, fill?: 0.7})",
      flat: "Same (a camera move only).",
      seconds: 2.8,
      demo: (t, env) => {
        const d = demoDashboard(demoEnv(env));
        return fitDemo(env, zoomPullBack({ t, env: demoEnv(env), scene: d.node, rect: d.cards[0] }));
      }
    },
    {
      id: "panel-tilt",
      n: 48,
      name: "Panel tilted in 3D",
      group: "ui",
      what: "A UI panel turns in perspective from a steep tilt toward the viewer while the camera dollies in, then keeps drifting.",
      call: "panelTilt({t, env, panel: Node, w, h, start?: 0, dur?: 2.2, from?: {rx, ry, r}, to?: {rx, ry, r}, dolly?: 380, x?, y?})",
      flat: "No floor reflection; the panel is solid.",
      seconds: 3,
      demo: (t, env) => demoBackdrop(env, [panelTilt({
        t,
        env,
        w: 1240,
        h: 720,
        panel: chartDraw({ t, env, series: DEMO_SERIES, labels: MONTHS, title: "Revenue by month", format: { prefix: "$", suffix: "k" }, x: 0, y: 0, w: 1240, h: 720, start: 0.5 })
      })])
    },
    {
      id: "camera-follow",
      n: 49,
      name: "Camera follows the cursor",
      group: "ui",
      what: "The cursor glides across a screen and clicks a card while the camera pushes in and follows it (standard easing); the card changes state.",
      call: "cameraFollow({t, env, scene: Node | (t) => Node, path: [{t, x, y, click?}], zoom?: 1.7, lag?: 0.3})",
      flat: "Same: a hard ripple ring.",
      seconds: 3.6,
      demo: (t, env) => {
        const e = demoEnv(env);
        const d = demoDashboard(e);
        const c = d.cards[1];
        const r = d.rows[1];
        const path = [{ t: 0.3, x: 1500, y: 960 }, { t: 1.4, x: c.x + c.w * 0.5, y: c.y + c.h * 0.55, click: true }, { t: 2.6, x: r.x + r.w * 0.3, y: r.y + r.h * 0.5, click: true }, { t: 3.4, x: r.x + r.w * 0.45, y: r.y + r.h * 1.1 }];
        return fitDemo(env, cameraFollow({ t, env: e, path, zoom: 1.65, scene: (tt) => demoDashboard(e, 99, tt >= 2.6 ? 11 : tt >= 1.4 ? 1 : -1).node }));
      }
    },
    {
      id: "custom-pointer",
      n: 50,
      name: "Custom pointer",
      group: "ui",
      what: "A brand-coloured rounded-triangle pointer with a name tag glides to targets along curves, leaning into its motion, and presses each one.",
      call: "pointer({t, env, path: [{t, x, y, click?}], label?, size?: 64, colour?})",
      flat: "Same: a solid pointer and a hard ring.",
      seconds: 3.6,
      demo: (t, env) => {
        const b = env.brand;
        const opts = ["Draft", "Review", "Publish"];
        const xs = [env.w * 0.25, env.w * 0.5, env.w * 0.75];
        const path = [
          { t: 0.2, x: env.w * 0.15, y: env.h * 0.85 },
          { t: 0.9, x: xs[0] + 40, y: env.h * 0.5 + 20, click: true },
          { t: 1.9, x: xs[1] + 40, y: env.h * 0.5 + 20, click: true },
          { t: 2.9, x: xs[2] + 40, y: env.h * 0.5 + 20, click: true }
        ];
        const hit = path.filter((p) => p.click && t >= p.t).length;
        return demoBackdrop(env, [
          ...opts.map((o, i) => panel(
            `o${i}`,
            b,
            {
              left: px(xs[i] - 230),
              top: px(env.h / 2 - 110),
              width: "460px",
              height: "220px",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              background: i < hit ? softColour(b) : b.surface,
              border: `${i < hit ? 4 : 2}px solid ${i < hit ? b.primary : lineColour(b)}`
            },
            [words("t", b, o, 44, { weight: 600, color: i < hit ? b.primary : b.ink })]
          )),
          pointer({ t, env, path, label: "Ana" })
        ]);
      }
    },
    {
      id: "connector-lines",
      n: 51,
      name: "Connector lines drawing",
      group: "ui",
      what: "Workflow nodes or name tags pop in, then curved lines draw between them one after another, a pulse travelling each finished line.",
      call: "connectors({t, env, nodes: [{id, x, y, label, icon?, initials?}], links: [{from, to}], start?, nodeSpan?: 0.6, linkDur?: 0.55, linkGap?: 0.25, vertical?})",
      flat: "Same: solid lines and a hard pulse dot.",
      seconds: 3.6,
      demo: (t, env) => {
        const W = env.w;
        const H = env.h;
        return demoBackdrop(env, [connectors({ t, env, nodes: [
          { id: "a", x: W * 0.16, y: H * 0.5, label: "New lead", icon: "inbox" },
          { id: "b", x: W * 0.43, y: H * 0.5, label: "Qualify", icon: "search" },
          { id: "c", x: W * 0.72, y: H * 0.26, label: "Book a call", icon: "calendar" },
          { id: "d", x: W * 0.72, y: H * 0.74, label: "Send email", icon: "mail" },
          { id: "e", x: W * 0.43, y: H * 0.18, label: "Ana", initials: "AN" }
        ], links: [{ from: "a", to: "b" }, { from: "b", to: "c" }, { from: "b", to: "d" }, { from: "e", to: "b" }] })]);
      }
    },
    {
      id: "avatar-network",
      n: 52,
      name: "Avatar network",
      group: "ui",
      what: "People (photos cropped round, or initials) pop in and drift around a central logo on a dot grid, joined to it by dashed lines.",
      call: "avatarNetwork({t, env, people: [{src?, initials?, crop?: {x, y, zoom}, online?}], logo?, start?, span?, seed?})",
      flat: "Hard concentric rings (one dashed) turn slowly instead of soft pulsing rings.",
      footage: true,
      seconds: 3.6,
      demo: (t, env) => {
        const srcs = [env.footage, env.footage2];
        const people = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => i % 3 === 2 || !srcs[i % 2] ? { initials: ["AN", "BK", "CJ", "DM", "EL", "FR", "GS", "HT"][i], online: i % 2 === 0 } : { src: srcs[i % 2], online: i % 4 === 1 });
        return avatarNetwork({ t, env, people, logo: env.logo });
      }
    },
    {
      id: "floating-icons",
      n: 53,
      name: "Floating app icons",
      group: "ui",
      what: "Generic tool icons fly in from depth and tumble into a floating cluster in 3D, each bobbing and turning on its own.",
      call: "floatingIcons({t, env, icons: GlyphName[], start?, x?, y?, spread?, seed?})  // glyphs: chat, mail, calendar, chart, doc, video, bell, folder, check, users, search, star, link, lock, phone, grid, sparkle, mic, home, inbox",
      flat: "Solid tiles with a hard extruded edge behind each (no sheen, no soft shadow).",
      seconds: 3.4,
      demo: (t, env) => demoBackdrop(env, [floatingIcons({ t, env, icons: ["chat", "mail", "calendar", "chart", "doc", "video", "bell", "folder", "users", "search", "link"] })])
    },
    {
      id: "video-call-tile",
      n: 54,
      name: "Video-call tile in the UI",
      group: "ui",
      what: "A product screen with a live video tile (name tag, moving audio bars, live badge, running timer) while notes are typed in and ticked beside it.",
      call: "videoCallTile({t, env, src?: env.footage, name, title?, notes: string[], notesTitle?: 'Notes', start?, each?: 1.0, clockStart?, x?, y?, w?, h?})",
      flat: "The live dot blinks instead of glowing; the name tag is a solid panel.",
      footage: true,
      seconds: 4.4,
      demo: (t, env) => demoBackdrop(env, [videoCallTile({
        t,
        env,
        name: "Ana",
        title: "Weekly check-in",
        notes: ["Wants a monthly report", "Asked about pricing for teams", "Follow up on Friday"]
      })])
    },
    {
      id: "ui-room",
      n: 55,
      name: "UI floating in a 3D scene",
      group: "ui",
      what: "Product windows hover on a curved ribbon in a 3D room, rising into place and bobbing, while the camera slowly pans.",
      call: "uiRoom({t, env, windows: (imagePath | Node)[], start?, ww?: 900, wh?: 580, step?: 34, radius?: 1900, pan?: 9, wrap?: false})",
      flat: "A hard-lined floor grid on the dark ground; no light pool or fading mask.",
      seconds: 4,
      demo: (t, env) => {
        const ww = 900;
        const wh = 580;
        const chart = chartDraw({
          t: t + 2,
          env,
          series: DEMO_SERIES,
          labels: MONTHS,
          title: "Revenue by month",
          format: { prefix: "$", suffix: "k" },
          x: 0,
          y: 0,
          w: ww,
          h: wh - 48,
          panelStyle: { border: "none", borderRadius: "0px", boxShadow: void 0 }
        });
        const list = cardsBuild({
          t: 9,
          env,
          items: [{ title: "North", value: "+18%", icon: "chart" }, { title: "South", value: "+11%", icon: "users" }, { title: "East", value: "+6%", icon: "mail" }],
          x: 30,
          y: 30,
          w: ww - 60,
          cardH: 140,
          gap: 20
        });
        const centre = env.screen || chartDraw({ t: 9, env, series: DEMO_SERIES.slice(0, 1), labels: MONTHS, kind: "line", x: 0, y: 0, w: ww, h: wh - 48 });
        return uiRoom({ t, env, windows: [list, centre, chart], ww, wh });
      }
    },
    {
      id: "device-frame",
      n: 71,
      name: "Device whose screen becomes the frame",
      group: "ui",
      what: "The classic product shot: a device rises into place showing the product screen, then the camera pushes in until the screen's content exactly fills the frame and the device leaves it, so the screen becomes the next shot. The device follows the frame: a laptop (16:10 screen) in landscape, a phone in portrait for a mobile layout, else a frameless rounded screen card (portrait and square). Rebuilt UI passed as a builder lays out natively at the screen's own size, so its text wraps and nothing is cut; a screenshot shows the whole `crop` region (the caller snaps it to whole elements) with a little ground around it, scaled to fit, never cut further. Never stretched; pixel-sharp.",
      call: `deviceFrame({t, env, screen: ((size: {w, h}) => Node) | image path | Node, start?: 0, enterDur?: dur("long4"), becomeAt?: seconds, becomeDur?: dur("long4"), device?: "auto" | "laptop" | "phone" | "card", layout?: "desktop" | "mobile", crop?: {x, y, w, h} (shares of the screenshot: the region the shot is about, snapped to whole elements by the caller), cropPad?: image px of ground around the region (default 2% of its longer side), fill?: the ground colour around it, screenSize?: {w, h} (the screenshot's or Node's natural size), x?, y?, w?, ground?})  // a builder is called with the frame's size (laptop, card) or the phone screen's size`,
      flat: "Solid deep-tone bezel or phone body with a hard rim (the card: a hard line edge), a solid base and notch; no gloss, gradient or soft shadow (a soft shadow only where the brand allows card shadows). The screen's ground around contained content is a solid colour.",
      seconds: 3.4,
      demo: (t, env) => {
        const b = env.brand;
        if (env.w > env.h * 1.05) {
          const screen = env.screen || ((size) => fitDemo({ ...env, w: size.w, h: size.h }, demoDashboard(demoEnv(env)).node));
          return deviceFrame({ t, env, screen, start: 0.1, becomeAt: 1.8 });
        }
        const chat = (size) => layer("chat-screen", [chatStream({
          t: t + 2.6,
          env: { ...env, w: size.w, h: size.h },
          title: "Assistant",
          question: "Which region grew fastest last month?",
          answer: "North grew fastest: revenue rose 18% on more repeat orders, while South held steady.",
          start: 0.2,
          x: size.w * 0.06,
          y: size.h * 0.05,
          w: size.w * 0.88,
          h: size.h * 0.9
        })], { background: b.background });
        return deviceFrame({ t, env, screen: chat, start: 0.1, becomeAt: 1.8 });
      }
    }
  ];

  // src/studio/fx/shapes.ts
  var f2 = (v) => String(Math.round(v * 100) / 100);
  var attr = (s) => String(s).replace(/[^#a-zA-Z0-9(),.\s%-]/g, "");
  var svgDoc2 = (vw, vh, body) => `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 ${f2(vw)} ${f2(vh)}" overflow="visible">${body}</svg>`;
  var svgFull = (key, env, body, style = {}) => svg(key, svgDoc2(env.w, env.h, body), { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h), ...style });
  var dash = (k) => `pathLength="1" stroke-dasharray="1 1" stroke-dashoffset="${f2(1 - clamp(k))}"`;
  function trackAt2(track, t) {
    if (!track.length) return { x: 0, y: 0 };
    if (t <= track[0].t) return { x: track[0].x, y: track[0].y };
    for (let i = 1; i < track.length; i++) {
      const a = track[i - 1];
      const b = track[i];
      if (t <= b.t) {
        const k = ease.inOutCubic(progress(t, a.t, b.t - a.t));
        return { x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k) };
      }
    }
    const last = track[track.length - 1];
    return { x: last.x, y: last.y };
  }
  function logoNode(key, env, style) {
    if (env.logo) return image(key, env.logo, { objectFit: "contain", ...style });
    const w = parseFloat(String(style.width)) || 200;
    const h = parseFloat(String(style.height)) || 200;
    const s = Math.min(w, h) * 0.8;
    return box(key, { ...style }, [box("mark", { left: px((w - s) / 2), top: px((h - s) / 2), width: px(s), height: px(s), background: env.brand.primary, borderRadius: px(env.brand.radius * 1.5) })]);
  }
  function pushFootage(key, env, src, t, scale) {
    if (!src) return box(key, { left: "0px", top: "0px", width: px(env.w), height: px(env.h), background: darkGround(env.brand) });
    return media(key, src, t, { left: "0px", top: "0px", width: px(env.w), height: px(env.h), transform: tf({ s: scale }), transformOrigin: "50% 50%" });
  }
  var mapPoint = (env, p, scale) => ({ x: env.w / 2 + (p.x - env.w / 2) * scale, y: env.h / 2 + (p.y - env.h / 2) * scale });
  function wordSwap2(key, words2, t, style, x, y, size, width) {
    const shown = words2.filter((w, i) => i === 0 || w.word !== words2[i - 1].word);
    let idx = 0;
    shown.forEach((w, i) => {
      if (t >= w.at) idx = i;
    });
    const p = ease.emphasizedDecelerate(progress(t, shown[idx]?.at ?? 0, 0.42));
    const hgt = size * 1.35;
    const kids = [];
    if (idx > 0 && p < 1) kids.push(text(`w${idx - 1}`, shown[idx - 1].word, { ...style, left: "0px", top: "0px", transform: tf({ y: -hgt * p }), opacity: 1 - p }));
    if (shown[idx]) {
      const enter = idx === 0 ? ease.emphasizedDecelerate(progress(t, shown[0].at, 0.5)) : p;
      kids.push(text(`w${idx}`, shown[idx].word, { ...style, left: "0px", top: "0px", transform: tf({ y: hgt * (1 - enter) }), opacity: enter }));
    }
    return box(key, { left: px(x), top: px(y - hgt / 2), width: px(width), height: px(hgt), overflow: "hidden" }, kids);
  }
  var LINE_ICONS = ["lock", "check", "bolt", "chat"];
  function iconPaths(icon, open) {
    switch (icon) {
      case "lock": {
        const o = clamp(open, -0.05, 1.25);
        const top = 34 - 10 * o;
        return [
          "M30 48 H70 Q78 48 78 56 V82 Q78 90 70 90 H30 Q22 90 22 82 V56 Q22 48 30 48 Z",
          `M34 48 V${f2(top)} A16 16 0 0 1 66 ${f2(top)} V${f2(48 - 16 * o)}`,
          "M50 64 V74"
        ];
      }
      case "check":
        return ["M50 12 A38 38 0 1 1 50 88 A38 38 0 1 1 50 12", "M32 51 L45 64 L69 38"];
      case "bolt":
        return ["M56 10 L24 56 H48 L42 90 L76 42 H52 Z"];
      case "chat":
        return ["M24 20 H76 Q88 20 88 32 V60 Q88 72 76 72 H48 L30 86 V72 H24 Q12 72 12 60 V32 Q12 20 24 20 Z", "M33 46 H35", "M49 46 H51", "M65 46 H67"];
    }
  }
  function lineIconSvg(icon, { draw = 1, open = 0, color = "#000000", width = 6 } = {}) {
    const paths = iconPaths(icon, open);
    const n = paths.length;
    const gap = n > 1 ? Math.min(0.22, 0.6 / (n - 1)) : 0;
    const span = 1 - gap * (n - 1);
    const body = paths.map((d, i) => {
      const k = ease.inOutCubic(clamp((draw - gap * i) / span));
      return k <= 2e-3 ? "" : `<path d="${d}" ${dash(k)}/>`;
    }).join("");
    return `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100" overflow="visible"><g fill="none" stroke="${attr(color)}" stroke-width="${f2(width)}" stroke-linecap="round" stroke-linejoin="round">${body}</g></svg>`;
  }
  function lineIconMorph(t, env, { steps, x = env.w / 2, y = env.h / 2, size = 280, color, width = 6.5, wordSize = 132, drawDur = 0.75 }) {
    const b = env.brand;
    const stroke = color ?? b.primary;
    const segs = [];
    steps.forEach((s, i) => {
      const last = segs[segs.length - 1];
      if (!last || last.icon !== s.icon) {
        if (last) last.end = s.at;
        segs.push({ icon: s.icon, start: s.at, end: Infinity, from: i });
      }
    });
    const tileSize = size * 1.3;
    const longest = Math.max(1, ...steps.map((s) => (s.word || "").length));
    const wordW = longest * wordSize * 0.58;
    const gap = wordSize * 0.55;
    const left = x - (tileSize + gap + wordW) / 2;
    const tileIn = settle(t - (steps[0]?.at ?? 0));
    const kids = [];
    steps.forEach((s, i) => {
      if (i === 0) return;
      const p = progress(t, s.at, 0.55);
      if (p <= 0 || p >= 1) return;
      const k = ease.standard(p);
      const d = tileSize * (1 + 0.28 * k);
      kids.push(box(`pulse${i}`, {
        left: px(left + tileSize / 2 - d / 2),
        top: px(y - d / 2),
        width: px(d),
        height: px(d),
        borderRadius: px(b.radius * 2.4 * (d / tileSize)),
        border: `4px solid ${stroke}`,
        boxSizing: "border-box",
        opacity: 1 - p
      }));
    });
    const icons = segs.map((s, j) => {
      const drawIn = ease.standard(progress(t, s.start + (j > 0 ? 0.22 : 0.1), drawDur));
      const drawOut = ease.emphasizedAccelerate(progress(t, s.end, 0.32));
      let open = 0;
      if (s.icon === "lock") {
        open = steps[s.from].open ? 1 : 0;
        for (let i = s.from + 1; i < steps.length && steps[i].icon === "lock"; i++) {
          open += ((steps[i].open ? 1 : 0) - (steps[i - 1].open ? 1 : 0)) * settle(t - steps[i].at, { frequency: 2.4 });
        }
      }
      const draw = clamp(drawIn - drawOut);
      return svg(
        `icon${j}`,
        lineIconSvg(s.icon, { draw, open, color: stroke, width }),
        { left: px((tileSize - size) / 2), top: px((tileSize - size) / 2 - (s.icon === "lock" ? size * 0.04 : 0)), width: px(size), height: px(size) }
      );
    }).filter((_, j) => progress(t, segs[j].start, 0.01) > 0 && progress(t, segs[j].end, 0.35) < 1);
    kids.push(box("tile", {
      left: px(left),
      top: px(y - tileSize / 2),
      width: px(tileSize),
      height: px(tileSize),
      background: b.surface,
      border: `2px solid ${b.line || b.soft2 || b.muted}`,
      boxSizing: "border-box",
      borderRadius: px(b.radius * 2.4),
      boxShadow: panelShadow(b),
      transform: tf({ s: lerp(0.85, 1, tileIn) }),
      opacity: clamp(tileIn * 2)
    }, icons));
    const words2 = steps.filter((s) => s.word).map((s) => ({ at: s.at + 0.05, word: s.word }));
    if (words2.length) kids.push(wordSwap2("word", words2, t, typeStyle(b, wordSize, { weight: 700, tracking: -0.02 }), left + tileSize + gap, y, wordSize, wordW + wordSize));
    return layer("line-icon", kids);
  }
  function typeToUi(t, env, { word = "AI", placeholder = "Ask anything", greeting = "Hi! What can I find for you?", x = env.w / 2, y = env.h / 2, at = 0 } = {}) {
    const b = env.brand;
    const flat = isFlat(b);
    const T = t - at;
    const k1 = ease.emphasized(progress(T, 0.85, 0.6));
    const k2 = ease.emphasized(progress(T, 2.35, 0.6));
    const line = b.line || b.soft2 || b.muted;
    const kids = [];
    const blobIn = ease.emphasizedDecelerate(progress(T, 0.8, 0.45));
    const pw = 900, ph = 132, bw = 1020, bh = 236;
    const w0 = 220;
    const w = lerp(lerp(w0, pw, k1), bw, k2);
    const h = lerp(lerp(w0, ph, k1), bh, k2);
    const rPill = h / 2;
    const rTop = lerp(rPill, 52, k2);
    const rTail = lerp(rPill, 14, k2);
    const cx = x + lerp(0, 80, k2);
    const fillK = ease.standard(progress(T, 1.15, 0.4));
    const fill = mixColor(b.primary, b.surface, fillK);
    const content = [];
    const phOpacity = progress(T, 1.45, 0.3) * (1 - progress(T, 2.3, 0.2));
    if (phOpacity > 0) {
      const caretOn = Math.floor(T * 2.4) % 2 === 0 ? 1 : 0.15;
      content.push(box("caret", { left: "60px", top: px(h / 2 - 28), width: "5px", height: "56px", background: b.primary, opacity: phOpacity * caretOn }));
      content.push(text("placeholder", placeholder, { ...typeStyle(b, 48, { body: true, weight: 500, color: b.muted }), left: "84px", top: px(h / 2 - 28), opacity: phOpacity }));
    }
    const btn = ease.emphasizedDecelerate(progress(T, 1.3, 0.45)) * (1 - ease.emphasizedAccelerate(progress(T, 2.3, 0.25)));
    if (btn > 0) {
      const d = 96;
      content.push(box("send", { left: px(w - d - 18), top: px(h / 2 - d / 2), width: px(d), height: px(d), borderRadius: "50%", background: b.primary, transform: tf({ s: btn }) }, [
        svg(
          "arrow",
          `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100"><path d="M50 70 V32 M34 46 L50 30 L66 46" fill="none" stroke="${attr(onFill(b, b.primary))}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
          { left: "18px", top: "18px", width: "60px", height: "60px" }
        )
      ]));
    }
    const typed = Math.floor(progress(T, 2.95, 0.95) * greeting.length);
    if (k2 > 0.6) {
      content.push(text("greeting", greeting.slice(0, typed), { ...typeStyle(b, 58, { body: true, weight: 600 }), left: "60px", top: px(h / 2 - 32), opacity: progress(T, 2.8, 0.2) }));
      if (typed < greeting.length && T > 2.85) {
        const est = 60 + greeting.slice(0, typed).length * 58 * 0.5;
        content.push(box("tcaret", { left: px(est + 6), top: px(h / 2 - 30), width: "5px", height: "60px", background: b.primary, opacity: Math.floor(T * 3) % 2 ? 0.2 : 1 }));
      }
    }
    if (T >= 0.8) {
      kids.push(box("control", {
        left: px(cx - w / 2),
        top: px(y - h / 2),
        width: px(w),
        height: px(h),
        background: fill,
        boxSizing: "border-box",
        border: `3px solid ${mixColor(b.primary, line, k2)}`,
        borderRadius: `${px(rTop)} ${px(rTop)} ${px(rTop)} ${px(rTail)}`,
        boxShadow: fillK > 0.5 ? panelShadow(b) : void 0,
        overflow: "hidden",
        transform: tf({ s: blobIn }),
        opacity: clamp(blobIn * 3)
      }, content));
    }
    const letters = word.split("");
    const ls = 300;
    const gone = progress(T, 0.95, 0.35);
    if (gone < 1) {
      kids.push(box("word", {
        left: "0px",
        top: px(y - ls * 0.62),
        width: px(env.w),
        height: px(ls * 1.25),
        display: "flex",
        justifyContent: "center",
        alignItems: "center",
        transform: flat ? tf({ sx: lerp(1, 0.12, k1), sy: lerp(1, 0.45, k1) }) : tf({ s: lerp(1, 0.35, k1) }),
        opacity: 1 - gone,
        filter: flat ? void 0 : `blur(${f2(28 * k1)}px)`
      }, letters.map((ch, i) => {
        const e = ease.emphasizedDecelerate(progress(T, 0.05 + i * 0.09, 0.55));
        return text(`l${i}`, ch, {
          ...typeStyle(b, ls, { weight: 800, tracking: -0.03, color: k1 > 0 ? mixColor(b.ink, b.primary, k1) : b.ink }),
          position: "relative",
          display: "inline-block",
          transform: tf({ y: (1 - e) * 120 }),
          opacity: clamp(e * 1.5)
        });
      })));
    }
    const av = settle(T - 2.75);
    if (av > 0) {
      const d = 128;
      kids.push(box("avatar", { left: px(cx - bw / 2 - d - 36), top: px(y + bh / 2 - d), width: px(d), height: px(d), borderRadius: "50%", background: b.primary, transform: tf({ s: av }) }, [
        svg(
          "spark",
          `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100"><path d="M50 16 Q54 46 84 50 Q54 54 50 84 Q46 54 16 50 Q46 46 50 16 Z" fill="${attr(onFill(b, b.primary))}"/></svg>`,
          { left: px(d * 0.22), top: px(d * 0.22), width: px(d * 0.56), height: px(d * 0.56) }
        )
      ]));
      kids.push(text("who", "Assistant", { ...typeStyle(b, 36, { body: true, weight: 600, color: b.muted }), left: px(cx - bw / 2 + 8), top: px(y - bh / 2 - 62), opacity: clamp(av) }));
    }
    return layer("type-to-ui", kids);
  }
  function buttonToOrb(t, env, { label = "+ New", live = "Live", name = "Your team", x = env.w / 2, y = env.h / 2, at = 0 } = {}) {
    const b = env.brand;
    const flat = isFlat(b);
    const T = t - at;
    const glow = emphasis(b);
    const pop = spring(T, { frequency: 2, damping: 0.62 });
    const press = T > 0.62 && T < 0.9 ? Math.sin((T - 0.62) / 0.28 * Math.PI) : 0;
    const k1 = ease.inOutCubic(progress(T, 0.9, 0.55));
    const k2 = ease.inOutExpo(progress(T, 2.4, 0.75));
    const D = 300;
    const TW = 1120, TH = 630;
    const w = lerp(lerp(380, D, k1), TW, k2);
    const h = lerp(lerp(124, D, k1), TH, k2);
    const r = lerp(lerp(Math.min(62, b.radius * 1.6), D / 2, k1), b.radius * 2, k2);
    const breathe = k1 >= 1 && k2 <= 0 ? 1 + 0.035 * Math.sin((T - 1.45) * Math.PI * 2 * 1.1) : 1;
    const scale = lerp(0.6, 1, pop) * (1 - 0.06 * press) * breathe;
    const kids = [];
    const orbOn = k1 * (1 - k2);
    if (orbOn > 0.01) {
      if (flat) {
        for (let i = 0; i < 3; i++) {
          const p = ((T - 1.3 - i * 0.33) % 1 + 1) % 1;
          if (T < 1.3 + i * 0.33) continue;
          const d = D * (1 + 0.85 * ease.outCubic(p));
          kids.push(box(`ring${i}`, {
            left: px(x - d / 2),
            top: px(y - d / 2),
            width: px(d),
            height: px(d),
            borderRadius: "50%",
            border: `6px solid ${b.primary}`,
            boxSizing: "border-box",
            opacity: (1 - p) * orbOn
          }));
        }
      } else {
        const d = D * 2.4 * (1 + 0.06 * Math.sin(T * Math.PI * 2 * 1.1));
        kids.push(box("glow", {
          left: px(x - d / 2),
          top: px(y - d / 2),
          width: px(d),
          height: px(d),
          borderRadius: "50%",
          background: `radial-gradient(circle, ${rgba(glow, 0.55)} 0%, ${rgba(b.primary, 0.25)} 35%, ${rgba(b.primary, 0)} 68%)`,
          opacity: orbOn
        }));
      }
    }
    const inside = [];
    const labelGone = progress(T, 0.9, 0.3);
    if (labelGone < 1) {
      inside.push(text("label", label, {
        ...typeStyle(b, 54, { weight: 700, color: onFill(b, b.primary) }),
        left: "0px",
        top: px(h / 2 - 31),
        width: px(w),
        textAlign: "center",
        opacity: 1 - labelGone,
        filter: flat ? void 0 : `blur(${f2(14 * labelGone)}px)`,
        transform: tf({ s: lerp(1, flat ? 0.4 : 0.8, labelGone) })
      }));
    }
    if (orbOn > 0.01) {
      if (flat) {
        const d = w * 0.62;
        inside.push(box("core", {
          left: px(w / 2 - d / 2),
          top: px(h / 2 - d / 2),
          width: px(d),
          height: px(d),
          borderRadius: "50%",
          border: `8px solid ${mixColor(b.primary, b.surface, 0.55)}`,
          boxSizing: "border-box",
          opacity: orbOn
        }));
        const d2 = w * 0.26;
        inside.push(box("dot", {
          left: px(w / 2 - d2 / 2),
          top: px(h / 2 - d2 / 2),
          width: px(d2),
          height: px(d2),
          borderRadius: "50%",
          background: b.surface,
          opacity: orbOn,
          transform: tf({ s: 1 + 0.12 * Math.sin(T * Math.PI * 2 * 1.1) })
        }));
      } else {
        inside.push(box("sphere", {
          left: "0px",
          top: "0px",
          width: px(w),
          height: px(h),
          opacity: orbOn,
          background: `radial-gradient(circle at 34% 30%, ${mixColor(b.primary, "#ffffff", 0.6)} 0%, ${b.primary} 42%, ${mixColor(b.primary, b.deep, 0.6)} 100%)`
        }));
        inside.push(box("sheen", {
          left: px(w * 0.2),
          top: px(h * 0.1),
          width: px(w * 0.36),
          height: px(h * 0.22),
          borderRadius: "50%",
          opacity: orbOn * 0.7,
          background: `radial-gradient(ellipse, ${rgba("#ffffff", 0.85)} 0%, ${rgba("#ffffff", 0)} 70%)`,
          transform: tf({ r: -24 })
        }));
      }
    }
    if (k2 > 0) {
      const fw = TW, fh = TH;
      const reveal = progress(T, 2.45, 0.5);
      inside.push(env.footage ? media("footage", env.footage, Math.max(0, T - 2.4), { left: px((w - fw) / 2), top: px((h - fh) / 2), width: px(fw), height: px(fh), opacity: reveal, transform: tf({ s: lerp(1.12, 1, ease.outCubic(progress(T, 2.4, 1.6))) }) }) : box("footage", { left: "0px", top: "0px", width: px(w), height: px(h), background: darkGround(b), opacity: reveal }));
      const ui = progress(T, 3.05, 0.4);
      if (ui > 0) {
        const chipBg = rgba(darkGround(b), 0.72);
        inside.push(box("live", {
          left: px(32),
          top: px(32),
          height: px(64),
          paddingLeft: "64px",
          paddingRight: "26px",
          borderRadius: "32px",
          background: chipBg,
          opacity: ui,
          transform: tf({ y: (1 - ease.outCubic(ui)) * -20 })
        }, [
          box("dot", { left: "24px", top: "22px", width: "20px", height: "20px", borderRadius: "50%", background: b.danger || b.primary, opacity: Math.floor(T * 1.6) % 2 ? 0.45 : 1 }),
          text("t", live, { ...typeStyle(b, 34, { body: true, weight: 600, color: b.surface }), position: "relative", top: "10px" })
        ]));
        inside.push(box("name", {
          left: px(32),
          top: px(h - 96),
          height: px(64),
          paddingLeft: "26px",
          paddingRight: "26px",
          borderRadius: px(b.radius),
          background: chipBg,
          opacity: ui,
          transform: tf({ y: (1 - ease.outCubic(ui)) * 20 })
        }, [
          text("t", name, { ...typeStyle(b, 34, { body: true, weight: 600, color: b.surface }), position: "relative", top: "10px" })
        ]));
        const glyphs = ["M50 22 V54 M38 40 V54 Q38 66 50 66 Q62 66 62 54 V40 M50 66 V78", "M26 36 H62 V64 H26 Z M62 46 L78 38 V62 L62 54", "M24 56 Q50 34 76 56 L70 66 L58 60 V52 Q50 48 42 52 V60 L30 66 Z"];
        glyphs.forEach((d, i) => {
          const e = ease.outBack(progress(T, 3.1 + i * 0.07, 0.4));
          const s = 84;
          const bx = w / 2 + (i - 1) * 112 - s / 2;
          const fillC = i === 2 ? b.danger || b.primary : rgba(darkGround(b), 0.72);
          const filled = i === 2;
          inside.push(box(`ctl${i}`, { left: px(bx), top: px(h - s - 28), width: px(s), height: px(s), borderRadius: "50%", background: fillC, transform: tf({ s: e }) }, [
            svg(
              "g",
              `<svg xmlns="http://www.w3.org/2000/svg" width="100%" height="100%" viewBox="0 0 100 100"><path d="${d}" fill="${filled ? attr(b.surface) : "none"}" stroke="${attr(b.surface)}" stroke-width="${filled ? 0 : 6}" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
              { left: "16px", top: "16px", width: "52px", height: "52px" }
            )
          ]));
        });
      }
    }
    kids.push(box("morph", {
      left: px(x - w / 2),
      top: px(y - h / 2),
      width: px(w),
      height: px(h),
      borderRadius: px(r),
      background: b.primary,
      overflow: "hidden",
      boxShadow: k2 > 0.5 ? panelShadow(b, "dialog") : void 0,
      transform: tf({ s: scale }),
      opacity: clamp(pop * 2)
    }, inside));
    return layer("button-orb", kids);
  }
  var BLOB_ANCHORS = [[0.16, 0.24], [0.8, 0.18], [0.64, 0.8], [0.22, 0.82], [0.5, 0.46], [0.94, 0.6], [0.04, 0.52], [0.38, 0.1]];
  function gradientBlobs(t, env, { colors, count = 5, seed = 7, speed = 1, ground: ground2, strength = 1 } = {}) {
    const b = env.brand;
    const flat = isFlat(b);
    const g = ground2 ?? b.background;
    const r = rng(seed);
    const palette = colors ?? (flat ? [mixColor(b.primary, g, 0.82), b.soft2 || mixColor(b.primary, g, 0.86), mixColor(b.primary, g, 0.7), mixColor(b.deep, g, 0.9), mixColor(b.primary, g, 0.72)] : [b.primary, emphasis(b), b.soft2 || mixColor(b.primary, g, 0.6), mixColor(b.primary, b.deep, 0.25), emphasis(b)]);
    const big = Math.max(env.w, env.h);
    const kids = [];
    for (let i = 0; i < count; i++) {
      const [ax, ay] = BLOB_ANCHORS[i % BLOB_ANCHORS.length];
      const s = big * (flat ? 0.2 + 0.16 * r() : 0.42 + 0.22 * r());
      const jx = (r() - 0.5) * 0.08, jy = (r() - 0.5) * 0.08;
      const px0 = (ax + jx) * env.w + noise(t * 0.16 * speed + i * 9.1, seed + i) * env.w * 0.14;
      const py0 = (ay + jy) * env.h + noise(t * 0.13 * speed + i * 4.7, seed + 31 + i) * env.h * 0.16;
      const c = palette[i % palette.length];
      const intro = ease.outCubic(progress(t, i * 0.08, 0.9));
      if (flat) {
        const kind = i % 4;
        const ww = kind === 2 ? s * 1.5 : s;
        const hh = kind === 2 ? s * 0.5 : s;
        const rot = (r() - 0.5) * 40 + t * 7 * speed * (i % 2 ? 1 : -1);
        const shape = kind === 3 ? { border: `${px(s * 0.1)} solid ${c}`, boxSizing: "border-box", borderRadius: "50%" } : { background: c, borderRadius: kind === 0 ? "50%" : kind === 1 ? px(s * 0.22) : px(hh) };
        kids.push(box(`b${i}`, { left: px(px0 - ww / 2), top: px(py0 - hh / 2), width: px(ww), height: px(hh), ...shape, opacity: intro * strength, transform: tf({ r: rot, s: lerp(0.8, 1, intro) }) }));
      } else {
        kids.push(box(`b${i}`, {
          left: px(px0 - s / 2),
          top: px(py0 - s / 2),
          width: px(s),
          height: px(s),
          borderRadius: "50%",
          background: `radial-gradient(circle, ${rgba(c, 0.7)} 0%, ${rgba(c, 0.32)} 38%, ${rgba(c, 0)} 70%)`,
          filter: "blur(40px)",
          opacity: intro * strength * 0.9,
          transform: tf({ s: 1 + 0.08 * noise(t * 0.3 * speed + i, seed + 77) })
        }));
      }
    }
    return layer("blobs", kids, { background: g, overflow: "hidden" });
  }
  function dotField(t, env, { spacing = 34, size = 3.4, mode = "wave", origin, speed = 560, wavelength = 300, ground: ground2, color, crest, intro = true } = {}) {
    const b = env.brand;
    const flat = isFlat(b);
    const g = ground2 ?? darkGround(b);
    const darkBg = (() => {
      const c = g.replace("#", "");
      const n = parseInt(c.length === 3 ? c.split("").map((x) => x + x).join("") : c, 16);
      return (n >> 16 & 255) * 0.3 + (n >> 8 & 255) * 0.59 + (n & 255) * 0.11 < 128;
    })();
    const dot = color ?? (darkBg ? mixColor(g, b.surface, 0.24) : mixColor(g, b.muted, 0.35));
    const top = crest ?? (darkBg ? mixColor(emphasis(b), b.surface, flat ? 0.2 : 0) : b.primary);
    const L = 10;
    const cols = Array.from({ length: L }, (_, i) => mixColor(dot, top, i / (L - 1)));
    const o = origin ?? { x: env.w / 2, y: env.h / 2 };
    const draw = (ctx, W, H) => {
      const sx = W / env.w;
      const sy = H / env.h;
      const buckets = Array.from({ length: L }, () => []);
      const reach = intro ? t * speed * 1.8 : Infinity;
      const offX = (env.w % spacing + spacing) / 2;
      const offY = (env.h % spacing + spacing) / 2;
      for (let yy = offY; yy < env.h; yy += spacing) {
        for (let xx = offX; xx < env.w; xx += spacing) {
          const d = Math.hypot(xx - o.x, yy - o.y);
          if (d > reach) continue;
          const appear2 = intro ? clamp((reach - d) / 220) : 1;
          let f = 0;
          if (mode === "wave") f = Math.pow(Math.max(0, Math.cos(2 * Math.PI * (d - t * speed) / wavelength)), 4) * (0.35 + 0.65 * clamp(1 - d / (Math.max(env.w, env.h) * 0.9)));
          else if (mode === "pulse") f = 0.5 + 0.5 * Math.sin(t * Math.PI * 2 * 0.7 - d / wavelength);
          if (intro && appear2 < 1) f = Math.max(f, (1 - appear2) * 0.8);
          const lvl = Math.round(clamp(f) * (L - 1));
          buckets[lvl].push(xx * sx, yy * sy, size * (1 + 1.4 * clamp(f)) * appear2 * sx);
        }
      }
      buckets.forEach((list, lvl) => {
        if (!list.length) return;
        ctx.fillStyle = cols[lvl];
        if (!flat && lvl >= L - 3) {
          ctx.shadowColor = top;
          ctx.shadowBlur = 14 * sx;
        } else ctx.shadowBlur = 0;
        ctx.beginPath();
        for (let i = 0; i < list.length; i += 3) {
          ctx.moveTo(list[i] + list[i + 2], list[i + 1]);
          ctx.arc(list[i], list[i + 1], Math.max(0.2, list[i + 2]), 0, Math.PI * 2);
        }
        ctx.fill();
      });
      ctx.shadowBlur = 0;
      void sy;
    };
    return layer("dot-field", [canvas("dots", draw, { position: "absolute", left: "0px", top: "0px", width: px(env.w), height: px(env.h) })], { background: g, overflow: "hidden" });
  }
  function hudRings(t, env, { footage = env.footage, track, radius = 170, label, push = 0.05, span = 4 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const scale = 1 + push * ease.inOutCubic(clamp(t / span));
    const c = mapPoint(env, trackAt2(track, t), scale);
    const R = radius * scale;
    const ink = b.surface;
    const hot = mixColor(emphasis(b), b.surface, flat ? 0.2 : 0);
    const k0 = ease.outExpo(progress(t, 0, 0.7));
    const Rr = R * lerp(1.6, 1, k0);
    const parts = [];
    for (let i = 0; i < 4; i++) {
      const base = R * (1.42 + 0.34 * i);
      const pts = [];
      for (let a = 0; a <= 96; a++) {
        const th2 = a / 96 * Math.PI * 2;
        const rr = base * (1 + 0.06 * Math.sin(3 * th2 + i * 1.7 + t * 0.6) + 0.04 * Math.sin(5 * th2 - i * 0.9 - t * 0.45));
        pts.push(`${a ? "L" : "M"}${f2(c.x + rr * Math.cos(th2))} ${f2(c.y + rr * Math.sin(th2))}`);
      }
      const kd = ease.inOutCubic(progress(t, 0.15 + i * 0.12, 0.9));
      if (kd > 0) parts.push(`<path d="${pts.join(" ")}Z" fill="none" stroke="${attr(ink)}" stroke-opacity="${f2(0.55 - i * 0.1)}" stroke-width="2" ${dash(kd)}/>`);
    }
    parts.push(`<circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="${f2(Rr)}" fill="none" stroke="${attr(ink)}" stroke-width="3" opacity="${f2(k0)}"/>`);
    parts.push(`<g transform="rotate(${f2(t * 40)} ${f2(c.x)} ${f2(c.y)})"><circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="${f2(Rr * 0.78)}" fill="none" stroke="${attr(ink)}" stroke-width="3" stroke-dasharray="4 14" opacity="${f2(0.8 * k0)}"/></g>`);
    const arcR = Rr * 1.15;
    const arcs = [];
    for (let i = 0; i < 3; i++) {
      const a0 = (i * 120 - t * 55) * (Math.PI / 180);
      const a1 = a0 + 70 * (Math.PI / 180) * ease.outCubic(progress(t, 0.3 + i * 0.08, 0.6));
      arcs.push(`<path d="M${f2(c.x + arcR * Math.cos(a0))} ${f2(c.y + arcR * Math.sin(a0))} A${f2(arcR)} ${f2(arcR)} 0 0 1 ${f2(c.x + arcR * Math.cos(a1))} ${f2(c.y + arcR * Math.sin(a1))}"/>`);
    }
    parts.push(`<g fill="none" stroke="${attr(hot)}" stroke-width="7" stroke-linecap="round">${arcs.join("")}</g>`);
    const ticks = [];
    const tk = progress(t, 0.4, 0.6);
    for (let i = 0; i < 72 * tk; i++) {
      const th2 = i / 72 * Math.PI * 2 + t * 0.12;
      const r1 = Rr * 1.3, r2 = Rr * (i % 6 === 0 ? 1.4 : 1.34);
      ticks.push(`M${f2(c.x + r1 * Math.cos(th2))} ${f2(c.y + r1 * Math.sin(th2))} L${f2(c.x + r2 * Math.cos(th2))} ${f2(c.y + r2 * Math.sin(th2))}`);
    }
    if (ticks.length) parts.push(`<path d="${ticks.join(" ")}" stroke="${attr(ink)}" stroke-width="2" opacity="0.6"/>`);
    const cross = [0, 90, 180, 270].map((deg) => {
      const th2 = deg * Math.PI / 180;
      return `M${f2(c.x + Rr * 0.86 * Math.cos(th2))} ${f2(c.y + Rr * 0.86 * Math.sin(th2))} L${f2(c.x + Rr * 1.08 * Math.cos(th2))} ${f2(c.y + Rr * 1.08 * Math.sin(th2))}`;
    }).join(" ");
    parts.push(`<path d="${cross}" stroke="${attr(hot)}" stroke-width="4" stroke-linecap="round" opacity="${f2(k0)}"/>`);
    parts.push(`<circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="7" fill="${attr(hot)}" opacity="${f2(k0)}"/>`);
    if (t > 0.5) {
      const ph = (t - 0.5) % 1.5 / 1.5;
      parts.push(`<circle cx="${f2(c.x)}" cy="${f2(c.y)}" r="${f2(R * lerp(0.3, 2.8, ease.outCubic(ph)))}" fill="none" stroke="${attr(hot)}" stroke-width="3" opacity="${f2((1 - ph) * 0.9)}"/>`);
    }
    const lk = ease.inOutCubic(progress(t, 0.8, 0.45));
    const chipW = label ? 72 + label.length * 40 * 0.56 : 0;
    const side = c.x + R * 1.75 + 98 + chipW > env.w - 48 ? -1 : 1;
    const th = (side > 0 ? -38 : -142) * Math.PI / 180;
    const p0 = { x: c.x + Rr * 1.15 * Math.cos(th), y: c.y + Rr * 1.15 * Math.sin(th) };
    const p1 = { x: c.x + side * R * 1.75, y: c.y - R * 1.45 };
    const p2 = { x: p1.x + side * 90, y: p1.y };
    if (label && lk > 0) parts.push(`<path d="M${f2(p0.x)} ${f2(p0.y)} L${f2(p1.x)} ${f2(p1.y)} L${f2(p2.x)} ${f2(p2.y)}" fill="none" stroke="${attr(ink)}" stroke-width="3" ${dash(lk)}/>`);
    const kids = [
      pushFootage("footage", env, footage, t, scale),
      box("tint", { left: "0px", top: "0px", width: px(env.w), height: px(env.h), background: rgba(darkGround(b), 0.3) }),
      svgFull("hud", env, parts.join(""), flat ? {} : { filter: `drop-shadow(0 0 6px ${rgba(hot, 0.85)})` })
    ];
    if (label) {
      const lp = ease.outCubic(progress(t, 1.1, 0.4));
      const edge = side > 0 ? { left: px(p2.x + 8), borderLeft: `8px solid ${hot}`, borderRadius: `0 ${px(b.radius)} ${px(b.radius)} 0`, clipPath: `inset(0 ${f2((1 - lp) * 100)}% 0 0)` } : { right: px(env.w - p2.x + 8), borderRight: `8px solid ${hot}`, borderRadius: `${px(b.radius)} 0 0 ${px(b.radius)}`, clipPath: `inset(0 0 0 ${f2((1 - lp) * 100)}%)` };
      kids.push(box("readout", {
        ...edge,
        top: px(p2.y - 40),
        height: "80px",
        paddingLeft: "28px",
        paddingRight: "28px",
        whiteSpace: "nowrap",
        background: rgba(darkGround(b), 0.75),
        overflow: "hidden"
      }, [
        text("t", labelCaseSafe(b, label), { ...typeStyle(b, 40, { body: true, weight: 600, color: b.surface }), position: "relative", top: "18px" })
      ]));
    }
    return layer("hud-rings", kids, { overflow: "hidden" });
  }
  var labelCaseSafe = (b, s) => b.effects?.label_case === "upper" ? s.toUpperCase() : s;
  function cornerBrackets(t, env, { footage = env.footage, rect, label, at = 0, arrows = true, push = 0.04, span = 4 }) {
    const b = env.brand;
    const T = t - at;
    const scale = 1 + push * ease.inOutCubic(clamp(t / span));
    const tl = mapPoint(env, { x: rect.x, y: rect.y }, scale);
    const br = mapPoint(env, { x: rect.x + rect.w, y: rect.y + rect.h }, scale);
    const snap = spring(T - 0.1, { frequency: 1.9, damping: 0.62 });
    const pad = lerp(110, 18, snap);
    const x0 = tl.x - pad, y0 = tl.y - pad, x1 = br.x + pad, y1 = br.y + pad;
    const arm = Math.min(x1 - x0, y1 - y0) * 0.26;
    const col = emphasis(b);
    const ink = b.surface;
    const kd = ease.outCubic(progress(T, 0.05, 0.55));
    const corners = [[x0, y0, 1, 1], [x1, y0, -1, 1], [x1, y1, -1, -1], [x0, y1, 1, -1]];
    const parts = [];
    corners.forEach(([cx, cy, dx, dy]) => {
      parts.push(`<path d="M${f2(cx)} ${f2(cy)} H${f2(cx + dx * arm)}" ${dash(kd)}/>`);
      parts.push(`<path d="M${f2(cx)} ${f2(cy)} V${f2(cy + dy * arm)}" ${dash(kd)}/>`);
    });
    const body = [`<g fill="none" stroke="${attr(col)}" stroke-width="12" stroke-linecap="square">${parts.join("")}</g>`];
    if (arrows) {
      const ar = [];
      const defs = [
        [x1 + 36, y0 - 36, x1 + 250, y0 - 220, 0.5],
        [x0 - 36, y1 + 36, x0 - 250, y1 + 220, 0.62]
      ];
      defs.forEach(([tx, ty, sx, sy, start]) => {
        const k = ease.inOutCubic(progress(T, start, 0.5));
        if (k <= 0) return;
        const ex = lerp(sx, tx, k), ey = lerp(sy, ty, k);
        ar.push(`<path d="M${f2(sx)} ${f2(sy)} L${f2(ex)} ${f2(ey)}"/>`);
        const hk = ease.outBack(progress(T, start + 0.4, 0.3));
        if (hk > 0) {
          const ang = Math.atan2(ty - sy, tx - sx);
          const L = 38 * hk;
          const a1 = ang + Math.PI * 0.8, a2 = ang - Math.PI * 0.8;
          ar.push(`<path d="M${f2(tx + L * Math.cos(a1))} ${f2(ty + L * Math.sin(a1))} L${f2(tx)} ${f2(ty)} L${f2(tx + L * Math.cos(a2))} ${f2(ty + L * Math.sin(a2))}"/>`);
        }
      });
      body.push(`<g fill="none" stroke="${attr(ink)}" stroke-width="6" stroke-linecap="round" stroke-linejoin="round">${ar.join("")}</g>`);
    }
    const kids = [
      pushFootage("footage", env, footage, t, scale),
      box("tint", { left: "0px", top: "0px", width: px(env.w), height: px(env.h), background: rgba(darkGround(b), 0.18) }),
      svgFull("brackets", env, body.join(""))
    ];
    if (label) {
      const lp = ease.outCubic(progress(T, 0.55, 0.45));
      const fg = onFill(b, col);
      kids.push(box("tab", {
        left: px(x0 - 6),
        top: px(y0 - 98),
        height: "78px",
        paddingLeft: "28px",
        paddingRight: "28px",
        background: col,
        borderRadius: px(b.radius),
        clipPath: `inset(0 ${f2((1 - lp) * 100)}% 0 0)`,
        transform: tf({ y: (1 - lp) * 12 })
      }, [
        text("t", labelCaseSafe(b, label), { ...typeStyle(b, 40, { body: true, weight: 700, color: fg }), position: "relative", top: "16px" })
      ]));
    }
    return layer("corner-brackets", kids, { overflow: "hidden" });
  }
  function patternToLogo(t, env, { converge = 1.9, logoW = 760, logoH = 200, ground: ground2, rays = 40, rings = 6 } = {}) {
    const b = env.brand;
    const cx = env.w / 2, cy = env.h / 2;
    const g = ground2 ?? b.background;
    const kIn = lerp(0.3, 1, ease.outCubic(progress(t, 0, 0.7)));
    const kC = ease.inExpo(progress(t, converge - 1.1, 1.1));
    const rot = 18 * ease.outCubic(progress(t, 0, converge)) + 40 * kC;
    const ex = logoW / 2 + 40, ey = logoH / 2 + 40;
    const parts = [];
    const lineCol = mixColor(b.primary, g, 0.35);
    if (kC < 1) {
      const rayPaths = [];
      for (let i = 0; i < rays; i++) {
        const th = i / rays * Math.PI * 2 + rot * Math.PI / 180;
        const land = 1 / Math.sqrt(Math.pow(Math.cos(th) / ex, 2) + Math.pow(Math.sin(th) / ey, 2));
        const r1 = lerp(lerp(land, 330, kIn), land, kC);
        const r2 = lerp(lerp(land, 1250 - i % 3 * 180, kIn), land + 4, kC);
        rayPaths.push(`M${f2(cx + r1 * Math.cos(th))} ${f2(cy + r1 * Math.sin(th))} L${f2(cx + r2 * Math.cos(th))} ${f2(cy + r2 * Math.sin(th))}`);
      }
      parts.push(`<path d="${rayPaths.join(" ")}" stroke="${attr(lineCol)}" stroke-width="3" stroke-linecap="round" fill="none" opacity="${f2(1 - kC * 0.4)}"/>`);
      for (let j = 0; j < rings; j++) {
        const s = lerp(1, 0, kC);
        const rx = lerp(ex, 200 + j * 150, kIn) * s + ex * (1 - s);
        const ry = lerp(ey, 200 + j * 150, kIn) * s + ey * (1 - s);
        const dir = j % 2 ? 1 : -1;
        const segs = [];
        for (let q = 0; q < 3; q++) {
          const a0 = (q * 120 + dir * rot * (1 + j * 0.3)) * Math.PI / 180;
          const a1 = a0 + (70 + 10 * (j % 3)) * Math.PI / 180 * ease.inOutCubic(progress(t, 0.1 + j * 0.06, 0.7));
          segs.push(`M${f2(cx + rx * Math.cos(a0))} ${f2(cy + ry * Math.sin(a0))} A${f2(rx)} ${f2(ry)} 0 0 1 ${f2(cx + rx * Math.cos(a1))} ${f2(cy + ry * Math.sin(a1))}`);
        }
        parts.push(`<path d="${segs.join(" ")}" stroke="${attr(j % 2 ? b.primary : mixColor(b.primary, b.deep, 0.4))}" stroke-width="${j % 2 ? 5 : 3}" stroke-linecap="round" fill="none"/>`);
      }
    }
    const shock = progress(t, converge, 0.6);
    if (shock > 0 && shock < 1) {
      const k = ease.outCubic(shock);
      parts.push(`<ellipse cx="${f2(cx)}" cy="${f2(cy)}" rx="${f2(ex * (1 + 0.6 * k))}" ry="${f2(ey * (1 + 1.6 * k))}" fill="none" stroke="${attr(b.primary)}" stroke-width="${f2(6 * (1 - k) + 1)}" opacity="${f2(1 - shock)}"/>`);
    }
    const lk = ease.outCubic(progress(t, converge - 0.12, 0.55));
    const kids = [svgFull("pattern", env, parts.join(""), { opacity: clamp(t / 0.25) })];
    if (lk > 0) {
      kids.push(logoNode("logo", env, {
        left: px(cx - logoW / 2),
        top: px(cy - logoH / 2),
        width: px(logoW),
        height: px(logoH),
        clipPath: `inset(0 ${f2((1 - lk) * 50)}% 0 ${f2((1 - lk) * 50)}%)`,
        transform: tf({ s: lerp(0.86, 1, spring(t - converge + 0.12, { frequency: 1.8, damping: 0.65 })) })
      }));
    }
    return layer("pattern-logo", kids, { background: g, overflow: "hidden" });
  }
  function logoFromDot(t, env, { color, ring = 190, logoW = 660, logoH = 170, gap = 52, ground: ground2, at = 0 } = {}) {
    const b = env.brand;
    const T = t - at;
    const col = color ?? b.primary;
    const cx = env.w / 2, cy = env.h / 2;
    const dot = settle(T, { frequency: 2.4 });
    const grow = ease.standard(progress(T, 0.35, 0.55));
    const open = ease.emphasizedDecelerate(progress(T, 0.55, 0.45));
    const slide = ease.standard(progress(T, 1.05, 0.8));
    const D = lerp(46 * dot, ring, grow);
    const bw = lerp(D / 2, ring * 0.12, open);
    const total = ring + gap + logoW;
    const ringCx = lerp(cx, cx - total / 2 + ring / 2, slide);
    const kids = [];
    if (slide > 0) {
      const maskLeft = ringCx + ring / 2 - bw / 2;
      const finalLeft = cx - total / 2 + ring + gap;
      const logoLeft = lerp(ringCx - logoW, finalLeft, slide);
      kids.push(box("mask", { left: px(maskLeft), top: px(cy - logoH / 2), width: px(Math.max(0, env.w - maskLeft)), height: px(logoH), overflow: "hidden" }, [
        logoNode("logo", env, { left: px(logoLeft - maskLeft), top: "0px", width: px(logoW), height: px(logoH) })
      ]));
    }
    kids.push(box("ring", {
      left: px(ringCx - D / 2),
      top: px(cy - D / 2),
      width: px(D),
      height: px(D),
      borderRadius: "50%",
      border: `${px(bw)} solid ${col}`,
      boxSizing: "border-box",
      transform: tf({ s: 1 + 0.03 * Math.sin(progress(T, 1.85, 0.4) * Math.PI) })
    }));
    return layer("logo-dot", kids, { background: ground2 ?? b.background, overflow: "hidden" });
  }
  function logoCircle(t, env, { next, zoomAt = 2.4, zoomDur = 0.9, disc = 540, logoW = 400, logoH = 150, ground: ground2 } = {}) {
    const b = env.brand;
    const flat = isFlat(b);
    const cx = env.w / 2, cy = env.h / 2;
    const g = ground2 ?? darkGround(b);
    const ring = emphasis(b, true);
    const ringCol = flat ? b.primary : ring;
    const pop = spring(t, { frequency: 1.7, damping: 0.68 });
    const kz = progress(t, zoomAt, zoomDur);
    const zoom = Math.exp(Math.log(26) * ease.inCubic(kz));
    const beat = Math.pow(Math.max(0, Math.sin(Math.max(0, t - 0.5) * Math.PI * 1.25)), 4);
    const kids = [];
    const R = disc / 2 * zoom * lerp(0.7, 1, pop);
    if (kz > 0.2 || t >= zoomAt + zoomDur) {
      kids.push(box("next-wrap", {
        left: "0px",
        top: "0px",
        width: px(env.w),
        height: px(env.h),
        overflow: "hidden",
        clipPath: `circle(${f2(R)}px at ${f2(cx)}px ${f2(cy)}px)`
      }, [next ?? demoScene("next", env, "Your data, answered", "light")]));
    }
    const group = [];
    if (flat) {
      for (let i = 0; i < 2; i++) {
        const p = ((t - 0.6 - i * 0.4) % 0.8 + 0.8) % 0.8 / 0.8;
        if (t < 0.6 + i * 0.4 || kz > 0) continue;
        const d = disc * (1.16 + 0.5 * ease.outCubic(p));
        group.push(box(`out${i}`, { left: px(-d / 2), top: px(-d / 2), width: px(d), height: px(d), borderRadius: "50%", border: `5px solid ${ringCol}`, boxSizing: "border-box", opacity: 1 - p }));
      }
    } else {
      const d = disc * 2.1 * (1 + 0.08 * beat);
      group.push(box("glow", {
        left: px(-d / 2),
        top: px(-d / 2),
        width: px(d),
        height: px(d),
        borderRadius: "50%",
        opacity: (1 - kz) * clamp(pop),
        background: `radial-gradient(circle, ${rgba(ring, 0.6)} 0%, ${rgba(b.primary, 0.3)} 34%, ${rgba(b.primary, 0)} 66%)`
      }));
    }
    const ringD = disc * 1.12 * (1 + 0.035 * beat);
    group.push(box("ring", { left: px(-ringD / 2), top: px(-ringD / 2), width: px(ringD), height: px(ringD), borderRadius: "50%", border: `${flat ? 12 : 6}px solid ${ringCol}`, boxSizing: "border-box" }));
    const discOpacity = 1 - progress(kz, 0.15, 0.25);
    group.push(box("disc", { left: px(-disc / 2), top: px(-disc / 2), width: px(disc), height: px(disc), borderRadius: "50%", background: b.surface, opacity: discOpacity }, [
      logoNode("logo", env, {
        left: px((disc - logoW) / 2),
        top: px((disc - logoH) / 2),
        width: px(logoW),
        height: px(logoH),
        opacity: clamp(progress(t, 0.25, 0.4)) * (1 - progress(kz, 0, 0.18)),
        transform: tf({ s: lerp(0.9, 1, ease.outCubic(progress(t, 0.25, 0.6))) })
      })
    ]));
    kids.unshift(box("ground", { left: "0px", top: "0px", width: px(env.w), height: px(env.h), background: g }));
    kids.push(box("group", { left: px(cx), top: px(cy), width: "0px", height: "0px", transform: tf({ s: zoom * lerp(0.7, 1, pop) }), opacity: clamp(pop * 3) }, group));
    if (kz > 0.2) kids.push(kids.splice(1, 1)[0]);
    return layer("logo-circle", kids, { overflow: "hidden" });
  }
  function risingBars(t, env, { columns, height = 560, width = 130, spacing = 230, beat = 0.5, start = 0.15, x = env.w / 2, y = env.h * 0.74, tilt = -20, turn = -30 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const n = columns.length;
    const max = Math.max(1e-6, ...columns.map((c) => c.value));
    const kids = [];
    const floorW = spacing * (n + 1.4), floorD = width * 5;
    const floorIn = ease.outCubic(progress(t, 0, 0.6));
    const gridLines = [];
    const step = 70;
    for (let gx = 0; gx <= floorW; gx += step) gridLines.push(`M${f2(gx)} 0 V${f2(floorD)}`);
    for (let gz = 0; gz <= floorD; gz += step) gridLines.push(`M0 ${f2(gz)} H${f2(floorW)}`);
    const floorCol = mixColor(b.primary, b.background, 0.9);
    kids.push(box("floor", {
      left: px(-floorW / 2),
      top: px(-floorD / 2),
      width: px(floorW),
      height: px(floorD),
      background: floorCol,
      transform: "rotateX(90deg)",
      opacity: floorIn,
      borderRadius: px(b.radius * 2)
    }, [
      svg("grid", svgDoc2(floorW, floorD, `<path d="${gridLines.join(" ")}" stroke="${attr(mixColor(b.primary, b.background, 0.7))}" stroke-width="2" fill="none"/>`), { left: "0px", top: "0px", width: px(floorW), height: px(floorD) })
    ]));
    columns.forEach((col, i) => {
      const t0 = start + i * 0.13;
      const rise = spring(t - t0, { frequency: 1.5, damping: 0.66 });
      let bounce = 0;
      if (beat > 0 && t > t0 + 1) {
        const sinceBeat = ((t - (start + n * 0.13 + 0.8) - i * 0.05) % beat + beat) % beat;
        bounce = 0.05 * Math.exp(-sinceBeat * 7) * Math.sin(sinceBeat * 20 + Math.PI / 2) * (t > start + n * 0.13 + 0.8 ? 1 : 0);
      }
      if (rise < 0.015) return;
      const h = Math.max(0.5, height * (col.value / max) * rise * (1 + bounce));
      const c = col.color ?? b.primary;
      const front = c;
      const side = mixColor(c, b.deep, 0.3);
      const topC = mixColor(c, b.surface, 0.32);
      const faces = [];
      const cxp = (i - (n - 1) / 2) * spacing;
      if ((col.shape ?? "bar") === "bar") {
        const w = width, d = width;
        faces.push(box("front", {
          left: px(-w / 2),
          top: px(-h),
          width: px(w),
          height: px(h),
          transform: `translateZ(${px(d / 2)})`,
          background: flat ? front : `linear-gradient(180deg, ${mixColor(front, b.surface, 0.18)} 0%, ${front} 55%, ${mixColor(front, b.deep, 0.12)} 100%)`
        }));
        faces.push(box("right", {
          left: px(-d / 2),
          top: px(-h),
          width: px(d),
          height: px(h),
          transform: `rotateY(90deg) translateZ(${px(w / 2)})`,
          background: flat ? side : `linear-gradient(180deg, ${mixColor(side, b.surface, 0.1)} 0%, ${side} 100%)`
        }));
        faces.push(box("left", { left: px(-d / 2), top: px(-h), width: px(d), height: px(h), transform: `rotateY(-90deg) translateZ(${px(w / 2)})`, background: side }));
        faces.push(box("top", { left: px(-w / 2), top: px(-d / 2), width: px(w), height: px(d), transform: `translateY(${px(-h)}) rotateX(90deg)`, background: topC }));
      } else {
        const r = width / 2;
        const N = 20;
        const fw = 2 * r * Math.tan(Math.PI / N) + 1.2;
        for (let j = 0; j < N; j++) {
          const deg = j * 360 / N;
          const light = 0.5 + 0.5 * Math.cos((deg - (turn + 60)) * Math.PI / 180);
          const shade = flat ? mixColor(c, b.deep, 0.34 * (1 - Math.round(light * 4) / 4)) : mixColor(c, b.deep, 0.34 * (1 - light));
          faces.push(box(`f${j}`, {
            left: px(-fw / 2),
            top: px(-h),
            width: px(fw),
            height: px(h),
            transform: `rotateY(${f2(deg)}deg) translateZ(${px(r * Math.cos(Math.PI / N) - 0.3)})`,
            background: shade,
            backfaceVisibility: "hidden"
          }));
        }
        faces.push(box("top", { left: px(-r), top: px(-r), width: px(2 * r), height: px(2 * r), borderRadius: "50%", transform: `translateY(${px(-h)}) rotateX(90deg)`, background: topC }));
      }
      kids.push(box(`col${i}`, { left: "0px", top: "0px", width: "0px", height: "0px", transformStyle: "preserve-3d", transform: `translate3d(${px(cxp)}, 0px, 0px)` }, faces));
    });
    const world = box("world", { left: px(x), top: px(y), width: "0px", height: "0px", transformStyle: "preserve-3d", transform: `rotateX(${tilt}deg) rotateY(${turn}deg)` }, kids);
    return layer("rising-bars", [world], { perspective: "2400px", perspectiveOrigin: `${f2(x)}px ${f2(env.h * 0.3)}px` });
  }
  function productObjects(t, env, { tiles, ribbon = true, depth = 40, ground: ground2 }) {
    const b = env.brand;
    const flat = isFlat(b);
    const g = ground2 ?? b.background;
    const kids = [];
    if (ribbon) kids.push(ribbonNode(t, env, flat));
    tiles.forEach((tile, i) => {
      const tone = tile.tone ?? "primary";
      const c = tone === "surface" ? b.surface : tone === "deep" ? b.deep || b.ink : tone === "soft" ? mixColor(b.primary, b.surface, 0.55) : b.primary;
      const iconCol = tone === "surface" ? b.primary : onFill(b, c);
      const sideC = tone === "surface" ? mixColor(b.surface, b.primary, 0.22) : mixColor(c, b.deep, 0.35);
      const pop = spring(t - 0.15 - i * 0.14, { frequency: 1.6, damping: 0.62 });
      const ry = lerp(-90, 0, pop) + 26 * Math.sin(t * 0.9 + i * 1.7);
      const rx = 14 * Math.cos(t * 0.7 + i * 2.3) - 6;
      const bob = 16 * Math.sin(t * 1.3 + i * 1.1);
      const s = tile.size;
      const rad = s * 0.24;
      const layers = [];
      const L = Math.max(6, Math.round(depth / 3));
      for (let j = L; j >= 1; j--) {
        layers.push(box(`d${j}`, {
          left: "0px",
          top: "0px",
          width: px(s),
          height: px(s),
          borderRadius: px(rad),
          background: j === L ? mixColor(sideC, b.deep, 0.15) : sideC,
          transform: `translateZ(${px(-(j * depth) / L)})`
        }));
      }
      const faceKids = [svg("icon", lineIconSvg(tile.icon, { color: iconCol, width: 7 }), { left: px(s * 0.22), top: px(s * 0.22), width: px(s * 0.56), height: px(s * 0.56) })];
      if (!flat) {
        const sweep = (t * 0.45 + i * 0.37) % 1.6 - 0.3;
        faceKids.unshift(box("sheen", {
          left: px(-s),
          top: px(-s * 0.5),
          width: px(s * 0.7),
          height: px(s * 2),
          transform: tf({ x: sweep * s * 2.4, r: 24 }),
          background: `linear-gradient(90deg, ${rgba("#ffffff", 0)} 0%, ${rgba("#ffffff", 0.38)} 50%, ${rgba("#ffffff", 0)} 100%)`
        }));
      }
      layers.push(box("face", {
        left: "0px",
        top: "0px",
        width: px(s),
        height: px(s),
        borderRadius: px(rad),
        overflow: "hidden",
        boxSizing: "border-box",
        border: tone === "surface" ? `3px solid ${b.line || b.soft2 || b.muted}` : flat ? `4px solid ${mixColor(c, b.surface, 0.22)}` : void 0,
        background: flat ? c : `linear-gradient(150deg, ${mixColor(c, "#ffffff", 0.28)} 0%, ${c} 55%, ${mixColor(c, b.deep, 0.18)} 100%)`
      }, faceKids));
      kids.push(box(`tile${i}`, {
        left: px(tile.x - s / 2),
        top: px(tile.y - s / 2 + bob),
        width: px(s),
        height: px(s),
        transformStyle: "preserve-3d",
        transform: `translateZ(${px(tile.z ?? 0)}) rotateX(${f2(rx)}deg) rotateY(${f2(ry)}deg) scale(${f2(lerp(0.4, 1, pop))})`,
        opacity: clamp(pop * 3)
      }, layers));
    });
    return layer("product-objects", kids, { background: g, perspective: "1800px", overflow: "hidden" });
  }
  function ribbonNode(t, env, flat) {
    const b = env.brand;
    const N = flat ? 90 : 160;
    const cx = env.w / 2, cy = env.h / 2;
    const fpx = 1600;
    const half = env.h * 0.075;
    const reveal = ease.inOutCubic(progress(t, 0, 1.4));
    const pts = [];
    for (let i = 0; i <= N; i++) {
      const u = i / N;
      const x3 = lerp(-env.w * 0.15, env.w * 1.15, u);
      const y3 = cy + env.h * 0.16 * Math.sin(u * Math.PI * 2.2 + t * 0.7) + env.h * 0.08;
      const z3 = 260 * Math.cos(u * Math.PI * 1.6 + t * 0.5);
      const tw = u * Math.PI * 3 + t * 1.1;
      const ny = Math.cos(tw), nz = Math.sin(tw);
      const proj = (x, y, z) => {
        const k = fpx / (fpx + z);
        return [cx + (x - cx) * k, cy + (y - cy) * k];
      };
      pts.push({ top: proj(x3, y3 - half * ny, z3 - half * nz), bot: proj(x3, y3 + half * ny, z3 + half * nz), z: z3, face: Math.sin(tw) });
    }
    const quads = [];
    const front = b.primary;
    const back = mixColor(b.primary, b.deep, 0.45);
    for (let i = 0; i < N; i++) {
      if ((i + 1) / N > reveal) break;
      const a = pts[i], c = pts[i + 1];
      let facing = (a.face + c.face) / 2;
      if (flat) facing = Math.round(facing * 2) / 2;
      const col = facing >= 0 ? mixColor(front, b.surface, flat ? 0.25 * facing : 0.4 * Math.pow(facing, 3)) : mixColor(back, b.deep, 0.3 * -facing);
      quads.push({
        z: (a.z + c.z) / 2,
        d: `M${f2(a.top[0])} ${f2(a.top[1])} L${f2(c.top[0])} ${f2(c.top[1])} L${f2(c.bot[0])} ${f2(c.bot[1])} L${f2(a.bot[0])} ${f2(a.bot[1])} Z`,
        c: col
      });
    }
    quads.sort((p, q) => q.z - p.z);
    const body = quads.map((q) => `<path d="${q.d}" fill="${attr(q.c)}" stroke="${attr(q.c)}" stroke-width="1.5" stroke-linejoin="round"/>`).join("");
    return svgFull("ribbon", env, body);
  }
  var HUD_TRACK = [{ t: 0, x: 1140, y: 630 }, { t: 1.6, x: 1175, y: 660 }, { t: 3.2, x: 1155, y: 645 }, { t: 4.5, x: 1168, y: 655 }];
  var shapeEffects = [
    {
      id: "line-icon-morph",
      n: 56,
      name: "Line icon drawn on, then morphs",
      group: "shape",
      what: "A line icon on a tile draws itself by stroke; as the words beside it change, a lock's shackle opens and shuts (settle spring, no bounce) and new icons (check, bolt, chat) undraw the old one and draw on.",
      call: 'lineIconMorph(t, env, {steps: [{at, icon: "lock"|"check"|"bolt"|"chat", open?, word?}], x?, y?, size?, color?}); lineIconSvg(icon, {draw, open, color, width})',
      flat: "Same: hard strokes on a flat tile; the state change rings are solid outlines.",
      seconds: 5,
      demo: (t, env) => layer("demo", [lineIconMorph(t, env, { steps: [
        { at: 0, icon: "lock", open: false, word: "Private" },
        { at: 1, icon: "lock", open: true, word: "Shared" },
        { at: 1.7, icon: "lock", open: false, word: "Secure" },
        { at: 2.5, icon: "check", word: "Verified" },
        { at: 3.3, icon: "bolt", word: "Instant" },
        { at: 4.1, icon: "chat", word: "Answered" }
      ] })], { background: env.brand.background })
    },
    {
      id: "type-to-ui",
      n: 57,
      name: "Type morphs into UI",
      group: "shape",
      what: 'Big letters ("AI") melt into a pill-shaped prompt field with a send button (emphasized path, no overshoot), which reshapes into a chat greeting bubble that types its line beside an assistant avatar.',
      call: "typeToUi(t, env, {word?, placeholder?, greeting?, x?, y?, at?})",
      flat: "The letters squeeze into the pill without blur; every shape is a solid fill with a hard border.",
      seconds: 4.2,
      demo: (t, env) => layer("demo", [typeToUi(t, env, { word: "AI" })], { background: env.brand.background })
    },
    {
      id: "button-to-orb",
      n: 58,
      name: "Button morphs into an orb",
      group: "shape",
      footage: true,
      what: 'A "+ New" button is pressed and melts into a breathing orb, which opens into a live video-call tile playing the footage with its chips and call controls.',
      call: "buttonToOrb(t, env, {label?, live?, name?, x?, y?, at?})  // env.footage plays in the tile",
      flat: "The orb is a solid circle with an inner ring and dot, and hard rings pulse out of it (no gradient sphere, sheen or glow).",
      seconds: 4.2,
      demo: (t, env) => layer("demo", [buttonToOrb(t, env)], { background: env.brand.background })
    },
    {
      id: "gradient-blobs",
      n: 59,
      name: "Drifting gradient blobs",
      group: "shape",
      what: "A background layer of large soft blobs in the brand colours drifting slowly behind the content.",
      call: "gradientBlobs(t, env, {colors?, count?: 5, seed?, speed?, ground?, strength?})  // a full-frame layer: put content above it",
      flat: "Hard-edged flat shapes (circles, rounded squares, pills, rings) in brand tints drift and turn slowly; no blur or gradient.",
      seconds: 5,
      demo: (t, env) => layer("demo", [
        gradientBlobs(t, env, {}),
        text("h", "Your data, answered", {
          ...typeStyle(env.brand, 120, { weight: 700, tracking: -0.02 }),
          left: "0px",
          width: px(env.w),
          top: px(env.h * 0.44),
          textAlign: "center",
          opacity: ease.outCubic(progress(t, 0.4, 0.6))
        })
      ])
    },
    {
      id: "dot-field",
      n: 60,
      name: "Dot-grid / particle field",
      group: "shape",
      what: "A background grid of dots on a canvas that fills in from a point, then sends rings of larger, brighter dots outward (or breathes as a whole).",
      call: 'dotField(t, env, {mode?: "wave"|"pulse"|"static", origin?, spacing?, size?, speed?, wavelength?, ground?, color?, crest?})',
      flat: "Same dots and waves as hard circles in brand colours; no glow on the crests.",
      seconds: 4,
      demo: (t, env) => layer("demo", [
        dotField(t, env, {}),
        text("h", "Every signal, in one place", {
          ...typeStyle(env.brand, 96, { weight: 700, color: env.brand.surface }),
          left: "0px",
          width: px(env.w),
          top: px(env.h * 0.45),
          textAlign: "center",
          opacity: ease.outCubic(progress(t, 0.8, 0.6))
        })
      ])
    },
    {
      id: "hud-rings",
      n: 61,
      name: "HUD rings over footage",
      group: "shape",
      footage: true,
      what: "Contour lines, concentric rings, rotating arcs, ticks and a repeating scan circle lock onto a subject in the footage and follow it, with a readout on a leader line.",
      call: "hudRings(t, env, {track: [{t, x, y}], radius?, label?, footage?, push?})",
      flat: "Same lines without the glow: hard white and brand-coloured strokes.",
      seconds: 4.5,
      demo: (t, env) => hudRings(t, env, { track: HUD_TRACK, radius: 170, label: "Voice detected" })
    },
    {
      id: "corner-brackets",
      n: 62,
      name: "Corner brackets and arrows",
      group: "shape",
      footage: true,
      what: "Four L-shaped brackets draw on from their corners and snap onto a subject in the footage, diagonal arrows draw in toward it, and a label tab slides out.",
      call: "cornerBrackets(t, env, {rect: {x, y, w, h}, label?, at?, arrows?, footage?})",
      flat: "Same: solid brand-coloured brackets, white arrows and a solid label tab.",
      seconds: 3.6,
      demo: (t, env) => cornerBrackets(t, env, { footage: env.footage2 || env.footage, rect: { x: 720, y: 440, w: 520, h: 280 }, label: "Every message, read" })
    },
    {
      id: "pattern-to-logo",
      n: 63,
      name: "Pattern converges into the logo",
      group: "shape",
      what: "Radial rays and broken concentric arcs turn and collapse inward onto the logo's outline; as they land the logo opens from the centre and one ring snaps outward.",
      call: "patternToLogo(t, env, {converge?: 1.9, logoW?, logoH?, ground?, rays?, rings?})  // env.logo",
      flat: "Same: hard lines and a solid ring, no glow.",
      seconds: 3.6,
      demo: (t, env) => patternToLogo(t, env, {})
    },
    {
      id: "logo-from-dot",
      n: 64,
      name: "Logo built from a dot",
      group: "shape",
      what: "A dot settles in and grows into a ring; the ring steps aside while the logo slides out from behind it through a mask (standard easing), ending as a ring-and-logo lockup.",
      call: "logoFromDot(t, env, {color?, ring?, logoW?, logoH?, gap?, ground?, at?})  // env.logo",
      flat: "Same: a solid dot and ring.",
      seconds: 3,
      demo: (t, env) => logoFromDot(t, env, {})
    },
    {
      id: "logo-circle",
      n: 65,
      name: "Logo in a glowing circle",
      group: "shape",
      what: "The logo sits on a disc inside a pulsing glowing ring, then the camera zooms through the circle into the next scene.",
      call: "logoCircle(t, env, {next?: Node, zoomAt?: 2.4, zoomDur?, disc?, logoW?, logoH?, ground?})  // env.logo",
      flat: "No glow: a thick solid ring that pulses and hard rings that ripple outward.",
      seconds: 3.8,
      demo: (t, env) => logoCircle(t, env, {})
    },
    {
      id: "rising-bars",
      n: 66,
      name: "Bars and cylinders rising",
      group: "shape",
      what: "CSS-3D columns rise from a floor grid one after another, the tallest in the brand colour, then bounce to the beat.",
      call: 'risingBars(t, env, {columns: [{value, shape?: "bar"|"cylinder", color?}], height?, width?, spacing?, beat?: 0.5, x?, y?})',
      flat: "Faces are solid mixes of the brand colours (front, darker side, lighter top); cylinder facets shade in hard steps.",
      seconds: 4,
      demo: (t, env) => {
        const b = env.brand;
        const values = [0.28, 0.4, 0.52, 0.66, 0.8, 1];
        return layer("demo", [
          risingBars(t, env, { columns: values.map((v, i) => ({ value: v, shape: i % 2 ? "cylinder" : "bar", color: mixColor(b.primary, b.surface, 0.62 * (1 - i / (values.length - 1))) })), y: env.h * 0.8 }),
          text("h", "Answers, up every week", {
            ...typeStyle(b, 80, { weight: 700, tracking: -0.02 }),
            left: "0px",
            width: px(env.w),
            top: px(env.h * 0.08),
            textAlign: "center",
            opacity: ease.outCubic(progress(t, 0.3, 0.5))
          })
        ], { background: b.background });
      }
    },
    {
      id: "product-objects",
      n: 67,
      name: "Stylised 3D product objects",
      group: "shape",
      what: "Extruded 3D app-icon tiles with line icons float and turn in space, a twisting ribbon flowing behind them.",
      call: 'productObjects(t, env, {tiles: [{x, y, z?, size, icon, tone?: "primary"|"surface"|"deep"|"soft"}], ribbon?: true, depth?, ground?})',
      flat: "Solid extruded faces in brand colours with a hard rim, no sheen; the ribbon is shaded in hard facets.",
      seconds: 5,
      demo: (t, env) => productObjects(t, env, { tiles: [
        { x: env.w * 0.3, y: env.h * 0.42, z: 80, size: 260, icon: "chat", tone: "primary" },
        { x: env.w * 0.6, y: env.h * 0.3, z: -60, size: 210, icon: "bolt", tone: "surface" },
        { x: env.w * 0.74, y: env.h * 0.64, z: 40, size: 230, icon: "check", tone: "deep" },
        { x: env.w * 0.44, y: env.h * 0.72, z: -20, size: 180, icon: "lock", tone: "soft" }
      ] })
    }
  ];

  // src/studio/fx/dom.ts
  var UNITLESS = /* @__PURE__ */ new Set(["opacity", "zIndex", "fontWeight", "lineHeight", "flex", "flexGrow", "flexShrink", "order", "zoom"]);
  function applyStyle(el, style, previous) {
    const s = el.style;
    if (previous) {
      for (const k of Object.keys(previous)) {
        if (!style || style[k] === void 0) s[k] = "";
      }
    }
    if (!style) return;
    for (const [k, v] of Object.entries(style)) {
      if (v === void 0) continue;
      const value = typeof v === "number" && !UNITLESS.has(k) ? `${v}px` : String(v);
      if (s[k] !== value) s[k] = value;
    }
  }
  var STATE = /* @__PURE__ */ new WeakMap();
  function create(node) {
    const tag = node.tag || "div";
    if (tag === "svg") {
      const holder = document.createElement("div");
      holder.dataset.fx = "svg";
      return holder;
    }
    return document.createElement(tag);
  }
  function update(el, node, prev) {
    applyStyle(el, node.style, prev?.style);
    if (!el.style.position) el.style.position = "absolute";
    if (node.text !== void 0) setText(el, node.text, Boolean(node.children?.length));
    if (node.svg !== void 0 && (!prev || prev.svg !== node.svg)) el.innerHTML = node.svg;
    if (node.tag === "img" && node.src && el.getAttribute("src") !== node.src) el.src = node.src;
    if (node.tag === "video" && node.src) {
      const v = el;
      if (v.getAttribute("src") !== node.src) {
        v.muted = true;
        v.preload = "auto";
        v.playsInline = true;
        v.src = node.src;
      }
      const want = node.time ?? 0;
      if (Math.abs(v.currentTime - want) > 1 / 120) {
        try {
          v.currentTime = want;
        } catch {
        }
      }
    }
    if (node.tag === "canvas" && node.draw) {
      const c = el;
      const w = Math.max(1, Math.round(c.clientWidth || parseFloat(String(node.style?.width)) || 1920));
      const h = Math.max(1, Math.round(c.clientHeight || parseFloat(String(node.style?.height)) || 1080));
      if (c.width !== w) c.width = w;
      if (c.height !== h) c.height = h;
      const ctx = c.getContext("2d");
      ctx.setTransform(1, 0, 0, 1, 0, 0);
      ctx.clearRect(0, 0, w, h);
      node.draw(ctx, w, h);
    }
    renderChildren(el, node.children || []);
  }
  function setText(el, value, hasChildren) {
    if (!hasChildren) {
      if (el.textContent !== value) el.textContent = value;
      return;
    }
    const first = el.firstChild;
    if (first && first.nodeType === 3) {
      if (first.nodeValue !== value) first.nodeValue = value;
    } else {
      el.insertBefore(document.createTextNode(value), first);
    }
  }
  function renderChildren(parent, children) {
    const before = STATE.get(parent) || /* @__PURE__ */ new Map();
    const after = /* @__PURE__ */ new Map();
    for (const [key, mounted] of before) {
      if (!children.some((n) => `${n.tag || "div"}:${n.key}` === key)) mounted.el.remove();
    }
    children.forEach((node, index) => {
      const key = `${node.tag || "div"}:${node.key}`;
      const mounted = before.get(key) || { el: create(node), node: void 0 };
      const at = parent.children[index] || null;
      if (at !== mounted.el) parent.insertBefore(mounted.el, at);
      update(mounted.el, node, mounted.node);
      mounted.node = node;
      after.set(key, mounted);
    });
    STATE.set(parent, after);
  }
  function render(stage, node) {
    if (getComputedStyle(stage).position === "static") stage.style.position = "relative";
    renderChildren(stage, [node]);
  }
  async function ready(stage) {
    const waits = [];
    stage.querySelectorAll("img").forEach((img) => {
      if (!img.complete) waits.push(new Promise((r) => img.addEventListener("load", r, { once: true })));
      else if (img.decode) waits.push(img.decode().catch(() => void 0));
    });
    stage.querySelectorAll("video").forEach((v) => {
      const video2 = v;
      if (video2.readyState < 2 || video2.seeking) {
        waits.push(new Promise((r) => {
          const done = () => r(void 0);
          video2.addEventListener("seeked", done, { once: true });
          video2.addEventListener("loadeddata", done, { once: true });
          setTimeout(done, 3e3);
        }));
      }
    });
    if (document.fonts?.ready) waits.push(document.fonts.ready);
    await Promise.all(waits);
  }

  // src/studio/fx/index.ts
  var catalog = [...transitionEffects, ...typeEffects, ...uiEffects, ...shapeEffects].sort((a, b) => a.n - b.n);
  return __toCommonJS(index_exports);
})();
