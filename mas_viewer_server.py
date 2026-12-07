#!/usr/bin/env python3
"""
MAS HTML Picture Viewer — Cross-Platform Local Backend Server (macOS & Windows)
Created by MAS (Nov 2026)
Copyright (c) 2026 MAS. All Rights Reserved.

Zero-dependency Python 3 server supporting JPEG, PNG, WebP, GIF, BMP, SVG, AVIF,
HEIC, TIFF, PSD, and Camera RAW files (NEF, CR2, CR3, ARW, DNG, ORF, RAF, RW2,
PEF, SRW, etc.) at folder or standalone-file level, with pure-Python EXIF + GPS
extraction and native macOS/Windows file pickers.
"""

import base64
import hashlib
import http.server
import json
import mimetypes
import os
import platform
import re
import shutil
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.parse
from pathlib import Path

__author__ = "MAS"
__copyright__ = "Copyright (c) 2026 MAS. All Rights Reserved."
__date__ = "Nov 2026"

IS_MAC = platform.system() == "Darwin"
IS_WIN = platform.system() == "Windows"

APP_DIR = Path(__file__).resolve().parent
HTML_FILE = APP_DIR / "MAS_HTML_Picture_Viewer.html"
CONFIG_FILE = APP_DIR / "viewer_config.json"
CACHE_DIR = Path(tempfile.gettempdir()) / "mas_html_picture_viewer_cache"
CACHE_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_START_DIR = Path.home() / "Downloads" / "album-d467168554-downloads"

BROWSER_NATIVE_EXTS = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".svg", ".bmp", ".ico", ".avif", ".jfif", ".apng"
}

CONVERT_STD_EXTS = {
    ".heic", ".heif", ".hif", ".tif", ".tiff", ".psd", ".jp2", ".j2k", ".jpx",
    ".tga", ".icns", ".pict", ".pct", ".sgi", ".exr", ".hdr", ".dds", ".pbm", ".pgm", ".ppm"
}

RAW_EXTS = {
    ".nef", ".nrw", ".cr2", ".cr3", ".crw", ".arw", ".srf", ".sr2", ".dng",
    ".orf", ".raf", ".rw2", ".rwl", ".pef", ".ptx", ".srw", ".3fr", ".fff",
    ".iiq", ".kdc", ".dcr", ".erf", ".mef", ".mos", ".mrw", ".x3f", ".raw",
    ".gpr", ".bay", ".cap", ".eip", ".mdc", ".pxn", ".r3d"
}

ALL_IMAGE_EXTS = BROWSER_NATIVE_EXTS | CONVERT_STD_EXTS | RAW_EXTS

CONVERT_LOCK = threading.Lock()
IN_FLIGHT = {}


def natural_key(text: str):
    return [int(tok) if tok.isdigit() else tok.lower() for tok in re.split(r"(\d+)", text)]


def load_config():
    default_path = str(DEFAULT_START_DIR) if DEFAULT_START_DIR.exists() else ""
    default = {
        "default_path": default_path,
        "recent_paths": [default_path] if default_path else [],
        "favorites": [],
    }
    if CONFIG_FILE.exists():
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
            default.update(data)
        except Exception:
            pass
    # Keep only existing recent paths
    default["recent_paths"] = [p for p in default.get("recent_paths", []) if p and Path(p).exists()]
    if default.get("default_path") and not Path(default["default_path"]).exists():
        default["default_path"] = ""
    return default


def save_config(cfg):
    try:
        CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception:
        pass


def add_recent_path(path_str: str):
    cfg = load_config()
    recents = [p for p in cfg.get("recent_paths", []) if p != path_str]
    recents.insert(0, path_str)
    cfg["recent_paths"] = recents[:15]
    save_config(cfg)


def get_cache_path(src_path: Path, kind: str, max_dim: int = 0) -> Path:
    st = src_path.stat()
    key = f"{src_path.resolve()}|{st.st_mtime_ns}|{st.st_size}|{kind}|{max_dim}"
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:24]
    return CACHE_DIR / f"{digest}_{kind}.jpg"


def extract_embedded_jpeg(raw_path: Path, out_path: Path) -> bool:
    """Scans a RAW file for the largest embedded JPEG preview (SOI..EOI)."""
    try:
        data = raw_path.read_bytes()
        best = b""
        idx = 0
        while True:
            start = data.find(b"\xff\xd8\xff", idx)
            if start == -1:
                break
            end = data.find(b"\xff\xd9", start + 3)
            if end == -1:
                break
            chunk = data[start : end + 2]
            if len(chunk) > len(best):
                best = chunk
            idx = start + 3
        if len(best) > 8192:
            out_path.write_bytes(best)
            return True
    except Exception:
        pass
    return False


def convert_to_jpeg(src_path: Path, dst_path: Path, max_dim: int = 0, quality: int = 90) -> bool:
    if dst_path.exists() and dst_path.stat().st_size > 0:
        return True

    with CONVERT_LOCK:
        ev = IN_FLIGHT.get(str(dst_path))
        if ev is None:
            ev = threading.Event()
            IN_FLIGHT[str(dst_path)] = ev
            is_owner = True
        else:
            is_owner = False

    if not is_owner:
        ev.wait(timeout=45)
        return dst_path.exists() and dst_path.stat().st_size > 0

    try:
        tmp_out = dst_path.with_suffix(".tmp.jpg")

        # 1. macOS native sips (ImageIO + CoreImage RAW)
        if IS_MAC and Path("/usr/bin/sips").exists():
            cmd = ["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions", str(quality)]
            if max_dim > 0:
                cmd += ["-Z", str(max_dim)]
            cmd += [str(src_path), "--out", str(tmp_out)]
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=35)
            if res.returncode == 0 and tmp_out.exists() and tmp_out.stat().st_size > 0:
                tmp_out.replace(dst_path)
                return True
            if tmp_out.exists():
                tmp_out.unlink(missing_ok=True)

            # macOS QuickLook fallback
            if Path("/usr/bin/qlmanage").exists():
                ql_dir = Path(tempfile.mkdtemp(prefix="mas_ql_"))
                try:
                    ql_size = max_dim if max_dim > 0 else 2560
                    subprocess.run(
                        ["/usr/bin/qlmanage", "-t", "-s", str(ql_size), "-o", str(ql_dir), str(src_path)],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=35
                    )
                    generated = list(ql_dir.glob("*.png"))
                    if generated:
                        subprocess.run(
                            ["/usr/bin/sips", "-s", "format", "jpeg", "-s", "formatOptions",
                             str(quality), str(generated[0]), "--out", str(tmp_out)],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=20
                        )
                        if tmp_out.exists() and tmp_out.stat().st_size > 0:
                            tmp_out.replace(dst_path)
                            return True
                finally:
                    shutil.rmtree(ql_dir, ignore_errors=True)

        # 2. Cross-platform optional Pillow / rawpy (great for Windows/Linux if installed)
        if src_path.suffix.lower() in RAW_EXTS:
            try:
                import rawpy  # type: ignore
                from PIL import Image  # type: ignore
                with rawpy.imread(str(src_path)) as raw:
                    rgb = raw.postprocess(use_camera_wb=True)
                im = Image.fromarray(rgb)
                if max_dim > 0:
                    im.thumbnail((max_dim, max_dim))
                im.save(str(tmp_out), "JPEG", quality=quality)
                if tmp_out.exists() and tmp_out.stat().st_size > 0:
                    tmp_out.replace(dst_path)
                    return True
            except Exception:
                pass

        try:
            from PIL import Image, ImageOps  # type: ignore
            with Image.open(str(src_path)) as im:
                im = ImageOps.exif_transpose(im)
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                if max_dim > 0:
                    im.thumbnail((max_dim, max_dim))
                im.save(str(tmp_out), "JPEG", quality=quality)
            if tmp_out.exists() and tmp_out.stat().st_size > 0:
                tmp_out.replace(dst_path)
                return True
        except Exception:
            pass

        # 3. Universal pure-Python embedded JPEG preview extractor for Camera RAW
        if src_path.suffix.lower() in RAW_EXTS:
            if extract_embedded_jpeg(src_path, tmp_out):
                if IS_MAC and max_dim > 0 and Path("/usr/bin/sips").exists():
                    subprocess.run(
                        ["/usr/bin/sips", "-Z", str(max_dim), str(tmp_out)],
                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=15
                    )
                if tmp_out.exists() and tmp_out.stat().st_size > 0:
                    tmp_out.replace(dst_path)
                    return True

        return False
    except Exception:
        return False
    finally:
        with CONVERT_LOCK:
            IN_FLIGHT.pop(str(dst_path), None)
        ev.set()


# ===== PURE-PYTHON EXIF + GPS PARSER (WORKS ON WINDOWS & MACOS, ZERO DEPS) =====
def parse_exif_and_gps(img_path: Path):
    """Reads JPEG APP1 or TIFF/RAW header and extracts camera EXIF + GPS lat/lon/alt."""
    result = {}
    try:
        with open(img_path, "rb") as f:
            data = f.read(262144)  # First 256 KB covers EXIF/GPS headers in JPEG & most RAW/TIFF
    except OSError:
        return result

    tiff_offset = -1
    if data[:2] == b"\xff\xd8":
        # JPEG: scan APP1 Exif\0\0
        pos = 2
        while pos + 4 < len(data):
            if data[pos] != 0xFF:
                break
            marker = data[pos + 1]
            if marker == 0xDA:  # SOS
                break
            if marker == 0xD9:
                break
            seg_len = struct.unpack(">H", data[pos + 2 : pos + 4])[0]
            if marker == 0xE1 and data[pos + 4 : pos + 10] == b"Exif\x00\x00":
                tiff_offset = pos + 10
                break
            pos += 2 + seg_len
    elif data[:4] in (b"II*\x00", b"MM\x00*"):
        # TIFF / NEF / CR2 / DNG / ARW / ORF / RW2
        tiff_offset = 0

    if tiff_offset < 0 or tiff_offset + 8 > len(data):
        return result

    endian = "<" if data[tiff_offset : tiff_offset + 2] == b"II" else ">" if data[tiff_offset : tiff_offset + 2] == b"MM" else None
    if not endian:
        return result

    def read_u16(off):
        return struct.unpack(endian + "H", data[off : off + 2])[0]

    def read_u32(off):
        return struct.unpack(endian + "I", data[off : off + 4])[0]

    def read_rat(off, signed=False):
        fmt = (endian + "ii") if signed else (endian + "II")
        num, den = struct.unpack(fmt, data[off : off + 8])
        return (num / den) if den else 0.0

    def read_ifd(ifd_rel):
        base = tiff_offset + ifd_rel
        if base + 2 > len(data):
            return {}
        count = read_u16(base)
        tags = {}
        for i in range(count):
            entry = base + 2 + i * 12
            if entry + 12 > len(data):
                break
            tag, typ, cnt = struct.unpack(endian + "HHI", data[entry : entry + 8])
            val_raw = data[entry + 8 : entry + 12]
            type_sizes = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 7: 1, 9: 4, 10: 8}
            sz = type_sizes.get(typ, 1) * cnt
            val_off = (entry + 8) if sz <= 4 else (tiff_offset + read_u32(entry + 8))
            if val_off + sz > len(data):
                continue
            if typ == 2:  # ASCII
                tags[tag] = data[val_off : val_off + cnt].split(b"\x00", 1)[0].decode("utf-8", errors="ignore").strip()
            elif typ == 3:  # SHORT
                tags[tag] = read_u16(val_off) if cnt == 1 else [read_u16(val_off + 2 * k) for k in range(cnt)]
            elif typ == 4:  # LONG
                tags[tag] = read_u32(val_off) if cnt == 1 else [read_u32(val_off + 4 * k) for k in range(cnt)]
            elif typ in (5, 10):  # RATIONAL / SRATIONAL
                signed = (typ == 10)
                tags[tag] = read_rat(val_off, signed) if cnt == 1 else [read_rat(val_off + 8 * k, signed) for k in range(cnt)]
            elif typ == 1:  # BYTE
                tags[tag] = data[val_off] if cnt == 1 else list(data[val_off : val_off + cnt])
        return tags

    try:
        ifd0_off = read_u32(tiff_offset + 4)
        ifd0 = read_ifd(ifd0_off)
        if 0x010F in ifd0:
            result["cameraMake"] = str(ifd0[0x010F])
        if 0x0110 in ifd0:
            result["cameraModel"] = str(ifd0[0x0110])
        if 0x0132 in ifd0:
            result["dateTaken"] = str(ifd0[0x0132])

        # Exif SubIFD
        if 0x8769 in ifd0 and isinstance(ifd0[0x8769], int):
            exif_ifd = read_ifd(ifd0[0x8769])
            if 0x829A in exif_ifd and isinstance(exif_ifd[0x829A], float):
                result["shutter"] = str(round(exif_ifd[0x829A], 6))
            if 0x829D in exif_ifd and isinstance(exif_ifd[0x829D], float):
                result["aperture"] = str(round(exif_ifd[0x829D], 2))
            if 0x8827 in exif_ifd:
                iso_v = exif_ifd[0x8827]
                result["iso"] = str(iso_v[0] if isinstance(iso_v, list) else iso_v)
            if 0x9003 in exif_ifd:
                result["dateTaken"] = str(exif_ifd[0x9003])
            if 0x920A in exif_ifd and isinstance(exif_ifd[0x920A], float):
                result["focalLength"] = str(round(exif_ifd[0x920A], 1))
            if 0xA405 in exif_ifd:
                result["focalLength35"] = str(exif_ifd[0xA405])
            if 0xA434 in exif_ifd:
                result["lensModel"] = str(exif_ifd[0xA434])

        # GPS SubIFD
        if 0x8825 in ifd0 and isinstance(ifd0[0x8825], int):
            gps = read_ifd(ifd0[0x8825])
            lat_vals = gps.get(0x0002)
            lat_ref = gps.get(0x0001, "N")
            lon_vals = gps.get(0x0004)
            lon_ref = gps.get(0x0003, "E")
            if isinstance(lat_vals, list) and len(lat_vals) >= 3 and isinstance(lon_vals, list) and len(lon_vals) >= 3:
                lat = lat_vals[0] + lat_vals[1] / 60.0 + lat_vals[2] / 3600.0
                lon = lon_vals[0] + lon_vals[1] / 60.0 + lon_vals[2] / 3600.0
                if str(lat_ref).upper().startswith("S"):
                    lat = -abs(lat)
                if str(lon_ref).upper().startswith("W"):
                    lon = -abs(lon)
                if -90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0 and not (lat == 0.0 and lon == 0.0):
                    result["gpsLat"] = round(lat, 6)
                    result["gpsLon"] = round(lon, 6)
            if 0x0006 in gps and isinstance(gps[0x0006], (int, float)):
                alt = float(gps[0x0006])
                if gps.get(0x0005) == 1:
                    alt = -alt
                result["gpsAlt"] = round(alt, 1)
    except Exception:
        pass

    return result


def build_item_info(p: Path):
    st = p.stat()
    ext = p.suffix.lower()
    return {
        "name": p.name,
        "path": str(p),
        "ext": ext.lstrip(".").upper() or "IMG",
        "size": st.st_size,
        "mtime": st.st_mtime,
        "is_raw": ext in RAW_EXTS,
        "is_native": ext in BROWSER_NATIVE_EXTS,
    }


def list_images_for_path(target_str: str):
    target = Path(target_str).expanduser()
    if not target.exists():
        return {"error": f"Path not found: {target_str}"}

    if target.is_file():
        if target.suffix.lower() not in ALL_IMAGE_EXTS:
            return {"error": f"Unsupported file format: {target.name}"}
        add_recent_path(str(target))
        return {
            "mode": "standalone",
            "path": str(target),
            "folder": str(target.parent),
            "name": target.name,
            "items": [build_item_info(target)],
            "selected_index": 0,
        }

    items = []
    try:
        for entry in target.iterdir():
            if entry.name.startswith("."):
                continue
            if entry.is_file() and entry.suffix.lower() in ALL_IMAGE_EXTS:
                try:
                    items.append(build_item_info(entry))
                except OSError:
                    continue
    except PermissionError:
        return {"error": f"Permission denied accessing folder: {target}"}

    items.sort(key=lambda x: natural_key(x["name"]))
    add_recent_path(str(target))
    return {
        "mode": "folder",
        "path": str(target),
        "folder": str(target),
        "name": target.name or str(target),
        "items": items,
        "selected_index": 0,
    }


def get_exif_metadata(img_path: Path):
    meta = {
        "name": img_path.name,
        "path": str(img_path),
        "ext": img_path.suffix.lstrip(".").upper(),
        "is_raw": img_path.suffix.lower() in RAW_EXTS,
    }
    try:
        st = img_path.stat()
        meta["size"] = st.st_size
        meta["mtime"] = st.st_mtime
    except OSError:
        pass

    # Pure-Python EXIF + GPS parser (works on Windows & macOS)
    meta.update(parse_exif_and_gps(img_path))

    # macOS extras via sips & mdls (adds HEIC/CR3 GPS & color profile)
    if IS_MAC:
        try:
            res = subprocess.run(
                ["/usr/bin/sips", "-g", "pixelWidth", "-g", "pixelHeight", "-g", "space",
                 "-g", "profile", "-g", "format", str(img_path)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=8
            )
            for line in res.stdout.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k, v = k.strip(), v.strip()
                    if v and v != "<nil>" and k not in meta:
                        meta[k] = v
        except Exception:
            pass

        mdls_keys = [
            ("kMDItemAcquisitionMake", "cameraMake"),
            ("kMDItemAcquisitionModel", "cameraModel"),
            ("kMDItemLensModel", "lensModel"),
            ("kMDItemISOSpeed", "iso"),
            ("kMDItemFNumber", "aperture"),
            ("kMDItemExposureTimeSeconds", "shutter"),
            ("kMDItemFocalLength", "focalLength"),
            ("kMDItemFocalLength35mm", "focalLength35"),
            ("kMDItemContentCreationDate", "dateTaken"),
            ("kMDItemColorSpace", "colorSpace"),
            ("kMDItemLatitude", "mdLat"),
            ("kMDItemLongitude", "mdLon"),
            ("kMDItemAltitude", "mdAlt"),
        ]
        try:
            cmd = ["/usr/bin/mdls"]
            for k, _ in mdls_keys:
                cmd += ["-name", k]
            cmd.append(str(img_path))
            res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=6)
            key_map = dict(mdls_keys)
            for line in res.stdout.splitlines():
                if "=" in line:
                    k, v = line.split("=", 1)
                    k, v = k.strip(), v.strip().strip('"')
                    if k in key_map and v and v != "(null)":
                        dst_k = key_map[k]
                        if dst_k not in meta:
                            meta[dst_k] = v
            if "gpsLat" not in meta and "mdLat" in meta and "mdLon" in meta:
                try:
                    lat = float(meta["mdLat"])
                    lon = float(meta["mdLon"])
                    if -90 <= lat <= 90 and -180 <= lon <= 180 and not (lat == 0 and lon == 0):
                        meta["gpsLat"] = round(lat, 6)
                        meta["gpsLon"] = round(lon, 6)
                except ValueError:
                    pass
            if "gpsAlt" not in meta and "mdAlt" in meta:
                try:
                    meta["gpsAlt"] = round(float(meta["mdAlt"]), 1)
                except ValueError:
                    pass
        except Exception:
            pass

    return meta


def native_pick_folder(default_dir: str = ""):
    if IS_MAC:
        script = 'POSIX path of (choose folder with prompt "Select a Picture Folder for MAS HTML Picture Viewer")'
        if default_dir and Path(default_dir).exists():
            safe = default_dir.replace('"', '\\"')
            script = f'POSIX path of (choose folder with prompt "Select a Picture Folder for MAS HTML Picture Viewer" default location POSIX file "{safe}")'
        try:
            res = subprocess.run(["/usr/bin/osascript", "-e", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            if res.returncode == 0:
                return res.stdout.strip().rstrip("/") or "/"
        except Exception:
            pass
        return None

    # Windows / Linux native tkinter folder picker
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        chosen = filedialog.askdirectory(
            title="Select a Picture Folder for MAS HTML Picture Viewer",
            initialdir=default_dir if (default_dir and Path(default_dir).exists()) else str(Path.home())
        )
        root.destroy()
        return chosen or None
    except Exception:
        return None


def native_pick_file(default_dir: str = ""):
    if IS_MAC:
        script = 'POSIX path of (choose file with prompt "Select a Standalone Picture for MAS HTML Picture Viewer")'
        if default_dir and Path(default_dir).exists():
            safe = default_dir.replace('"', '\\"')
            script = f'POSIX path of (choose file with prompt "Select a Standalone Picture for MAS HTML Picture Viewer" default location POSIX file "{safe}")'
        try:
            res = subprocess.run(["/usr/bin/osascript", "-e", script], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=120)
            if res.returncode == 0:
                return res.stdout.strip()
        except Exception:
            pass
        return None

    # Windows / Linux native tkinter file picker
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        chosen = filedialog.askopenfilename(
            title="Select a Standalone Picture for MAS HTML Picture Viewer",
            initialdir=default_dir if (default_dir and Path(default_dir).exists()) else str(Path.home()),
            filetypes=[("All Pictures & RAW", "*.*")]
        )
        root.destroy()
        return chosen or None
    except Exception:
        return None


def reveal_in_os(target: str):
    if IS_MAC:
        subprocess.Popen(["/usr/bin/open", "-R", target])
    elif IS_WIN:
        subprocess.Popen(["explorer", "/select,", os.path.normpath(target)])
    else:
        subprocess.Popen(["xdg-open", str(Path(target).parent)])


class MASViewerHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format, *args):
        pass

    def send_json(self, payload, status=200):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def send_file_bytes(self, file_path: Path, content_type: str, cache_max_age: int = 3600):
        try:
            data = file_path.read_bytes()
        except OSError as e:
            self.send_json({"error": str(e)}, status=404)
            return
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", f"private, max-age={cache_max_age}")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if route in ("/", "/index.html", "/MAS_HTML_Picture_Viewer.html"):
            if not HTML_FILE.exists():
                self.send_json({"error": "MAS_HTML_Picture_Viewer.html missing"}, status=404)
                return
            self.send_file_bytes(HTML_FILE, "text/html; charset=utf-8", cache_max_age=0)
            return

        if route == "/api/status":
            cfg = load_config()
            initial = getattr(self.server, "initial_path", "") or cfg.get("default_path", "")
            if initial and not Path(initial).exists():
                initial = ""
            self.send_json({
                "ok": True,
                "server": "MAS HTML Picture Viewer",
                "author": __author__,
                "os": platform.system(),
                "initial_path": initial,
                "default_path": cfg.get("default_path", ""),
                "recent_paths": cfg.get("recent_paths", []),
                "favorites": cfg.get("favorites", []),
            })
            return

        if route == "/api/browse":
            target = qs.get("path", [""])[0]
            if not target:
                target = getattr(self.server, "initial_path", "") or load_config().get("default_path", "")
            if not target:
                self.send_json({"error": "No folder selected"}, status=400)
                return
            result = list_images_for_path(target)
            self.send_json(result, status=200 if "error" not in result else 400)
            return

        if route == "/api/thumb":
            raw_p = qs.get("path", [""])[0]
            size = max(120, min(int(qs.get("size", ["480"])[0]), 1200))
            p = Path(raw_p)
            if not p.is_file():
                self.send_json({"error": "File not found"}, status=404)
                return
            if p.suffix.lower() == ".svg":
                self.send_file_bytes(p, "image/svg+xml", cache_max_age=86400)
                return
            cache_file = get_cache_path(p, "thumb", size)
            if convert_to_jpeg(p, cache_file, max_dim=size, quality=86):
                self.send_file_bytes(cache_file, "image/jpeg", cache_max_age=86400)
            elif p.suffix.lower() in BROWSER_NATIVE_EXTS:
                mime = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
                self.send_file_bytes(p, mime, cache_max_age=86400)
            else:
                self.send_json({"error": "Could not generate thumbnail"}, status=500)
            return

        if route == "/api/image":
            raw_p = qs.get("path", [""])[0]
            p = Path(raw_p)
            if not p.is_file():
                self.send_json({"error": "File not found"}, status=404)
                return
            ext = p.suffix.lower()
            if ext in BROWSER_NATIVE_EXTS:
                mime = mimetypes.guess_type(str(p))[0] or "image/jpeg"
                if ext == ".webp":
                    mime = "image/webp"
                elif ext == ".avif":
                    mime = "image/avif"
                self.send_file_bytes(p, mime, cache_max_age=3600)
                return
            cache_file = get_cache_path(p, "full", 0)
            if convert_to_jpeg(p, cache_file, max_dim=0, quality=93):
                self.send_file_bytes(cache_file, "image/jpeg", cache_max_age=3600)
            else:
                self.send_json({"error": f"Unable to decode {p.name}"}, status=500)
            return

        if route == "/api/meta":
            raw_p = qs.get("path", [""])[0]
            p = Path(raw_p)
            if not p.is_file():
                self.send_json({"error": "File not found"}, status=404)
                return
            self.send_json(get_exif_metadata(p))
            return

        self.send_json({"error": "Not found"}, status=404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        route = parsed.path
        length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except Exception:
            body = {}

        if route == "/api/pick-folder":
            chosen = native_pick_folder(body.get("default_dir", ""))
            self.send_json({"ok": True, "path": chosen} if chosen else {"ok": False, "cancelled": True})
            return

        if route == "/api/pick-file":
            chosen = native_pick_file(body.get("default_dir", ""))
            self.send_json({"ok": True, "path": chosen} if chosen else {"ok": False, "cancelled": True})
            return

        if route == "/api/reveal":
            target = body.get("path", "")
            if target and Path(target).exists():
                reveal_in_os(target)
                self.send_json({"ok": True})
            else:
                self.send_json({"ok": False, "error": "Path does not exist"}, status=404)
            return

        if route == "/api/favorites":
            cfg = load_config()
            cfg["favorites"] = body.get("favorites", [])
            save_config(cfg)
            self.send_json({"ok": True})
            return

        if route == "/api/snapshot":
            data_url = body.get("data_url", "")
            filename = body.get("filename", "snapshot.png")
            base_folder = body.get("folder", "")
            if not data_url.startswith("data:image/"):
                self.send_json({"ok": False, "error": "Invalid image data"}, status=400)
                return
            try:
                _, b64 = data_url.split(",", 1)
                img_bytes = base64.b64decode(b64)
            except Exception as e:
                self.send_json({"ok": False, "error": f"Decode failed: {e}"}, status=400)
                return

            safe_name = re.sub(r'[^a-zA-Z0-9._ -]+', '_', filename).strip() or "snapshot.png"
            dest_dir = Path(base_folder) / "MAS_Snapshots" if base_folder and Path(base_folder).is_dir() else (Path.home() / "Downloads" / "MAS_Snapshots")
            try:
                dest_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                dest_dir = Path.home() / "Downloads" / "MAS_Snapshots"
                dest_dir.mkdir(parents=True, exist_ok=True)

            out_path = dest_dir / safe_name
            counter = 1
            while out_path.exists():
                out_path = dest_dir / f"{out_path.stem}_{counter}{out_path.suffix}"
                counter += 1

            out_path.write_bytes(img_bytes)
            self.send_json({"ok": True, "saved_path": str(out_path), "filename": out_path.name})
            return

        self.send_json({"error": "Not found"}, status=404)


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    port = int(os.environ.get("MAS_VIEWER_PORT", "8789"))
    initial_path = sys.argv[1] if len(sys.argv) > 1 else (str(DEFAULT_START_DIR) if DEFAULT_START_DIR.exists() else "")

    server = ThreadingHTTPServer(("127.0.0.1", port), MASViewerHandler)
    server.initial_path = initial_path
    print(f"MAS HTML Picture Viewer (Developed by {__author__}, {__date__})")
    print(f"Running at http://127.0.0.1:{port}/  |  OS: {platform.system()}")
    if initial_path:
        print(f"Initial path: {initial_path}")
    sys.stdout.flush()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down MAS HTML Picture Viewer.")
        server.server_close()


if __name__ == "__main__":
    main()
