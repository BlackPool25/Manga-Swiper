#!/usr/bin/env bash
# Installs the uinput rule + input group, then live-tests with F24.
set -e
RULE='KERNEL=="uinput", GROUP="input", MODE="0660", TAG+="uaccess"'
echo "$RULE" | sudo tee /etc/udev/rules.d/99-reader-remote.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo groupadd -f input
sudo usermod -aG input "$USER"
echo "modprobe uinput" | sudo tee /etc/modules-load.d/reader-remote.conf
echo "Log out and back in for the input group, then re-run: DynTest F24"
echo "Quick test (may fail until re-login):"
python3 - <<'EOF'
try:
    import sys
    sys.path.insert(0, ".")
    from src.evdev_output import EvdevOutput
    out = EvdevOutput()
    out.emit(["f24"])
    out.close()
    print("F24 emitted OK — uinput path works")
except Exception as e:
    print(f"not yet: {e}")
EOF
