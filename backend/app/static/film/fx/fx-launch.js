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

  // src/studio/fx/.launch-entry.ts
  var launch_entry_exports = {};
  __export(launch_entry_exports, {
    BEZIER: () => BEZIER,
    DURATION: () => DURATION,
    EMPHASIZED_PATH: () => EMPHASIZED_PATH,
    FILM_STRETCH: () => FILM_STRETCH,
    FILM_STRETCH_RANGE: () => FILM_STRETCH_RANGE,
    FULL: () => FULL,
    SETTLE: () => SETTLE,
    STAGGER: () => STAGGER,
    accentWord: () => accentWord,
    beatPunch: () => beatPunch,
    box: () => box,
    buttonPress: () => buttonPress,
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
    continuousCamera: () => continuousCamera,
    countUp: () => countUp,
    cubicBezier: () => cubicBezier,
    curveSweep: () => curveSweep,
    cutOnBeat: () => cutOnBeat,
    darkGround: () => darkGround,
    demoScene: () => demoScene,
    deviceFrame: () => deviceFrame,
    dur: () => dur,
    ease: () => ease,
    easing: () => easing,
    emphasis: () => emphasis,
    fadeThrough: () => fadeThrough,
    frame: () => frame,
    gauge: () => gauge,
    grammar: () => grammar,
    groundOf: () => groundOf,
    hashString: () => hashString,
    highlightBand: () => highlightBand,
    image: () => image,
    iris: () => iris,
    isFlat: () => isFlat,
    isHex: () => isHex,
    labelCase: () => labelCase,
    layer: () => layer,
    lerp: () => lerp,
    lineIconMorph: () => lineIconMorph,
    lineIconSvg: () => lineIconSvg,
    lineReveal: () => lineReveal,
    logoFromDot: () => logoFromDot,
    luminance: () => luminance,
    macroZoom: () => macroZoom,
    matchCut: () => matchCut,
    media: () => media,
    mixColor: () => mixColor,
    ms: () => ms,
    noise: () => noise,
    onFill: () => onFill,
    panelShadow: () => panelShadow,
    progress: () => progress,
    pushSlide: () => pushSlide,
    px: () => px,
    ready: () => ready,
    remap: () => remap,
    render: () => render,
    rgb: () => rgb,
    rgba: () => rgba,
    rng: () => rng,
    rngFor: () => rngFor,
    sequenceFrame: () => sequenceFrame,
    settle: () => settle,
    shapeReveal: () => shapeReveal,
    sharedAxisZ: () => sharedAxisZ,
    shotOnBeat: () => shotOnBeat,
    spring: () => spring,
    stagger: () => stagger,
    staggerAt: () => staggerAt,
    staggerStep: () => staggerStep,
    svg: () => svg,
    text: () => text,
    tf: () => tf,
    thinkingSteps: () => thinkingSteps,
    typeCaret: () => typeCaret,
    typeStyle: () => typeStyle,
    typeToUi: () => typeToUi,
    typingTimes: () => typingTimes,
    uiToFrame: () => uiToFrame,
    video: () => video,
    withoutGround: () => withoutGround,
    zoomPullBack: () => zoomPullBack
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

  // src/studio/fx/transitions.ts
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
  var axis = (d, env) => {
    const horizontal = d === "left" || d === "right";
    const sign = d === "left" || d === "up" ? -1 : 1;
    return { horizontal, sign, D: horizontal ? env.w : env.h };
  };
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
  function sharedAxisZ({ from, to, p, env, direction = "in", ground }) {
    const k = clamp(p);
    const split = 0.35;
    const kOut = ease.emphasizedAccelerate(progress(k, 0, split));
    const kIn = ease.emphasizedDecelerate(progress(k, split, 1 - split));
    const oFrom = k < split ? 1 - kOut : 0;
    const oTo = k > split ? kIn : 0;
    if (oFrom > 0 && oTo > 0) throw new Error("sharedAxisZ: both scenes visible at once");
    const fallback = ground ?? env.brand.background;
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
  function fadeThrough({ from, to, p, env, ground }) {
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
    return layer("fadethrough", kids, { overflow: "hidden", background: ground ?? env.brand.background });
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
  var contrast = (a, c) => {
    const [hi, lo] = [luminance(a), luminance(c)].sort((x, y) => y - x);
    return (hi + 0.05) / (lo + 0.05);
  };
  var visibleOn = (color, ground, fallback) => contrast(color, ground) >= 3 ? color : fallback;
  function readable(b, color, ground) {
    const toward = luminance(ground) > 0.3 ? b.ink : b.surface;
    let c = color;
    for (let i = 1; i <= 10 && contrast(c, ground) < 3; i++) c = mixColor(color, toward, i * 0.1);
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

  // src/studio/fx/ui.ts
  var lineColour = (b) => b.line || b.soft2 || mixColor(b.muted, b.surface, 0.7);
  var softColour = (b) => b.soft || mixColor(b.primary, b.surface, 0.92);
  var soft2Colour = (b) => b.soft2 || mixColor(b.primary, b.surface, 0.8);
  var successColour = (b) => b.success || b.primary;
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
  var pathOf = (pts) => pts.map((p, i) => `${i ? "L" : "M"}${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join("");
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
        body.push(`<path d="${pathOf(part)}L${last[0].toFixed(1)} ${plot.h}L${part[0][0].toFixed(1)} ${plot.h}Z" fill="${flat ? mixColor(col, b.surface, 0.86) : `url(#${gid})`}"/>`);
      }
      body.push(`<path d="${pathOf(part)}" fill="none" stroke="${col}" stroke-width="${si === 0 ? 7 : 5}" stroke-linecap="round" stroke-linejoin="round"${si > 0 ? ' stroke-dasharray="2 14"' : ""}/>`);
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
    ground,
    device = "auto",
    layout,
    crop,
    cropPad,
    screenSize,
    fill
  }) {
    const b = env.brand;
    const flat = isFlat(b);
    const bg = ground ?? b.background;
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

  // src/studio/fx/shapes.ts
  var f2 = (v) => String(Math.round(v * 100) / 100);
  var attr = (s) => String(s).replace(/[^#a-zA-Z0-9(),.\s%-]/g, "");
  var dash = (k) => `pathLength="1" stroke-dasharray="1 1" stroke-dashoffset="${f2(1 - clamp(k))}"`;
  function logoNode(key, env, style) {
    if (env.logo) return image(key, env.logo, { objectFit: "contain", ...style });
    const w = parseFloat(String(style.width)) || 200;
    const h = parseFloat(String(style.height)) || 200;
    const s = Math.min(w, h) * 0.8;
    return box(key, { ...style }, [box("mark", { left: px((w - s) / 2), top: px((h - s) / 2), width: px(s), height: px(s), background: env.brand.primary, borderRadius: px(env.brand.radius * 1.5) })]);
  }
  function wordSwap(key, words2, t, style, x, y, size, width) {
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
    if (words2.length) kids.push(wordSwap("word", words2, t, typeStyle(b, wordSize, { weight: 700, tracking: -0.02 }), left + tileSize + gap, y, wordSize, wordW + wordSize));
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
  function logoFromDot(t, env, { color, ring = 190, logoW = 660, logoH = 170, gap = 52, ground, at = 0 } = {}) {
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
    return layer("logo-dot", kids, { background: ground ?? b.background, overflow: "hidden" });
  }

  // src/studio/fx/.launch-entry.ts
  var catalog = [{ "id": "cut-on-beat", "n": 1, "name": "Hard cut on the beat", "group": "transition", "what": "Plain hard cuts that land on the music's beats, with no punch-in by default (the next point within an act). `shotOnBeat(beats, t)` says which shot shows; `punch` (or `beatPunch(since)`) adds an optional short punch-in.", "call": "cutOnBeat({from, to, p, env, at?: 0.5, punch?: 0, span?: 0.12}); shotOnBeat(beats, t) -> {index, since, beat}; beatPunch(since, amount?: 0.06) -> scale", "flat": "Same (a cut has no style).", "seconds": 1.8 }, { "id": "shape-reveal", "n": 7, "name": "Shape mask reveal", "group": "transition", "what": 'The next shot appears through a growing, turning shape (4-point star by default), a brand-coloured band of the same shape leading its edge; grows on the standard easing. For a launch reveal use `shape: "circle"`.', "call": 'shapeReveal({from, to, p, env, shape?: "star4" | "star5" | "starburst" | "circle" | "square" | "tile", at?: {x, y}, turn?: 45, color?})', "flat": "Same: hard edges and a solid band.", "seconds": 1.3 }, { "id": "iris", "n": 9, "name": "Iris / circle expand", "group": "transition", "what": "A circle grows from a point until it fills the frame and opens the next scene, a brand-coloured ring leading its edge (standard easing: quick open, soft landing at the corners).", "call": "iris({from, to, p, env, at?: {x, y}, ring?: true})", "flat": "Same: a hard-edged circle and a solid ring (no glow).", "seconds": 1.6 }, { "id": "color-bloom", "n": 10, "name": "Colour bloom wipe", "group": "transition", "what": "A blob of brand colour blooms from a point until it fills the frame (standard easing), then the next scene's content rises onto it (emphasized decelerate).", "call": "colorBloom({from, to, p, env, at?: {x, y}, color?, seed?})", "flat": "A hard-edged organic blob in a solid colour (no blur or glowing core).", "seconds": 1.5 }, { "id": "curve-sweep", "n": 11, "name": "Curved-shape sweep", "group": "transition", "what": "Large curved bands sweep across (a light brand tint, then the primary) on the standard easing, and the last carries the next scene in behind its curved edge.", "call": 'curveSweep({from, to, p, env, direction?: "right" | "left" | "up" | "down", bulge?: 0.22})', "flat": "Same: solid, hard-edged bands.", "seconds": 1.4 }, { "id": "push-slide", "n": 12, "name": "Push / slide", "group": "transition", "what": "Shared axis X/Y: the whole layout slides out as the next slides in on the standard easing (a sequence of steps or proof points). The outgoing scene clears the edge (102%) so no sliver lingers; whole-pixel positions; the last frame is the next scene alone. No blur by default; `blur: true` adds a light motion blur at full speed.", "call": 'pushSlide({from, to, p, env, direction?: "left" | "right" | "up" | "down", blur?: false})  // about dur("long2")', "flat": "Same (no blur by default on any brand).", "seconds": 1.2 }, { "id": "match-cut", "n": 16, "name": "Match cut on position", "group": "transition", "what": "Container transform: the outgoing shot's main shape stays in place while the scenes swap around it (standard easing), morphing to the next shot's shape, size and colour on the emphasized path; the plain-cut swap has no punch-in.", "call": 'matchCut({from, to, p, env, rect: {x, y, w, h}, toRect?, color?, toColor?, radius?, toRadius?, swap?: "push" | "cut"})', "flat": "Same: solid shape (a shadow only where the brand allows dialog shadows).", "seconds": 1.5 }, { "id": "ui-to-frame", "n": 19, "name": "UI element becomes the frame", "group": "transition", "what": "Container transform: a UI element (here a search field) lifts, grows to fill the frame on the emphasized easing and becomes the next scene.", "call": "uiToFrame({from, to, p, env, rect: {x, y, w, h}, radius?, color?, label?})", "flat": "Same (the lift shadow only where the brand allows dialog shadows).", "seconds": 1.5 }, { "id": "continuous-camera", "n": 20, "name": "No cut: continuous camera", "group": "transition", "what": "One large canvas filmed by a camera that glides between stops (standard easing, zooming out mid-move), with no cuts.", "call": "continuousCamera({scene, size: {w, h}, waypoints: [{t, x, y, scale, dip?}], t, env}); cameraAt(waypoints, t, env) -> {x, y, scale, transform}", "flat": "Same.", "seconds": 3 }, { "id": "type-caret", "n": 21, "name": "Typing with a caret", "group": "type", "what": "Letters appear one by one behind a blinking caret, with uneven keystroke timing and short pauses after punctuation. The line keeps its final layout, so nothing shifts while it types. `typingTimes` gives each keystroke's second for sound sync.", "call": "typeCaret({text, t, env, start?: 0, cps?: 15, seed?, caret?: true, caretColor?, size?, color?, weight?, x?, y?, align?}); typingTimes(text, {start, cps, seed}) -> seconds[]", "flat": "Same: solid caret bar, crisp letter entrances (emphasized decelerate; the caret leaves on emphasized accelerate).", "seconds": 3.2 }, { "id": "accent-word", "n": 34, "name": "Accent word", "group": "type", "what": "The words rise into place behind a mask (emphasized decelerate); one word arrives last in a different colour (a brand gradient sliding across it), with a very small pop and an underline drawing in on the standard easing.", "call": "accentWord({text, accent: index | word, t, env, start?: 0, brandMoment?: false, underline?: true, size?, x?, y?, align?})", "flat": "The accent word is the solid emphasis colour (no gradient); the underline stays a solid bar.", "seconds": 2.6 }, { "id": "highlight-band", "n": 35, "name": "Highlight band sweep", "group": "type", "what": 'A colour band slides in under a phrase (standard easing) and the phrase turns to the band\'s readable colour exactly where the band has passed; `style: "marker"` draws a lower highlighter stroke instead.', "call": 'highlightBand({text, highlight, t, env, start?: 0.3, dur?: 0.55, style?: "block" | "marker", bandColor?, brandMoment?, size?, x?, y?, align?})', "flat": "Same: a hard-edged solid band.", "seconds": 2.2 }, { "id": "chapter", "n": 36, "name": "Big numbered chapters", "group": "type", "what": 'A huge numeral ("01.") rolls up digit by digit like an odometer (emphasized decelerate), its dot settles in without a bounce, a rule draws in and the chapter title rises beside it; the next chapter rolls the digits on and swaps the title. Only for films with 3 or more proof points.', "call": 'chapter({n, title, t, env, start?: 0, from?, fromTitle?, kicker?, size?, x?, y?, tone?: "light" | "dark"})', "flat": "Numerals in solid primary instead of a gradient.", "seconds": 3.4 }, { "id": "chat-stream", "n": 39, "name": "Chat typing and streaming", "group": "ui", "what": "A chat window: the question is typed into the input with a caret, sent with a button dip, lands as a bubble, three dots think, then the answer streams in word by word.", "call": "chatStream({t, env, question, answer, history?: [{from, text}], title?, placeholder?, start?: 0.3, cps?: 24, wps?: 7, x?, y?, w?, h?})", "flat": "Same: solid bubbles and a solid caret; no glows. Bubbles and the window settle in without a bounce.", "seconds": 6 }, { "id": "thinking-steps", "n": 40, "name": "Thinking states", "group": "ui", "what": "Status lines appear one after another (settle spring, no bounce); the working line shimmers beside a spinner and turns into a check as the next begins.", "call": "thinkingSteps({t, env, steps: string[], start?: 0.2, each?: 0.9, title?, x?, y?, w?})", "flat": "The shimmer is a hard-edged band of the primary colour sweeping through the letters (clip, no gradient).", "seconds": 4.4 }, { "id": "cards-build", "n": 41, "name": "Cards build in with stagger", "group": "ui", "what": "List items or cards build in one after another with a small stagger (40 ms stretched, from the motion tokens): they rise and fade in on the settle spring, almost no overshoot, in a list or a grid.", "call": "cardsBuild({t, env, items: [{title, detail?, value?, icon?}], start?: 0.2, span?: seconds over which to spread them (default: staggerStep() apart), columns?: 1, x?, y?, w?, cardH?: 150, gap?: 24})", "flat": "Same: solid cards; shadows only where the brand allows.", "seconds": 2.4 }, { "id": "button-press", "n": 43, "name": "Button press and state change", "group": "ui", "what": "The cursor glides in (standard easing) and presses a button (scale dip, ripple inside); the button turns to the success colour and widens on the settle spring as its label changes to a check and the new state.", "call": "buttonPress({t, env, label, doneLabel, at?: 1.0, x?, y?, size?: 44, cursor?: true, from?: {x, y}, doneColour?})", "flat": "The ripple is a solid tint circle; no glow.", "seconds": 2.8 }, { "id": "gauge-count", "n": 44, "name": "Gauge and number count-up", "group": "ui", "what": "A dial sweeps round while the number in its middle counts up (emphasized decelerate: fast, then a long settle); plain count-up figures (prefix, suffix, decimals, separators) for stat rows.", "call": "gauge({t, env, value, max?: 100, start?, dur?: 1.6, format?: {prefix, suffix, decimals, separator, point}, label?, x?, y?, size?: 560}); countUp({t, env, value, key?, from?, start?, dur?, format?, size?, label?, x?, y?, align?})", "flat": "The arc is solid primary with a hard head dot (no gradient, no halo).", "seconds": 2.6 }, { "id": "chart-draw", "n": 45, "name": "Charts drawing on", "group": "ui", "what": "A chart panel whose lines draw left to right on the standard easing, the main series as a filled area with a dot and a value tag riding its head.", "call": "chartDraw({t, env, series: [{values, label?, colour?}], labels?, kind?: 'area'|'line', start?, dur?: 1.8, title?, format?, x?, y?, w?, h?, min?, max?})", "flat": "The area is a solid tint (no fade), the head dot has no halo.", "seconds": 2.8 }, { "id": "macro-zoom", "n": 46, "name": "Macro zoom on one control", "group": "ui", "what": "The camera pushes into one control of a screen on the emphasized path until it fills the frame, and a focus ring settles around it without a bounce.", "call": "macroZoom({t, env, scene: Node, rect: {x, y, w, h}, start?: 0.3, dur?: 1.4, fill?: 0.62, ring?: true})", "flat": "Same: a solid ring.", "seconds": 2.8 }, { "id": "zoom-pull-back", "n": 47, "name": "Zoom in, then pull back", "group": "ui", "what": "Starts close on a detail, drifting in, then pulls back on the standard easing to reveal the whole screen.", "call": "zoomPullBack({t, env, scene: Node, rect: {x, y, w, h}, start?: 0, hold?: 0.9, dur?: 1.3, fill?: 0.7})", "flat": "Same (a camera move only).", "seconds": 2.8 }, { "id": "camera-follow", "n": 49, "name": "Camera follows the cursor", "group": "ui", "what": "The cursor glides across a screen and clicks a card while the camera pushes in and follows it (standard easing); the card changes state.", "call": "cameraFollow({t, env, scene: Node | (t) => Node, path: [{t, x, y, click?}], zoom?: 1.7, lag?: 0.3})", "flat": "Same: a hard ripple ring.", "seconds": 3.6 }, { "id": "line-icon-morph", "n": 56, "name": "Line icon drawn on, then morphs", "group": "shape", "what": "A line icon on a tile draws itself by stroke; as the words beside it change, a lock's shackle opens and shuts (settle spring, no bounce) and new icons (check, bolt, chat) undraw the old one and draw on.", "call": 'lineIconMorph(t, env, {steps: [{at, icon: "lock"|"check"|"bolt"|"chat", open?, word?}], x?, y?, size?, color?}); lineIconSvg(icon, {draw, open, color, width})', "flat": "Same: hard strokes on a flat tile; the state change rings are solid outlines.", "seconds": 5 }, { "id": "type-to-ui", "n": 57, "name": "Type morphs into UI", "group": "shape", "what": 'Big letters ("AI") melt into a pill-shaped prompt field with a send button (emphasized path, no overshoot), which reshapes into a chat greeting bubble that types its line beside an assistant avatar.', "call": "typeToUi(t, env, {word?, placeholder?, greeting?, x?, y?, at?})", "flat": "The letters squeeze into the pill without blur; every shape is a solid fill with a hard border.", "seconds": 4.2 }, { "id": "logo-from-dot", "n": 64, "name": "Logo built from a dot", "group": "shape", "what": "A dot settles in and grows into a ring; the ring steps aside while the logo slides out from behind it through a mask (standard easing), ending as a ring-and-logo lockup.", "call": "logoFromDot(t, env, {color?, ring?, logoW?, logoH?, gap?, ground?, at?})  // env.logo", "flat": "Same: a solid dot and ring.", "seconds": 3 }, { "id": "shared-axis-z", "n": 68, "name": "Shared axis Z (deeper / back out)", "group": "transition", "what": `Going deeper into something or coming back out: scale and fade together. A scene's ground comes from its root node's background (else the brand's): it stays full-frame (crossfading when the two differ) and only the content scales, so nothing reads as a card. "in": the old content grows to 1.06 as it fades out over the first 35%, the new content grows from 0.92 as it fades in; "out" mirrors it. The two scenes' contents are never on screen together.`, "call": 'sharedAxisZ({from, to, p, env, direction?: "in" | "out", ground?})  // about dur("long2") to dur("long4")', "flat": "Same: a plain fade and scale over the brand's solid ground (no blur, no glow).", "seconds": 2.6 }, { "id": "fade-through", "n": 69, "name": "Fade through", "group": "transition", "what": "Changing topic with no shared element: the old scene fades out fully (emphasized accelerate, gone by 40%), then the new one fades in while growing from 0.92 to full size (emphasized decelerate). No ghosting: the two never overlap.", "call": 'fadeThrough({from, to, p, env, ground?})  // about dur("long2")', "flat": "Same: a plain fade over the brand's solid ground.", "seconds": 1.5 }, { "id": "line-reveal", "n": 70, "name": "Masked line reveal", "group": "type", "what": "The main headline move: each line rises from behind a mask, one after another (emphasized decelerate, about 120 ms apart), and can rise out again the same way. Lines of 6 words or fewer read best.", "call": 'lineReveal({lines: string[], t, env, start?: 0, stagger?: ms(120), riseDur?: dur("long2"), out?: seconds, outDur?: dur("medium4"), size?, color?, weight?: 700, body?, x?, y?, align?})', "flat": "Same: solid type in the brand's display font, a hard mask edge.", "seconds": 3.2 }, { "id": "device-frame", "n": 71, "name": "Device whose screen becomes the frame", "group": "ui", "what": "The classic product shot: a device rises into place showing the product screen, then the camera pushes in until the screen's content exactly fills the frame and the device leaves it, so the screen becomes the next shot. The device follows the frame: a laptop (16:10 screen) in landscape, a phone in portrait for a mobile layout, else a frameless rounded screen card (portrait and square). Rebuilt UI passed as a builder lays out natively at the screen's own size, so its text wraps and nothing is cut; a screenshot shows the whole `crop` region (the caller snaps it to whole elements) with a little ground around it, scaled to fit, never cut further. Never stretched; pixel-sharp.", "call": `deviceFrame({t, env, screen: ((size: {w, h}) => Node) | image path | Node, start?: 0, enterDur?: dur("long4"), becomeAt?: seconds, becomeDur?: dur("long4"), device?: "auto" | "laptop" | "phone" | "card", layout?: "desktop" | "mobile", crop?: {x, y, w, h} (shares of the screenshot: the region the shot is about, snapped to whole elements by the caller), cropPad?: image px of ground around the region (default 2% of its longer side), fill?: the ground colour around it, screenSize?: {w, h} (the screenshot's or Node's natural size), x?, y?, w?, ground?})  // a builder is called with the frame's size (laptop, card) or the phone screen's size`, "flat": "Solid deep-tone bezel or phone body with a hard rim (the card: a hard line edge), a solid base and notch; no gloss, gradient or soft shadow (a soft shadow only where the brand allows card shadows). The screen's ground around contained content is a solid colour.", "seconds": 3.4 }];
  var grammar = { "about": "The feature-launch motion grammar for /brag films (Apple and Google product-film style). The only source of truth: build_fx.mjs builds the launch bundle (fx-launch.js) and its catalogue from `effects`; backend/scripts/brag_grammar.py checks a run's hand-overs against `relations` and `limits`. Effects not listed here never reach a launch pack. A relation's `duration` names its token range: a hand-over lasts at least the first token x the lowest film stretch and at most the second x the highest. `durations_ms` and `film_stretch_range` mirror fx/tokens.ts (a test keeps them equal).", "effects": ["cut-on-beat", "match-cut", "ui-to-frame", "continuous-camera", "macro-zoom", "zoom-pull-back", "push-slide", "shared-axis-z", "fade-through", "iris", "shape-reveal", "curve-sweep", "color-bloom", "line-reveal", "accent-word", "highlight-band", "type-caret", "chat-stream", "thinking-steps", "type-to-ui", "cards-build", "button-press", "gauge-count", "chart-draw", "camera-follow", "chapter", "line-icon-morph", "logo-from-dot", "device-frame"], "relations": { "next-point": { "when": "The next point within an act", "transitions": ["cut-on-beat"], "kind": "default", "note": "A hard cut on the beat, no punch-in." }, "container": { "when": "A card, field or row becomes the next screen", "transitions": ["match-cut", "ui-to-frame"], "kind": "decorative", "note": "Container transform: the shared element carries across the cut while its contents swap. The signature move.", "duration": ["long2", "extraLong1"] }, "same-screen": { "when": "Staying on the same screen", "transitions": ["continuous-camera", "macro-zoom", "zoom-pull-back"], "kind": "decorative", "note": "Camera continuity: no cut, the camera moves on the one screen.", "duration": ["long2", "extraLong4"] }, "sequence": { "when": "Moving through a sequence: steps, a list of proof points", "transitions": ["push-slide"], "kind": "decorative", "note": "Shared axis X/Y, without blur.", "duration": ["medium2", "long2"] }, "depth": { "when": "Going deeper into something or coming back out", "transitions": ["shared-axis-z"], "kind": "decorative", "note": "Shared axis Z: scale and fade together.", "duration": ["medium2", "long2"] }, "topic": { "when": "Changing topic with no shared element", "transitions": ["fade-through"], "kind": "decorative", "note": "Fade through: the old scene fades out fully, then the new one fades in; the two never overlap (no ghosting).", "duration": ["medium2", "long2"] }, "reveal": { "when": "The product reveal", "transitions": ["iris", "shape-reveal"], "kind": "reveal", "note": 'Exactly once. shape-reveal only with shape: "circle". When the colour moment is the reveal (a colour bloom into the product), write one reveal hand-over with "colour": true and a colour-moment transition: it counts as the reveal and the colour moment, and as one designed transition for spacing.', "duration": ["long2", "extraLong2"] }, "colour-moment": { "when": "Problem to solution (optional)", "transitions": ["curve-sweep", "color-bloom"], "kind": "colour", "note": "At most once in the film: the one brand-colour wash.", "duration": ["long2", "extraLong2"] } }, "limits": { "decorative_types": 3, "reveals": 1, "colour_moments": 1, "snap_seconds": 0.15, "designed_gap_seconds": 4, "hold_after_seconds": 1.5 }, "animations": [{ "use": "Headlines", "pieces": ["line-reveal"], "note": "The masked line reveal: each line rises from behind a mask, one after another. The main type move." }, { "use": "Emphasis", "pieces": ["accent-word", "highlight-band"], "note": "Accent word in a solid colour; highlight band (the marker style)." }, { "use": "AI moments", "pieces": ["type-caret", "chat-stream", "thinking-steps", "type-to-ui"], "note": "" }, { "use": "Product proof", "pieces": ["cards-build", "button-press", "gauge-count", "chart-draw", "camera-follow"], "note": "Cards with a small stagger and almost no overshoot." }, { "use": "Structure", "pieces": ["chapter"], "note": "Numbered chapters, only for films with 3 or more proof points." }, { "use": "Trust", "pieces": ["line-icon-morph"], "note": "A line icon drawn on, then morphing (a lock)." }, { "use": "Logo", "pieces": ["logo-from-dot"], "note": "" }, { "use": "Device", "pieces": ["device-frame"], "note": "A device whose screen becomes the frame, chosen by the frame's shape: landscape a laptop (its screen 16:10); portrait a phone if the screen is a mobile layout, else a frameless rounded screen card cropped to the part that matters; square the screen card. Never stretch a screen's proportions." }], "durations_ms": { "short1": 50, "short2": 100, "short3": 150, "short4": 200, "medium1": 250, "medium2": 300, "medium3": 350, "medium4": 400, "long1": 450, "long2": 500, "long3": 550, "long4": 600, "extraLong1": 700, "extraLong2": 800, "extraLong3": 900, "extraLong4": 1e3 }, "film_stretch_range": [1.2, 1.5], "storyboard": { "about": "Storyboard principles every launch film follows (the checker reads `limits`; the README renders `principles`).", "principles": ["One hero per frame, filling 40-60% of it. To show detail, zoom in rather than shrink the UI.", 'Every line gets a picture that makes it true. Before any layout, write the visual idea for each line: "buried" means things pile on top of the subject; "waiting" means time visibly passing. A label is not a picture.', "One spine object travels through the whole film and changes state in every act (for example the buyer's question, a request, a document).", "Shot sizes in sequence: wide to establish (the device), medium for the window, close-up for the detail. Never hold a whole screen while asking the viewer to read one cell.", "Three layers in every frame: a ground, a context layer (UI or scene, may be dimmed) and the focal element.", "A colour script: dark for the problem, light from the reveal onward, with at most one colour moment.", "Real product screens prove claims: the reveal, trust and admin beats show the product's actual screens, not icons.", "Keywords on screen, sentences in captions: on-screen text of 4 words or fewer that never repeats the caption; captions at 40-48 px.", "One main action per shot (typing, building, pressing, counting, or a camera move with a reason), followed by a settle. Aim for no more than 30-35% nearly still frames, counted on content motion: a frame is moving when any element visibly changes (a line typing, a bar filling, a row building). Reach it with the content's own action, never with camera drift."], "limits": { "hero_share": [0.4, 0.6], "text_px": { "ui": 28, "headline": 96, "caption": [40, 48] }, "keyword_words": 4, "end_card_words": 10, "still_share_max": 0.35, "still_share_aim": [0.3, 0.35] }, "shot_sizes": ["wide", "medium", "close", "macro"], "actions": ["typing", "building", "pressing", "counting", "camera", "reveal", "footage"], "tones": ["dark", "light", "colour"], "proof_beats": ["reveal", "trust", "admin"], "acts": ["hook", "stakes", "promise", "proof", "payoff"], "motion_guidance": { "intro": "Motion that serves the shot. Choose your own moves; the list below names what spoils a film, not what to use.", "do": ["One motion language for the whole film: the motion tokens, the same kind of move for the same purpose, so the film feels made by one hand.", "Every move has a reason: the camera moves to reveal a detail, to follow an action or to connect two things; otherwise it holds. Holds, pushes, pull-backs, tracks, follows and content builds are all yours to choose.", "Let most shots be carried by what happens in them (typing, building, a press, a count, footage), with the camera still or barely moving."], "avoid": ["The same move on every shot, such as a slow push-in on each screen: it reads as a template and flattens every moment into one.", "Camera drift or zoom added only so a frame is not still. A hold while something is read is right.", "Zooming or moving while the viewer is reading text, and moving in and then out on the same shot.", "Several unrelated moves at once, or random changes of direction; moves that are still drifting when the cut comes (settle first, or hand over through the transition)."] }, "script_guidance": { "intro": "The script sells. It is marketing: the buyer's problem, what it costs them and the outcome they get, never how the feature is configured.", "do": ["Open on the buyer's problem in their own words: a moment they recognise from their working day.", "Make the cost felt: time lost, a decision made late, a customer kept waiting; only what the brief supports.", "Promise the outcome, not the mechanism: what the buyer can now do or know, and how fast.", "Prove it with outcomes the product's screens show; say safety and trust plainly where the brief requires it.", "End on the outcome and one call to action from the brief.", "Plain spoken language: short lines, the buyer's words, technical terms only when the buyer uses them."], "avoid": ["Configuration and setup: settings paths, menus, connectors, URLs, sign-in steps, permissions to grant, fields to fill.", "Technical internals the buyer does not care about (protocols, servers, APIs), unless the buyer is technical and the brief says so.", "Feature tours, lists of capabilities read out, and filler (seamless, unlock, powerful, effortless).", "Claims, numbers or customers the brief does not support."] }, "sound_guidance": { "intro": "Sound follows picture. Use the studio's sound effects (`sounds.json`) to make the actions felt; choose your own cues.", "do": ["One sound family for the film: the same kind of sound for the same kind of action, so it feels designed.", "Give the main action of each shot its sound where it helps: keys for typing, a click for a press, a soft pop or slide for an element arriving, ticks for a count, a whoosh matched to a transition's direction and length.", "Build to the reveal: a riser into a hit on the music's drop, after a beat of silence.", "Put each cue's peak on its frame (the manifest gives the peak); use another variant when a sound repeats.", "Mix the effects well under the voice (about 18-24 dB below it), a little louder in the gaps; the voice is always clear."], "avoid": ["A sound on every element or every word: it turns into noise.", "Harsh, loud or cartoon sounds, sudden spikes, and effects that cover a word.", "The same sample repeated identically, and cues that drift off their frame.", "Sound that contradicts the picture (a whoosh with no movement, a click with no press)."] }, "lessons": ["Camera drift or a push-in added to every shot to keep frames moving: it reads as a template. Hold, and let the content act.", "Animated numbers passing through values the screen does not have (a count-up through 28.9% to 31.0%): show the real value, rising or revealed.", "Typing, streaming or a build still running when the cut comes: finish or settle before the cut.", "Text cut by the frame edge, captions over the words of the UI, a badge pushed half out of frame.", "Labels standing in for pictures; slides of centred type on a plain ground; the logo repeated in several scenes.", "Cuts in the middle of a phrase; transitions back to back.", "Blur, glow or a shadow that pops off at the end of a transition on a brand that forbids them.", "Product shots that are mostly empty window or empty ground; a whole screen held while the viewer is asked to read one cell.", 'Footage that contradicts the line (daylight for "late at night", a visible brand logo on a device).', "Any shape scaled unevenly: a screen, a card or a logo stretched or squashed."] } };
  return __toCommonJS(launch_entry_exports);
})();
