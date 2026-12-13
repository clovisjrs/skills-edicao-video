#!/usr/bin/env python3
"""ve.py: motor de edição de vídeo da skill editor-de-video.

Funciona no chat do Claude (claude.ai e app), no Claude Code e em qualquer Linux
com Python 3. Usa o FFmpeg do sistema; se não houver, instala o pacote
imageio-ffmpeg (binário estático vindo do PyPI). Textos e legendas são
desenhados com Pillow e fontes livres da pasta fonts/, sem depender de libass.

Uso: python3 ve.py <comando> [opções]   (python3 ve.py -h para a lista)
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = {
    "poppins-bold": os.path.join(SKILL_DIR, "fonts", "Poppins-Bold.ttf"),
    "poppins": os.path.join(SKILL_DIR, "fonts", "Poppins-Regular.ttf"),
    "anton": os.path.join(SKILL_DIR, "fonts", "Anton-Regular.ttf"),
}
BIN_DIR = os.path.join(tempfile.gettempdir(), "ve_bin")
WORK = os.path.join(tempfile.gettempdir(), "ve_work")
os.makedirs(WORK, exist_ok=True)

PRESETS = {
    "reels": (1080, 1920), "vertical": (1080, 1920), "9:16": (1080, 1920),
    "youtube": (1920, 1080), "horizontal": (1920, 1080), "16:9": (1920, 1080),
    "quadrado": (1080, 1080), "1:1": (1080, 1080),
    "feed": (1080, 1350), "4:5": (1080, 1350),
}
ENC_V = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p"]
ENC_A = ["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]
FINAL = ["-movflags", "+faststart"]
VERBOSE = True


# ----------------------------------------------------------------- utilidades
def log(*a):
    print(*a, file=sys.stderr, flush=True)


def pip_install(*pkgs):
    base = [sys.executable, "-m", "pip", "install", "-q", *pkgs]
    r = subprocess.run(base, capture_output=True, text=True)
    if r.returncode != 0 and "externally-managed" in (r.stderr + r.stdout):
        r = subprocess.run(base + ["--break-system-packages"], capture_output=True, text=True)
    if r.returncode != 0:
        r = subprocess.run(base + ["--user", "--break-system-packages"], capture_output=True, text=True)
    return r.returncode == 0


def ffmpeg_exe():
    exe = shutil.which("ffmpeg")
    if exe:
        return exe
    link = os.path.join(BIN_DIR, "ffmpeg")
    if os.path.exists(link):
        return link
    try:
        import imageio_ffmpeg  # noqa
    except ImportError:
        log("FFmpeg ausente: instalando imageio-ffmpeg pelo pip...")
        if not pip_install("imageio-ffmpeg"):
            sys.exit("ERRO: não foi possível obter o FFmpeg (pip install imageio-ffmpeg falhou).")
        import importlib
        importlib.invalidate_caches()
    import imageio_ffmpeg
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    os.makedirs(BIN_DIR, exist_ok=True)
    try:
        os.symlink(exe, link)
    except FileExistsError:
        pass
    return link


def ensure_path():
    exe = ffmpeg_exe()
    d = os.path.dirname(exe)
    if d not in os.environ.get("PATH", "").split(os.pathsep):
        os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")
    return exe


def ensure_pillow():
    try:
        import PIL  # noqa
    except ImportError:
        log("Instalando Pillow...")
        pip_install("pillow")


def run(args, quiet=False):
    cmd = [ffmpeg_exe(), "-hide_banner", "-y", "-loglevel", "error", "-stats"] + args
    if VERBOSE and not quiet:
        log("$ ffmpeg " + " ".join(shlexq(a) for a in args))
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        tail = "\n".join(r.stderr.strip().splitlines()[-25:])
        sys.exit(f"ERRO no FFmpeg:\n{tail}")
    return r


_FC_FLAG = None


def fc_file(path):
    """Opção para ler o filter_complex de arquivo (FFmpeg 7+ usa -/filter_complex)."""
    global _FC_FLAG
    if _FC_FLAG is None:
        v = subprocess.run([ffmpeg_exe(), "-version"], capture_output=True, text=True).stdout
        m = re.search(r"version n?(\d+)", v)
        _FC_FLAG = "-/filter_complex" if (m and int(m[1]) >= 7) else "-filter_complex_script"
    return [_FC_FLAG, path]


def shlexq(s):
    s = str(s)
    return s if re.fullmatch(r"[\w@%+=:,./-]+", s) else "'" + s.replace("'", "'\\''") + "'"


def out_dir():
    d = "/mnt/user-data/outputs"
    if os.path.isdir("/mnt/user-data"):
        os.makedirs(d, exist_ok=True)
        return d
    d = os.path.abspath("saida")
    os.makedirs(d, exist_ok=True)
    return d


def resolve_out(path):
    if os.path.dirname(path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        return path
    return os.path.join(out_dir(), path)


def tsec(v):
    """'1:23.5' | '83.5' | '01:02:03' -> segundos."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    v = str(v).strip().replace(",", ".")
    parts = v.split(":")
    s = 0.0
    for p in parts:
        s = s * 60 + float(p)
    return s


def fmt_t(s):
    m, sec = divmod(max(0.0, s), 60)
    h, m = divmod(int(m), 60)
    return f"{h:02d}:{m:02d}:{sec:06.3f}" if h else f"{m:02d}:{sec:06.3f}"


def is_image(path):
    return os.path.splitext(path)[1].lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".heic", ".heif", ".gif")


def even(n):
    n = int(round(n))
    return n - (n % 2)


# ----------------------------------------------------------------- inspeção
def probe(path):
    """Informações do arquivo. Usa ffprobe se existir; senão interpreta 'ffmpeg -i'."""
    info = {"arquivo": path, "duracao": 0.0, "largura": 0, "altura": 0, "fps": 0.0,
            "tem_video": False, "tem_audio": False, "rotacao": 0, "tamanho_mb": round(os.path.getsize(path) / 1e6, 2)}
    fp = shutil.which("ffprobe")
    if fp:
        r = subprocess.run([fp, "-v", "error", "-show_format", "-show_streams", "-of", "json", path],
                           capture_output=True, text=True)
        if r.returncode == 0:
            j = json.loads(r.stdout)
            info["duracao"] = float(j.get("format", {}).get("duration", 0) or 0)
            for s in j.get("streams", []):
                if s.get("codec_type") == "video" and not info["tem_video"]:
                    if s.get("disposition", {}).get("attached_pic"):
                        continue
                    info["tem_video"] = True
                    info["largura"], info["altura"] = s.get("width", 0), s.get("height", 0)
                    fr = s.get("avg_frame_rate") or s.get("r_frame_rate") or "0/1"
                    try:
                        a, b = fr.split("/")
                        info["fps"] = round(float(a) / float(b), 3) if float(b) else 0.0
                    except Exception:
                        pass
                    rot = int(float(s.get("tags", {}).get("rotate", 0) or 0))
                    for sd in s.get("side_data_list", []) or []:
                        if "rotation" in sd:
                            rot = int(float(sd["rotation"]))
                    info["rotacao"] = rot
                elif s.get("codec_type") == "audio":
                    info["tem_audio"] = True
            _fix_rot(info)
            return info
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path], capture_output=True, text=True)
    e = r.stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", e)
    if m:
        info["duracao"] = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3])
    for line in e.splitlines():
        if "Video:" in line and not info["tem_video"] and "attached pic" not in line:
            info["tem_video"] = True
            m = re.search(r", (\d{2,5})x(\d{2,5})", line)
            if m:
                info["largura"], info["altura"] = int(m[1]), int(m[2])
            m = re.search(r"([\d.]+) fps", line) or re.search(r"([\d.]+) tbr", line)
            if m:
                info["fps"] = float(m[1])
        if "Audio:" in line:
            info["tem_audio"] = True
    m = re.search(r"rotation of (-?[\d.]+) degrees", e) or re.search(r"rotate\s*:\s*(-?\d+)", e)
    if m:
        info["rotacao"] = int(float(m[1]))
    _fix_rot(info)
    return info


def _fix_rot(info):
    if abs(info["rotacao"]) % 180 == 90:
        info["largura"], info["altura"] = info["altura"], info["largura"]
    if is_image(info["arquivo"]):
        info["duracao"] = 0.0


def cmd_probe(a):
    res = [probe(f) for f in a.arquivos]
    print(json.dumps(res if len(res) > 1 else res[0], ensure_ascii=False, indent=1))


def cmd_setup(a):
    exe = ensure_path()
    ensure_pillow()
    v = subprocess.run([exe, "-version"], capture_output=True, text=True).stdout.splitlines()[0]
    enc = subprocess.run([exe, "-hide_banner", "-encoders"], capture_output=True, text=True).stdout
    filt = subprocess.run([exe, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    print(json.dumps({
        "ffmpeg": exe, "versao": v, "ffprobe": shutil.which("ffprobe"),
        "libx264": "libx264" in enc, "aac": " aac " in enc,
        "filtros": {f: (f" {f} " in filt) for f in ["subtitles", "drawtext", "zoompan", "xfade", "loudnorm",
                                                    "afftdn", "sidechaincompress", "deshake", "vidstabdetect"]},
        "fontes": {k: os.path.exists(p) for k, p in FONTS.items()},
        "saida": out_dir(), "temp": WORK,
    }, ensure_ascii=False, indent=1))


def cmd_frames(a):
    """Folha de contato: N quadros com o tempo, para o Claude conferir o vídeo visualmente."""
    ensure_pillow()
    from PIL import Image, ImageDraw, ImageFont
    info = probe(a.entrada)
    dur = info["duracao"] or 1
    n = max(1, a.n)
    times = [tsec(t) for t in a.tempos.split(",")] if a.tempos else [dur * (i + 0.5) / n for i in range(n)]
    thumbs = []
    for i, t in enumerate(times):
        p = os.path.join(WORK, f"fr_{i}.jpg")
        run(["-ss", f"{t:.3f}", "-i", a.entrada, "-frames:v", "1", "-vf", "scale=480:-2", "-q:v", "4", p], quiet=True)
        if os.path.exists(p):
            thumbs.append((t, Image.open(p).convert("RGB")))
    if not thumbs:
        sys.exit("ERRO: nenhum quadro extraído.")
    cols = min(len(thumbs), a.colunas)
    rows = math.ceil(len(thumbs) / cols)
    tw, th = thumbs[0][1].size
    sheet = Image.new("RGB", (cols * tw, rows * th), "black")
    font = ImageFont.truetype(FONTS["poppins-bold"], max(14, tw // 18))
    for i, (t, im) in enumerate(thumbs):
        im = im.resize((tw, th))
        d = ImageDraw.Draw(im)
        d.text((8, 6), fmt_t(t), font=font, fill="yellow", stroke_width=2, stroke_fill="black")
        sheet.paste(im, ((i % cols) * tw, (i // cols) * th))
    outp = a.saida or os.path.join(WORK, "quadros_" + os.path.splitext(os.path.basename(a.entrada))[0] + ".jpg")
    sheet.save(outp, quality=85)
    print(outp)


# ----------------------------------------------------------------- áudio: silêncio
def detect_silences(path, noise=-35, mind=0.6):
    r = subprocess.run([ffmpeg_exe(), "-hide_banner", "-i", path, "-af",
                        f"silencedetect=noise={noise}dB:d={mind}", "-f", "null", "-"],
                       capture_output=True, text=True)
    sil, start = [], None
    for line in r.stderr.splitlines():
        m = re.search(r"silence_start: (-?[\d.]+)", line)
        if m:
            start = max(0.0, float(m[1]))
        m = re.search(r"silence_end: ([\d.]+)", line)
        if m and start is not None:
            sil.append((start, float(m[1])))
            start = None
    if start is not None:
        sil.append((start, probe(path)["duracao"]))
    return sil


def speech_regions(path, noise=-35, mind=0.4):
    dur = probe(path)["duracao"]
    sil = detect_silences(path, noise, mind)
    regs, cur = [], 0.0
    for s, e in sil:
        if s - cur > 0.15:
            regs.append((cur, s))
        cur = e
    if dur - cur > 0.15:
        regs.append((cur, dur))
    return regs or [(0.0, dur)]


def cmd_silencios(a):
    sil = detect_silences(a.entrada, a.ruido, a.minimo)
    total = sum(e - s for s, e in sil)
    print(json.dumps({"silencios": [[round(s, 3), round(e, 3)] for s, e in sil],
                      "total_segundos": round(total, 2), "duracao": round(probe(a.entrada)["duracao"], 2)},
                     indent=1))


# ----------------------------------------------------------------- cortes
def keep_cut(src, dst, keeps, info=None):
    info = info or probe(src)
    keeps = [(max(0, s), min(info["duracao"], e)) for s, e in keeps if e - s > 0.04]
    if not keeps:
        sys.exit("ERRO: nada a manter depois do corte.")
    expr = "+".join(f"between(t,{s:.3f},{e:.3f})" for s, e in keeps)
    args = ["-i", src]
    fc = []
    if info["tem_video"]:
        fc.append(f"[0:v]select='{expr}',setpts=N/FRAME_RATE/TB[v]")
    if info["tem_audio"]:
        fc.append(f"[0:a]aselect='{expr}',asetpts=N/SR/TB[a]")
    script = os.path.join(WORK, "cut_filter.txt")
    with open(script, "w") as f:
        f.write(";".join(fc))
    args += fc_file(script)
    if info["tem_video"]:
        args += ["-map", "[v]"] + ENC_V
    if info["tem_audio"]:
        args += ["-map", "[a]"] + ENC_A
    run(args + FINAL + [dst])
    return sum(e - s for s, e in keeps)


def parse_ranges(txt):
    out = []
    for part in txt.split(","):
        part = part.strip()
        if not part:
            continue
        a_, b_ = re.split(r"\s*(?:-|a|até)\s*(?=\d)", part, maxsplit=1)
        out.append((tsec(a_), tsec(b_)))
    return out


def cmd_cortar(a):
    info = probe(a.entrada)
    dur = info["duracao"]
    if a.manter:
        keeps = parse_ranges(a.manter)
    elif a.remover:
        rem = sorted(parse_ranges(a.remover))
        keeps, cur = [], 0.0
        for s, e in rem:
            if s > cur:
                keeps.append((cur, s))
            cur = max(cur, e)
        if cur < dur:
            keeps.append((cur, dur))
    else:
        keeps = [(tsec(a.inicio) or 0.0, tsec(a.fim) if a.fim else dur)]
    dst = resolve_out(a.saida)
    nd = keep_cut(a.entrada, dst, keeps, info)
    print(json.dumps({"saida": dst, "duracao_antes": round(dur, 2), "duracao_depois": round(nd, 2)}))


def cmd_tirar_silencios(a):
    info = probe(a.entrada)
    if not info["tem_audio"]:
        sys.exit("ERRO: o arquivo não tem áudio.")
    sil = detect_silences(a.entrada, a.ruido, a.minimo)
    keeps, cur = [], 0.0
    for s, e in sil:
        ks, ke = cur, s + a.margem
        if ke - ks > 0.05:
            keeps.append((ks, ke))
        cur = max(cur, e - a.margem)
    if info["duracao"] - cur > 0.05:
        keeps.append((cur, info["duracao"]))
    dst = resolve_out(a.saida)
    nd = keep_cut(a.entrada, dst, keeps, info)
    print(json.dumps({"saida": dst, "duracao_antes": round(info["duracao"], 2), "duracao_depois": round(nd, 2),
                      "cortes": len(sil)}))


# ----------------------------------------------------------------- formato
def frame_filter(W, H, mode, fps=None):
    """Cadeia de filtros que leva o vídeo [in] a WxH. mode: blur | crop | fit."""
    tail = f",setsar=1{',fps=' + str(fps) if fps else ''},format=yuv420p"
    if mode == "crop":
        return f"[in]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}{tail}[out]"
    if mode == "fit":
        return (f"[in]scale={W}:{H}:force_original_aspect_ratio=decrease,"
                f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=black{tail}[out]")
    return (f"[in]split=2[bg0][fg0];[bg0]scale={W // 4}:{H // 4}:force_original_aspect_ratio=increase,"
            f"crop={W // 4}:{H // 4},boxblur=8:2,scale={W}:{H},setsar=1[bg];"
            f"[fg0]scale={W}:{H}:force_original_aspect_ratio=decrease,setsar=1[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2{tail}[out]")


def size_of(fmt):
    if fmt in PRESETS:
        return PRESETS[fmt]
    m = re.fullmatch(r"(\d+)x(\d+)", fmt or "")
    if m:
        return even(int(m[1])), even(int(m[2]))
    sys.exit(f"ERRO: formato desconhecido '{fmt}'. Use: {', '.join(PRESETS)} ou LxA.")


def cmd_formato(a):
    W, H = size_of(a.formato)
    info = probe(a.entrada)
    fc = frame_filter(W, H, a.modo, a.fps).replace("[in]", "[0:v]")
    if a.modo == "crop" and a.foco is not None:
        # foco horizontal 0 (esquerda) a 1 (direita) para enquadrar a pessoa
        fc = fc.replace(f"crop={W}:{H}", f"crop={W}:{H}:(iw-{W})*{a.foco}:(ih-{H})/2")
    args = ["-i", a.entrada, "-filter_complex", fc, "-map", "[out]"] + ENC_V
    if info["tem_audio"]:
        args += ["-map", "0:a:0"] + ENC_A
    dst = resolve_out(a.saida)
    run(args + FINAL + [dst])
    print(dst)


# ----------------------------------------------------------------- preparo comum
def prep_clip(src, W, H, fps, mode="blur", dur=None, kenburns=False, idx=0, start=None, end=None):
    """Normaliza qualquer vídeo ou imagem para WxH, fps, áudio estéreo 48 kHz (silêncio se faltar)."""
    dst = os.path.join(WORK, f"prep_{idx}.mp4")
    if is_image(src):
        ensure_pillow()
        from PIL import Image, ImageOps, ImageFilter
        im = ImageOps.exif_transpose(Image.open(src)).convert("RGB")
        scale = 1.25 if kenburns else 1.0
        CW, CH = even(W * scale), even(H * scale)
        if mode == "crop":
            canvas = ImageOps.fit(im, (CW, CH), Image.LANCZOS)
        else:
            bg = ImageOps.fit(im, (CW // 8, CH // 8)).filter(ImageFilter.GaussianBlur(3)).resize((CW, CH))
            fg = ImageOps.contain(im, (CW, CH), Image.LANCZOS)
            bg.paste(fg, ((CW - fg.width) // 2, (CH - fg.height) // 2))
            canvas = bg if mode == "blur" else Image.new("RGB", (CW, CH), "black")
            if mode == "fit":
                canvas.paste(fg, ((CW - fg.width) // 2, (CH - fg.height) // 2))
        ip = os.path.join(WORK, f"img_{idx}.jpg")
        canvas.save(ip, quality=93)
        d = dur or 3.0
        nfr = max(1, int(round(d * fps)))
        if kenburns:
            dirs = [("zoom+0.0009", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
                    ("if(eq(on,0),1.2,zoom-0.0009)", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"),
                    ("1.15", f"(iw-iw/zoom)*on/{nfr}", "ih/2-(ih/zoom/2)"),
                    ("1.15", f"(iw-iw/zoom)*(1-on/{nfr})", "ih/2-(ih/zoom/2)")]
            z, x, y = dirs[idx % len(dirs)]
            vf = (f"zoompan=z='{z}':x='{x}':y='{y}':d={nfr}:s={W}x{H}:fps={fps},"
                  f"setsar=1,format=yuv420p")
            args = ["-i", ip, "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
                    "-filter_complex", f"[0:v]{vf}[v]", "-map", "[v]", "-map", "1:a",
                    "-frames:v", str(nfr), "-t", f"{d:.3f}"]
        else:
            args = ["-loop", "1", "-framerate", str(fps), "-i", ip, "-f", "lavfi", "-i",
                    "anullsrc=r=48000:cl=stereo", "-vf", f"scale={W}:{H},setsar=1,format=yuv420p",
                    "-map", "0:v", "-map", "1:a", "-t", f"{d:.3f}"]
        run(args + ENC_V + ENC_A + [dst], quiet=True)
        return dst, d
    info = probe(src)
    pre = []
    if start is not None:
        pre += ["-ss", f"{start:.3f}"]
    if end is not None:
        pre += ["-to", f"{end:.3f}"]
    fc = frame_filter(W, H, mode, fps).replace("[in]", "[0:v]")
    args = pre + ["-i", src]
    if info["tem_audio"]:
        fc += ";[0:a]aformat=sample_rates=48000:channel_layouts=stereo[a]"
        amap = "[a]"
    else:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        amap = "1:a"
    args += ["-filter_complex", fc, "-map", "[out]", "-map", amap, "-shortest"]
    run(args + ENC_V + ENC_A + [dst], quiet=True)
    return dst, probe(dst)["duracao"]


def join_prepped(clips, dst, xfade=0.0, kind="fade"):
    """clips: lista de (arquivo, duração), todos no mesmo formato."""
    if len(clips) == 1:
        shutil.copy(clips[0][0], dst)
        return clips[0][1]
    if xfade <= 0:
        lst = os.path.join(WORK, "concat.txt")
        with open(lst, "w") as f:
            for c, _ in clips:
                f.write(f"file '{c}'\n")
        run(["-f", "concat", "-safe", "0", "-i", lst, "-c", "copy"] + FINAL + [dst])
        return sum(d for _, d in clips)
    args = []
    for c, _ in clips:
        args += ["-i", c]
    fc, off, vprev, aprev = [], 0.0, "[0:v]", "[0:a]"
    total = clips[0][1]
    for i in range(1, len(clips)):
        x = min(xfade, clips[i - 1][1] / 2, clips[i][1] / 2)
        off = total - x
        fc.append(f"{vprev}[{i}:v]xfade=transition={kind}:duration={x:.3f}:offset={off:.3f}[v{i}]")
        fc.append(f"{aprev}[{i}:a]acrossfade=d={x:.3f}[a{i}]")
        vprev, aprev = f"[v{i}]", f"[a{i}]"
        total = total + clips[i][1] - x
    fc[-1] = fc[-1]
    script = os.path.join(WORK, "join_filter.txt")
    with open(script, "w") as f:
        f.write(";".join(fc))
    run(args + fc_file(script) + ["-map", vprev, "-map", aprev] + ENC_V + ENC_A + FINAL + [dst])
    return total


def cmd_juntar(a):
    W, H = size_of(a.formato) if a.formato else _auto_size(a.arquivos)
    clips = []
    for i, f in enumerate(a.arquivos):
        clips.append(prep_clip(f, W, H, a.fps, a.modo, dur=a.duracao_imagem, kenburns=a.kenburns, idx=i))
        log(f"  preparado {i + 1}/{len(a.arquivos)}: {os.path.basename(f)}")
    dst = resolve_out(a.saida)
    total = join_prepped(clips, dst, a.transicao, a.tipo)
    print(json.dumps({"saida": dst, "duracao": round(total, 2), "formato": f"{W}x{H}"}))


def _auto_size(files):
    for f in files:
        if not is_image(f):
            i = probe(f)
            if i["largura"]:
                return (1080, 1920) if i["altura"] > i["largura"] else (1920, 1080)
    return (1080, 1920)


def cmd_slides(a):
    a.formato = a.formato or "reels"
    a.kenburns = not a.sem_movimento
    cmd_juntar(a)


# ----------------------------------------------------------------- textos e legendas
def _font(name, size):
    from PIL import ImageFont
    return ImageFont.truetype(FONTS.get(name, FONTS["poppins-bold"]), max(8, int(size)))


def _color(c, alpha=255):
    from PIL import ImageColor
    named = {"branco": "white", "preto": "black", "amarelo": "#FFD400", "vermelho": "#E53935",
             "azul": "#1E88E5", "verde": "#43A047", "dourado": "#D4AF37", "rosa": "#EC407A", "laranja": "#FB8C00"}
    rgb = ImageColor.getrgb(named.get(str(c).lower(), c))
    return rgb[:3] + (alpha,)


POS_Y = {"topo": 0.12, "top": 0.12, "centro": 0.5, "center": 0.5, "meio": 0.5,
         "baixo": 0.78, "bottom": 0.78, "rodape": 0.88, "lower": 0.88}


def draw_text_event(img, ev):
    from PIL import ImageDraw
    W, H = img.size
    d = ImageDraw.Draw(img)
    base = min(W, H)
    size = ev.get("tamanho", 0.065) * base if ev.get("tamanho", 0.065) < 1 else ev["tamanho"]
    font = _font(ev.get("fonte", "poppins-bold"), size)
    text = str(ev["texto"])
    if ev.get("maiusculas"):
        text = text.upper()
    hl = ev.get("destaque_idx")  # índice de palavra destacada (legenda palavra a palavra)
    cor = _color(ev.get("cor", "white"))
    cor_hl = _color(ev.get("cor_destaque", "#FFD400"))
    max_w = ev.get("largura_max", 0.86) * W
    words = text.split()
    space = font.getlength(" ")
    lines, cur, cw = [], [], 0.0
    for i, w in enumerate(words):
        wl = font.getlength(w)
        if cur and cw + space + wl > max_w:
            lines.append(cur)
            cur, cw = [], 0.0
        cw += (space if cur else 0) + wl
        cur.append((w, wl, i))
    if cur:
        lines.append(cur)
    asc, desc = font.getmetrics()
    lh = asc + desc
    gap = int(lh * 0.12)
    block_h = len(lines) * lh + (len(lines) - 1) * gap
    yc = ev.get("y", POS_Y.get(ev.get("posicao", "baixo"), 0.78)) * H
    top = int(yc - block_h / 2)
    widths = [sum(wl for _, wl, _ in ln) + space * (len(ln) - 1) for ln in lines]
    align = ev.get("alinhamento", "centro")
    margin = 0.07 * W
    sw = int(size * 0.09) if ev.get("contorno", True) else 0
    if ev.get("caixa"):
        pad = size * 0.35
        bw = max(widths)
        x0 = (W - bw) / 2 if align == "centro" else (margin if align == "esquerda" else W - margin - bw)
        d.rounded_rectangle([x0 - pad, top - pad * 0.6, x0 + bw + pad, top + block_h + pad * 0.6],
                            radius=int(size * 0.3), fill=_color(ev.get("cor_caixa", "black"),
                                                                int(255 * ev.get("opacidade_caixa", 0.62))))
        sw = 0 if ev.get("contorno") is None else sw
    for li, ln in enumerate(lines):
        lw = widths[li]
        x = (W - lw) / 2 if align == "centro" else (margin if align == "esquerda" else W - margin - lw)
        y = top + li * (lh + gap)
        for w, wl, idx in ln:
            fill = cor_hl if hl is not None and idx == hl else cor
            if ev.get("sombra", True) and not ev.get("caixa"):
                d.text((x + size * 0.04, y + size * 0.05), w, font=font, fill=(0, 0, 0, 120))
            d.text((x, y), w, font=font, fill=fill, stroke_width=sw, stroke_fill=_color(ev.get("cor_contorno", "black")))
            x += wl + space


def draw_image_event(img, ev):
    from PIL import Image, ImageOps
    W, H = img.size
    logo = ImageOps.exif_transpose(Image.open(ev["imagem"])).convert("RGBA")
    lw = int(ev.get("largura", 0.18) * W)
    logo = logo.resize((lw, max(1, int(logo.height * lw / logo.width))), Image.LANCZOS)
    if ev.get("opacidade", 1) < 1:
        alpha = logo.getchannel("A").point(lambda p: int(p * ev["opacidade"]))
        logo.putalpha(alpha)
    m = int(ev.get("margem", 0.04) * min(W, H))
    pos = ev.get("posicao", "inf-dir")
    x = {"esq": m, "dir": W - logo.width - m}.get(pos.split("-")[-1], (W - logo.width) // 2)
    y = {"sup": m, "inf": H - logo.height - m}.get(pos.split("-")[0], (H - logo.height) // 2)
    if pos == "centro":
        x, y = (W - logo.width) // 2, (H - logo.height) // 2
    img.alpha_composite(logo, (int(x), int(y)))


def overlay_track(events, W, H, dur):
    """Gera uma trilha de PNGs transparentes (concat) com todos os textos e imagens no tempo certo."""
    ensure_pillow()
    from PIL import Image
    for e in events:
        e["inicio"] = max(0.0, tsec(e.get("inicio", 0)) or 0.0)
        e["fim"] = min(dur, tsec(e.get("fim", dur)) if e.get("fim") is not None else dur)
    cuts = sorted({0.0, dur, *[e["inicio"] for e in events], *[e["fim"] for e in events]})
    cuts = [c for c in cuts if 0 <= c <= dur]
    tdir = tempfile.mkdtemp(dir=WORK, prefix="ov_")
    cache, entries = {}, []
    for a_, b_ in zip(cuts, cuts[1:]):
        if b_ - a_ < 0.001:
            continue
        mid = (a_ + b_) / 2
        active = tuple(i for i, e in enumerate(events) if e["inicio"] <= mid < e["fim"])
        if active not in cache:
            img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            for i in active:
                ev = events[i]
                (draw_image_event if "imagem" in ev else draw_text_event)(img, ev)
            p = os.path.join(tdir, f"o{len(cache):04d}.png")
            img.save(p)
            cache[active] = p
        entries.append((cache[active], b_ - a_))
    lst = os.path.join(tdir, "list.txt")
    with open(lst, "w") as f:
        for p, d in entries:
            f.write(f"file '{p}'\nduration {d:.4f}\n")
        f.write(f"file '{entries[-1][0]}'\n")
    return lst


def burn_events(src, dst, events):
    info = probe(src)
    W, H = info["largura"], info["altura"]
    lst = overlay_track(events, W, H, info["duracao"])
    fc = "[1:v]format=rgba[ov];[0:v][ov]overlay=0:0:eof_action=pass:format=auto,format=yuv420p[v]"
    args = ["-i", src, "-f", "concat", "-safe", "0", "-i", lst, "-filter_complex", fc, "-map", "[v]"] + ENC_V
    if info["tem_audio"]:
        args += ["-map", "0:a:0", "-c:a", "copy"]
    run(args + FINAL + [dst])


def cmd_texto(a):
    if a.spec:
        events = json.load(open(a.spec)) if os.path.exists(a.spec) else json.loads(a.spec)
    else:
        events = [{"texto": a.texto, "inicio": a.inicio or 0, "fim": a.fim, "posicao": a.posicao,
                   "tamanho": a.tamanho, "cor": a.cor, "caixa": a.caixa, "fonte": a.fonte,
                   "maiusculas": a.maiusculas}]
    dst = resolve_out(a.saida)
    burn_events(a.entrada, dst, events)
    print(dst)


def cmd_marca(a):
    ev = {"imagem": a.imagem, "posicao": a.posicao, "largura": a.largura, "opacidade": a.opacidade,
          "inicio": a.inicio or 0, "fim": a.fim}
    dst = resolve_out(a.saida)
    burn_events(a.entrada, dst, [ev])
    print(dst)


# legendas ---------------------------------------------------------------
def parse_srt(path):
    txt = open(path, encoding="utf-8-sig").read()
    segs = []
    for blk in re.split(r"\n\s*\n", txt.strip()):
        m = re.search(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)", blk)
        if not m:
            continue
        lines = blk.splitlines()
        k = [i for i, ln in enumerate(lines) if "-->" in ln][0]
        segs.append({"inicio": tsec(m[1]), "fim": tsec(m[2]), "texto": " ".join(lines[k + 1:]).strip()})
    return segs


def write_srt(segs, path):
    def f(s):
        h, r = divmod(s, 3600)
        m, r = divmod(r, 60)
        return f"{int(h):02d}:{int(m):02d}:{int(r):02d},{int(round((r % 1) * 1000)) % 1000:03d}"
    with open(path, "w", encoding="utf-8") as fh:
        for i, s in enumerate(segs, 1):
            fh.write(f"{i}\n{f(s['inicio'])} --> {f(s['fim'])}\n{s['texto']}\n\n")


def split_long(segs, max_chars):
    out = []
    for s in segs:
        words = s["texto"].split()
        if len(s["texto"]) <= max_chars or len(words) < 2:
            out.append(s)
            continue
        chunks, cur = [], []
        for w in words:
            if cur and len(" ".join(cur + [w])) > max_chars:
                chunks.append(cur)
                cur = []
            cur.append(w)
        chunks.append(cur)
        total = sum(len(" ".join(c)) for c in chunks)
        t = s["inicio"]
        for c in chunks:
            d = (s["fim"] - s["inicio"]) * len(" ".join(c)) / total
            out.append({"inicio": t, "fim": t + d, "texto": " ".join(c)})
            t += d
    return out


def text_to_segments(text, src, max_chars):
    """Alinhamento aproximado: distribui o texto dado pelas regiões com fala (sem transcrição automática)."""
    regs = speech_regions(src)
    words = text.split()
    total_t = sum(e - s for s, e in regs)
    nchar = sum(len(w) + 1 for w in words)
    segs, wi = [], 0
    for s, e in regs:
        share = (e - s) / total_t * nchar
        acc, chunk = 0, []
        while wi < len(words) and (acc < share or not chunk):
            chunk.append(words[wi])
            acc += len(words[wi]) + 1
            wi += 1
        if chunk:
            segs.append({"inicio": s, "fim": e, "texto": " ".join(chunk)})
    if wi < len(words) and segs:
        segs[-1]["texto"] += " " + " ".join(words[wi:])
    return split_long(segs, max_chars)


def word_events(words, style, max_words=3, max_chars=22):
    """Legenda estilo 'palavra a palavra' (CapCut): grupos curtos com a palavra falada destacada."""
    groups, cur = [], []
    for w in words:
        txt = w["palavra"].strip()
        if not txt:
            continue
        if cur and (len(cur) >= max_words or len(" ".join(x["palavra"] for x in cur + [w])) > max_chars
                    or w["inicio"] - cur[-1]["fim"] > 0.6):
            groups.append(cur)
            cur = []
        cur.append({"palavra": txt, "inicio": w["inicio"], "fim": w["fim"]})
    if cur:
        groups.append(cur)
    evs = []
    for gi, g in enumerate(groups):
        text = " ".join(x["palavra"] for x in g)
        nxt = groups[gi + 1][0]["inicio"] if gi + 1 < len(groups) else float("inf")
        for i, w in enumerate(g):
            end = g[i + 1]["inicio"] if i + 1 < len(g) else min(w["fim"] + 0.15, nxt)
            evs.append(dict(style, texto=text, inicio=w["inicio"], fim=max(end, w["inicio"] + 0.05), destaque_idx=i))
    return evs


STYLES = {
    "padrao": {"fonte": "poppins-bold", "tamanho": 0.058, "cor": "white", "posicao": "baixo"},
    "caixa": {"fonte": "poppins-bold", "tamanho": 0.052, "cor": "white", "posicao": "baixo", "caixa": True},
    "impacto": {"fonte": "anton", "tamanho": 0.085, "cor": "white", "posicao": "centro", "maiusculas": True,
                "cor_destaque": "#FFD400"},
    "palavra": {"fonte": "poppins-bold", "tamanho": 0.07, "cor": "white", "posicao": "baixo", "maiusculas": True,
                "cor_destaque": "#FFD400"},
    "classico": {"fonte": "poppins", "tamanho": 0.045, "cor": "white", "posicao": "rodape", "caixa": True,
                 "opacidade_caixa": 0.5},
}


def cmd_legendar(a):
    info = probe(a.entrada)
    style = dict(STYLES[a.estilo])
    if a.cor:
        style["cor"] = a.cor
    if a.destaque:
        style["cor_destaque"] = a.destaque
    if a.posicao:
        style["posicao"] = a.posicao
    if a.tamanho:
        style["tamanho"] = a.tamanho
    max_chars = a.max_caracteres or (44 if info["largura"] < info["altura"] else 84)
    events = []
    if a.json and a.estilo in ("palavra", "impacto"):
        j = json.load(open(a.json))
        words = [w for s in j.get("segmentos", []) for w in s.get("palavras", [])]
        if words:
            events = word_events(words, style, max_words=a.palavras)
    if not events:
        if a.srt:
            segs = parse_srt(a.srt)
        elif a.json:
            j = json.load(open(a.json))
            segs = [{"inicio": s["inicio"], "fim": s["fim"], "texto": s["texto"]} for s in j["segmentos"]]
        elif a.texto:
            t = open(a.texto, encoding="utf-8").read() if os.path.exists(a.texto) else a.texto
            segs = text_to_segments(t, a.entrada, max_chars)
            write_srt(segs, os.path.join(out_dir(), "legenda_aproximada.srt"))
        else:
            sys.exit("ERRO: informe --srt, --json (de 'transcrever') ou --texto.")
        segs = split_long(segs, max_chars)
        events = [dict(style, **s) for s in segs]
    dst = resolve_out(a.saida)
    burn_events(a.entrada, dst, events)
    print(json.dumps({"saida": dst, "legendas": len(events)}))


# ----------------------------------------------------------------- transcrição
def cmd_transcrever(a):
    ensure_path()
    wav = os.path.join(WORK, "audio16k.wav")
    run(["-i", a.entrada, "-vn", "-ac", "1", "-ar", "16000", wav], quiet=True)
    base = os.path.splitext(os.path.basename(a.entrada))[0]
    segs, motor, erros = None, None, []
    if a.motor in ("auto", "faster"):
        try:
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                log("Instalando faster-whisper...")
                if not pip_install("faster-whisper"):
                    raise RuntimeError("pip install faster-whisper falhou")
                from faster_whisper import WhisperModel
            model = WhisperModel(a.modelo, device="cpu", compute_type="int8")
            it, _ = model.transcribe(wav, language=a.idioma, word_timestamps=True, vad_filter=True,
                                     initial_prompt=a.vocabulario)
            segs = [{"inicio": s.start, "fim": s.end, "texto": s.text.strip(),
                     "palavras": [{"palavra": w.word.strip(), "inicio": w.start, "fim": w.end} for w in (s.words or [])]}
                    for s in it]
            motor = f"faster-whisper/{a.modelo}"
        except Exception as e:  # noqa
            erros.append(f"faster-whisper: {str(e)[:300]}")
    if segs is None and a.motor in ("auto", "whisper"):
        try:
            import whisper
            model = whisper.load_model(a.modelo)
            r = model.transcribe(wav, language=a.idioma, word_timestamps=True, initial_prompt=a.vocabulario)
            segs = [{"inicio": s["start"], "fim": s["end"], "texto": s["text"].strip(),
                     "palavras": [{"palavra": w["word"].strip(), "inicio": w["start"], "fim": w["end"]}
                                  for w in s.get("words", [])]} for s in r["segments"]]
            motor = f"openai-whisper/{a.modelo}"
        except Exception as e:  # noqa
            erros.append(f"openai-whisper: {str(e)[:300]}")
    if segs is None:
        print(json.dumps({"status": "TRANSCRICAO_INDISPONIVEL", "erros": erros,
                          "alternativa": "peça ao usuário o texto falado (ou um .srt) e use 'legendar --texto'"},
                         ensure_ascii=False, indent=1))
        sys.exit(2)
    d = out_dir()
    jpath, spath, tpath = (os.path.join(d, base + ext) for ext in (".json", ".srt", ".txt"))
    json.dump({"motor": motor, "segmentos": segs}, open(jpath, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    write_srt(segs, spath)
    open(tpath, "w", encoding="utf-8").write("\n".join(s["texto"] for s in segs))
    print(json.dumps({"status": "ok", "motor": motor, "segmentos": len(segs), "json": jpath, "srt": spath,
                      "txt": tpath}, ensure_ascii=False, indent=1))


# ----------------------------------------------------------------- áudio
def cmd_musica(a):
    info = probe(a.entrada)
    dur = info["duracao"]
    fade = min(a.fade, dur / 3)
    m = (f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo,atrim=start={tsec(a.inicio_musica) or 0},"
         f"asetpts=PTS-STARTPTS,atrim=0:{dur:.3f},volume={a.volume},"
         f"afade=t=in:d={fade:.2f},afade=t=out:st={max(0, dur - fade):.3f}:d={fade:.2f}[m]")
    if info["tem_audio"] and not a.substituir:
        voice = f"[0:a]aformat=sample_rates=48000:channel_layouts=stereo,volume={a.volume_voz}[v0]"
        if a.abaixar:
            fc = (f"{m};{voice};[v0]asplit=2[v][sc];"
                  f"[m][sc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[md];"
                  f"[v][md]amix=inputs=2:duration=first:normalize=0[a]")
        else:
            fc = f"{m};{voice};[v0][m]amix=inputs=2:duration=first:normalize=0[a]"
    else:
        fc = m.replace("[m]", "[a]")
    args = ["-i", a.entrada, "-stream_loop", "-1", "-i", a.musica, "-filter_complex", fc,
            "-map", "0:v:0", "-map", "[a]", "-c:v", "copy"] + ENC_A + ["-t", f"{dur:.3f}"]
    dst = resolve_out(a.saida)
    run(args + FINAL + [dst])
    print(dst)


def cmd_melhorar(a):
    info = probe(a.entrada)
    vf, af = [], []
    if a.estabilizar:
        vf.append("deshake")
    if a.cor:
        vf.append("eq=contrast=1.06:brightness=0.02:saturation=1.18")
    if a.clarear:
        vf.append("eq=brightness=0.06:gamma=1.12")
    if a.nitidez:
        vf.append("unsharp=5:5:0.6")
    if a.ruido:
        af += ["highpass=f=80", "afftdn=nf=-25"]
    if a.volume:
        af.append("loudnorm=I=-14:TP=-1.5:LRA=11")
    args = ["-i", a.entrada]
    if vf:
        args += ["-vf", ",".join(vf + ["format=yuv420p"])] + ENC_V
    else:
        args += ["-c:v", "copy"]
    if info["tem_audio"]:
        args += (["-af", ",".join(af)] + ENC_A) if af else ["-c:a", "copy"]
    dst = resolve_out(a.saida)
    run(args + FINAL + [dst])
    print(dst)


def atempo_chain(f):
    parts = []
    while f > 2.0:
        parts.append("atempo=2.0")
        f /= 2.0
    while f < 0.5:
        parts.append("atempo=0.5")
        f /= 0.5
    parts.append(f"atempo={f:.4f}")
    return ",".join(parts)


def cmd_velocidade(a):
    info = probe(a.entrada)
    args = ["-i", a.entrada, "-vf", f"setpts=PTS/{a.fator}"] + ENC_V
    if info["tem_audio"]:
        args += ["-af", atempo_chain(a.fator)] + ENC_A
    dst = resolve_out(a.saida)
    run(args + FINAL + [dst])
    print(dst)


def cmd_audio(a):
    dst = resolve_out(a.saida)
    codec = ["-c:a", "libmp3lame", "-q:a", "2"] if dst.endswith(".mp3") else ENC_A
    run(["-i", a.entrada, "-vn"] + codec + [dst])
    print(dst)


# ----------------------------------------------------------------- exportação
def cmd_exportar(a):
    info = probe(a.entrada)
    dst = resolve_out(a.saida)
    if dst.endswith(".gif"):
        w = a.largura or 480
        pal = os.path.join(WORK, "pal.png")
        run(["-i", a.entrada, "-vf", f"fps=12,scale={w}:-1:flags=lanczos,palettegen", pal], quiet=True)
        run(["-i", a.entrada, "-i", pal, "-lavfi", f"fps=12,scale={w}:-1:flags=lanczos[x];[x][1:v]paletteuse", dst])
        print(dst)
        return
    vf = []
    if a.formato:
        W, H = size_of(a.formato)
        vf.append(frame_filter(W, H, a.modo, a.fps).replace("[in]", "").replace("[out]", ""))
    elif a.largura:
        vf.append(f"scale={even(a.largura)}:-2")
    args = ["-i", a.entrada]
    if vf:
        if ";" in vf[0]:
            args += ["-filter_complex", "[0:v]" + vf[0] + "[v]", "-map", "[v]"]
        else:
            args += ["-vf", vf[0], "-map", "0:v:0"]
    else:
        args += ["-map", "0:v:0"]
    venc = list(ENC_V)
    if a.max_mb:
        abr = 128
        kbps = int(a.max_mb * 8 * 1024 * 0.93 / max(1, info["duracao"])) - abr
        if kbps < 150:
            sys.exit(f"ERRO: {a.max_mb} MB é pouco para {info['duracao']:.0f} s. Reduza a duração ou aumente o limite.")
        venc = ["-c:v", "libx264", "-preset", "veryfast", "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k",
                "-bufsize", f"{kbps * 2}k", "-pix_fmt", "yuv420p"]
        aenc = ["-c:a", "aac", "-b:a", f"{abr}k", "-ac", "2"]
    else:
        aenc = ENC_A
    args += venc
    if info["tem_audio"]:
        args += ["-map", "0:a:0"] + aenc
    run(args + FINAL + [dst])
    print(json.dumps({"saida": dst, "tamanho_mb": round(os.path.getsize(dst) / 1e6, 2)}))


def cmd_capa(a):
    ensure_pillow()
    from PIL import Image
    info = probe(a.entrada)
    t = tsec(a.tempo) if a.tempo is not None else info["duracao"] * 0.3
    raw = os.path.join(WORK, "capa_raw.png")
    run(["-ss", f"{t:.3f}", "-i", a.entrada, "-frames:v", "1", raw], quiet=True)
    img = Image.open(raw).convert("RGBA")
    if a.titulo:
        draw_text_event(img, {"texto": a.titulo, "fonte": "anton", "tamanho": 0.11, "posicao": a.posicao,
                              "maiusculas": True, "cor": a.cor, "contorno": True})
    dst = resolve_out(a.saida)
    img.convert("RGB").save(dst, quality=92)
    print(dst)


# ----------------------------------------------------------------- CLI
def main():
    global VERBOSE
    p = argparse.ArgumentParser(prog="ve.py", description="Editor de vídeo por linha de comando (skill editor-de-video)")
    p.add_argument("-q", "--quieto", action="store_true")
    sp = p.add_subparsers(dest="cmd", required=True)

    s = sp.add_parser("setup", help="prepara FFmpeg e Pillow e mostra o que está disponível")
    s.set_defaults(f=cmd_setup)
    s = sp.add_parser("info", help="duração, resolução, fps, áudio")
    s.add_argument("arquivos", nargs="+")
    s.set_defaults(f=cmd_probe)
    s = sp.add_parser("quadros", help="folha de contato com N quadros (para conferir visualmente)")
    s.add_argument("entrada")
    s.add_argument("--n", type=int, default=6)
    s.add_argument("--colunas", type=int, default=3)
    s.add_argument("--tempos", help="lista de tempos, ex.: 0:02,0:10,1:05")
    s.add_argument("--saida")
    s.set_defaults(f=cmd_frames)
    s = sp.add_parser("silencios", help="lista os silêncios")
    s.add_argument("entrada")
    s.add_argument("--ruido", type=float, default=-35)
    s.add_argument("--minimo", type=float, default=0.6)
    s.set_defaults(f=cmd_silencios)

    s = sp.add_parser("cortar", help="aparar ou manter/remover trechos")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--inicio")
    s.add_argument("--fim")
    s.add_argument("--manter", help="trechos a manter: '0:05-0:20,0:31-0:45'")
    s.add_argument("--remover", help="trechos a remover: '0:10-0:14,1:02-1:09'")
    s.set_defaults(f=cmd_cortar)
    s = sp.add_parser("tirar-silencios", help="remove pausas e silêncios (jump cut)")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--ruido", type=float, default=-35, help="limiar em dB (-30 ambiente ruidoso, -45 silencioso)")
    s.add_argument("--minimo", type=float, default=0.6, help="pausa mínima a cortar, em segundos")
    s.add_argument("--margem", type=float, default=0.15, help="respiro mantido antes/depois da fala")
    s.set_defaults(f=cmd_tirar_silencios)

    s = sp.add_parser("formato", help="mudar proporção: reels, youtube, quadrado, feed ou LxA")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--formato", default="reels")
    s.add_argument("--modo", choices=["blur", "crop", "fit"], default="blur",
                   help="blur: fundo desfocado; crop: corta e preenche; fit: barras pretas")
    s.add_argument("--foco", type=float, help="no modo crop, posição horizontal 0 (esq) a 1 (dir)")
    s.add_argument("--fps", type=int)
    s.set_defaults(f=cmd_formato)

    for name, fn, hlp in (("juntar", cmd_juntar, "junta vídeos e imagens em sequência"),
                          ("slides", cmd_slides, "vídeo a partir de fotos (com movimento)")):
        s = sp.add_parser(name, help=hlp)
        s.add_argument("arquivos", nargs="+")
        s.add_argument("--saida", required=True)
        s.add_argument("--formato")
        s.add_argument("--modo", choices=["blur", "crop", "fit"], default="blur")
        s.add_argument("--fps", type=int, default=30)
        s.add_argument("--transicao", type=float, default=0.0 if name == "juntar" else 0.6, help="segundos de transição")
        s.add_argument("--tipo", default="fade", help="fade, dissolve, slideleft, slideup, circleopen, wipeleft, fadeblack...")
        s.add_argument("--duracao-imagem", type=float, default=3.0)
        if name == "juntar":
            s.add_argument("--kenburns", action="store_true", help="movimento nas imagens")
        else:
            s.add_argument("--sem-movimento", action="store_true")
        s.set_defaults(f=fn)

    s = sp.add_parser("texto", help="título/letreiro, ou vários via --spec JSON")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--texto")
    s.add_argument("--inicio")
    s.add_argument("--fim")
    s.add_argument("--posicao", default="topo")
    s.add_argument("--tamanho", type=float, default=0.07)
    s.add_argument("--cor", default="white")
    s.add_argument("--fonte", default="poppins-bold", choices=list(FONTS))
    s.add_argument("--caixa", action="store_true")
    s.add_argument("--maiusculas", action="store_true")
    s.add_argument("--spec", help="arquivo ou string JSON com lista de eventos de texto/imagem")
    s.set_defaults(f=cmd_texto)
    s = sp.add_parser("marca", help="logo ou marca d'água")
    s.add_argument("entrada")
    s.add_argument("imagem")
    s.add_argument("saida")
    s.add_argument("--posicao", default="inf-dir", help="sup-esq, sup-dir, inf-esq, inf-dir, centro")
    s.add_argument("--largura", type=float, default=0.18)
    s.add_argument("--opacidade", type=float, default=0.9)
    s.add_argument("--inicio")
    s.add_argument("--fim")
    s.set_defaults(f=cmd_marca)

    s = sp.add_parser("transcrever", help="transcrição com Whisper (se disponível no ambiente)")
    s.add_argument("entrada")
    s.add_argument("--idioma", default="pt")
    s.add_argument("--modelo", default="small")
    s.add_argument("--motor", choices=["auto", "faster", "whisper"], default="auto")
    s.add_argument("--vocabulario", help="nomes e termos para orientar o Whisper")
    s.set_defaults(f=cmd_transcrever)
    s = sp.add_parser("legendar", help="queima legendas no vídeo")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--srt")
    s.add_argument("--json", help="JSON gerado por 'transcrever' (permite estilo palavra a palavra)")
    s.add_argument("--texto", help="texto falado (arquivo ou string): alinhamento aproximado pelas pausas")
    s.add_argument("--estilo", choices=list(STYLES), default="padrao")
    s.add_argument("--cor")
    s.add_argument("--destaque")
    s.add_argument("--posicao")
    s.add_argument("--tamanho", type=float)
    s.add_argument("--palavras", type=int, default=3)
    s.add_argument("--max-caracteres", type=int)
    s.set_defaults(f=cmd_legendar)

    s = sp.add_parser("musica", help="trilha de fundo (com volume automático sob a voz)")
    s.add_argument("entrada")
    s.add_argument("musica")
    s.add_argument("saida")
    s.add_argument("--volume", type=float, default=0.18)
    s.add_argument("--volume-voz", type=float, default=1.0)
    s.add_argument("--fade", type=float, default=2.0)
    s.add_argument("--inicio-musica")
    s.add_argument("--abaixar", action=argparse.BooleanOptionalAction, default=True,
                   help="abaixa a música quando há fala (ducking)")
    s.add_argument("--substituir", action="store_true", help="troca o áudio original pela música")
    s.set_defaults(f=cmd_musica)
    s = sp.add_parser("melhorar", help="cor, brilho, nitidez, ruído, volume, estabilização")
    s.add_argument("entrada")
    s.add_argument("saida")
    for flag in ("cor", "clarear", "nitidez", "ruido", "volume", "estabilizar"):
        s.add_argument("--" + flag, action="store_true")
    s.set_defaults(f=cmd_melhorar)
    s = sp.add_parser("velocidade", help="acelerar (2) ou câmera lenta (0.5)")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--fator", type=float, required=True)
    s.set_defaults(f=cmd_velocidade)
    s = sp.add_parser("audio", help="extrai o áudio (mp3 ou m4a)")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.set_defaults(f=cmd_audio)
    s = sp.add_parser("exportar", help="versão final: formato, tamanho máximo em MB, GIF")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--formato")
    s.add_argument("--modo", choices=["blur", "crop", "fit"], default="blur")
    s.add_argument("--fps", type=int)
    s.add_argument("--largura", type=int)
    s.add_argument("--max-mb", type=float)
    s.set_defaults(f=cmd_exportar)
    s = sp.add_parser("capa", help="miniatura (thumbnail) com título")
    s.add_argument("entrada")
    s.add_argument("saida")
    s.add_argument("--tempo")
    s.add_argument("--titulo")
    s.add_argument("--posicao", default="centro")
    s.add_argument("--cor", default="#FFD400")
    s.set_defaults(f=cmd_capa)

    a = p.parse_args()
    VERBOSE = not a.quieto
    ensure_path()
    a.f(a)


if __name__ == "__main__":
    main()
