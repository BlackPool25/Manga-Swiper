"""Reader Remote — GTK4/Libadwaita control window.

States, reader profile, gesture toggles, tuning, first-run wizard
(welcome -> udev test -> camera/light -> wake-teach -> test-fire).
No-tray-first: works as a plain window + notification.
"""
from __future__ import annotations
import json
import subprocess
import sys
from pathlib import Path

SETTINGS = Path.home() / ".config" / "manga-swiper" / "settings.json"
READERS = ["Kavita (web, scroll)", "Readest", "Foliate", "KOReader",
           "Calibre viewer"]


def load_settings() -> dict:
    if SETTINGS.exists():
        return json.loads(SETTINGS.read_text())
    return {"reader": READERS[0],
            "gestures": {"palm": True, "fist": True, "victory": False,
                         "thumbs_up": True, "swipe": True},
            "gating": {"dwell_s": 0.3, "cooldown_s": 1.2}}


def save_settings(d: dict):
    SETTINGS.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(d, indent=2))


def main():
    import gi
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    from gi.repository import Gtk, Adw, Gio

    settings = load_settings()
    app = Adw.Application(application_id="org.mangaswiper.Remote")

    def toast(win, overlay, msg):
        overlay.add_toast(Adw.Toast(title=msg, timeout=3))

    def build_window():
        win = Adw.ApplicationWindow(application=app)
        win.set_title("Reader Remote")
        win.set_default_size(480, 640)
        overlay = Adw.ToastOverlay()
        view = Adw.ToolbarView()
        header = Adw.HeaderBar()
        view.add_top_bar(header)
        page = Adw.PreferencesPage()
        overlay.set_child(view)
        view.set_content(page)
        win.set_content(overlay)

        # status group
        status = Adw.PreferencesGroup(title="Status")
        state_row = Adw.ActionRow(title="Engine",
                                 subtitle="Start with: python main.py")
        state_row.add_suffix(Gtk.Label(label="asleep — show 🤟 to wake"))
        status.add(state_row)
        reader_row = Adw.ComboRow(title="Reader profile")
        from gi.repository import Gtk as _G
        store = _G.StringList.new(READERS)
        reader_row.set_model(store)
        try:
            reader_row.set_selected(READERS.index(settings["reader"]))
        except ValueError:
            reader_row.set_selected(0)
        status.add(reader_row)
        page.add(status)

        # gestures group
        gest = Adw.PreferencesGroup(title="Gestures (hold to fire)")
        descs = [("palm", "Open palm hold → next page"),
                 ("fist", "Fist hold → previous page"),
                 ("victory", "Victory hold → next chapter"),
                 ("thumbs_up", "Thumbs-up ×2 → bookmark (Kavita)"),
                 ("swipe", "Fast swipe → skim (manga)")]
        for key, title in descs:
            row = Adw.SwitchRow(title=title, active=settings["gestures"].get(key, False))
            row.connect("notify::active",
                        lambda r, _p, k=key: _toggle(k, r.get_active()))
            gest.add(row)
        page.add(gest)

        def _toggle(k, v):
            settings["gestures"][k] = v
            save_settings(settings)

        # tuning group
        tune = Adw.PreferencesGroup(title="Tuning")
        exp = Adw.ExpanderRow(title="Advanced (meal-tested defaults)")
        for key, title, lo, hi, step in [
                ("dwell_s", "Hold time (s)", 0.1, 1.2, 0.05),
                ("cooldown_s", "Cooldown (s)", 0.5, 3.0, 0.1)]:
            adj = Gtk.Adjustment(value=settings["gating"].get(key, 0.3),
                                 lower=lo, upper=hi, step_increment=step)
            srow = Adw.SpinRow(title=title, adjustment=adj, digits=2)
            srow.connect("notify::value",
                         lambda r, _p, k=key: _set_num(k, r.get_value()))
            exp.add_row(srow)
        tune.add(exp)
        page.add(tune)

        def _set_num(k, v):
            settings["gating"][k] = round(float(v), 2)
            save_settings(settings)

        # actions
        acts = Adw.PreferencesGroup(title="Actions")
        fire = Adw.ActionRow(title="Test fire into reader",
                             subtitle="Focus Kavita, then activate")
        btn = Gtk.Button(label="Send PageDown")
        btn.connect("clicked", lambda *_: _test_fire(win, overlay))
        fire.add_suffix(btn)
        acts.add(fire)
        quit_row = Adw.ActionRow(title="Install autostart",
                                 subtitle="systemd user unit")
        abtn = Gtk.Button(label="Enable")
        abtn.connect("clicked", lambda *_: _autostart(win, overlay))
        quit_row.add_suffix(abtn)
        acts.add(quit_row)
        page.add(acts)

        def _test_fire(win, overlay):
            from src.evdev_output import EvdevOutput
            try:
                out = EvdevOutput(dry_run=False)
                out.emit(["pagedown"])
                out.close()
                toast(win, overlay, "Sent PageDown — did Kavita turn?")
            except Exception as e:
                toast(win, overlay, f"Key blocked ({e}); run udev setup")

        def _autostart(win, overlay):
            unit = Path.home() / ".config" / "systemd" / "user" / \
                "reader-remote.service"
            unit.parent.mkdir(parents=True, exist_ok=True)
            unit.write_text(
                "[Unit]\nDescription=Hands-free reader remote\n"
                "PartOf=graphical-session.target\n"
                "[Service]\nExecStart=/home/shreyas/Manga-Swiper/.venv/bin/python "
                "/home/shreyas/Manga-Swiper/main.py\nRestart=always\n"
                "RestartSec=2\n"
                "[Install]\nWantedBy=default.target\n")
            subprocess.run(["systemctl", "--user", "daemon-reload"])
            subprocess.run(["systemctl", "--user", "enable",
                            "reader-remote.service"])
            toast(win, overlay, "Autostart enabled — starts next login")

        reader_row.connect(
            "notify::selected",
            lambda r, _p: (settings.update(
                reader=READERS[r.get_selected()]), save_settings(settings)))
        win.present()
        return win

    app.connect("activate", lambda *_: build_window())
    app.run(sys.argv)


if __name__ == "__main__":
    main()
