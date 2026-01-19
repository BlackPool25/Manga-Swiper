"""
Input Controller Module
Keyboard input using ydotool (Wayland) with auto-start daemon support.
"""

import os
import subprocess
import shutil
import time
from typing import Optional


class SetupError(Exception):
    """Raised when input backend setup fails."""
    pass


class InputController:
    """
    Keyboard input controller with ydotool and pynput support.
    Auto-starts ydotoold daemon if not running.
    """
    
    KEY_MAPPING = {
        "left": "left", "right": "right", "up": "up", "down": "down",
        "enter": "enter", "return": "enter", "space": "space",
        "tab": "tab", "escape": "escape", "esc": "escape",
        "backspace": "backspace", "delete": "delete",
        "home": "home", "end": "end",
        "pageup": "pageup", "page_up": "pageup",
        "pagedown": "pagedown", "page_down": "pagedown",
    }
    
    def __init__(self):
        """Initialize the input controller."""
        self._session_type = os.environ.get("XDG_SESSION_TYPE", "x11").lower()
        self._ydotool_path = shutil.which("ydotool")
        self._ydotoold_path = shutil.which("ydotoold")
        self._use_ydotool = False
        self._pynput_keyboard = None
        self._pynput_Key = None
        self._daemon_process = None
        
        socket_path = os.environ.get("YDOTOOL_SOCKET", "/tmp/.ydotool_socket")
        
        # Try to use ydotool
        if self._ydotool_path:
            # Check if daemon is running (socket exists or process running)
            if os.path.exists(socket_path) or self._check_ydotoold():
                self._use_ydotool = True
                print("Using ydotool for keyboard input")
            elif self._ydotoold_path:
                # Try to auto-start the daemon
                if self._start_ydotoold():
                    self._use_ydotool = True
                    print("Using ydotool for keyboard input (auto-started daemon)")
        
        # Fall back to pynput if ydotool not available
        if not self._use_ydotool:
            try:
                from pynput.keyboard import Controller, Key
                self._pynput_keyboard = Controller()
                self._pynput_Key = Key
                print("Using pynput for keyboard input")
            except ImportError:
                raise SetupError(
                    "No keyboard backend available.\n"
                    "Install ydotool: sudo apt install ydotool"
                )
            except Exception as e:
                raise SetupError(f"pynput initialization failed: {e}")
    
    def _check_ydotoold(self) -> bool:
        """Check if ydotoold daemon is running."""
        try:
            result = subprocess.run(
                ["pgrep", "-x", "ydotoold"],
                capture_output=True,
                timeout=2
            )
            return result.returncode == 0
        except Exception:
            return False
    
    def _start_ydotoold(self) -> bool:
        """Try to start ydotoold daemon."""
        try:
            print("Starting ydotoold daemon...")
            # Start ydotoold in background
            self._daemon_process = subprocess.Popen(
                [self._ydotoold_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True
            )
            # Wait a moment for it to initialize
            time.sleep(0.5)
            
            # Check if it started
            socket_path = os.environ.get("YDOTOOL_SOCKET", "/tmp/.ydotool_socket")
            if os.path.exists(socket_path) or self._check_ydotoold():
                print("ydotoold daemon started successfully")
                return True
            else:
                print("Warning: ydotoold may not have started properly")
                return False
        except Exception as e:
            print(f"Failed to start ydotoold: {e}")
            return False
    
    def press_key(self, key: str, duration_ms: float = 50.0) -> bool:
        """Press and release a key."""
        key_lower = key.lower().strip()
        
        if self._use_ydotool:
            return self._press_ydotool(key_lower)
        else:
            return self._press_pynput(key_lower, duration_ms)
    
    def _press_ydotool(self, key: str) -> bool:
        """Press key using ydotool."""
        mapped_key = self.KEY_MAPPING.get(key, key)
        
        try:
            cmd = [self._ydotool_path, "key", "--key-delay", "20", mapped_key]
            print(f"DEBUG: ydotool cmd: {' '.join(cmd)}")
            
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode != 0:
                print(f"ydotool failed: {result.stderr}")
                return False
            
            return True
        except Exception as e:
            print(f"ydotool key error: {e}")
            return False
    
    def _press_pynput(self, key: str, duration_ms: float) -> bool:
        """Press key using pynput."""
        try:
            key_map = {
                "left": self._pynput_Key.left,
                "right": self._pynput_Key.right,
                "up": self._pynput_Key.up,
                "down": self._pynput_Key.down,
                "enter": self._pynput_Key.enter,
                "return": self._pynput_Key.enter,
                "space": self._pynput_Key.space,
                "tab": self._pynput_Key.tab,
                "escape": self._pynput_Key.esc,
                "esc": self._pynput_Key.esc,
                "backspace": self._pynput_Key.backspace,
                "delete": self._pynput_Key.delete,
                "home": self._pynput_Key.home,
                "end": self._pynput_Key.end,
                "pageup": self._pynput_Key.page_up,
                "page_up": self._pynput_Key.page_up,
                "pagedown": self._pynput_Key.page_down,
                "page_down": self._pynput_Key.page_down,
            }
            
            key_obj = key_map.get(key, key)
            
            print(f"DEBUG: pynput pressing: {key}")
            self._pynput_keyboard.press(key_obj)
            time.sleep(duration_ms / 1000.0)
            self._pynput_keyboard.release(key_obj)
            
            return True
        except Exception as e:
            print(f"pynput error: {e}")
            return False
    
    def type_text(self, text: str) -> bool:
        """Type a string of text."""
        if self._use_ydotool:
            try:
                result = subprocess.run(
                    [self._ydotool_path, "type", "--key-delay", "8", "--", text],
                    capture_output=True,
                    text=True,
                    timeout=10
                )
                return result.returncode == 0
            except Exception as e:
                print(f"ydotool type error: {e}")
                return False
        else:
            try:
                self._pynput_keyboard.type(text)
                return True
            except Exception as e:
                print(f"pynput type error: {e}")
                return False
    
    def get_backend_info(self) -> str:
        """Get information about the current backend."""
        backend = "ydotool" if self._use_ydotool else "pynput"
        return f"Backend: {backend}, Session: {self._session_type}"


def get_available_keys() -> list:
    """Get list of available key names."""
    return list(InputController.KEY_MAPPING.keys())
