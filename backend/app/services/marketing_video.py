"""Shared media tools for marketing videos: the renderer and ffmpeg, probing, narration (Cartesia, with the
workspace's own voices and pronunciation dictionary), brand staging and master checks.

Launch films themselves are written and directed per workspace (services/film_studio.py); nothing here holds a
look, a voice, music or a reference.
"""
from __future__ import annotations

import base64
import html
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path

from app.config import ROOT, settings
from app.services.marketing_voice import save_sse_take


def _remotion_dir() -> Path:
    """REMOTION_DIR when set, otherwise the vendored render/remotion."""
    configured = (settings.env_value("remotion_dir") or "").strip()
    if configured:
        return Path(configured).expanduser()
    return ROOT / "render" / "remotion"


REMOTION_DIR = _remotion_dir()
REMOTION_DIR = _remotion_dir()






def voice_settings():
    """The workspace's Cartesia connection (key, voices and model). No env file or default is read."""
    return settings


def binary(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    os_name = {"Darwin": "darwin", "Linux": "linux", "Windows": "win32"}.get(platform.system(), "linux")
    arch = "arm64" if platform.machine() in {"arm64", "aarch64"} else "x64"
    candidate = REMOTION_DIR / "node_modules" / "@remotion" / f"compositor-{os_name}-{arch}" / name
    if candidate.is_file():
        return str(candidate)
    raise RuntimeError(f"The video renderer needs {name}. Run npm install in render/remotion.")


_NATURAL_DEFAULT = {"confident"}


def tts_generation_config(profile: dict) -> dict:
    """English may carry a directed emotion; other languages must not. Over-direction is what makes clones sound recited."""
    config = {"speed": float(profile.get("speed") or 1.0)}
    language = profile.get("language") or "en"
    emotion = profile.get("emotion")
    if language == "en" and emotion and emotion not in _NATURAL_DEFAULT:
        config["emotion"] = emotion
    return config


def narrator_profile() -> dict:
    from app.services.brand_voices import film_profile

    return film_profile("narrator")


def narrator_id() -> str:
    """The brand narrator's voice, or "" when the workspace has not chosen one."""
    from app.services.brand_voices import NoBrandVoice

    try:
        return narrator_profile()["voice_id"]
    except NoBrandVoice:
        return ""


def brand_pronunciation_id() -> str:
    return pronunciation_lexicon().get("id", "")


def pronunciation_lexicon() -> dict:
    """The workspace's own pronunciation list (`profile.pronunciation`: {id, items}), or none. Never shipped in
    code: each workspace keeps its own (AC-4640)."""
    from app.services.profile import load_profile

    value = load_profile().get("pronunciation")
    return value if isinstance(value, dict) else {}


def pronunciation_dict_id(text: str) -> str:
    """Attach the private lexicon to any script using a term the model reads wrong.

    A mispronounced word is fixed once in the lexicon, never by respelling visible copy.
    """
    lexicon = pronunciation_lexicon()
    if not lexicon.get("id"):
        return ""
    for item in lexicon.get("items", []):
        flags = 0 if item.get("case_sensitive") else re.IGNORECASE
        if re.search(rf"\b{re.escape(item['text'])}\b", text, flags):
            return lexicon["id"]
    return ""


def video_status() -> dict:
    voice_config = voice_settings()
    cloud_voice = bool(voice_config.cartesia_api_key and narrator_id())
    try:
        ready = bool(binary("ffmpeg") and binary("ffprobe") and shutil.which("node") and
                     (REMOTION_DIR / "node_modules" / "@remotion" / "renderer").is_dir())
    except RuntimeError:
        ready = False
    voice = f"Cartesia · {narrator_profile()['name']}" if cloud_voice else "Choose a brand narrator in Settings → Brand voices" if not narrator_id() else "Not configured"
    return {"ready": ready and cloud_voice, "preview_ready": ready and bool(shutil.which("say")), "voice": voice,
            "label": "Launch film · 1080p · measured narration · captions"}


class FrameOverflow(ValueError):
    """A shot's on-screen text does not fit the video frame. The script needs shorter text for that shot."""


_RENDER_ERROR = re.compile(r"^\s*(?:[A-Za-z]*Error|Error): (.+)$", re.M)


def render_error(output: str) -> str:
    """The renderer's own one-line reason (e.g. "Shot 3 text exceeds the frame: ..."), secrets removed."""
    from app.errors import error_detail

    match = _RENDER_ERROR.search(output or "")
    return error_detail(match.group(1), 300) if match else ""


def run(args: list[str], timeout=120) -> str:
    env = os.environ.copy()
    if Path(args[0]).name in {"ffmpeg", "ffprobe"} and "@remotion" in args[0]:
        env["DYLD_LIBRARY_PATH" if platform.system() == "Darwin" else "LD_LIBRARY_PATH"] = str(Path(args[0]).parent)
    try:
        proc = subprocess.run(args, cwd=REMOTION_DIR, capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Video production timed out. Completed content is saved; retry this campaign.") from exc
    if proc.returncode:
        # Only the renderer's one-line reason is shown (redacted); raw stderr can hold local paths and details.
        reason = render_error(f"{proc.stderr}\n{proc.stdout}")
        if "exceeds the frame" in reason:
            raise FrameOverflow(f"{reason}. Shorten that shot's on-screen text so it fits the frame.")
        if reason:
            raise RuntimeError(f"Video production failed during {Path(args[0]).name}: {reason}")
        raise RuntimeError(f"Video production failed during {Path(args[0]).name}. Check the renderer installation and retry.")
    return proc.stdout


def probe(path: Path) -> dict:
    return json.loads(run([binary("ffprobe"), "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))


def speak(text: str, path: Path, *, preview=False, profile=None, transcript: str | None = None) -> None:
    profile = profile or narrator_profile()
    voice_id = profile["voice_id"]
    voice_config = voice_settings()
    transcript = transcript or text
    if profile.get("pauses"):
        from app.services.marketing_performance import directed_transcript
        transcript = directed_transcript(text, profile["pauses"])
    if not preview and profile.get("provider") == "elevenlabs" and voice_id:
        from app.clients.http import post
        from app.services.marketing_voice import save_elevenlabs_take

        key, model = (voice_config.elevenlabs_api_key or "").strip(), (voice_config.elevenlabs_model or "").strip()
        if not key or not model:
            raise RuntimeError("Connect ElevenLabs and choose its model in Settings → Connections → ElevenLabs.")
        for attempt in range(2):
            try:
                response = post(f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}/with-timestamps?output_format=pcm_44100",
                                headers={"xi-api-key": key}, timeout=120,
                                json={"text": transcript, "model_id": model,
                                      "voice_settings": {"speed": max(0.7, min(1.2, float(profile.get("speed") or 1.0)))}})
                response.raise_for_status()
                save_elevenlabs_take(response.json(), text, path)
                return
            except Exception:
                if attempt:
                    raise RuntimeError("Narration provider failed. Check the ElevenLabs connection and retry.")
                time.sleep(2)
    elif not preview and voice_config.cartesia_api_key and voice_id:
        from app.clients.http import post
        if not (voice_config.cartesia_model or "").strip():
            raise RuntimeError("Choose a Cartesia model in Settings → Connections → Cartesia.")
        for attempt in range(2):
            try:
                response = post("https://api.cartesia.ai/tts/sse", headers={
                    "Cartesia-Version": "2026-08-14", "Authorization": f"Bearer {voice_config.cartesia_api_key}"},
                    json={"model_id": voice_config.cartesia_model, "transcript": transcript,
                          "voice": voice_id, "language": profile.get("language", "en"), "add_timestamps": True,
                          **({"pronunciation_dict_id": pronunciation_dict_id(text)} if pronunciation_dict_id(text) else {}), "use_normalized_timestamps": False,
                          "generation_config": tts_generation_config(profile),
                          "output_format": {"container": "raw", "encoding": "pcm_s16le", "sample_rate": 44100}}, timeout=90)
                response.raise_for_status()
                save_sse_take(response.text, text, path)
                return
            except Exception:
                if attempt:
                    raise RuntimeError("Narration provider failed. Check the Cartesia connection and retry.")
                time.sleep(2)
    else:
        if not preview:
            raise RuntimeError("A production narration voice is required. System voice is available for explicit local previews only.")
        say = shutil.which("say")
        if not say:
            raise RuntimeError("Configure a Cartesia voice or use a Mac with a system voice to render narration.")
        script = path.with_suffix(".txt")
        script.write_text(text, encoding="utf-8")
        run([say, "-v", profile["preview_voice"], "-r", str(profile["preview_wpm"]), "-f", str(script), "--file-format=WAVE", "--data-format=LEI16@44100", "-o", str(path)])


def product_label() -> str:
    from app.services.profile import load_profile

    profile = load_profile()
    return profile.get("product_name") or profile.get("workspace") or "Product"


def module_label() -> str:
    """Short module name (the first product module) for tight on-screen labels; the full product name otherwise."""
    from app.services.profile import product_modules

    modules = product_modules()
    return modules[0] if modules else product_label()


def _header_label() -> str:
    from app.services.profile import load_profile

    company = str(load_profile().get("company_name") or "").strip()
    module = module_label()
    return f"{company} / {module}" if company and company.lower() != module.lower() else product_label()


def stage_brand(public: Path) -> None:
    """Films read `brand-logo-dark.svg`, `brand-logo-light.svg`, `brand-mark.svg` and, when the workspace has a
    real one, `brand-wordmark.svg` (the name without the mark; `brand.logo_parts` says which are real); SVG only,
    so raster uploads are wrapped rather than renamed."""
    from app.services.brand import brand_asset, mark_svg, wordmark_svg

    def svg_for(stem: str, fallback: str) -> str:
        path = brand_asset(stem)
        if path is None:
            return fallback
        if path.suffix.lower() == ".svg":
            return path.read_text()
        media = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
        data = base64.b64encode(path.read_bytes()).decode("ascii")
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="80" viewBox="0 0 320 80"><image href="data:{media};base64,{data}" width="320" height="80" preserveAspectRatio="xMidYMid meet"/></svg>'

    (public / "brand-logo-dark.svg").write_text(svg_for("logo-dark", wordmark_svg(dark=True)))
    (public / "brand-logo-light.svg").write_text(svg_for("logo-light", wordmark_svg(dark=False)))
    (public / "brand-mark.svg").write_text(svg_for("mark", mark_svg()))
    if brand_asset("wordmark") is not None:  # never a generated stand-in: films build the logo from real parts only
        (public / "brand-wordmark.svg").write_text(svg_for("wordmark", ""))
    else:
        (public / "brand-wordmark.svg").unlink(missing_ok=True)


def validate_master(info: dict, aspect: str, seconds: float):
    streams = info.get("streams", [])
    picture = next((s for s in streams if s.get("codec_type") == "video"), {})
    width, height = (1080, 1920) if aspect == "portrait" else (1920, 1080)
    # Films render at FILM_RENDER_SCALE (default 2: 4K from the 1080p composition); any whole multiple is accepted.
    sizes = {(width * k, height * k) for k in (1, 2, 3)}
    if (picture.get("width"), picture.get("height")) not in sizes or not any(s.get("codec_type") == "audio" for s in streams):
        raise ValueError("The film failed resolution/audio quality checks.")
    if picture.get("codec_name") != "h264" or picture.get("pix_fmt") != "yuv420p":
        raise ValueError("The film must use H.264 with a platform-compatible pixel format.")
    try:
        numerator, denominator = picture.get("r_frame_rate", "0/1").split("/")
        fps = float(numerator) / float(denominator)
    except (ValueError, ZeroDivisionError):
        fps = 0
    if abs(fps - 30) > 0.01:
        raise ValueError("The film failed its 30fps frame-rate check.")
    if abs(float(info["format"]["duration"]) - seconds) > 0.5:
        raise ValueError("The film failed its duration check.")


def measure_audio(path: Path) -> dict:
    """Measure the encoded master, not just its requested normalization target."""
    command = binary("ffmpeg")
    env = os.environ.copy()
    env["DYLD_LIBRARY_PATH" if platform.system() == "Darwin" else "LD_LIBRARY_PATH"] = str(Path(command).parent)
    result = subprocess.run([command, "-i", str(path), "-vn", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json",
                             "-f", "null", "-"], capture_output=True, text=True, env=env, timeout=120)
    matches = re.findall(r'\{\s*"input_i".*?\}', result.stderr, re.S)
    if result.returncode or not matches:
        raise ValueError("Could not measure the film's encoded audio.")
    raw = json.loads(matches[-1])
    return {"integrated_lufs": float(raw["input_i"]), "true_peak_dbtp": float(raw["input_tp"])}


def _document_css() -> str:
    """The workspace's design system as CSS variables and fonts (collateral_design.css); "" when it cannot be read."""
    try:
        from app.services.collateral_design import css

        return css()
    except Exception:
        logging.getLogger(__name__).exception("design system CSS unavailable for a video document")
        return ""


def document_html(title: str, markdown: str) -> str:
    """Print-ready, escaped HTML. Model HTML/scripts and external resources never execute."""
    blocks = []
    for paragraph in re.split(r"\n\s*\n", markdown):
        escaped = html.escape(paragraph)
        escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
        if escaped.startswith("#"):
            blocks.append(f"<h2>{escaped.lstrip('# ').strip()}</h2>")
        else:
            blocks.append("<p>" + escaped.replace("\n", "<br>") + "</p>")
    return '<!doctype html><html lang="en"><meta charset="utf-8"><title>' + html.escape(title) + '''</title>
<style>''' + _document_css() + '''body{font:17px/1.65 var(--body);color:var(--text-primary);max-width:820px;margin:64px auto;padding:32px}
header{color:var(--primary-500);font-weight:700;letter-spacing:2px}h1{font:var(--heading-weight) 46px/1.1 var(--display);letter-spacing:-1px}h2{font-size:25px;break-after:avoid}p{orphans:3;widows:3}@media print{body{margin:0;max-width:none;padding:0;font-size:11pt}@page{size:A4;margin:20mm}}</style>
<header>''' + html.escape(_header_label().upper()) + '</header><h1>' + html.escape(title) + "</h1>" + "".join(blocks) + "</html>"


def _design_brand() -> dict:
    """The design system's palette and fonts for the film (render/remotion reads `brand` from the props)."""
    from app.services.collateral_design import video_brand

    try:
        return video_brand()
    except Exception:
        import logging

        logging.getLogger(__name__).exception("design system palette unavailable for the film; using the film's own colours")
        return {}


def design_font_files() -> list[tuple[Path, str]]:
    """(source, staged name) of the design system's display and body font files, staged next to Inter so the film can
    load them (the film kit's BrandFonts loads a brand font only when its file is staged). Workspace fonts (AC-4629)
    are staged under `brand-fonts/` and listed in the film's `brand.fonts` (family, weight, style)."""
    from app.services.collateral_design import FONT_DIR, font_spec, get

    try:
        ds = get()
    except Exception:
        return []
    out: list[tuple[Path, str]] = []
    for font_id in dict.fromkeys((ds.typography.display, ds.typography.body)):
        for name, weight, style in font_spec(font_id).get("files", []):
            if isinstance(name, Path):
                staged = f"brand-fonts/{font_id}-{weight.replace(' ', '_')}-{style}{name.suffix.lower()}"
                if name.is_file() and staged not in [n for _, n in out]:
                    out.append((name, staged))
            elif (FONT_DIR / name).is_file() and name not in [n for _, n in out]:
                out.append((FONT_DIR / name, name))
    return out