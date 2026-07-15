import sys
import os
import psutil
import yaml
import shutil
import subprocess
from subprocess import TimeoutExpired
from PyQt6.QtWidgets import QApplication, QMainWindow, QLabel, QHBoxLayout, QWidget, QGraphicsDropShadowEffect
from PyQt6.QtCore import Qt, QTimer, QObject, pyqtSignal
from PyQt6.QtGui import QFont, QColor

# Optional global hotkey support using pynput
try:
    from pynput.keyboard import GlobalHotKeys
    PYNPUT_AVAILABLE = True
except ImportError:
    GlobalHotKeys = None
    PYNPUT_AVAILABLE = False
    print('pynput not installed; run `pip install pynput` to enable global hotkeys')

class KiloHUD(QMainWindow):
    def __init__(self):
        super().__init__()

        self.config = self.load_config()
        # Ultra-minimal horizontal bar: fixed small height, wider width
        win_cfg = self.config.get('window', {})
        width = int(win_cfg.get('width', 650))
        height = int(win_cfg.get('height', 25))
        self.setFixedSize(width, height)

        # Position top-left with offsets suitable for XFCE top bar
        try:
            screen_geo = QApplication.primaryScreen().geometry()
            x = screen_geo.x() + 15
            y = screen_geo.y() + 45
            self.setGeometry(x, y, width, height)
        except Exception:
            self.setGeometry(15, 45, width, height)

        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint |
            Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        # Central widget: fully transparent
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.layout = QHBoxLayout(self.central_widget)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(10)
        self.central_widget.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.central_widget.setStyleSheet('background: transparent;')

        # Font selection (prefer modern monospace)
        font_cfg = self.config.get('font', {})
        pref_families = font_cfg.get('family') if isinstance(font_cfg.get('family'), list) else [font_cfg.get('family')]
        chosen_family = None
        for fam in pref_families:
            if fam:
                try:
                    QFont(fam)
                    chosen_family = fam
                    break
                except Exception:
                    continue
        if not chosen_family:
            chosen_family = 'Monospace'

        stats_size = 9
        stats_font = QFont(chosen_family, stats_size)

        # Single-line label
        self.lbl_stats = QLabel("")
        self.lbl_stats.setFont(stats_font)
        self.lbl_stats.setTextFormat(Qt.TextFormat.PlainText)
        text_color = self.config.get('colors', {}).get('value', '#FFFFFF')
        self.lbl_stats.setStyleSheet(f"color: {text_color};")
        self.lbl_stats.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.layout.addWidget(self.lbl_stats)

        # Drop shadow for legibility
        try:
            shadow = QGraphicsDropShadowEffect()
            shadow.setBlurRadius(2)
            shadow.setColor(QColor(0, 0, 0, 255))
            shadow.setOffset(1, 1)
            self.lbl_stats.setGraphicsEffect(shadow)
        except Exception:
            pass

        # Cached measurements
        self.last_cpu = None
        self.last_ram = None
        self.last_stats_text = None

        # GPU availability
        monitoring = self.config.get('monitoring', {})
        self.gpu_type = monitoring.get('gpu_type', 'none')
        self.gpu_enabled = bool(monitoring.get('show_gpu', False)) and self.gpu_type == 'nvidia' and shutil.which('nvidia-smi') is not None

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_stats)
        self.timer.start(1000)

        # Setup global hotkey listener if pynput is available
        self.hotkey_listener = None
        self.hotkey_bridge = None
        if PYNPUT_AVAILABLE and GlobalHotKeys is not None:
            try:
                class HotkeyBridge(QObject):
                    toggle_signal = pyqtSignal()

                self.hotkey_bridge = HotkeyBridge()
                self.hotkey_bridge.toggle_signal.connect(self.toggle_visibility)

                hotkey_str = self.config.get('hotkey', '<ctrl>+<shift>+h')
                self.hotkey_listener = GlobalHotKeys({hotkey_str: self.hotkey_bridge.toggle_signal.emit})
                self.hotkey_listener.start()
            except Exception:
                self.hotkey_listener = None
                self.hotkey_bridge = None

    def load_config(self):
        config_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config.yaml')
        defaults = {
            'window': {'width': 650, 'height': 25, 'position_x': 15, 'position_y': 45},
            'colors': {
                'background': 'rgba(15, 15, 15, 0.7)',
                'border': 'rgba(255, 255, 255, 0.08)',
                'title': '#00E1D9',
                'label': 'rgba(255,255,255,0.55)',
                'value': '#FFFFFF'
            },
            'font': {'family': ['JetBrains Mono', 'Fira Code', 'Ubuntu Mono', 'Monospace'], 'size': 11},
            'monitoring': {'show_cpu_temp': True, 'show_gpu': True, 'gpu_type': 'nvidia'},
            'hotkey': '<ctrl>+<shift>+h'
        }

        # Create the config file with defaults if it doesn't exist (include YAML header)
        if not os.path.exists(config_path):
            with open(config_path, 'w') as f:
                f.write('---\n')
                yaml.safe_dump(defaults, f, sort_keys=False)
            return defaults

        # Load existing config and merge with defaults to tolerate partial files
        with open(config_path, 'r') as f:
            data = yaml.safe_load(f) or {}

        merged = {}
        for key, val in defaults.items():
            if key in data and isinstance(data[key], dict):
                merged[key] = {**val, **data[key]}
            else:
                merged[key] = data.get(key, val)

        # Ensure monitoring key exists
        if 'monitoring' not in merged or not isinstance(merged['monitoring'], dict):
            merged['monitoring'] = defaults['monitoring']

        # Ensure numeric types for width/height/size
        try:
            merged['window']['width'] = int(merged['window']['width'])
            merged['window']['height'] = int(merged['window']['height'])
            merged['window']['position_x'] = int(merged['window']['position_x'])
            merged['window']['position_y'] = int(merged['window']['position_y'])
            merged['font']['size'] = int(merged['font']['size'])
            # Normalize monitoring values
            merged['monitoring']['show_cpu_temp'] = bool(merged['monitoring'].get('show_cpu_temp', True))
            merged['monitoring']['show_gpu'] = bool(merged['monitoring'].get('show_gpu', True))
            merged['monitoring']['gpu_type'] = str(merged['monitoring'].get('gpu_type', 'nvidia'))
        except Exception:
            # Fall back to defaults on any conversion error
            merged = defaults

        return merged

    def _get_cpu_temp(self):
        """Attempt to read CPU temperature from common Linux sensor keys."""
        try:
            temps = psutil.sensors_temperatures()
            if not temps:
                return 'N/A'

            # Common sensor keys on Linux
            candidates = ['coretemp', 'cpu_thermal', 'k10temp']
            for key in candidates:
                if key in temps and temps[key]:
                    # pick first sensor entry with a valid current value
                    for entry in temps[key]:
                        if hasattr(entry, 'current') and entry.current is not None:
                            return round(entry.current)

            # Fallback: find any sensor with 'cpu' or 'core' in its label
            for key, entries in temps.items():
                if 'cpu' in key.lower() or 'core' in key.lower():
                    for entry in entries:
                        if hasattr(entry, 'current') and entry.current is not None:
                            return round(entry.current)

            # If nothing found, return N/A
            return 'N/A'
        except Exception:
            return 'N/A'

    def _get_nvidia_gpu(self):
        """Query nvidia-smi for utilization and temperature for the first GPU.
        Returns (util_percent, temp_c) or (None, None) on failure.
        """
        try:
            cmd = ['nvidia-smi', '--query-gpu=utilization.gpu,temperature.gpu', '--format=csv,noheader,nounits']
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=0.4)
            out = proc.stdout.strip()
            if not out:
                return (None, None)

            # take first line, values separated by comma
            first = out.splitlines()[0]
            parts = [p.strip() for p in first.split(',')]
            if len(parts) >= 2:
                try:
                    util = float(parts[0])
                except Exception:
                    util = None
                try:
                    temp = float(parts[1])
                except Exception:
                    temp = None
                return (util, temp)

            return (None, None)
        except TimeoutExpired:
            return (None, None)
        except FileNotFoundError:
            return (None, None)
        except Exception:
            return (None, None)

    def _get_top_memory_process(self):
        """Return (name, mb) of the top RAM-consuming process excluding this python process, or (None, None)."""
        try:
            me = os.getpid()
            top_name = None
            top_rss = 0
            for proc in psutil.process_iter(['pid', 'name', 'memory_info']):
                try:
                    info = proc.info
                    pid = info.get('pid')
                    name = (info.get('name') or '').strip()
                    if not name:
                        continue
                    if pid == me:
                        continue
                    lname = name.lower()
                    if 'python' in lname:
                        continue
                    mem = info.get('memory_info')
                    if mem is None:
                        continue
                    rss = getattr(mem, 'rss', 0)
                    if rss > top_rss:
                        top_rss = rss
                        top_name = name
                except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                    continue

            if top_name and top_rss > 0:
                mb = int(top_rss / (1024 * 1024))
                return (top_name, mb)
            return (None, None)
        except Exception:
            return (None, None)

    def update_stats(self):
        try:
            cpu = psutil.cpu_percent(interval=None)
        except Exception:
            cpu = None

        try:
            vmem = psutil.virtual_memory()
            ram_pct = vmem.percent
            ram_used_gb = vmem.used / (1024 ** 3)
        except Exception:
            ram_pct = None
            ram_used_gb = None

        # CPU temperature
        cpu_temp = self._get_cpu_temp() if self.config.get('monitoring', {}).get('show_cpu_temp') else None

        # GPU info (util, temp)
        gpu_util = None
        gpu_temp = None
        if self.gpu_enabled:
            gpu_util, gpu_temp = self._get_nvidia_gpu()

        # Build a single-line plain-text status bar string
        def fmt_temp(t):
            return f"{t}°C" if t not in (None, 'N/A') else 'N/A'

        title = "KiloHUD"

        # CPU
        if cpu is not None:
            cpu_part = f"CPU: {int(cpu)}%"
            if self.config.get('monitoring', {}).get('show_cpu_temp'):
                cpu_part = f"CPU: {int(cpu)}% · {fmt_temp(cpu_temp)}"
        else:
            cpu_part = "CPU: N/A"

        # RAM
        if ram_pct is not None:
            ram_used = f"{ram_used_gb:.1f}MB" if ram_used_gb is not None else ''
            # show percent and (approx MB)
            ram_part = f"RAM: {int(ram_pct)}%"
            if ram_used:
                ram_part = f"RAM: {int(ram_pct)}% · {ram_used}"
        else:
            ram_part = "RAM: N/A"

        # GPU - only include if enabled and data available
        gpu_part = None
        if self.config.get('monitoring', {}).get('show_gpu') and self.gpu_enabled:
            if gpu_util is not None:
                gpu_part = f"GPU: {int(gpu_util)}% · {fmt_temp(gpu_temp)}"

        # Top memory process
        top_name, top_mb = self._get_top_memory_process()
        top_part = None
        if top_name:
            try:
                display_name = top_name.split('.')[0].lower()
            except Exception:
                display_name = top_name
            top_part = f"Top: {display_name} ({top_mb}MB)"

        # Assemble parts, omitting None sections
        parts = [cpu_part, ram_part]
        if gpu_part:
            parts.append(gpu_part)
        if top_part:
            parts.append(top_part)

        final_text = f"{title}  |  " + "  |  ".join(parts)

        # Only update if changed
        if final_text != self.last_stats_text:
            self.lbl_stats.setText(final_text)
            self.last_stats_text = final_text
            self.last_cpu = cpu
            self.last_ram = ram_pct

    def toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def closeEvent(self, event):
        # Stop hotkey listener cleanly if running
        try:
            if getattr(self, 'hotkey_listener', None):
                try:
                    self.hotkey_listener.stop()
                except Exception:
                    pass
        except Exception:
            pass
        super().closeEvent(event)

if __name__ == "__main__":
    app = QApplication(sys.argv)
    hud = KiloHUD()
    hud.show()
    sys.exit(app.exec())
