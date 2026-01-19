#!/usr/bin/env python3
"""
Gesture Recognition - Configuration UI
Tkinter-based interface for configuring gestures and macros.
"""

import tkinter as tk
from tkinter import ttk, messagebox
import json
from pathlib import Path
import threading
import cv2
from PIL import Image, ImageTk
import sys

# Add parent to path for imports
sys.path.insert(0, str(Path(__file__).parent))

from src.hand_detector import HandDetector
from src.gesture_classifier import GestureClassifier, GestureType
from src.state_machine import GestureStateMachine
from src.input_controller import InputController, SetupError, get_available_keys
from src.macro_manager import MacroManager
from src.visualizer import Visualizer


class SettingsPanel(ttk.Frame):
    """Settings configuration panel."""
    
    def __init__(self, parent, config_path: Path):
        super().__init__(parent)
        self.config_path = config_path
        self.settings = self._load_settings()
        
        self._create_widgets()
    
    def _load_settings(self) -> dict:
        if self.config_path.exists():
            with open(self.config_path, 'r') as f:
                return json.load(f)
        return {}
    
    def _save_settings(self):
        with open(self.config_path, 'w') as f:
            json.dump(self.settings, f, indent=2)
        messagebox.showinfo("Saved", "Settings saved successfully!")
    
    def _create_widgets(self):
        # Camera settings
        camera_frame = ttk.LabelFrame(self, text="Camera", padding=10)
        camera_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(camera_frame, text="Device ID:").grid(row=0, column=0, sticky="w")
        self.camera_id_var = tk.IntVar(value=self.settings.get("camera", {}).get("device_id", 0))
        camera_spin = ttk.Spinbox(camera_frame, from_=0, to=10, textvariable=self.camera_id_var, width=5)
        camera_spin.grid(row=0, column=1, padx=5)
        
        ttk.Label(camera_frame, text="Resolution:").grid(row=1, column=0, sticky="w")
        self.width_var = tk.IntVar(value=self.settings.get("camera", {}).get("width", 640))
        self.height_var = tk.IntVar(value=self.settings.get("camera", {}).get("height", 480))
        res_frame = ttk.Frame(camera_frame)
        res_frame.grid(row=1, column=1, columnspan=2)
        ttk.Entry(res_frame, textvariable=self.width_var, width=6).pack(side="left")
        ttk.Label(res_frame, text="x").pack(side="left")
        ttk.Entry(res_frame, textvariable=self.height_var, width=6).pack(side="left")
        
        # Detection settings
        detect_frame = ttk.LabelFrame(self, text="Detection", padding=10)
        detect_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(detect_frame, text="Detection Confidence:").grid(row=0, column=0, sticky="w")
        self.detect_conf_var = tk.DoubleVar(value=self.settings.get("detection", {}).get("min_detection_confidence", 0.7))
        detect_scale = ttk.Scale(detect_frame, from_=0.1, to=1.0, variable=self.detect_conf_var, orient="horizontal")
        detect_scale.grid(row=0, column=1, sticky="we", padx=5)
        ttk.Label(detect_frame, textvariable=self.detect_conf_var).grid(row=0, column=2)
        
        ttk.Label(detect_frame, text="Tracking Confidence:").grid(row=1, column=0, sticky="w")
        self.track_conf_var = tk.DoubleVar(value=self.settings.get("detection", {}).get("min_tracking_confidence", 0.5))
        track_scale = ttk.Scale(detect_frame, from_=0.1, to=1.0, variable=self.track_conf_var, orient="horizontal")
        track_scale.grid(row=1, column=1, sticky="we", padx=5)
        
        # Gesture settings
        gesture_frame = ttk.LabelFrame(self, text="Gesture", padding=10)
        gesture_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(gesture_frame, text="Swipe Threshold (%):").grid(row=0, column=0, sticky="w")
        self.swipe_var = tk.IntVar(value=self.settings.get("gesture", {}).get("swipe_threshold_percent", 15))
        swipe_scale = ttk.Scale(gesture_frame, from_=5, to=50, variable=self.swipe_var, orient="horizontal")
        swipe_scale.grid(row=0, column=1, sticky="we", padx=5)
        ttk.Label(gesture_frame, textvariable=self.swipe_var).grid(row=0, column=2)
        
        ttk.Label(gesture_frame, text="Cooldown (ms):").grid(row=1, column=0, sticky="w")
        self.cooldown_var = tk.IntVar(value=self.settings.get("state_machine", {}).get("cooldown_ms", 500))
        cooldown_spin = ttk.Spinbox(gesture_frame, from_=100, to=2000, increment=100, 
                                     textvariable=self.cooldown_var, width=8)
        cooldown_spin.grid(row=1, column=1, padx=5, sticky="w")
        
        # Save button
        save_btn = ttk.Button(self, text="Save Settings", command=self._on_save)
        save_btn.pack(pady=20)
    
    def _on_save(self):
        self.settings = {
            "camera": {
                "device_id": self.camera_id_var.get(),
                "width": self.width_var.get(),
                "height": self.height_var.get()
            },
            "detection": {
                "min_detection_confidence": round(self.detect_conf_var.get(), 2),
                "min_tracking_confidence": round(self.track_conf_var.get(), 2),
                "max_num_hands": 1
            },
            "gesture": {
                "swipe_threshold_percent": self.swipe_var.get(),
                "min_tracking_frames": 3
            },
            "state_machine": {
                "cooldown_ms": self.cooldown_var.get()
            },
            "debug": {
                "show_landmarks": True,
                "show_gesture_state": True,
                "show_fps": True
            }
        }
        self._save_settings()


class MacroEditorPanel(ttk.Frame):
    """Macro editor panel."""
    
    def __init__(self, parent, macro_manager: MacroManager):
        super().__init__(parent)
        self.macro_manager = macro_manager
        
        self._create_widgets()
        self._refresh_list()
    
    def _create_widgets(self):
        # Macro list
        list_frame = ttk.Frame(self)
        list_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        columns = ("name", "gesture", "action", "enabled")
        self.tree = ttk.Treeview(list_frame, columns=columns, show="headings", height=8)
        self.tree.heading("name", text="Name")
        self.tree.heading("gesture", text="Gesture")
        self.tree.heading("action", text="Action")
        self.tree.heading("enabled", text="Enabled")
        
        self.tree.column("name", width=120)
        self.tree.column("gesture", width=120)
        self.tree.column("action", width=100)
        self.tree.column("enabled", width=60)
        
        scrollbar = ttk.Scrollbar(list_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scrollbar.set)
        
        self.tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Button(btn_frame, text="Add Macro", command=self._on_add).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="Edit", command=self._on_edit).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="Delete", command=self._on_delete).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="Toggle", command=self._on_toggle).pack(side="left", padx=2)
        ttk.Button(btn_frame, text="Save", command=self._on_save).pack(side="right", padx=2)
    
    def _refresh_list(self):
        for item in self.tree.get_children():
            self.tree.delete(item)
        
        for macro in self.macro_manager.macros:
            self.tree.insert("", "end", iid=macro.id, values=(
                macro.name,
                macro.gesture.value,
                macro.action.value,
                "✓" if macro.enabled else "✗"
            ))
    
    def _on_add(self):
        dialog = MacroDialog(self, "Add Macro")
        self.wait_window(dialog)
        
        if dialog.result:
            self.macro_manager.add_macro(**dialog.result)
            self._refresh_list()
    
    def _on_edit(self):
        selected = self.tree.selection()
        if not selected:
            messagebox.showwarning("Select", "Please select a macro to edit")
            return
        
        macro_id = selected[0]
        macro = next((m for m in self.macro_manager.macros if m.id == macro_id), None)
        if macro:
            dialog = MacroDialog(self, "Edit Macro", macro)
            self.wait_window(dialog)
            
            if dialog.result:
                self.macro_manager.update_macro(
                    macro_id,
                    name=dialog.result["name"],
                    gesture=dialog.result["gesture"],
                    action=dialog.result["action"],
                    fingers=dialog.result.get("fingers", [])
                )
                self._refresh_list()
    
    def _on_delete(self):
        selected = self.tree.selection()
        if not selected:
            return
        
        if messagebox.askyesno("Confirm", "Delete selected macro?"):
            self.macro_manager.remove_macro(selected[0])
            self._refresh_list()
    
    def _on_toggle(self):
        selected = self.tree.selection()
        if not selected:
            return
        
        macro_id = selected[0]
        macro = next((m for m in self.macro_manager.macros if m.id == macro_id), None)
        if macro:
            macro.enabled = not macro.enabled
            self._refresh_list()
    
    def _on_save(self):
        self.macro_manager.save()
        messagebox.showinfo("Saved", "Macros saved successfully!")


class MacroDialog(tk.Toplevel):
    """Dialog for adding/editing macros."""
    
    def __init__(self, parent, title, macro=None):
        super().__init__(parent)
        self.title(title)
        self.result = None
        self.macro = macro
        
        self._create_widgets()
        
        self.transient(parent)
        self.grab_set()
    
    def _create_widgets(self):
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        
        # Name
        ttk.Label(frame, text="Name:").grid(row=0, column=0, sticky="w")
        self.name_var = tk.StringVar(value=self.macro.name if self.macro else "")
        ttk.Entry(frame, textvariable=self.name_var, width=25).grid(row=0, column=1, pady=2)
        
        # Gesture
        ttk.Label(frame, text="Gesture:").grid(row=1, column=0, sticky="w")
        self.gesture_var = tk.StringVar(value=self.macro.gesture.value if self.macro else "SWIPE_LEFT")
        gestures = [g.value for g in GestureType if g != GestureType.NONE]
        gesture_combo = ttk.Combobox(frame, textvariable=self.gesture_var, values=gestures, state="readonly")
        gesture_combo.grid(row=1, column=1, pady=2)
        
        # Action
        ttk.Label(frame, text="Key:").grid(row=2, column=0, sticky="w")
        self.action_var = tk.StringVar(value=self.macro.action.value if self.macro else "right")
        keys = get_available_keys()
        action_combo = ttk.Combobox(frame, textvariable=self.action_var, values=keys, state="readonly")
        action_combo.grid(row=2, column=1, pady=2)
        
        # Fingers
        ttk.Label(frame, text="Required Fingers:").grid(row=3, column=0, sticky="w")
        self.finger_vars = {
            "Index": tk.BooleanVar(value=8 in (self.macro.fingers if self.macro else [8, 12])),
            "Middle": tk.BooleanVar(value=12 in (self.macro.fingers if self.macro else [8, 12]))
        }
        finger_frame = ttk.Frame(frame)
        finger_frame.grid(row=3, column=1, sticky="w")
        for name, var in self.finger_vars.items():
            ttk.Checkbutton(finger_frame, text=name, variable=var).pack(side="left")
        
        # Buttons
        btn_frame = ttk.Frame(frame)
        btn_frame.grid(row=4, column=0, columnspan=2, pady=10)
        ttk.Button(btn_frame, text="OK", command=self._on_ok).pack(side="left", padx=5)
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(side="left", padx=5)
    
    def _on_ok(self):
        from src.macro_manager import MacroAction
        
        fingers = []
        if self.finger_vars["Index"].get():
            fingers.append(8)
        if self.finger_vars["Middle"].get():
            fingers.append(12)
        
        self.result = {
            "name": self.name_var.get(),
            "gesture": GestureType(self.gesture_var.get()),
            "action_type": "key",
            "action_value": self.action_var.get(),
            "fingers": fingers
        }
        
        # For update, we need different format
        if self.macro:
            self.result = {
                "name": self.name_var.get(),
                "gesture": GestureType(self.gesture_var.get()),
                "action": MacroAction(type="key", value=self.action_var.get()),
                "fingers": fingers
            }
        
        self.destroy()


class TestPanel(ttk.Frame):
    """Live testing panel with camera preview."""
    
    def __init__(self, parent, config_path: Path, macro_manager: MacroManager):
        super().__init__(parent)
        self.config_path = config_path
        self.macro_manager = macro_manager
        self.running = False
        self.cap = None
        
        self._create_widgets()
    
    def _load_settings(self) -> dict:
        if self.config_path.exists():
            with open(self.config_path, 'r') as f:
                return json.load(f)
        return {}
    
    def _create_widgets(self):
        # Video display
        self.video_label = ttk.Label(self)
        self.video_label.pack(pady=10)
        
        # Status
        self.status_var = tk.StringVar(value="Click 'Start' to begin testing")
        ttk.Label(self, textvariable=self.status_var, font=("", 12)).pack()
        
        # Controls
        btn_frame = ttk.Frame(self)
        btn_frame.pack(pady=10)
        
        self.start_btn = ttk.Button(btn_frame, text="Start", command=self._toggle_capture)
        self.start_btn.pack(side="left", padx=5)
        
        ttk.Button(btn_frame, text="Test Key", command=self._test_key).pack(side="left", padx=5)
    
    def _toggle_capture(self):
        if self.running:
            self._stop_capture()
        else:
            self._start_capture()
    
    def _start_capture(self):
        settings = self._load_settings()
        camera_id = settings.get("camera", {}).get("device_id", 0)
        
        self.cap = cv2.VideoCapture(camera_id)
        if not self.cap.isOpened():
            self.status_var.set(f"❌ Failed to open camera {camera_id}")
            return
        
        self.running = True
        self.start_btn.config(text="Stop")
        self.status_var.set("Running... Make gestures to test")
        
        # Initialize components
        detect_conf = settings.get("detection", {}).get("min_detection_confidence", 0.7)
        track_conf = settings.get("detection", {}).get("min_tracking_confidence", 0.5)
        swipe_threshold = settings.get("gesture", {}).get("swipe_threshold_percent", 15)
        cooldown_ms = settings.get("state_machine", {}).get("cooldown_ms", 500)
        
        self.detector = HandDetector(detect_conf, track_conf)
        self.classifier = GestureClassifier(swipe_threshold)
        self.state_machine = GestureStateMachine(cooldown_ms)
        self.visualizer = Visualizer()
        
        try:
            self.input_controller = InputController()
        except SetupError as e:
            self.status_var.set(f"⚠️ Input: {e}")
            self.input_controller = None
        
        def on_trigger(gesture):
            macro = self.macro_manager.match_gesture(
                gesture,
                self.classifier._last_extended_fingers
            )
            if macro and self.input_controller:
                self.status_var.set(f"🎯 {macro.name}: {gesture.value}")
                self.input_controller.press_key(macro.action.value)
        
        self.state_machine.set_trigger_callback(on_trigger)
        
        self._update_frame()
    
    def _stop_capture(self):
        self.running = False
        self.start_btn.config(text="Start")
        self.status_var.set("Stopped")
        
        if self.cap:
            self.cap.release()
            self.cap = None
        
        if hasattr(self, 'detector'):
            self.detector.close()
    
    def _update_frame(self):
        if not self.running:
            return
        
        ret, frame = self.cap.read()
        if ret:
            frame = cv2.flip(frame, 1)
            
            # Process
            hand_data = self.detector.detect(cv2.flip(frame, 1))
            
            required = None
            for macro in self.macro_manager.get_enabled_macros():
                if macro.fingers:
                    required = macro.fingers
                    break
            
            gesture_result = self.classifier.classify(hand_data, required)
            state_info = self.state_machine.update(gesture_result)
            
            # Visualize
            frame = self.visualizer.draw(frame, hand_data, gesture_result, state_info)
            
            # Convert for Tkinter
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            img = Image.fromarray(frame_rgb)
            img = img.resize((480, 360))
            imgtk = ImageTk.PhotoImage(image=img)
            
            self.video_label.imgtk = imgtk
            self.video_label.configure(image=imgtk)
        
        self.after(30, self._update_frame)
    
    def _test_key(self):
        try:
            controller = InputController()
            controller.press_key("right")
            self.status_var.set("✓ Pressed 'right' key")
        except Exception as e:
            self.status_var.set(f"❌ Input error: {e}")


class ConfigApp(tk.Tk):
    """Main configuration application."""
    
    def __init__(self):
        super().__init__()
        
        self.title("Gesture Recognition Config")
        self.geometry("600x500")
        
        # Config paths
        self.config_dir = Path(__file__).parent / "config"
        self.settings_path = self.config_dir / "settings.json"
        self.macros_path = self.config_dir / "macros.json"
        
        # Initialize macro manager
        self.macro_manager = MacroManager(self.macros_path)
        
        self._create_widgets()
    
    def _create_widgets(self):
        # Notebook for tabs
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=10, pady=10)
        
        # Settings tab
        settings_panel = SettingsPanel(notebook, self.settings_path)
        notebook.add(settings_panel, text="Settings")
        
        # Macros tab
        macro_panel = MacroEditorPanel(notebook, self.macro_manager)
        notebook.add(macro_panel, text="Macros")
        
        # Test tab
        self.test_panel = TestPanel(notebook, self.settings_path, self.macro_manager)
        notebook.add(self.test_panel, text="Test")
        
        # Status bar
        status_frame = ttk.Frame(self)
        status_frame.pack(fill="x", padx=10, pady=5)
        
        try:
            controller = InputController()
            status = f"✓ {controller.get_backend_info()}"
        except SetupError as e:
            status = f"⚠️ {str(e)[:50]}..."
        
        ttk.Label(status_frame, text=status).pack(side="left")
        
        # Run button
        ttk.Button(status_frame, text="Run Headless", 
                  command=self._run_headless).pack(side="right")
    
    def _run_headless(self):
        import subprocess
        subprocess.Popen([sys.executable, "main.py"])
        messagebox.showinfo("Started", "Gesture recognition started in headless mode")
    
    def destroy(self):
        if hasattr(self, 'test_panel'):
            self.test_panel._stop_capture()
        super().destroy()


def main():
    app = ConfigApp()
    app.mainloop()


if __name__ == "__main__":
    main()
