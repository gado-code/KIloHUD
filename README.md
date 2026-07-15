# KiloHUD

KiloHUD is a minimal, ultra-lightweight, click-through system overlay for Linux built with PyQt6. It displays live system metrics in a compact horizontal bar so you can monitor CPU, RAM, GPU and the most memory-hungry process without leaving your current application.

## Features

- Ultra-minimal horizontal HUD that sits at the top-left of your screen.
- Click-through and non-intrusive (transparent window with text-only display).
- Low CPU and memory footprint — designed for gaming and everyday use.
- Global hotkey to toggle visibility (default: Ctrl+Shift+H) via `pynput`.
- Monitors:
  - CPU usage (%) and CPU temperature (if available via `psutil`).
  - RAM usage (%) and the top memory-consuming process.
  - NVIDIA GPU usage and temperature (via `nvidia-smi`) when available.
- Configurable via `config.yaml` in the project root.

## Installation

1. Create a Python virtual environment and activate it:

```bash
python3 -m venv venv
source venv/bin/activate
```

2. Install dependencies:

```bash
pip install --upgrade pip
pip install PyQt6 PyYAML psutil pynput
```

3. Run the HUD:

```bash
python3 src/main.py
```

## Configuration

The application reads `config.yaml` from the project root. If it doesn't exist, a default will be created for you. You can customize window size, colors, font, monitoring options and the hotkey.

Example `config.yaml` structure (auto-generated defaults):

```yaml
window:
  width: 650
  height: 25
  position_x: 15
  position_y: 45
colors:
  value: "#FFFFFF"
  label: "rgba(255,255,255,0.55)"
font:
  family: ["JetBrains Mono", "Fira Code", "Ubuntu Mono", "Monospace"]
  size: 9
monitoring:
  show_cpu_temp: true
  show_gpu: true
  gpu_type: "nvidia"
hotkey: "<ctrl>+<shift>+h"
```

## Notes

- GPU monitoring requires `nvidia-smi` and an NVIDIA driver.
- Hotkey support is optional; install `pynput` to enable it.

## License

MIT
