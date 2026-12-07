<p align="center">
  <img alt="MAS HTML Picture Viewer" src="https://raw.githubusercontent.com/MASVibes/MASVibes/main/assets/repo-header-viewer.png" width="100%" />
</p>

# MAS HTML Picture Viewer

> **Zero-install tools built for real-world workflows.**

A fast, lightweight, cross-platform browser image & Camera RAW inspector for **macOS** and **Windows** — built by **MAS**.

- **Live Web App:** [https://masvibes.github.io/mas-html-picture-viewer/](https://masvibes.github.io/mas-html-picture-viewer/)
- **Download Offline Bundle:** [`MAS_HTML_Picture_Viewer_Shareable.zip`](./MAS_HTML_Picture_Viewer_Shareable.zip)
- **Quick Share Note:** [`Share_Message.txt`](./Share_Message.txt) · **Plain-Text Guide:** [`README.txt`](./README.txt)

---

## Quick Start

### Option 1 — Run Directly in Your Browser (Zero-Install)
Open the **[Live Web App ↗](https://masvibes.github.io/mas-html-picture-viewer/)** or double-click [`MAS_HTML_Picture_Viewer.html`](./MAS_HTML_Picture_Viewer.html) locally in Chrome, Edge, Safari, or Firefox, then drag & drop any photo or folder onto the window.

### Option 2 — Full Local Power (macOS & Windows)
Download and unzip [`MAS_HTML_Picture_Viewer_Shareable.zip`](./MAS_HTML_Picture_Viewer_Shareable.zip):
- **macOS:** Double-click `Open MAS Picture Viewer.command`
- **Windows:** Double-click `Open MAS Picture Viewer (Windows).bat`

> Uses the included zero-dependency Python 3 helper (`mas_viewer_server.py`) for native file dialogs, full local Camera RAW/HEIC decoding, and saving snapshots directly to disk — or falls back automatically to the standalone HTML viewer if Python is not installed.

---

## Key Features

- **Universal Format Support** — JPEG, PNG, WebP, GIF, BMP, SVG, AVIF, HEIC/HEIF, TIFF, PSD, and Camera RAW (`NEF`, `CR2`, `CR3`, `ARW`, `DNG`, `ORF`, `RAF`, `RW2`, `PEF`, `SRW`, `3FR`, etc.)
- **Folder & Standalone Modes** — Open full directories or single images via drag & drop or native picker
- **GPS Location & Satellite Map (`M`)** — Top bar indicator turns **GREEN** when EXIF GPS coordinates exist (opens an interactive **ESRI World Imagery** satellite map with coordinate copy + Google/Apple Maps links) or **RED** when no GPS metadata is present
- **Live Inspector (`I`)** — Real-time RGB Histogram, mini ESRI satellite map, full Camera EXIF inspector, and non-destructive Quick Studio adjustments (hold `\` to compare original)
- **Fast Navigation & Review** — Left thumbnail rail (`T`), 1:1 Contact Sheet grid (`G`), smooth zoom/pan, rotate/flip, hover Magnifier Loupe (`L`), Composition Grids (`#`), Dark/Light mode (`D`), Slideshow (`S`), Fullscreen (`Enter`)
- **Snapshot & Crop Studio (`C` / `X`)** — Capture full frame, current zoom, or custom crop with optional filename/date stamp, then Copy, Download, or Save to disk

---

## Repository Contents

| File | Description |
| :--- | :--- |
| [`MAS_HTML_Picture_Viewer.html`](./MAS_HTML_Picture_Viewer.html) | Standalone single-file HTML viewer (offline-ready, macOS & Windows) |
| [`index.html`](./index.html) | GitHub Pages entry point redirecting to `MAS_HTML_Picture_Viewer.html` |
| [`mas_viewer_server.py`](./mas_viewer_server.py) | Zero-dependency Python 3 local helper server for RAW/HEIC/EXIF & native dialogs |
| [`Open MAS Picture Viewer.command`](./Open%20MAS%20Picture%20Viewer.command) | macOS double-click launcher |
| [`Open MAS Picture Viewer (Windows).bat`](./Open%20MAS%20Picture%20Viewer%20(Windows).bat) | Windows double-click launcher |
| [`MAS_HTML_Picture_Viewer_Shareable.zip`](./MAS_HTML_Picture_Viewer_Shareable.zip) | Complete shareable offline ZIP bundle |
| [`README.txt`](./README.txt) | Plain-text usage & sharing instructions |
| [`Share_Message.txt`](./Share_Message.txt) | Ready-to-send share note |
| [`LICENSE`](./LICENSE) | MAS copyright & license notice |

---

<p align="center">
  <sub>© 2026 <strong>MAS</strong>. All Rights Reserved.</sub>
</p>
