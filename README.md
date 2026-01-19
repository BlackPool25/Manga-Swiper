# Gesture-Based Manga Reader Navigation

Control your manga reader with hand gestures! No keyboard needed.

## Features

- 🖐️ **Two-finger swipe** for page navigation (left/right)
- ⚙️ **Configuration GUI** to customize gestures and actions
- 🎯 **Low latency** (<200ms response time)
- 🐧 **Ubuntu 24.04** with X11 and Wayland support

## Quick Start

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# For Wayland users (Ubuntu 24.04 default)
sudo apt install ydotool
sudo systemctl enable --now ydotool

# Launch configuration UI
python config_ui.py

# Or run headless (after configuring)
python main.py
```

## Default Gestures

| Gesture | Action | Description |
|---------|--------|-------------|
| Two-finger swipe left | Right Arrow | Next page |
| Two-finger swipe right | Left Arrow | Previous page |

## Configuration

Run `python config_ui.py` to open the settings interface:

- **Settings Tab**: Camera selection, detection sensitivity
- **Macro Editor**: Add/edit gesture-to-action mappings
- **Test Tab**: Live preview with gesture detection

## Requirements

- Python 3.10+
- USB Webcam (tested with Logitech)
- Ubuntu 24.04 (X11 or Wayland)

## Project Structure

```
├── src/                    # Core modules
├── ui/                     # Tkinter GUI
├── config/                 # Settings and macros
├── tests/                  # Validation scripts
├── main.py                 # Headless mode
└── config_ui.py            # Configuration GUI
```

## License

MIT License
