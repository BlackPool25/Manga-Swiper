"""Reader Remote — GTK4/Libadwaita control window (M2).

Engine state comes from ~/.local/share/manga-swiper/state.json written
by main.py (landmark skeletons only, never video). Includes first-run
setup wizard, PiP skeleton overlay, toasts, undo button and autostart.
Run with the system Python (PyGObject): python3 ui/reader_remote.py
"""
from __future__ import annotations
import math
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evdev_output import EvdevOutput                      # noqa: E402
from src.focus import active_window                           # noqa: E402
from src.profiles import (get_profile, inverse_keys, keys_for,  # noqa: E402
                          reader_names)
from src.settings import (load_settings, read_state, save_settings)  # noqa: E402

EDGES = [(0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
         (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15),
         (15, 16), (13, 17), (17, 18), (18, 19), (19, 20), (0, 17)]
FINGER_TIPS = {4, 8, 12, 16, 20}
KEY_MODE_LABELS = ["Hybrid F13–F16 (Recommended)", "Native reader defaults"]
KEY_MODES = ["hybrid", "native"]


def engine_python() -> str:
    venv = ROOT / ".venv" / "bin" / "python"
    return str(venv) if venv.exists() else sys.executable


def write_autostart_unit() -> Path:
    unit = Path.home() / ".config" / "systemd" / "user" / "reader-remote.service"
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(
        "[Unit]\nDescription=Hands-free reader remote\n"
        "PartOf=graphical-session.target\nAfter=graphical-session.target\n"
        "[Service]\n"
        f"ExecStart={engine_python()} {ROOT / 'main.py'}\n"
        "Restart=always\nRestartSec=2\nStartLimitIntervalSec=60\n"
        "StartLimitBurst=3\nNoNewPrivileges=true\n"
        "[Install]\nWantedBy=default.target\n")
    return unit


def _send_keys(keys: list[str]):
    out = EvdevOutput()
    try:
        out.emit(keys)
    finally:
        out.close()


def _rounded_rect(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def main():
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Adw, GLib, Gtk

    settings = load_settings()
    app = Adw.Application(application_id="org.mangaswiper.Remote")

    class PiPWindow(Gtk.Window):
        def __init__(self, get_state):
            super().__init__(title="Reader Remote")
            self.get_state = get_state
            self.set_decorated(False)
            self.set_default_size(230, 270)
            self.set_resizable(False)
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            head.set_margin_top(8)
            head.set_margin_bottom(2)
            head.set_margin_start(10)
            head.set_margin_end(6)
            title = Gtk.Label(label="Reader Remote", xalign=0, hexpand=True)
            title.add_css_class("heading")
            close = Gtk.Button(label="×")
            close.add_css_class("flat")
            close.connect("clicked", lambda *_: self.hide())
            head.append(title)
            head.append(close)
            box.append(head)
            self.area = Gtk.DrawingArea()
            self.area.set_content_width(230)
            self.area.set_content_height(232)
            self.area.set_draw_func(self._draw)
            box.append(self.area)
            self.set_child(box)
            self.connect("close-request", self._on_close)
            GLib.timeout_add(100, self._tick)

        def _on_close(self, *_):
            self.hide()
            return True

        def _tick(self):
            if self.get_visible():
                self.area.queue_draw()
            return True

        def _draw(self, area, cr, w, h):
            st = self.get_state()
            cr.set_source_rgba(0.07, 0.07, 0.09, 0.92)
            _rounded_rect(cr, 0, 0, w, h, 0)
            cr.fill()
            lm = st.get("landmarks")
            mode = st.get("mode", "asleep")
            # skeleton region
            if lm and len(lm) >= 21:
                xs = [p[0] for p in lm]
                ys = [p[1] for p in lm]
                x0, x1 = min(xs), max(xs)
                y0, y1 = min(ys), max(ys)
                span = max(x1 - x0, y1 - y0, 0.15)
                cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
                def px(x):
                    return w / 2 + (x - cx) / span * (w * 0.72)
                def py(y):
                    return h * 0.46 + (y - cy) / span * (h * 0.68)
                cr.set_line_width(2.0)
                cr.set_source_rgb(0.35, 0.82, 0.68)
                for a, b in EDGES:
                    cr.move_to(px(lm[a][0]), py(lm[a][1]))
                    cr.line_to(px(lm[b][0]), py(lm[b][1]))
                    cr.stroke()
                for i, p in enumerate(lm):
                    cr.arc(px(p[0]), py(p[1]), 4.0 if i in FINGER_TIPS else 2.6,
                           0, 2 * math.pi)
                    if i in FINGER_TIPS:
                        cr.set_source_rgb(1.0, 0.83, 0.47)
                    else:
                        cr.set_source_rgb(0.75, 0.92, 0.86)
                    cr.fill()
            else:
                cr.set_source_rgb(0.55, 0.55, 0.6)
                cr.select_font_face("Sans")
                cr.set_font_size(13)
                cr.move_to(w / 2 - 28, h * 0.47)
                cr.show_text("no hand")

            # wake arc (top-right ring) using hold progress or idle countdown
            hp = float(st.get("hold_progress", 0.0) or 0.0)
            idle_s = max(1.0, float(st.get("idle_s", 15.0) or 15.0))
            rem = float(st.get("awake_remaining", 0.0) or 0.0)
            if st.get("hold_pose") == "ilove":
                arc = hp
            elif mode == "awake":
                arc = max(0.0, min(1.0, rem / idle_s))
            else:
                arc = 0.0
            ax, ay, r = w - 26, 26, 11
            cr.set_line_width(3.5)
            cr.set_source_rgba(1, 1, 1, 0.16)
            cr.arc(ax, ay, r, 0, 2 * math.pi)
            cr.stroke()
            if arc > 0:
                cr.set_source_rgb(1.0, 0.83, 0.47)
                cr.arc(ax, ay, r, -math.pi / 2, -math.pi / 2 + 2 * math.pi * arc)
                cr.stroke()

            # confidence bar
            conf = max(0.0, min(1.0, float(st.get("confidence", 0.0) or 0.0)))
            bx, by, bw, bh = 14, h - 30, w - 28, 6
            cr.set_source_rgba(1, 1, 1, 0.14)
            _rounded_rect(cr, bx, by, bw, bh, 3)
            cr.fill()
            cr.set_source_rgb(0.35, 0.82, 0.68)
            _rounded_rect(cr, bx, by, max(bh, bw * conf), bh, 3)
            cr.fill()

            label = {"asleep": "asleep — show ILoveYou to wake",
                     "awake": f"awake — {rem:.0f}s",
                     "palm_covered": "palm covered — sleep"}.get(mode, mode)
            cr.set_source_rgb(0.82, 0.82, 0.86)
            cr.set_font_size(11)
            cr.move_to(14, h - 10)
            cr.show_text(label)

    class SetupWizard(Adw.Window):
        def __init__(self, parent, on_done):
            super().__init__(transient_for=parent, modal=True,
                             title="Reader Remote setup")
            self.set_default_size(540, 580)
            self.on_done = on_done
            self.pages = []
            tv = Adw.ToolbarView()
            hb = Adw.HeaderBar()
            tv.add_top_bar(hb)
            self.carousel = Adw.Carousel()
            self.carousel.set_interactive(False)
            self._build_pages()
            tv.set_content(self.carousel)
            bottom = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
            bottom.set_margin_top(8)
            bottom.set_margin_bottom(14)
            bottom.set_margin_start(16)
            bottom.set_margin_end(16)
            self.back_btn = Gtk.Button(label="Back")
            self.back_btn.connect("clicked", lambda *_: self._back())
            self.next_btn = Gtk.Button(label="Next")
            self.next_btn.add_css_class("suggested-action")
            self.next_btn.connect("clicked", lambda *_: self._next())
            try:
                dots = Adw.CarouselIndicatorDots(carousel=self.carousel)
            except Exception:
                dots = Adw.CarouselIndicatorDots()
                dots.set_carousel(self.carousel)
            dots.set_halign(Gtk.Align.CENTER)
            dots.set_valign(Gtk.Align.CENTER)
            dots.set_hexpand(True)
            bottom.append(self.back_btn)
            bottom.append(dots)
            bottom.append(self.next_btn)
            tv.add_bottom_bar(bottom)
            self.set_content(tv)
            self.carousel.connect("notify::position", self._on_pos)
            self._on_pos()

        def _page(self, title, body, control=None):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            box.set_margin_top(28)
            box.set_margin_bottom(20)
            box.set_margin_start(28)
            box.set_margin_end(28)
            box.set_hexpand(True)
            box.set_vexpand(True)
            t = Gtk.Label(label=title, xalign=0, wrap=True)
            t.add_css_class("title-1")
            b = Gtk.Label(label=body, xalign=0, wrap=True)
            b.add_css_class("body")
            b.add_css_class("dim-label")
            box.append(t)
            box.append(b)
            if control is not None:
                box.append(control)
            self.pages.append(box)
            self.carousel.append(box)
            return box

        def _build_pages(self):
            # 1 welcome
            self._page(
                "Hands-free page turning",
                "Reader Remote turns pages when you hold a hand pose in front "
                "of the webcam. Palm = next, fist = previous, 🤟 wakes. "
                "Everything runs offline; only landmarks (never video) are "
                "kept locally, and only if you record eval data.\n\n"
                "This wizard checks the pieces in ~1 minute.")
            # 2 uinput
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            status = Gtk.Label(label="", xalign=0, wrap=True)
            btn = Gtk.Button(label="Send test key (F24)")
            btn.set_halign(Gtk.Align.START)
            def _test_uinput(*_):
                try:
                    _send_keys(["f24"])
                    status.set_text("F24 emitted — uinput works.")
                except Exception as e:
                    status.set_text(f"Not ready: {e}\nRun: sudo "
                                    "./scripts/install-uinput.sh, then re-login.")
            btn.connect("clicked", _test_uinput)
            box.append(btn)
            box.append(status)
            self._page("1. Keyboard output (uinput)",
                       "Reader Remote writes keys through /dev/uinput so it "
                       "works on Wayland. First run installs a udev rule and "
                       "adds you to the input group (one re-login).", box)
            # 3 focus
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            fstatus = Gtk.Label(label="", xalign=0, wrap=True)
            fbtn = Gtk.Button(label="Check active window")
            fbtn.set_halign(Gtk.Align.START)
            def _test_focus(*_):
                info = active_window()
                if info.cls:
                    fstatus.set_text(f"Backend: {info.backend}\nFocused window: "
                                     f"{info.cls} — {info.title}")
                elif info.backend.startswith("gnome:missing"):
                    fstatus.set_text("GNOME needs the 'Focused Window D-Bus' "
                                     "extension (D-Bus). Install it, then check "
                                     "again. Without focus detection, keys are "
                                     "suppressed (fail-closed).")
                else:
                    fstatus.set_text(f"No focused window found ({info.backend}).")
            fbtn.connect("clicked", _test_focus)
            link = Gtk.LinkButton(
                label="Install Focused Window D-Bus (GNOME)",
                uri="https://extensions.gnome.org/extension/5592/focused-window-d-bus/")
            link.set_halign(Gtk.Align.START)
            box.append(fbtn)
            box.append(fstatus)
            box.append(link)
            self._page("2. Focus guard",
                       "Keys are only sent while your reader window is focused. "
                       "On GNOME Wayland this needs a small shell extension; "
                       "KDE works with kdotool; Sway/Hyprland are built in.", box)
            # 4 keys
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            keys_lbl = Gtk.Label(label="", xalign=0, wrap=True)
            keys_lbl.set_selectable(True)
            def _refresh_keys():
                prof = get_profile(settings.get("reader", "kavita"))
                km = keys_for(prof.name, settings.get("key_mode", "hybrid"))
                rows = "\n".join(f"{a}: {'+'.join(k)}" for a, k in km.items())
                keys_lbl.set_text(f"{prof.label} ({settings.get('key_mode')})\n{rows}"
                                  f"\n\n{prof.hint}")
            _refresh_keys()
            box.append(keys_lbl)
            self._page("3. Reader keys",
                       "Hybrid mode sends F13–F16 and avoids stray browser "
                       "shortcuts if another tab is focused. Bind them once in "
                       "your reader (Kavita: Settings → Key Binds).", box)
            # 5 test fire + autostart
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            status2 = Gtk.Label(label="", xalign=0, wrap=True)
            fire = Gtk.Button(label="Send 'next page' key")
            fire.set_halign(Gtk.Align.START)
            def _fire(*_):
                try:
                    keys = keys_for(settings.get("reader", "kavita"),
                                    settings.get("key_mode", "hybrid"))["NEXT"]
                    _send_keys(keys)
                    status2.set_text(f"Sent {'+'.join(keys)}. Did the reader turn?")
                except Exception as e:
                    status2.set_text(f"Key blocked ({e}); run the uinput setup.")
            fire.connect("clicked", _fire)
            auto = Adw.SwitchRow(title="Start engine at login (systemd user unit)")
            auto.set_active(False)
            box.append(fire)
            box.append(status2)
            box.append(auto)
            self._page("4. Test fire + autostart",
                       "Focus your reader, then send a test key. Finish to save "
                       "the wizard and enable autostart if checked.", box)
            self._auto = auto

        def _on_pos(self, *_):
            pos = int(self.carousel.get_position())
            n = len(self.pages)
            self.back_btn.set_sensitive(pos > 0)
            self.next_btn.set_label("Finish" if pos >= n - 1 else "Next")

        def _back(self):
            pos = int(self.carousel.get_position())
            if pos > 0:
                self.carousel.scroll_to(self.pages[pos - 1], True)

        def _next(self):
            pos = int(self.carousel.get_position())
            if pos < len(self.pages) - 1:
                self.carousel.scroll_to(self.pages[pos + 1], True)
                return
            if self._auto.get_active():
                try:
                    write_autostart_unit()
                    subprocess.run(["systemctl", "--user", "daemon-reload"],
                                   timeout=8)
                    subprocess.run(["systemctl", "--user", "enable",
                                    "reader-remote.service"], timeout=8)
                except Exception:
                    pass
            settings["wizard_done"] = True
            save_settings(settings)
            self.on_done()
            self.close()

    class MainWindow(Adw.ApplicationWindow):
        def __init__(self, application):
            super().__init__(application=application)
            self.set_title("Reader Remote")
            self.set_default_size(520, 720)
            self._state = {}
            self._last_toast_seq = 0
            self.pip = None
            self.overlay = Adw.ToastOverlay()
            view = Adw.ToolbarView()
            header = Adw.HeaderBar()
            view.add_top_bar(header)
            page = Adw.PreferencesPage()
            self.overlay.set_child(view)
            view.set_content(page)
            self.set_content(self.overlay)

            # status
            status = Adw.PreferencesGroup(title="Status")
            self.state_row = Adw.ActionRow(title="Engine")
            self.state_badge = Gtk.Label(label="offline")
            self.state_badge.add_css_class("dim-label")
            self.state_row.add_suffix(self.state_badge)
            status.add(self.state_row)
            self.focus_row = Adw.ActionRow(title="Focus guard",
                                           subtitle="checking…")
            status.add(self.focus_row)
            self.extension_link = Gtk.LinkButton(
                label="Install GNOME extension",
                uri="https://extensions.gnome.org/extension/5592/focused-window-d-bus/")
            self.focus_row.add_suffix(self.extension_link)
            self.extension_link.set_visible(False)
            self.error_row = Adw.ActionRow(title="Warning")
            self.error_row.set_visible(False)
            status.add(self.error_row)
            page.add(status)

            # reader profile + key mode
            readers = Adw.PreferencesGroup(title="Reader")
            self.reader_row = Adw.ComboRow(title="Reader profile")
            self._reader_names = reader_names()
            self.reader_row.set_model(Gtk.StringList.new(
                [get_profile(n).label for n in self._reader_names]))
            if settings.get("reader") in self._reader_names:
                self.reader_row.set_selected(self._reader_names.index(settings["reader"]))
            self.reader_row.connect("notify::selected", self._on_reader)
            readers.add(self.reader_row)
            self.keymode_row = Adw.ComboRow(title="Key mapping")
            self.keymode_row.set_model(Gtk.StringList.new(KEY_MODE_LABELS))
            km = settings.get("key_mode", "hybrid")
            self.keymode_row.set_selected(KEY_MODES.index(km) if km in KEY_MODES else 0)
            self.keymode_row.connect("notify::selected", self._on_keymode)
            readers.add(self.keymode_row)
            self.hint_row = Adw.ActionRow(title="Setup hint")
            try:
                self.hint_row.set_subtitle_lines(0)
            except Exception:
                pass
            readers.add(self.hint_row)
            page.add(readers)
            self._update_hint()

            # gestures
            gest = Adw.PreferencesGroup(title="Gestures (hold to fire)")
            for key, title, sensitive in [
                    ("palm", "Open palm hold → next page", True),
                    ("fist", "Closed fist hold → previous page", True),
                    ("victory", "Victory hold → next chapter", True),
                    ("thumbs_up", "Thumbs-up hold → bookmark", True),
                    ("swipe", "Swipe → skim (temporarily disabled)", False)]:
                row = Adw.SwitchRow(title=title)
                row.set_active(bool(settings.get("gestures", {}).get(key, False)))
                row.set_sensitive(sensitive)
                row.connect("notify::active", self._on_gesture, key)
                gest.add(row)
            page.add(gest)

            # tuning
            tune = Adw.PreferencesGroup(title="Tuning")
            exp = Adw.ExpanderRow(title="Advanced (meal-tested defaults)")
            for key, title, lo, hi, step in [
                    ("dwell_s", "Hold time (s)", 0.1, 1.2, 0.05),
                    ("cooldown_s", "Cooldown (s)", 0.5, 3.0, 0.1),
                    ("idle_s", "Awake after wake/command (s)", 5.0, 60.0, 1.0)]:
                adj = Gtk.Adjustment(value=float(settings["gating"].get(key, 0.3)),
                                     lower=lo, upper=hi, step_increment=step)
                srow = Adw.SpinRow(title=title, adjustment=adj, digits=2)
                srow.connect("notify::value", self._on_tuning, key)
                exp.add_row(srow)
            tune.add(exp)
            page.add(tune)

            # actions
            acts = Adw.PreferencesGroup(title="Actions")
            fire_row = Adw.ActionRow(title="Test fire into reader",
                                     subtitle="Focus your reader, then click")
            fbtn = Gtk.Button(label="Send next key")
            fbtn.connect("clicked", lambda *_: self._test_fire())
            fire_row.add_suffix(fbtn)
            acts.add(fire_row)
            pip_row = Adw.SwitchRow(title="Picture-in-picture skeleton overlay")
            pip_row.connect("notify::active", self._on_pip)
            acts.add(pip_row)
            self.pip_row = pip_row
            undo_row = Adw.ActionRow(title="Undo last page turn",
                                     subtitle="reverses the last next/prev command")
            self.undo_btn = Gtk.Button(label="Undo")
            self.undo_btn.add_css_class("pill")
            self.undo_btn.set_sensitive(False)
            self.undo_btn.connect("clicked", lambda *_: self._undo())
            undo_row.add_suffix(self.undo_btn)
            acts.add(undo_row)
            auto_row = Adw.ActionRow(title="Install autostart",
                                     subtitle="systemd user unit")
            abtn = Gtk.Button(label="Enable")
            abtn.connect("clicked", lambda *_: self._enable_autostart())
            auto_row.add_suffix(abtn)
            acts.add(auto_row)
            wiz_row = Adw.ActionRow(title="Setup wizard",
                                    subtitle="uinput test, focus check, keys, test fire")
            wbtn = Gtk.Button(label="Open")
            wbtn.connect("clicked", lambda *_: SetupWizard(
                self, lambda: self.toast("Setup saved")).present())
            wiz_row.add_suffix(wbtn)
            acts.add(wiz_row)
            page.add(acts)

            GLib.timeout_add(200, self._poll)
            if not settings.get("wizard_done", False):
                GLib.timeout_add(300, self._open_wizard_once)
            self._update_undo()

        def toast(self, msg, timeout=3):
            self.overlay.add_toast(Adw.Toast(title=msg, timeout=timeout))

        def _open_wizard_once(self):
            w = SetupWizard(self, lambda: self.toast("Setup saved"))
            w.present()
            return False

        def _save(self):
            save_settings(settings)

        def _on_reader(self, row, _p):
            idx = row.get_selected()
            if 0 <= idx < len(self._reader_names):
                settings["reader"] = self._reader_names[idx]
                self._save()
                self._update_hint()

        def _on_keymode(self, row, _p):
            idx = row.get_selected()
            if 0 <= idx < len(KEY_MODES):
                settings["key_mode"] = KEY_MODES[idx]
                self._save()
                self._update_hint()

        def _update_hint(self):
            prof = get_profile(settings.get("reader", "kavita"))
            km = keys_for(prof.name, settings.get("key_mode", "hybrid"))
            mapping = "  ".join(f"{a}={'+'.join(k)}" for a, k in km.items())
            self.hint_row.set_subtitle(f"{mapping}\n{prof.hint}")

        def _on_gesture(self, row, _p, key):
            settings.setdefault("gestures", {})[key] = bool(row.get_active())
            self._save()

        def _on_tuning(self, row, _p, key):
            settings.setdefault("gating", {})[key] = round(float(row.get_value()), 2)
            self._save()

        def _on_pip(self, row, _p):
            if row.get_active():
                if self.pip is None:
                    self.pip = PiPWindow(lambda: self._state)
                self.pip.present()
            elif self.pip is not None:
                self.pip.hide()

        def _keys(self, action):
            return keys_for(settings.get("reader", "kavita"),
                            settings.get("key_mode", "hybrid"))[action]

        def _test_fire(self):
            try:
                keys = self._keys("NEXT")
                _send_keys(keys)
                self.toast(f"Sent {'+'.join(keys)} — did the reader turn?")
            except Exception as e:
                self.toast(f"Key blocked ({e}); run uinput setup", 4)

        def _undo(self):
            ev = (self._state or {}).get("last_event") or {}
            if not ev:
                self.toast("Nothing to undo")
                return
            if time.time() - float(ev.get("wall_ts", 0)) > 5.5:
                self.toast("Undo expired (5 s window)")
                return
            inv = inverse_keys(settings.get("reader", "kavita"),
                               settings.get("key_mode", "hybrid"),
                               ev.get("action", ""))
            if not inv:
                self.toast("Last action has no inverse")
                return
            try:
                _send_keys(inv)
                self.toast(f"Undid {ev.get('type', 'action')}")
            except Exception as e:
                self.toast(f"Key blocked ({e})", 4)

        def _enable_autostart(self):
            try:
                write_autostart_unit()
                subprocess.run(["systemctl", "--user", "daemon-reload"],
                               timeout=8, check=False)
                subprocess.run(["systemctl", "--user", "enable",
                                "reader-remote.service"], timeout=8, check=False)
                self.toast("Autostart enabled — starts next login")
            except Exception as e:
                self.toast(f"Autostart failed: {e}", 4)

        def _update_undo(self):
            ev = (self._state or {}).get("last_event") or {}
            fresh = bool(ev) and (time.time() - float(ev.get("wall_ts", 0)) <= 5.5)
            can = fresh and ev.get("action") in ("NEXT", "PREV")
            self.undo_btn.set_sensitive(bool(can))

        def _poll(self):
            st = read_state()
            self._state = st
            fresh = bool(st) and (time.time() - float(st.get("wall_ts", 0)) < 2.5)
            if not fresh:
                self.state_row.set_subtitle("Engine not running — start: python main.py")
                self.state_badge.set_text("offline")
                self.focus_row.set_subtitle("unknown (engine offline)")
                self.extension_link.set_visible(False)
                self.error_row.set_visible(False)
            else:
                mode = st.get("mode", "asleep")
                rem = float(st.get("awake_remaining", 0.0) or 0.0)
                if mode == "asleep":
                    self.state_row.set_subtitle("asleep — show 🤟 to wake")
                    self.state_badge.set_text("asleep")
                elif mode == "awake":
                    self.state_row.set_subtitle(f"awake — command window {rem:.0f}s")
                    self.state_badge.set_text("awake")
                elif mode == "palm_covered":
                    self.state_row.set_subtitle("palm covered — sleeping")
                    self.state_badge.set_text("covered")
                else:
                    self.state_row.set_subtitle(mode)
                    self.state_badge.set_text(mode)
                backend = st.get("focus_backend", "") or "unknown"
                cls = st.get("focus_cls", "")
                gunit = backend.startswith("gnome:")
                self.focus_row.set_subtitle(
                    f"{backend}" + (f" · {cls}" if cls else " · no reader focused"))
                self.extension_link.set_visible(gunit and "missing" in backend)
                err = str(st.get("error", "") or "")
                self.error_row.set_visible(bool(err))
                if err:
                    self.error_row.set_subtitle(err)
                ev = st.get("last_event") or {}
                seq = int(ev.get("seq", 0) or 0)
                if seq and seq != self._last_toast_seq \
                        and time.time() - float(ev.get("wall_ts", 0)) < 3.0:
                    self._last_toast_seq = seq
                    label = str(ev.get("type", "action")).replace("_", " ")
                    self.toast(f"→ {label}", 2)
            self._update_undo()
            return True

    def on_activate(*_):
        win = MainWindow(app)
        win.present()

    app.connect("activate", on_activate)
    app.run(sys.argv)


if __name__ == "__main__":
    main()
