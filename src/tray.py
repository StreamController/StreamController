import os
import sys
import glob
import subprocess
from gi.repository import GLib
from PIL import Image
from loguru import logger as log
import globals as gl
from src.backend.trayicon import DBusTrayIcon, DBusMenu

class TrayIcon(DBusTrayIcon):
    MenuPath = "/com/core447/StreamController/Menu"
    IndicatorPath = "/org/ayatana/NotificationItem/com_core447_StreamController_TrayIcon"
    AppId = "com.core447.StreamController.TrayIcon"
    IconName = "com.core447.StreamController"
    PixmapSizes = (22, 32, 48, 64)

    def __init__(self):
        if gl.IS_MAC:
            return
        self.menu = DBusMenu()
        self.menu.add_menu_item(1, "Show Window", callback=self.on_show)
        self.menu.add_menu_item(2, menu_type="separator")
        self.menu.add_menu_item(3, "Settings", callback=self.on_settings)
        self.menu.add_menu_item(4, "Store", callback=self.on_store)
        self.menu.add_menu_item(5, "About", callback=self.on_about)
        self.menu.add_menu_item(6, menu_type="separator")
        self.menu.add_menu_item(7, "Quit", callback=self.on_quit)
        self.menu.add_menu_item(8, "Quit and Restart", callback=self.on_restart)
        super().__init__(self.menu, self.IndicatorPath, self.MenuPath, self.AppId, "StreamController")
        self.set_icon(self.IconName, path=self.get_icon_theme_path(), pixmaps=self.get_icon_pixmaps())
        self.set_tooltip("StreamController")
        self.sni_service.on_activate = self.on_show

        self.main_win = None
        self.show_about_action = None
        self.show_store_action = None
        self.show_settings_action = None
        self.quit_app_action = None
        self.activate_id = -1

    def get_icon_theme_path(self) -> str:
        """
        The tray host resolves the icon on its own side, so IconThemePath is only useful if it
        points somewhere the host can actually read. Inside a Flatpak it never can - and it
        doesn't have to, because Flatpak exports our icon into the host's icon theme. Hosts
        like the GNOME AppIndicator extension show a placeholder instead of falling back to
        the theme once a path is set, so only hand out a path if the icon is missing from the
        installed theme, which is the case when running from source.
        """
        for data_dir in [GLib.get_user_data_dir(), *GLib.get_system_data_dirs()]:
            if glob.glob(os.path.join(data_dir, "icons", "*", "*", "apps", f"{self.IconName}.*")):
                return ""

        log.info(f"{self.IconName} is not in an installed icon theme, pointing the tray at our own assets")
        return os.path.join(gl.MAIN_PATH, "Assets", "icons")

    @log.catch(default=[])
    def get_icon_pixmaps(self) -> list[tuple[int, int, bytes]]:
        """
        The icon as (width, height, ARGB32 in network byte order), for hosts that can't resolve
        IconName. Plasma only looks for icon theme directories when it starts, so if ours was
        created later (e.g. by the first system Flatpak) the icon stays blank until the next login.
        """
        path = os.path.join(gl.MAIN_PATH, "Assets", "icons", "hicolor", "512x512", "apps", f"{self.IconName}.png")
        pixmaps = []
        with Image.open(path) as image:
            image = image.convert("RGBA")
            for size in self.PixmapSizes:
                r, g, b, a = image.resize((size, size), Image.Resampling.LANCZOS).split()
                pixmaps.append((size, size, Image.merge("RGBA", (a, r, g, b)).tobytes()))
        return pixmaps

    @log.catch
    def initialize(self, main_win):
        self.main_win = main_win
        self.show_about_action = main_win.menu_button.open_about_action
        self.show_store_action = main_win.menu_button.open_store_action
        self.show_settings_action = main_win.menu_button.open_settings_action
        self.quit_app_action = main_win.menu_button.quit_action
        app_settings = gl.settings_manager.get_app_settings()
        show_now = app_settings.get("ui",{}).get("tray-icon", True)
        if show_now:
            self.register()

    @log.catch
    def start(self):
        self.register()

    @log.catch
    def stop(self):
        self.unregister()

    @log.catch
    def on_show(self):
        # Wayland only lets a window come to the front with the token of the click that asked for it
        if self.sni_service.activation_token:
            self.main_win.set_startup_id(self.sni_service.activation_token)
        self.main_win.present()

    @log.catch
    def on_settings(self):
        self.show_settings_action.activate()

    @log.catch
    def on_store(self):
        self.show_store_action.activate()

    @log.catch
    def on_about(self):
        self.on_show()
        self.show_about_action.activate()

    @log.catch
    def on_quit(self):
        self.quit_app_action.activate()

    @log.catch
    def on_restart(self):
        pid = str(os.getpid())
        restart_cmd = [sys.executable, *sys.argv]

        restart_script = """
pid="$1"
shift

sleep 0.5

if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null
fi

while kill -0 "$pid" 2>/dev/null; do
    sleep 0.2
done

exec "$@"
"""

        subprocess.Popen(
            ["/bin/sh", "-c", restart_script, "streamcontroller-restart", pid, *restart_cmd],
            cwd=gl.MAIN_PATH,
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        self.quit_app_action.activate()



# import os
# os.environ["PYSTRAY_BACKEND"] = "appindicator"
# # import pystray

# from pystray import _appindicator
# from PIL import Image
# from pystray import Menu, MenuItem

# class TrayIcon(_appindicator.Icon):
#     def __init__(self):
#         icon_image = Image.open("flatpak/icon_256.png")
#         menu = Menu(
#             MenuItem("StreamController", enabled=False, action=None),
#             MenuItem("Open", self.on_open),
#             MenuItem("Quit", self.on_quit)
#         )
#         super().__init__("StreamController", icon_image, menu=menu, title="StreamController")

#     def on_open(self):
#         print("Open")

#     def on_quit(self):
#         print("Quit")
#         self.stop()  # Stop the icon running when "Quit" is clicked

# if __name__ == "__main__":
#     # Usage
#     stream_controller_icon = TrayIcon()
#     stream_controller_icon.run()
