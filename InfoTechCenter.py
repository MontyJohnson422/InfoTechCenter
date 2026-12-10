import tkinter as tk
from tkinter import filedialog, messagebox, colorchooser
import os
import sys
import json
import math
import random
import threading
import urllib.request
import urllib.parse
import base64
import webbrowser
import ctypes
import platform
import socket
from datetime import datetime

# ============================================================
# AURORA DRIVE OS - STANDARD LIBRARY ONLY
# ============================================================

APP_NAME = "AURORA DRIVE OS"

BG = "#070B14"
PANEL = "#101B2D"
PANEL2 = "#14243A"
BLUE = "#168BFF"
CYAN = "#42DFFF"
WHITE = "#EAF5FF"
MUTED = "#8298B5"
GREEN = "#50E6B0"
ORANGE = "#FFB86B"

WEATHER_CITY = "Richland, Michigan"

root = tk.Tk()
root.title(APP_NAME)
root.geometry("1440x900")
root.minsize(1100, 700)
root.configure(bg=BG)
root.option_add("*Button.Relief", "flat")
root.option_add("*Button.BorderWidth", 0)
root.option_add("*Entry.Relief", "flat")
root.option_add("*Text.Relief", "flat")
root.option_add("*Listbox.Relief", "flat")

songs = []
song_index = -1
playing = False
paused = False
audio_open = False
audio_duration = 0
audio_position = 0
dragging_seek = False

route_destination = ""
zoom = 1.0
THEME_MODE = "dark"
ACCENT_COLOR = CYAN
map_route_geometry = []
map_stations_data = []
map_origin_data = None
map_destination_points = []
map_tile_images = []
map_tile_cache = {}
# Pixel offsets used to pan the map without moving route/station data.
map_pan_x = 0.0
map_pan_y = 0.0
map_drag_last = None

is_windows = platform.system() == "Windows"

try:
    mci = ctypes.windll.winmm.mciSendStringW if is_windows else None
except Exception:
    mci = None

# Weather widget references are global so background requests
# can safely update the Home screen.
weather_status = None
weather_temp = None
weather_icon = None
weather_description = None
weather_details = None
forecast_frame = None
hourly_frame = None
weather_city_entry = None

# Music widget references
playlist = None
current_song_label = None
status_label = None
play_button = None
seek_scale = None
time_label = None

# Navigation widget references
map_canvas = None
destination_entry = None
route_info = None
origin_entry = None
fuel_type_var = None
tank_capacity_entry = None
mpg_entry = None
fuel_price_entry = None
google_places_key_entry = None
planner_results = None
planner_status = None
planner_busy = False
planner_route_data = []


# ============================================================
# UI HELPERS
# ============================================================

def label(parent, text, size=12, color=WHITE,
          weight="normal", bg=None, **kwargs):
    return tk.Label(
        parent,
        text=text,
        font=("Segoe UI", size, weight),
        fg=color,
        bg=bg or parent.cget("bg"),
        **kwargs
    )


def button(parent, text, command, accent=False):
    return tk.Button(
        parent,
        text=text,
        command=command,
        font=("Segoe UI", 10, "bold"),
        fg=BG if accent else WHITE,
        bg=CYAN if accent else PANEL2,
        activebackground=BLUE,
        activeforeground=WHITE,
        relief="flat",
        bd=0,
        padx=15,
        pady=9,
        cursor="hand2"
    )


def apply_theme(mode=None, accent=None):
    """Apply a cohesive light/dark palette and selected interface accent."""
    global THEME_MODE, ACCENT_COLOR, BG, PANEL, PANEL2, BLUE, CYAN, WHITE, MUTED, GREEN, ORANGE
    old_palette = {"bg": BG, "panel": PANEL, "panel2": PANEL2,
                   "white": WHITE, "muted": MUTED, "green": GREEN, "orange": ORANGE}
    if mode: THEME_MODE = mode
    if accent: ACCENT_COLOR = accent
    if THEME_MODE == "light":
        BG, PANEL, PANEL2 = "#EAF0F7", "#FFFFFF", "#DCE6F1"
        WHITE, MUTED, GREEN, ORANGE = "#14263B", "#5B6D82", "#16845D", "#A65A13"
    else:
        BG, PANEL, PANEL2 = "#070B14", "#101B2D", "#14243A"
        WHITE, MUTED, GREEN, ORANGE = "#EAF5FF", "#8298B5", "#50E6B0", "#FFB86B"
    BLUE = CYAN = ACCENT_COLOR
    root.configure(bg=BG)
    recolor = {old_palette["bg"]: BG, old_palette["panel"]: PANEL,
               old_palette["panel2"]: PANEL2, old_palette["white"]: WHITE,
               old_palette["muted"]: MUTED, old_palette["green"]: GREEN,
               old_palette["orange"]: ORANGE}
    def recolor_tree(widget):
        try:
            current = widget.cget("bg")
            if current in recolor: widget.configure(bg=recolor[current])
        except Exception: pass
        try:
            current = widget.cget("fg")
            if current in recolor: widget.configure(fg=recolor[current])
        except Exception: pass
        for child in widget.winfo_children(): recolor_tree(child)
    for frame in (body, sidebar, content):
        try: frame.configure(bg=BG)
        except Exception: pass
        recolor_tree(frame)
    root.option_add("*Button.Relief", "flat")
    root.option_add("*Button.BorderWidth", 0)
    root.option_add("*Entry.Relief", "flat")
    root.option_add("*Text.Relief", "flat")
    if globals().get("current_page"):
        nav_to(current_page)

def choose_interface_color():
    picked = colorchooser.askcolor(color=ACCENT_COLOR, title="Choose Aurora accent color")
    if picked and picked[1]: apply_theme(accent=picked[1])

def toggle_theme():
    apply_theme(mode="light" if THEME_MODE == "dark" else "dark")


def format_time(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


def rounded_rect(canvas, x1, y1, x2, y2, radius=12, **kwargs):
    """Canvas rounded rectangle built from a smooth polygon."""
    r = max(2, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    points = [x1+r,y1, x2-r,y1, x2,y1, x2,y1+r,
              x2,y2-r, x2,y2, x2-r,y2, x1+r,y2,
              x1,y2, x1,y2-r, x1,y1+r, x1,y1]
    return canvas.create_polygon(points, smooth=True, splinesteps=12, **kwargs)


def clear_content():
    for widget in content.winfo_children():
        widget.destroy()


def widget_alive(widget):
    try:
        return widget is not None and bool(widget.winfo_exists())
    except tk.TclError:
        return False


# ============================================================
# AUDIO ENGINE
# ============================================================

def mci_command(command):
    if not mci:
        return ""

    result = ctypes.create_unicode_buffer(256)
    error = mci(command, result, 255, 0)

    if error:
        return ""

    return result.value


def close_audio():
    global audio_open, playing, paused

    if is_windows and audio_open:
        mci_command("stop aurora")
        mci_command("close aurora")

    audio_open = False
    playing = False
    paused = False


def open_song(path):
    global audio_open, playing, paused
    global audio_duration, audio_position

    if not is_windows:
        try:
            import subprocess

            if sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])

            messagebox.showinfo(
                "Audio playback",
                "The song has been opened in your default music player. "
                "In-app playback controls are supported on Windows."
            )
            return False

        except Exception as error:
            messagebox.showerror("Playback error", str(error))
            return False

    close_audio()

    mci_command(f'open "{path}" type mpegvideo alias aurora')

    length = mci_command("status aurora length")

    if not length:
        messagebox.showerror(
            "Playback error",
            "Windows could not open this audio file. "
            "Try an MP3 file."
        )
        return False

    try:
        audio_duration = int(length) / 1000
    except (ValueError, TypeError):
        audio_duration = 0

    audio_position = 0
    audio_open = True

    mci_command("play aurora")
    playing = True
    paused = False

    return True


def select_song(index):
    global song_index

    if not songs:
        return

    song_index = index % len(songs)
    open_song(songs[song_index])
    update_music_display()


def play_song():
    global playing, paused

    if not songs:
        messagebox.showinfo("Music", "Add some songs first.")
        return

    if song_index < 0:
        select_song(0)
        return

    if is_windows and audio_open:
        if paused:
            mci_command("resume aurora")
        else:
            mci_command("play aurora")

        playing = True
        paused = False
    elif not is_windows:
        open_song(songs[song_index])
    else:
        select_song(song_index)

    update_music_display()


def pause_song():
    global playing, paused

    if is_windows and audio_open:
        mci_command("pause aurora")
        playing = False
        paused = True

    update_music_display()


def stop_song():
    global playing, paused, audio_position

    if is_windows and audio_open:
        mci_command("stop aurora")
        mci_command("seek aurora to start")

    playing = False
    paused = False
    audio_position = 0

    update_music_display()


def next_song():
    if songs:
        select_song((song_index + 1) % len(songs))


def previous_song():
    if not songs:
        return

    if is_windows and audio_open:
        try:
            position = int(
                mci_command("status aurora position")
            ) / 1000

            if position > 3:
                seek_to(0)
                return
        except (ValueError, TypeError):
            pass

    select_song((song_index - 1) % len(songs))


def skip_forward():
    if not is_windows or not audio_open:
        messagebox.showinfo(
            "Skip forward",
            "In-app skipping is available on Windows."
        )
        return

    seek_to(audio_position + 15)


def seek_to(seconds):
    global audio_position

    if not is_windows or not audio_open:
        return

    seconds = max(0, min(float(seconds), audio_duration))
    milliseconds = int(seconds * 1000)

    mci_command(f"seek aurora to {milliseconds}")

    audio_position = seconds

    if playing:
        mci_command("play aurora")


def add_songs():
    files = filedialog.askopenfilenames(
        title="Choose music",
        filetypes=[
            ("Audio files", "*.mp3 *.wav *.wma *.mid *.midi"),
            ("All files", "*.*")
        ]
    )

    for path in files:
        if path not in songs:
            songs.append(path)

    refresh_playlist()
    update_music_display()


def remove_song():
    global song_index

    if not widget_alive(playlist):
        return

    selection = playlist.curselection()

    if not selection:
        return

    index = selection[0]

    if index == song_index:
        close_audio()
        song_index = -1
    elif index < song_index:
        song_index -= 1

    songs.pop(index)

    refresh_playlist()
    update_music_display()


def refresh_playlist():
    if not widget_alive(playlist):
        return

    playlist.delete(0, tk.END)

    for path in songs:
        playlist.insert(tk.END, "  " + os.path.basename(path))

    if 0 <= song_index < len(songs):
        playlist.selection_clear(0, tk.END)
        playlist.selection_set(song_index)


def playlist_double_click(event=None):
    if not widget_alive(playlist):
        return

    selection = playlist.curselection()

    if selection:
        select_song(selection[0])


def update_music_display():
    if widget_alive(current_song_label):
        if 0 <= song_index < len(songs):
            current_song_label.config(
                text=os.path.basename(songs[song_index])
            )
        else:
            current_song_label.config(text="No song selected")

    if widget_alive(status_label):
        if playing:
            status_label.config(text="NOW PLAYING", fg=GREEN)
        elif paused:
            status_label.config(text="PAUSED", fg=ORANGE)
        else:
            status_label.config(text="READY", fg=MUTED)

    if widget_alive(play_button):
        play_button.config(text="Ⅱ" if playing else "▶")

    refresh_playlist()


def seek_press(event=None):
    global dragging_seek
    dragging_seek = True


def seek_release(event=None):
    global dragging_seek

    dragging_seek = False

    if is_windows and audio_open and widget_alive(seek_scale):
        seek_to(seek_scale.get())


def update_audio_progress():
    global audio_position

    if is_windows and audio_open and playing:
        try:
            position = mci_command("status aurora position")

            if position:
                audio_position = int(position) / 1000

            if audio_duration > 0 and audio_position >= audio_duration:
                next_song()

        except (ValueError, TypeError):
            pass

    if widget_alive(seek_scale) and not dragging_seek:
        if audio_duration > 0:
            seek_scale.config(to=max(1, audio_duration))
            seek_scale.set(audio_position)

            if widget_alive(time_label):
                time_label.config(
                    text=f"{format_time(audio_position)} / "
                         f"{format_time(audio_duration)}"
                )
        else:
            seek_scale.set(0)

            if widget_alive(time_label):
                time_label.config(text="0:00 / 0:00")

    root.after(500, update_audio_progress)


# ============================================================
# WEATHER SYSTEM
# ============================================================

def get_weather_code(code):
    descriptions = {
        0: ("Clear sky", "☀"),
        1: ("Mostly clear", "🌤"),
        2: ("Partly cloudy", "⛅"),
        3: ("Overcast", "☁"),
        45: ("Foggy", "☁"),
        48: ("Foggy", "☁"),
        51: ("Light drizzle", "🌦"),
        53: ("Drizzle", "🌦"),
        55: ("Heavy drizzle", "🌧"),
        61: ("Light rain", "🌧"),
        63: ("Rain", "🌧"),
        65: ("Heavy rain", "🌧"),
        71: ("Light snow", "❄"),
        73: ("Snow", "❄"),
        75: ("Heavy snow", "❄"),
        80: ("Rain showers", "🌦"),
        81: ("Showers", "🌧"),
        82: ("Heavy showers", "🌧"),
        95: ("Thunderstorm", "⛈")
    }

    return descriptions.get(
        code, ("Current conditions", "☁")
    )


def fetch_weather(city):
    """Fetch weather in a background thread."""

    try:
        query = urllib.parse.urlencode({
            "name": city,
            "count": 1
        })

        geo_url = (
            "https://geocoding-api.open-meteo.com/v1/search?"
            + query
        )

        request = urllib.request.Request(
            geo_url,
            headers={"User-Agent": "AuroraDriveOS/1.0"}
        )

        with urllib.request.urlopen(
            request, timeout=12
        ) as response:
            geo = json.loads(
                response.read().decode("utf-8")
            )

        results = geo.get("results", [])

        if not results:
            raise ValueError(
                "Location not found. Check the city name."
            )

        place = results[0]

        lat = place["latitude"]
        lon = place["longitude"]
        name = place.get("name", city)
        region = place.get("admin1", "")

        params = urllib.parse.urlencode({
            "latitude": lat,
            "longitude": lon,
            "current": (
                "temperature_2m,relative_humidity_2m,"
                "apparent_temperature,is_day,precipitation,"
                "weather_code,wind_speed_10m"
            ),
            "hourly": (
                "temperature_2m,weather_code,"
                "precipitation_probability,wind_speed_10m"
            ),
            "forecast_hours": 24,
            "daily": (
                "weather_code,temperature_2m_max,"
                "temperature_2m_min,"
                "precipitation_probability_max"
            ),
            "temperature_unit": "fahrenheit",
            "wind_speed_unit": "mph",
            "timezone": "auto",
            "forecast_days": 5
        })

        url = "https://api.open-meteo.com/v1/forecast?" + params

        request = urllib.request.Request(
            url,
            headers={"User-Agent": "AuroraDriveOS/1.0"}
        )

        with urllib.request.urlopen(
            request, timeout=12
        ) as response:
            data = json.loads(
                response.read().decode("utf-8")
            )

        current = data["current"]
        hourly = data["hourly"]
        daily = data["daily"]

        description, icon = get_weather_code(
            current["weather_code"]
        )

        days = []

        for i in range(len(daily["time"])):
            day = datetime.strptime(
                daily["time"][i], "%Y-%m-%d"
            ).strftime("%a")

            day_description, day_icon = get_weather_code(
                daily["weather_code"][i]
            )

            days.append({
                "day": day,
                "icon": day_icon,
                "high": round(
                    daily["temperature_2m_max"][i]
                ),
                "low": round(
                    daily["temperature_2m_min"][i]
                ),
                "rain": daily[
                    "precipitation_probability_max"
                ][i]
            })

        hourly_items = []
        hourly_times = hourly.get("time", [])
        current_time = datetime.strptime(
            current["time"], "%Y-%m-%dT%H:%M"
        )
        start_index = 0
        for index, stamp in enumerate(hourly_times):
            if datetime.strptime(stamp, "%Y-%m-%dT%H:%M") >= current_time:
                start_index = index
                break

        for index in range(start_index, min(start_index + 8, len(hourly_times))):
            hour_description, hour_icon = get_weather_code(
                hourly["weather_code"][index]
            )
            hour_time = datetime.strptime(
                hourly_times[index], "%Y-%m-%dT%H:%M"
            )
            rain_chance = hourly.get("precipitation_probability", [None] * len(hourly_times))[index]
            hourly_items.append({
                "time": hour_time.strftime("%I %p").lstrip("0"),
                "icon": hour_icon,
                "temperature": round(hourly["temperature_2m"][index]),
                "rain": rain_chance,
                "description": hour_description,
            })

        result = {
            "city": name,
            "region": region,
            "temperature": round(
                current["temperature_2m"]
            ),
            "feels": round(
                current["apparent_temperature"]
            ),
            "humidity": current["relative_humidity_2m"],
            "wind": round(
                current["wind_speed_10m"]
            ),
            "description": description,
            "icon": icon,
            "hours": hourly_items,
            "days": days
        }

        # Return the result to Tkinter's main thread.
        root.after(
            0,
            lambda result=result: show_weather(result)
        )

    except Exception as error:
        error_message = str(error)

        root.after(
            0,
            lambda msg=error_message: show_weather_error(msg)
        )


def show_weather_error(message):
    if widget_alive(weather_status):
        weather_status.config(
            text=f"Weather unavailable: {message}"
        )


def refresh_weather():
    if not widget_alive(weather_status):
        return

    city = WEATHER_CITY

    if widget_alive(weather_city_entry):
        entered = weather_city_entry.get().strip()

        if entered:
            city = entered

    weather_status.config(
        text="Updating outside conditions..."
    )

    threading.Thread(
        target=fetch_weather,
        args=(city,),
        daemon=True
    ).start()


def show_weather(data):
    """Update weather widgets from Tkinter's main thread."""

    if not widget_alive(weather_status):
        return

    weather_status.config(
        text=(
            f'{data["city"]}, {data["region"]}  '
            '•  LIVE WEATHER'
        )
    )

    if widget_alive(weather_temp):
        weather_temp.config(
            text=f'{data["temperature"]}°'
        )

    if widget_alive(weather_icon):
        weather_icon.config(text=data["icon"])

    if widget_alive(weather_description):
        weather_description.config(
            text=data["description"]
        )

    if widget_alive(weather_details):
        weather_details.config(
            text=(
                f'Feels like {data["feels"]}°   •   '
                f'Humidity {data["humidity"]}%   •   '
                f'Wind {data["wind"]} mph'
            )
        )

    if widget_alive(hourly_frame):
        for widget in hourly_frame.winfo_children():
            widget.destroy()

        for hour in data.get("hours", []):
            item = tk.Frame(hourly_frame, bg=PANEL2)
            item.pack(side="left", expand=True, fill="both", padx=2)

            label(item, hour["time"], 8, MUTED, bg=PANEL2).pack(pady=(6, 2))
            label(item, hour["icon"], 15, CYAN, bg=PANEL2).pack(pady=1)
            label(item, f'{hour["temperature"]}°', 10, WHITE, "bold", bg=PANEL2).pack(pady=1)
            rain_text = f'{hour["rain"]}% rain' if hour["rain"] is not None else "-- rain"
            label(item, rain_text, 7, MUTED, bg=PANEL2).pack(pady=(1, 6))

    if widget_alive(forecast_frame):
        for widget in forecast_frame.winfo_children():
            widget.destroy()

        for day in data["days"]:
            item = tk.Frame(
                forecast_frame,
                bg=PANEL
            )
            item.pack(
                side="left",
                expand=True,
                fill="both",
                padx=5
            )

            label(
                item, day["day"],
                10, MUTED, bg=PANEL
            ).pack(pady=(8, 3))

            label(
                item, day["icon"],
                20, CYAN, bg=PANEL
            ).pack(pady=3)

            label(
                item,
                f'{day["high"]}° / {day["low"]}°',
                10, WHITE, "bold", bg=PANEL
            ).pack(pady=3)

            label(
                item,
                f'{day["rain"]}% rain',
                9, MUTED, bg=PANEL
            ).pack(pady=(0, 8))


# ============================================================
# MAIN WINDOW
# ============================================================

header = tk.Frame(root, bg=BG, height=72)
header.pack(fill="x", padx=34, pady=(18, 4))
header.pack_propagate(False)

brand = tk.Frame(header, bg=BG)
brand.pack(side="left", fill="y")

label(
    brand, "AURORA", 21, CYAN, "bold", bg=BG
).pack(side="left", padx=(0, 8), pady=12)

label(
    brand, "DRIVE OS", 17, WHITE, bg=BG
).pack(side="left", pady=14)

header_right = tk.Frame(header, bg=BG)
header_right.pack(side="right", fill="y")

clock_label = label(
    header_right, "", 13, WHITE, "bold", bg=BG
)
clock_label.pack(side="right", padx=(20, 0), pady=22)

label(
    header_right, "●  SYSTEM ONLINE",
    10, GREEN, "bold", bg=BG
).pack(side="right", pady=22)


def update_clock():
    clock_label.config(
        text=datetime.now().strftime("%a  %I:%M %p")
    )
    root.after(1000, update_clock)


divider = tk.Frame(root, bg="#182A43", height=1)
divider.pack(fill="x", padx=34, pady=(0, 14))

body = tk.Frame(root, bg=BG)
body.pack(
    fill="both",
    expand=True,
    padx=25,
    pady=(0, 24)
)

sidebar = tk.Frame(body, bg=BG, width=205)
sidebar.pack(
    side="left",
    fill="y",
    padx=(0, 22)
)
sidebar.pack_propagate(False)

content = tk.Frame(body, bg=BG)
content.pack(
    side="left",
    fill="both",
    expand=True
)


# ============================================================
# SIDEBAR
# ============================================================

label(
    sidebar, "YOUR VEHICLE",
    9, MUTED, "bold", bg=BG
).pack(
    anchor="w",
    padx=12,
    pady=(12, 16)
)

nav_buttons = {}


def nav_to(page):
    global current_page
    current_page = page

    for name, btn in nav_buttons.items():
        btn.config(
            bg=PANEL2 if name == page else BG,
            fg=CYAN if name == page else MUTED
        )

    clear_content()

    if page == "HOME":
        draw_home()
    elif page == "MUSIC":
        draw_music()
    elif page == "NAVIGATION":
        draw_navigation()
    elif page == "VEHICLE":
        draw_vehicle()
    elif page == "FUEL":
        draw_fuel()


def add_nav_item(name, symbol):
    b = tk.Button(
        sidebar,
        text=f"  {symbol}     {name}",
        command=lambda: nav_to(name),
        font=("Segoe UI", 11, "bold"),
        fg=MUTED,
        bg=BG,
        activebackground=PANEL2,
        activeforeground=CYAN,
        relief="flat",
        bd=0,
        anchor="w",
        padx=12,
        pady=15,
        cursor="hand2"
    )

    b.pack(fill="x", pady=3)
    nav_buttons[name] = b


add_nav_item("HOME", "⌂")
add_nav_item("NAVIGATION", "⌖")
add_nav_item("MUSIC", "♫")
add_nav_item("VEHICLE", "◈")
add_nav_item("FUEL", "⛽")

label(sidebar, "APPEARANCE", 8, MUTED, "bold", bg=BG).pack(anchor="w", padx=12, pady=(24, 7))
button(sidebar, "◐  Light / Dark mode", toggle_theme).pack(fill="x", padx=5, pady=3)
button(sidebar, "◉  Interface color", choose_interface_color).pack(fill="x", padx=5, pady=3)
label(
    sidebar, "AURORA INTERFACE",
    8, MUTED, "bold", bg=BG
).pack(anchor="w", padx=12, pady=(18, 8))

label(
    sidebar,
    "Connected\nReady for the road",
    10, GREEN, bg=BG, justify="left"
).pack(anchor="w", padx=12)

label(
    sidebar, "VERSION 3.0",
    8, "#50647F", bg=BG
).pack(side="bottom", anchor="w", padx=12, pady=15)


# ============================================================
# HOME PAGE
# ============================================================

def draw_home():
    global weather_status
    global weather_temp
    global weather_icon
    global weather_description
    global weather_details
    global forecast_frame
    global hourly_frame
    global weather_city_entry

    clear_content()

    label(
        content, "Good afternoon.",
        28, WHITE, "bold", bg=BG
    ).pack(anchor="w", pady=(10, 0))

    label(
        content,
        "Your drive, your music, your world.",
        12, MUTED, bg=BG
    ).pack(anchor="w", pady=(3, 12))
    top = tk.Frame(content, bg=BG)
    top.pack(fill="x")

    # Weather panel
    weather_panel = tk.Frame(top, bg=PANEL)
    weather_panel.pack(
        side="left",
        fill="both",
        expand=True,
        padx=(0, 12)
    )

    weather_top = tk.Frame(weather_panel, bg=PANEL)
    weather_top.pack(
        fill="x",
        padx=22,
        pady=(18, 5)
    )

    label(
        weather_top, "OUTSIDE CONDITIONS",
        10, MUTED, "bold", bg=PANEL
    ).pack(side="left")

    button(
        weather_top, "↻ Refresh",
        refresh_weather
    ).pack(side="right")

    weather_status = label(
        weather_panel,
        "Getting local weather...",
        9, MUTED, bg=PANEL
    )
    weather_status.pack(
        anchor="w",
        padx=22,
        pady=(3, 5)
    )

    weather_main = tk.Frame(weather_panel, bg=PANEL)
    weather_main.pack(fill="x", padx=22, pady=3)

    weather_icon = label(
        weather_main, "☁",
        43, CYAN, bg=PANEL
    )
    weather_icon.pack(side="left", padx=(0, 20))

    weather_temp = label(
        weather_main, "--°",
        43, WHITE, "bold", bg=PANEL
    )
    weather_temp.pack(side="left")

    weather_description = label(
        weather_panel,
        "Waiting for conditions...",
        13, WHITE, "bold", bg=PANEL
    )
    weather_description.pack(
        anchor="w",
        padx=22,
        pady=(0, 3)
    )

    weather_details = label(
        weather_panel, "",
        10, MUTED, bg=PANEL
    )
    weather_details.pack(
        anchor="w",
        padx=22,
        pady=(0, 12)
    )

    label(
        weather_panel, "NEXT 8 HOURS",
        9, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=(0, 6))

    hourly_frame = tk.Frame(weather_panel, bg=PANEL)
    hourly_frame.pack(fill="x", padx=18, pady=(0, 12))

    city_row = tk.Frame(weather_panel, bg=PANEL)
    city_row.pack(
        fill="x",
        padx=22,
        pady=(0, 16)
    )

    label(
        city_row, "Location:",
        9, MUTED, bg=PANEL
    ).pack(side="left")

    weather_city_entry = tk.Entry(
        city_row,
        font=("Segoe UI", 10),
        bg=PANEL2,
        fg=WHITE,
        insertbackground=WHITE,
        relief="flat",
        width=18
    )
    weather_city_entry.insert(0, WEATHER_CITY)
    weather_city_entry.pack(
        side="left",
        padx=8,
        ipady=5
    )

    button(
        city_row, "Set",
        refresh_weather,
        accent=True
    ).pack(side="left")

    # Forecast
    forecast_panel = tk.Frame(top, bg=PANEL)
    forecast_panel.pack(
        side="left",
        fill="both",
        expand=True
    )

    label(
        forecast_panel, "5-DAY FORECAST",
        10, MUTED, "bold", bg=PANEL
    ).pack(
        anchor="w",
        padx=20,
        pady=(20, 10)
    )

    forecast_frame = tk.Frame(
        forecast_panel,
        bg=PANEL
    )
    forecast_frame.pack(
        fill="both",
        expand=True,
        padx=12,
        pady=(0, 12)
    )

    # Lower section
    lower = tk.Frame(content, bg=BG)
    lower.pack(
        fill="both",
        expand=True,
        pady=(18, 0)
    )

    music_panel = tk.Frame(lower, bg=PANEL)
    music_panel.pack(
        side="left",
        fill="both",
        expand=True,
        padx=(0, 12)
    )

    label(
        music_panel, "YOUR MUSIC",
        10, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=(20, 8))

    label(
        music_panel, "Soundtrack for the journey.",
        18, WHITE, "bold", bg=PANEL
    ).pack(anchor="w", padx=22)

    home_song_name = (
        os.path.basename(songs[song_index])
        if 0 <= song_index < len(songs)
        else "No song selected"
    )

    label(
        music_panel, home_song_name,
        11, CYAN, bg=PANEL
    ).pack(anchor="w", padx=22, pady=8)

    music_actions = tk.Frame(music_panel, bg=PANEL)
    music_actions.pack(anchor="w", padx=22, pady=12)

    button(
        music_actions, "♫ Open Music",
        lambda: nav_to("MUSIC"),
        accent=True
    ).pack(side="left", padx=(0, 8))

    button(
        music_actions, "▶ Play",
        play_song
    ).pack(side="left")

    visual_panel = tk.Frame(lower, bg=PANEL)
    visual_panel.pack(
        side="left",
        fill="both",
        expand=True
    )

    label(
        visual_panel, "AUDIO ATMOSPHERE",
        10, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=(20, 6))

    label(
        visual_panel, "Immersive sound.",
        18, WHITE, "bold", bg=PANEL
    ).pack(anchor="w", padx=22)

    mini_canvas = tk.Canvas(
        visual_panel,
        bg=PANEL,
        highlightthickness=0,
        height=115
    )
    mini_canvas.pack(
        fill="x",
        padx=18,
        pady=12
    )

    def animate_home():
        if not widget_alive(mini_canvas):
            return

        mini_canvas.delete("all")
        width = max(100, mini_canvas.winfo_width())

        for i in range(35):
            x = 8 + i * (width - 16) / 35
            height = (
                random.randint(8, 72)
                if playing
                else random.randint(4, 18)
            )

            mini_canvas.create_line(
                x,
                80 - height,
                x,
                80 + height / 3,
                fill=CYAN if i % 3 else BLUE,
                width=3,
                capstyle=tk.ROUND
            )

        mini_canvas.after(130, animate_home)

    animate_home()
    refresh_weather()


# ============================================================
# MUSIC PAGE
# ============================================================

def draw_music():
    global playlist, current_song_label
    global status_label, play_button
    global seek_scale, time_label

    clear_content()

    label(
        content, "Your music.",
        28, WHITE, "bold", bg=BG
    ).pack(anchor="w", pady=(10, 0))

    label(
        content,
        "A little atmosphere for every mile.",
        12, MUTED, bg=BG
    ).pack(anchor="w", pady=(3, 8))
    main = tk.Frame(content, bg=BG)
    main.pack(fill="both", expand=True)

    player = tk.Frame(main, bg=PANEL)
    player.pack(
        side="left",
        fill="both",
        expand=True,
        padx=(0, 14)
    )

    playlist_panel = tk.Frame(main, bg=PANEL)
    playlist_panel.pack(
        side="left",
        fill="both",
        expand=True
    )

    label(
        player, "NOW PLAYING",
        10, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=25, pady=(25, 12))

    artwork = tk.Canvas(
        player,
        width=240,
        height=190,
        bg=PANEL,
        highlightthickness=0
    )
    artwork.pack(pady=8)

    artwork.create_oval(
        45, 5, 195, 155,
        fill="#112E50", outline=""
    )
    artwork.create_oval(
        65, 25, 175, 135,
        fill="#0C1C32",
        outline=CYAN,
        width=2
    )
    artwork.create_oval(
        94, 54, 146, 106,
        fill=BLUE, outline=""
    )
    artwork.create_oval(
        111, 71, 129, 89,
        fill=WHITE, outline=""
    )
    artwork.create_arc(
        25, 10, 215, 185,
        start=210, extent=115,
        outline=CYAN,
        width=2,
        style="arc"
    )

    current_song_label = label(
        player, "No song selected",
        17, WHITE, "bold", bg=PANEL
    )
    current_song_label.pack(pady=(12, 4), padx=20)

    status_label = label(
        player, "READY",
        9, MUTED, "bold", bg=PANEL
    )
    status_label.pack(pady=(0, 12))

    seek_scale = tk.Scale(
        player,
        from_=0,
        to=100,
        orient="horizontal",
        showvalue=0,
        resolution=1,
        bg=PANEL,
        fg=CYAN,
        troughcolor="#263D5A",
        activebackground=CYAN,
        highlightthickness=0,
        bd=0,
        sliderrelief="flat"
    )
    seek_scale.pack(
        fill="x",
        padx=30,
        pady=(8, 0)
    )
    seek_scale.bind(
        "<ButtonPress-1>",
        seek_press
    )
    seek_scale.bind(
        "<ButtonRelease-1>",
        seek_release
    )

    time_label = label(
        player, "0:00 / 0:00",
        9, MUTED, bg=PANEL
    )
    time_label.pack(
        anchor="e",
        padx=32,
        pady=(0, 12)
    )

    controls = tk.Frame(player, bg=PANEL)
    controls.pack(pady=10)

    button(
        controls, "⏮", previous_song
    ).pack(side="left", padx=5)

    play_button = button(
        controls, "▶", play_song, accent=True
    )
    play_button.config(
        font=("Segoe UI", 16, "bold"),
        padx=19,
        pady=10
    )
    play_button.pack(side="left", padx=5)

    button(
        controls, "⏹", stop_song
    ).pack(side="left", padx=5)

    button(
        controls, "⏭", next_song
    ).pack(side="left", padx=5)

    skip_row = tk.Frame(player, bg=PANEL)
    skip_row.pack(pady=(8, 20))

    button(
        skip_row, "↻ 15 SEC",
        lambda: seek_to(audio_position - 15)
    ).pack(side="left", padx=5)

    button(
        skip_row, "+15 SEC ↠",
        skip_forward
    ).pack(side="left", padx=5)

    label(
        playlist_panel, "PLAYLIST",
        10, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=(25, 5))

    label(
        playlist_panel, "Your library",
        20, WHITE, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=(0, 14))

    playlist = tk.Listbox(
        playlist_panel,
        bg=PANEL,
        fg=WHITE,
        selectbackground="#164D78",
        selectforeground=WHITE,
        font=("Segoe UI", 10),
        relief="flat",
        bd=0,
        highlightthickness=0,
        activestyle="none"
    )
    playlist.pack(
        fill="both",
        expand=True,
        padx=18,
        pady=8
    )
    playlist.bind(
        "<Double-Button-1>",
        playlist_double_click
    )

    playlist_actions = tk.Frame(
        playlist_panel,
        bg=PANEL
    )
    playlist_actions.pack(
        fill="x",
        padx=18,
        pady=(8, 20)
    )

    button(
        playlist_actions, "+ Add Songs",
        add_songs,
        accent=True
    ).pack(side="left", padx=(0, 7))

    button(
        playlist_actions, "Remove",
        remove_song
    ).pack(side="left")

    refresh_playlist()
    update_music_display()


# ============================================================
# NAVIGATION PAGE
# ============================================================

def draw_navigation():
    global map_canvas, destination_entry, route_info
    global origin_entry, fuel_type_var, tank_capacity_entry
    global mpg_entry, fuel_price_entry, google_places_key_entry, planner_results, planner_status

    clear_content()

    label(
        content, "Navigation & fuel planner.",
        26, WHITE, "bold", bg=BG
    ).pack(anchor="w", pady=(8, 0))
    label(
        content,
        "Plan multiple stops, estimate fuel use, and find nearby fuel stations.",
        11, MUTED, bg=BG
    ).pack(anchor="w", pady=(3, 7))
    main = tk.Frame(content, bg=BG)
    main.pack(fill="both", expand=True)

    map_area = tk.Frame(main, bg="#0B1727")
    map_area.pack(side="left", fill="both", expand=True, padx=(0, 12))
    map_canvas = tk.Canvas(map_area, bg="#0B1727", highlightthickness=0,
                           cursor="hand2")
    map_canvas.pack(fill="both", expand=True)
    # Dragging pans the complete map layer: tiles, route, and all markers.
    map_canvas.bind("<ButtonPress-1>", start_map_drag)
    map_canvas.bind("<B1-Motion>", move_map_drag)
    map_canvas.bind("<ButtonRelease-1>", end_map_drag)
    # Mouse-wheel zoom works on Windows/macOS and Linux mouse wheels.
    map_canvas.bind("<MouseWheel>", map_mousewheel)
    map_canvas.bind("<Button-4>", lambda event: change_zoom(0.5))
    map_canvas.bind("<Button-5>", lambda event: change_zoom(-0.5))

    # Floating zoom controls stay over the map without taking space from it.
    map_zoom_controls = tk.Frame(map_area, bg=PANEL, bd=0,
                                 highlightthickness=1, highlightbackground=CYAN)
    map_zoom_controls.place(relx=1.0, x=-14, y=14, anchor="ne")
    zoom_in_button = button(map_zoom_controls, "+", lambda: change_zoom(0.5), accent=True)
    zoom_in_button.configure(font=("Segoe UI", 14, "bold"), padx=13, pady=2)
    zoom_in_button.pack(fill="x")
    zoom_out_button = button(map_zoom_controls, "−", lambda: change_zoom(-0.5))
    zoom_out_button.configure(font=("Segoe UI", 14, "bold"), padx=13, pady=2)
    zoom_out_button.pack(fill="x")
    zoom_reset_button = button(map_zoom_controls, "Reset", reset_map_zoom)
    zoom_reset_button.configure(font=("Segoe UI", 8, "bold"), padx=8, pady=5)
    zoom_reset_button.pack(fill="x")

    # Scrollable planner column keeps all controls accessible on smaller screens.
    panel = tk.Frame(main, bg=PANEL, width=365)
    panel.pack(side="right", fill="y")
    panel.pack_propagate(False)
    panel_canvas = tk.Canvas(panel, bg=PANEL, highlightthickness=0, bd=0)
    panel_scroll = tk.Scrollbar(panel, orient="vertical", command=panel_canvas.yview)
    panel_canvas.configure(yscrollcommand=panel_scroll.set)
    panel_scroll.pack(side="right", fill="y")
    panel_canvas.pack(side="left", fill="both", expand=True)
    controls = tk.Frame(panel_canvas, bg=PANEL)
    window_id = panel_canvas.create_window((0, 0), window=controls, anchor="nw")
    controls.bind("<Configure>", lambda event: panel_canvas.configure(
        scrollregion=panel_canvas.bbox("all")))
    panel_canvas.bind("<Configure>", lambda event: panel_canvas.itemconfigure(
        window_id, width=event.width))

    def section_title(text):
        label(controls, text, 9, CYAN, "bold", bg=PANEL).pack(
            anchor="w", padx=15, pady=(15, 6))

    section_title("STARTING LOCATION")
    origin_entry = tk.Entry(
        controls, bg=PANEL2, fg=WHITE, insertbackground=WHITE,
        relief="flat", font=("Segoe UI", 10)
    )
    origin_entry.pack(fill="x", padx=15, ipady=8)
    # Start in Richland; GPS can replace this with the vehicle position.
    origin_entry.insert(0, "Richland, Michigan, USA")
    button(controls, "Use vehicle GPS location", read_vehicle_gps).pack(
        fill="x", padx=15, pady=(6, 0))
    label(controls, "Map starts in Richland, Michigan. Connect a GPS receiver through gpsd on localhost:2947 to use the vehicle's live coordinates.",
          8, MUTED, bg=PANEL, wraplength=320, justify="left").pack(
              anchor="w", padx=15, pady=(4, 0))

    section_title("DESTINATIONS  •  ONE PER LINE")
    destination_entry = tk.Text(
        controls, height=4, bg=PANEL2, fg=WHITE,
        insertbackground=WHITE, relief="flat",
        font=("Segoe UI", 10), wrap="word"
    )
    destination_entry.pack(fill="x", padx=15)
    if route_destination:
        destination_entry.insert("1.0", route_destination)

    button(controls, "Calculate route & fuel", find_route, accent=True).pack(
        fill="x", padx=15, pady=(10, 5))
    button(controls, "Find nearest gas stations", find_nearby_stations_only).pack(
        fill="x", padx=15, pady=(0, 8))

    section_title("YOUR VEHICLE")
    fuel_type_var = tk.StringVar(value=fuel_grade)
    tk.OptionMenu(
        controls, fuel_type_var,
        "Regular unleaded", "Midgrade", "Premium", "Diesel"
    ).pack(fill="x", padx=15)

    vehicle_grid = tk.Frame(controls, bg=PANEL)
    vehicle_grid.pack(fill="x", padx=15, pady=(8, 0))
    left = tk.Frame(vehicle_grid, bg=PANEL)
    right = tk.Frame(vehicle_grid, bg=PANEL)
    left.pack(side="left", fill="x", expand=True, padx=(0, 5))
    right.pack(side="left", fill="x", expand=True, padx=(5, 0))
    label(left, "TANK SIZE (GAL)", 8, MUTED, "bold", bg=PANEL).pack(anchor="w")
    tank_capacity_entry = tk.Entry(left, bg=PANEL2, fg=WHITE, insertbackground=WHITE,
                                   relief="flat", font=("Segoe UI", 10))
    tank_capacity_entry.pack(fill="x", ipady=7, pady=(4, 0))
    tank_capacity_entry.insert(0, str(fuel_tank_capacity) if fuel_tank_capacity else "")
    label(right, "FUEL ECONOMY (MPG)", 8, MUTED, "bold", bg=PANEL).pack(anchor="w")
    mpg_entry = tk.Entry(right, bg=PANEL2, fg=WHITE, insertbackground=WHITE,
                         relief="flat", font=("Segoe UI", 10))
    mpg_entry.pack(fill="x", ipady=7, pady=(4, 0))
    mpg_entry.insert(0, str(fuel_economy_mpg) if fuel_economy_mpg else "")

    label(controls, "Price for selected fuel ($ per gallon)",
          8, MUTED, bg=PANEL).pack(anchor="w", padx=15, pady=(10, 4))
    fuel_price_entry = tk.Entry(controls, bg=PANEL2, fg=WHITE,
                                insertbackground=WHITE, relief="flat",
                                font=("Segoe UI", 10))
    fuel_price_entry.pack(fill="x", padx=15, ipady=7)
    fuel_price_entry.insert(0, "3.25")
    section_title("LIVE STATION FUEL PRICES")
    label(controls, "Google Places API key (optional)", 8, MUTED, bg=PANEL).pack(
        anchor="w", padx=15, pady=(0, 4))
    google_places_key_entry = tk.Entry(controls, bg=PANEL2, fg=WHITE,
        insertbackground=WHITE, relief="flat", font=("Segoe UI", 9), show="•")
    google_places_key_entry.pack(fill="x", padx=15, ipady=7)
    label(controls, "With a Google Places API key and billing enabled, the planner requests published station fuelPrices when available. Otherwise it shows station locations only. Satellite images do not contain dependable live pump prices.",
          8, ORANGE, bg=PANEL, wraplength=320, justify="left").pack(
              anchor="w", padx=15, pady=(4, 0))

    section_title("ROUTE SUMMARY & FUEL REQUIRED")
    route_info = label(controls, "Enter a starting point and one or more destinations, then calculate.",
                       9, MUTED, bg=PANEL, wraplength=320, justify="left")
    route_info.pack(anchor="w", padx=15, pady=(0, 5))
    planner_status = label(controls, "Ready", 9, MUTED, bg=PANEL,
                           wraplength=320, justify="left")
    planner_status.pack(anchor="w", padx=15, pady=4)
    planner_results = tk.Frame(controls, bg=PANEL)
    planner_results.pack(fill="x", padx=15, pady=(2, 12))

    section_title("NEAREST GAS STATIONS")
    label(controls,
          "Nearest mapped stations are searched within 15 km of your selected starting point and plotted on the same map. Station distances are straight-line; route distances use road geometry.",
          8, MUTED, bg=PANEL, wraplength=320, justify="left").pack(
              anchor="w", padx=15, pady=(0, 8))
    draw_map()


def _osm_tile_number(lat, lon, zoom_level):
    lat = max(-85.05112878, min(85.05112878, lat))
    n = 2 ** zoom_level
    x = (lon + 180.0) / 360.0 * n
    lat_rad = math.radians(lat)
    y = (1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n
    return x, y


def _tile_image(z, x, y):
    key = (z, x, y)
    if key in map_tile_cache:
        return map_tile_cache[key]
    n = 2 ** z
    if y < 0 or y >= n:
        return None
    x = x % n
    url = f"https://tile.openstreetmap.org/{z}/{x}/{y}.png"
    request = urllib.request.Request(
        url, headers={"User-Agent": "AuroraDriveOS/2.3 (OpenStreetMap tile map)"}
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        raw = response.read()
    image = tk.PhotoImage(data=base64.b64encode(raw))
    map_tile_cache[key] = image
    return image


def start_map_drag(event):
    """Remember the pointer position when the user starts dragging the map."""
    global map_drag_last
    if not widget_alive(map_canvas):
        return
    map_drag_last = (event.x, event.y)
    map_canvas.configure(cursor="fleur")


def move_map_drag(event):
    """Pan the map smoothly while keeping tiles and overlays aligned."""
    global map_pan_x, map_pan_y, map_drag_last
    if map_drag_last is None or not widget_alive(map_canvas):
        return
    dx = event.x - map_drag_last[0]
    dy = event.y - map_drag_last[1]
    if dx or dy:
        map_pan_x += dx
        map_pan_y += dy
        map_drag_last = (event.x, event.y)
        draw_map()


def end_map_drag(event=None):
    """Finish a map drag and restore the normal grab cursor."""
    global map_drag_last
    map_drag_last = None
    if widget_alive(map_canvas):
        map_canvas.configure(cursor="hand2")


def reset_map_pan():
    """Center the map again after a new search or route is loaded."""
    global map_pan_x, map_pan_y, map_drag_last
    map_pan_x = 0.0
    map_pan_y = 0.0
    map_drag_last = None


def draw_map():
    """Render real OpenStreetMap road tiles, then overlay the OSRM route/stations."""
    global map_tile_images
    if not widget_alive(map_canvas):
        return
    map_canvas.delete("all")
    w = max(map_canvas.winfo_width(), 500)
    h = max(map_canvas.winfo_height(), 400)
    light = THEME_MODE == "light"
    fallback = "#F1F5F9" if light else "#091525"
    map_canvas.configure(bg=fallback)

    coords = list(map_route_geometry)
    if map_origin_data:
        coords.append((map_origin_data["lon"], map_origin_data["lat"]))
    coords.extend((item["lon"], item["lat"]) for item in map_stations_data)
    coords.extend((item["lon"], item["lat"]) for item in map_destination_points)
    if not coords:
        center_lon, center_lat = -85.455, 42.376  # Richland, Michigan
        coords = [(center_lon, center_lat)]
    else:
        center_lon = (min(pt[0] for pt in coords) + max(pt[0] for pt in coords)) / 2
        center_lat = (min(pt[1] for pt in coords) + max(pt[1] for pt in coords)) / 2

    # Select a tile zoom that keeps the complete route in the visible map area.
    lon_span = max(max(pt[0] for pt in coords) - min(pt[0] for pt in coords), 0.002)
    lat_span = max(max(pt[1] for pt in coords) - min(pt[1] for pt in coords), 0.002)
    target_pixels = max(256, min(w, h) * 0.78)
    zoom_level = 16
    for candidate in range(16, 8, -1):
        px_per_lon = (256 * (2 ** candidate)) / 360.0
        px_per_lat = px_per_lon / max(0.2, math.cos(math.radians(center_lat)))
        if max(lon_span * px_per_lat, lat_span * px_per_lon) <= target_pixels:
            zoom_level = candidate
            break
    zoom_level = max(8, min(18, zoom_level + int(round((zoom - 1.0) * 2))))

    center_tx, center_ty = _osm_tile_number(center_lat, center_lon, zoom_level)
    center_px, center_py = center_tx * 256, center_ty * 256
    # Subtract pan offsets so the map content follows the pointer.
    left_px = center_px - w / 2 - map_pan_x
    top_py = center_py - h / 2 - map_pan_y
    first_x, first_y = math.floor(left_px / 256), math.floor(top_py / 256)
    last_x = math.floor((left_px + w) / 256)
    last_y = math.floor((top_py + h) / 256)
    map_tile_images = []
    try:
        for ty in range(first_y, last_y + 1):
            for tx in range(first_x, last_x + 1):
                tile = _tile_image(zoom_level, tx, ty)
                if tile is not None:
                    map_tile_images.append(tile)
                    map_canvas.create_image(
                        tx * 256 - left_px, ty * 256 - top_py,
                        image=tile, anchor="nw"
                    )
    except Exception as exc:
        map_canvas.create_rectangle(0, 0, w, h, fill=fallback, outline="")
        map_canvas.create_text(
            w / 2, h / 2,
            text="Map tiles unavailable. Check your internet connection.\n" + str(exc)[:100],
            fill=WHITE, justify="center", font=("Segoe UI", 10)
        )

    def xy(lon, lat):
        tx, ty = _osm_tile_number(lat, lon, zoom_level)
        return tx * 256 - left_px, ty * 256 - top_py

    # Route geometry returned by OSRM follows actual roads.
    if len(map_route_geometry) >= 2:
        line = []
        for lon, lat in map_route_geometry:
            line.extend(xy(lon, lat))
        map_canvas.create_line(*line, fill="#07518A", width=10,
                               capstyle=tk.ROUND, joinstyle=tk.ROUND)
        map_canvas.create_line(*line, fill=CYAN, width=4,
                               capstyle=tk.ROUND, joinstyle=tk.ROUND)
    text_color = "#26384B" if light else WHITE
    if map_origin_data:
        ox, oy = xy(map_origin_data["lon"], map_origin_data["lat"])
        map_canvas.create_oval(ox-10, oy-10, ox+10, oy+10,
                               fill=GREEN, outline=WHITE, width=2)
        map_canvas.create_text(ox+13, oy-13, text="START", anchor="w",
                               fill=text_color, font=("Segoe UI", 8, "bold"))
    for i, station in enumerate(map_stations_data, 1):
        sx, sy = xy(station["lon"], station["lat"])
        map_canvas.create_oval(sx-6, sy-6, sx+6, sy+6,
                               fill=ORANGE, outline=WHITE, width=1)
        map_canvas.create_text(sx+9, sy+1, text=f"GAS {i}", anchor="w",
                               fill=text_color, font=("Segoe UI", 8, "bold"))
    for i, point in enumerate(map_destination_points, 1):
        dx, dy = xy(point["lon"], point["lat"])
        map_canvas.create_oval(dx-8, dy-8, dx+8, dy+8,
                               fill=ACCENT_COLOR, outline=WHITE, width=2)
        map_canvas.create_text(dx+11, dy-11, text=f"STOP {i}", anchor="w",
                               fill=text_color, font=("Segoe UI", 8, "bold"))
    map_canvas.create_text(14, 14, anchor="nw",
                           text="OPENSTREETMAP  •  REAL-WORLD ROADS",
                           fill=text_color, font=("Segoe UI", 9, "bold"))
    map_canvas.create_text(14, h-12, anchor="sw",
                           text="© OpenStreetMap contributors  •  Route geometry: OSRM",
                           fill=text_color, font=("Segoe UI", 8))

def _http_json(url, timeout=18, method="GET", payload=None):
    data = None if payload is None else payload.encode("utf-8")
    request = urllib.request.Request(
        url, data=data,
        headers={"User-Agent": "AuroraDriveOS/2.2 (navigation fuel planner)"},
        method=method
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def geocode_place(place):
    # Accept direct GPS coordinates as "latitude, longitude".
    try:
        parts = [float(part.strip()) for part in place.split(",")]
        if len(parts) == 2 and -90 <= parts[0] <= 90 and -180 <= parts[1] <= 180:
            return {"name": place, "lat": parts[0], "lon": parts[1]}
    except (ValueError, TypeError):
        pass
    query = urllib.parse.urlencode({"q": place, "format": "jsonv2", "limit": 1})
    results = _http_json("https://nominatim.openstreetmap.org/search?" + query)
    if not results:
        raise ValueError(f"Could not find location: {place}")
    return {"name": place, "lat": float(results[0]["lat"]),
            "lon": float(results[0]["lon"])}


def haversine_miles(lat1, lon1, lat2, lon2):
    radius = 3958.7613
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * radius * math.asin(math.sqrt(a))


def get_route_legs(locations):
    coordinate_text = ";".join(f'{point["lon"]},{point["lat"]}' for point in locations)
    url = ("https://router.project-osrm.org/route/v1/driving/" + coordinate_text
           + "?overview=full&geometries=geojson&steps=true")
    data = _http_json(url, timeout=25)
    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError("The routing service could not calculate this journey.")
    legs = data["routes"][0].get("legs", [])
    geometry=data["routes"][0].get("geometry",{}).get("coordinates",[])
    return {"legs":[{"miles":leg["distance"]/1609.344,"minutes":leg["duration"]/60,
                     "steps":[step.get("maneuver",{}) for step in leg.get("steps",[])]}
                    for leg in legs],
            "geometry": [(float(pt[0]),float(pt[1])) for pt in geometry]}


def find_nearby_fuel_stations(origin, google_api_key="", fuel_type="Regular unleaded"):
    # Google Places can return current published fuelPrices; OSM is the location-only fallback.
    if google_api_key:
        try:
            headers = {"Content-Type": "application/json",
                       "X-Goog-Api-Key": google_api_key,
                       "X-Goog-FieldMask": "places.id,places.displayName,places.formattedAddress,places.location"}
            payload = json.dumps({
                "includedTypes": ["gas_station"],
                "maxResultCount": 10,
                "locationRestriction": {"circle": {
                    "center": {"latitude": origin["lat"], "longitude": origin["lon"]},
                    "radius": 15000
                }}
            }).encode("utf-8")
            request = urllib.request.Request(
                "https://places.googleapis.com/v1/places:searchNearby", data=payload,
                headers=headers, method="POST")
            with urllib.request.urlopen(request, timeout=25) as response:
                places = json.loads(response.read().decode("utf-8")).get("places", [])
            stations = []
            fuel_enum = {
                "Regular unleaded": "REGULAR_UNLEADED",
                "Midgrade": "MIDGRADE",
                "Premium": "PREMIUM",
                "Diesel": "DIESEL"
            }.get(fuel_type, "REGULAR_UNLEADED")
            for place in places:
                loc = place.get("location", {})
                lat, lon = loc.get("latitude"), loc.get("longitude")
                if lat is None or lon is None:
                    continue
                station = {
                    "name": place.get("displayName", {}).get("text", "Fuel station"),
                    "brand": "", "address": place.get("formattedAddress", ""),
                    "lat": float(lat), "lon": float(lon),
                    "miles": haversine_miles(origin["lat"], origin["lon"], float(lat), float(lon)),
                    "price": None, "price_updated": ""
                }
                # Fuel prices are only returned for stations/data that Google has them for.
                try:
                    detail_url = "https://places.googleapis.com/v1/places/" + place["id"]
                    detail_req = urllib.request.Request(detail_url,
                        headers={"X-Goog-Api-Key": google_api_key,
                                 "X-Goog-FieldMask": "fuelOptions.fuelPrices"})
                    with urllib.request.urlopen(detail_req, timeout=15) as response:
                        detail = json.loads(response.read().decode("utf-8"))
                    prices = detail.get("fuelOptions", {}).get("fuelPrices", [])
                    match = next((item for item in prices if item.get("type") == fuel_enum), None)
                    if match:
                        p = match.get("price", {})
                        amount = float(p.get("units", 0)) + float(p.get("nanos", 0)) / 1_000_000_000
                        station["price"] = amount
                        station["price_updated"] = match.get("updateTime", "")
                except Exception:
                    pass
                stations.append(station)
            stations.sort(key=lambda item: item["miles"])
            if stations:
                return stations[:5]
        except Exception:
            # Invalid/unavailable API key falls back to public mapped station locations.
            pass

    query = (f'[out:json][timeout:20];(node["amenity"="fuel"](around:15000,{origin["lat"]},{origin["lon"]});'
             f'way["amenity"="fuel"](around:15000,{origin["lat"]},{origin["lon"]});'
             f'relation["amenity"="fuel"](around:15000,{origin["lat"]},{origin["lon"]}););out center tags;')
    encoded = urllib.parse.urlencode({"data": query})
    data = _http_json("https://overpass-api.de/api/interpreter?" + encoded, timeout=30)
    stations = []
    for item in data.get("elements", []):
        tags = item.get("tags", {})
        lat = item.get("lat", item.get("center", {}).get("lat"))
        lon = item.get("lon", item.get("center", {}).get("lon"))
        if lat is None or lon is None:
            continue
        stations.append({
            "name": tags.get("name", "Fuel station"), "brand": tags.get("brand", ""),
            "address": " ".join(filter(None, [tags.get("addr:housenumber"),
                tags.get("addr:street"), tags.get("addr:city")])),
            "lat": float(lat), "lon": float(lon),
            "miles": haversine_miles(origin["lat"], origin["lon"], float(lat), float(lon)),
            "price": None, "price_updated": ""
        })
    stations.sort(key=lambda station: station["miles"])
    return stations[:5]


def read_vehicle_gps():
    """Read a GPS fix from a local gpsd service (common on Linux/Raspberry Pi)."""
    if not widget_alive(origin_entry):
        return
    try:
        with socket.create_connection(("127.0.0.1", 2947), timeout=3) as sock:
            sock.settimeout(5)
            sock.sendall(b'?WATCH={"enable":true,"json":true};\n')
            buffer = b""
            deadline = datetime.now().timestamp() + 5
            while datetime.now().timestamp() < deadline:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                buffer += chunk
                for line in buffer.splitlines():
                    try:
                        packet = json.loads(line.decode("utf-8"))
                    except Exception:
                        continue
                    if packet.get("class") == "TPV" and packet.get("mode", 0) >= 2:
                        lat, lon = packet.get("lat"), packet.get("lon")
                        if lat is not None and lon is not None:
                            root.after(0, lambda: (origin_entry.delete(0, "end"),
                                origin_entry.insert(0, f"{lat:.6f}, {lon:.6f}"),
                                planner_status.config(text="GPS fix received from gpsd.", fg=GREEN)))
                            return
            raise RuntimeError("GPS receiver did not provide a position fix.")
    except Exception as error:
        messagebox.showwarning("Vehicle GPS", str(error) + "\n\nConnect a GPS receiver to gpsd, or enter the vehicle's current address/coordinates manually.")


def _planner_worker(origin_text, destinations, fuel_type, tank_capacity, mpg, price, google_api_key):
    try:
        origin = geocode_place(origin_text)
        places = [origin]
        for destination in destinations:
            places.append(geocode_place(destination))
        route_data = get_route_legs(places)
        legs = route_data["legs"]
        stations = find_nearby_fuel_stations(origin, google_api_key, fuel_type)

        route_rows = []
        total_miles = 0.0
        total_gallons = 0.0
        for index, leg in enumerate(legs):
            gallons = leg["miles"] / mpg
            total_miles += leg["miles"]
            total_gallons += gallons
            route_rows.append({
                "destination": destinations[index],
                "miles": leg["miles"],
                "minutes": leg["minutes"],
                "gallons": gallons,
                "cumulative_gallons": total_gallons,
                "steps": leg.get("steps", [])
            })

        result = {
            "origin": origin_text, "fuel_type": fuel_type,
            "tank_capacity": tank_capacity, "mpg": mpg, "price": price,
            "rows": route_rows, "total_miles": total_miles,
            "total_gallons": total_gallons,
            "total_minutes": sum(leg["minutes"] for leg in legs),
            "full_tank_cost": tank_capacity * price if price is not None else None,
            "trip_cost": total_gallons * price if price is not None else None,
            "stations": stations, "geometry": route_data["geometry"],
            "origin_point": origin, "destination_points": places[1:]
        }
        root.after(0, lambda result=result: show_planner_results(result))
    except Exception as error:
        message = str(error)
        root.after(0, lambda message=message: show_planner_error(message))


def _stations_only_worker(origin_text, fuel_type):
    try:
        origin = geocode_place(origin_text)
        stations = find_nearby_fuel_stations(origin, "", fuel_type)
        result = {"origin": origin, "stations": stations}
        root.after(0, lambda result=result: show_station_only_results(result))
    except Exception as error:
        message = str(error)
        root.after(0, lambda message=message: show_planner_error(message))


def show_station_only_results(result):
    global map_origin_data, map_stations_data, map_route_geometry, map_destination_points
    reset_map_pan()
    map_origin_data = result["origin"]
    map_stations_data = result["stations"]
    map_route_geometry = []
    map_destination_points = []
    if widget_alive(planner_status):
        planner_status.config(text="Nearby station search complete. Locations are mapped; live pump prices may not be available.", fg=GREEN)
    if widget_alive(planner_results):
        for child in planner_results.winfo_children(): child.destroy()
        label(planner_results, "NEAREST FUEL STATIONS", 9, CYAN, "bold", bg=PANEL).pack(anchor="w", pady=4)
        if not map_stations_data:
            label(planner_results, "No mapped stations found within 15 km of this starting point.", 9, ORANGE, bg=PANEL, wraplength=320).pack(anchor="w", pady=4)
        for station in map_stations_data:
            title = station["name"] + (" • " + station["brand"] if station.get("brand") else "")
            detail = f'{station["miles"]:.2f} mi away  •  {station.get("address") or "Address not listed"}'
            label(planner_results, title, 9, WHITE, "bold", bg=PANEL, wraplength=320).pack(anchor="w", pady=(6,1))
            label(planner_results, detail, 8, MUTED, bg=PANEL, wraplength=320).pack(anchor="w")
            button(planner_results, "Open station on map", lambda lat=station["lat"], lon=station["lon"]: webbrowser.open(f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}")).pack(anchor="w", pady=(2,5))
    draw_map()


def find_nearby_stations_only():
    if planner_busy: return
    origin_text = origin_entry.get().strip()
    if not origin_text:
        messagebox.showinfo("Fuel stations", "Enter a starting location first.")
        return
    planner_status.config(text="Searching OpenStreetMap for nearby fuel stations…", fg=CYAN)
    for child in planner_results.winfo_children(): child.destroy()
    threading.Thread(target=_stations_only_worker,
                     args=(origin_text, fuel_type_var.get()), daemon=True).start()


def find_route():
    global route_destination, planner_busy
    global fuel_grade, fuel_tank_capacity, fuel_economy_mpg
    if planner_busy:
        return
    origin_text = origin_entry.get().strip()
    raw_destinations = destination_entry.get("1.0", "end").strip()
    destinations = [part.strip() for line in raw_destinations.splitlines()
                    for part in line.split(";") if part.strip()]
    if not origin_text or not destinations:
        messagebox.showinfo("Route planner", "Enter a starting location and at least one destination.")
        return
    try:
        tank_capacity = float(tank_capacity_entry.get())
        mpg = float(mpg_entry.get())
        price_text = fuel_price_entry.get().strip().replace("$", "")
        price = float(price_text) if price_text else None
        if tank_capacity <= 0 or mpg <= 0 or (price is not None and price < 0):
            raise ValueError
    except ValueError:
        messagebox.showerror("Vehicle settings", "Tank size and MPG must be positive numbers. Fuel price must be zero or higher.")
        return

    route_destination = "\n".join(destinations)
    fuel_type = fuel_type_var.get()
    google_api_key = google_places_key_entry.get().strip() if widget_alive(google_places_key_entry) else ""
    fuel_grade = fuel_type
    fuel_tank_capacity = tank_capacity
    fuel_economy_mpg = mpg
    planner_busy = True
    planner_status.config(text="Looking up locations, road distances, and nearby fuel stations…", fg=CYAN)
    route_info.config(text="Calculating your route and fuel requirements…")
    for child in planner_results.winfo_children():
        child.destroy()
    threading.Thread(
        target=_planner_worker,
        args=(origin_text, destinations, fuel_type, tank_capacity, mpg, price, google_api_key),
        daemon=True
    ).start()


def show_planner_error(message):
    global planner_busy
    planner_busy = False
    if widget_alive(planner_status):
        planner_status.config(text="Could not complete lookup: " + message, fg=ORANGE)


def show_planner_results(result):
    global planner_busy, planner_route_data, map_route_geometry
    global map_stations_data, map_origin_data, map_destination_points
    planner_busy = False
    planner_route_data = result["rows"]
    reset_map_pan()
    map_route_geometry = result.get("geometry",[])
    map_stations_data = result.get("stations",[])
    map_origin_data = result.get("origin_point")
    map_destination_points = result.get("destination_points",[])
    if not widget_alive(planner_results):
        return

    if widget_alive(route_info):
        route_info.config(text=(
            f'{result["total_miles"]:.1f} road miles  •  '
            f'{result["total_minutes"] / 60:.1f} hr estimated driving\n'
            f'{result["total_gallons"]:.2f} gal estimated for all stops'
        ))
    if widget_alive(planner_status):
        planner_status.config(text="Route lookup complete. Station prices appear only when the data provider returns them; check timestamp and confirm at pump.", fg=GREEN)

    def result_line(text, color=WHITE, bold=False):
        label(planner_results, text, 9, color, "bold" if bold else "normal",
              bg=PANEL, justify="left", wraplength=320).pack(anchor="w", pady=3)

    result_line(f'FULL TANK ({result["tank_capacity"]:.1f} gal) • {result["fuel_type"]}', CYAN, True)
    if result["price"] is None:
        result_line("Enter a local $/gal price to calculate tank and trip cost.", ORANGE)
    else:
        result_line(f'Full tank estimate: ${result["full_tank_cost"]:,.2f} at ${result["price"]:.2f}/gal', WHITE, True)
        result_line(f'Estimated trip fuel cost: ${result["trip_cost"]:,.2f}')

    result_line("ROAD ROUTE & GUIDANCE", CYAN, True)
    result_line(f'{len(result.get("geometry", [])):,} road-shape points loaded from OSRM. The route is drawn to geographic scale; live GPS tracking and voice turn-by-turn are not enabled.', MUTED)
    result_line("FUEL NEEDED FOR EACH DESTINATION", CYAN, True)
    for index, row in enumerate(result["rows"], 1):
        result_line(
            f'{index}. {row["destination"]}\n'
            f'   {row["miles"]:.1f} mi  •  {row["minutes"]:.0f} min  •  '
            f'{row["gallons"]:.2f} gal for this leg\n'
            f'   {row["cumulative_gallons"]:.2f} gal used since start'
        )

    maneuvers = []
    for row in result["rows"]:
        for maneuver in row.get("steps", []):
            kind = maneuver.get("type", "continue").replace("_", " ").title()
            modifier = maneuver.get("modifier", "")
            road_name = maneuver.get("name", "")
            instruction = " ".join(part for part in (kind, modifier, ("onto " + road_name) if road_name else "") if part)
            if instruction and instruction.lower() not in ("depart", "arrive"):
                maneuvers.append(instruction)
    if maneuvers:
        result_line("ROAD MANEUVERS", CYAN, True)
        for number, instruction in enumerate(maneuvers[:12], 1):
            result_line(f"{number}. {instruction}")
        if len(maneuvers) > 12:
            result_line(f"+ {len(maneuvers)-12} additional maneuvers", MUTED)

    result_line("NEAREST FUEL STATIONS", CYAN, True)
    if not result["stations"]:
        result_line("No mapped fuel stations found within 15 km of the starting location.", ORANGE)
    else:
        for station in result["stations"]:
            station_name = station["name"]
            if station["brand"] and station["brand"] != station_name:
                station_name += " • " + station["brand"]
            address = station["address"] or "Address not listed on OpenStreetMap"
            price_line = (f'\n   {station["price"]:.3f}/gal ({result["fuel_type"]})' if station.get("price") is not None else "\n   Live price unavailable")
            updated_line = (f'\n   Updated: {station["price_updated"]}' if station.get("price_updated") else "")
            result_line(f'{station_name}\n   {station["miles"]:.1f} mi away (straight-line)\n   {address}{price_line}{updated_line}')
            button(
                planner_results, "Open station on map",
                lambda lat=station["lat"], lon=station["lon"]: webbrowser.open(
                    f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}"
                )
            ).pack(anchor="w", pady=(0, 7))

    draw_map()


def choose_route(mode):
    # Live road routing is calculated by the planner; this preserves the old button callback.
    if not route_destination:
        messagebox.showinfo("Navigation", "Calculate a route first.")
    else:
        messagebox.showinfo("Route planner", "The current planner uses the routing service's recommended driving route.")


def start_route():
    if not route_destination:
        messagebox.showinfo("Navigation", "Calculate a route first.")
        return
    messagebox.showinfo(
        "Navigation preview",
        "Your route and fuel estimates are ready. This application does not yet provide live GPS tracking or turn-by-turn voice guidance."
    )


def clear_route():
    global route_destination, planner_route_data
    global map_route_geometry, map_stations_data, map_origin_data, map_destination_points
    reset_map_pan()
    route_destination = ""
    planner_route_data = []
    map_route_geometry = []
    map_stations_data = []
    map_origin_data = None
    map_destination_points = []
    if widget_alive(destination_entry):
        destination_entry.delete("1.0", "end")
    if widget_alive(route_info):
        route_info.config(text="No route selected.")
    if widget_alive(planner_results):
        for child in planner_results.winfo_children():
            child.destroy()
    if widget_alive(planner_status):
        planner_status.config(text="Ready", fg=MUTED)
    draw_map()


def change_zoom(amount):
    """Zoom the map in or out by one OpenStreetMap tile level."""
    global zoom
    zoom = max(0.5, min(3.0, zoom + amount))
    draw_map()


def reset_map_zoom():
    """Return to the automatic route-fitting zoom level."""
    global zoom
    zoom = 1.0
    draw_map()


def map_mousewheel(event):
    """Translate wheel movement into a single zoom step."""
    if getattr(event, "delta", 0) > 0:
        change_zoom(0.5)
    elif getattr(event, "delta", 0) < 0:
        change_zoom(-0.5)
    return "break"


# ============================================================
# VEHICLE PAGE
# ============================================================

def draw_vehicle():
    clear_content()

    label(
        content, "Vehicle status.",
        28, WHITE, "bold", bg=BG
    ).pack(anchor="w", pady=(10, 0))

    label(
        content, "Your vehicle at a glance.",
        12, MUTED, bg=BG
    ).pack(anchor="w", pady=(3, 8))
    stats = tk.Frame(content, bg=BG)
    stats.pack(fill="x")

    values = [
        ("RANGE", "286 mi", "Estimated driving range"),
        ("BATTERY", "82%", "Battery level"),
        ("TIRE PRESSURE", "Normal", "All tires"),
        ("CABIN", "21°C", "Interior temperature")
    ]

    for title, value, subtitle in values:
        card = tk.Frame(stats, bg=PANEL)
        card.pack(
            side="left",
            fill="both",
            expand=True,
            padx=6
        )

        label(
            card, title,
            9, MUTED, "bold", bg=PANEL
        ).pack(anchor="w", padx=16, pady=(20, 10))

        label(
            card, value,
            23, CYAN, "bold", bg=PANEL
        ).pack(anchor="w", padx=16)

        label(
            card, subtitle,
            9, MUTED, bg=PANEL
        ).pack(anchor="w", padx=16, pady=(5, 20))

    lower = tk.Frame(content, bg=BG)
    lower.pack(
        fill="both",
        expand=True,
        pady=(18, 0)
    )

    status = tk.Frame(lower, bg=PANEL)
    status.pack(
        side="left",
        fill="both",
        expand=True,
        padx=(0, 10)
    )

    label(
        status, "VEHICLE HEALTH",
        10, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=(22, 15))

    for name, state in [
        ("Engine", "System ready"),
        ("Brakes", "Normal"),
        ("Tire pressure", "Normal"),
        ("Lighting", "Operational"),
        ("Connectivity", "Connected")
    ]:
        row = tk.Frame(status, bg=PANEL)
        row.pack(fill="x", padx=22, pady=9)

        label(
            row, name,
            11, WHITE, bg=PANEL
        ).pack(side="left")

        label(
            row, "● " + state,
            10, GREEN, bg=PANEL
        ).pack(side="right")

    drive = tk.Frame(lower, bg=PANEL)
    drive.pack(
        side="left",
        fill="both",
        expand=True
    )

    label(
        drive, "DRIVE INFORMATION",
        10, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=(22, 15))

    label(
        drive, "Comfort mode",
        19, WHITE, "bold", bg=PANEL
    ).pack(anchor="w", padx=22, pady=5)

    label(
        drive,
        "A balanced setup for everyday driving.\n\n"
        "Vehicle readings shown here are demonstration values "
        "and are not connected to your car.",
        11, MUTED, bg=PANEL,
        justify="left",
        wraplength=350
    ).pack(anchor="w", padx=22, pady=8)



# ============================================================
# FUEL PAGE
# Live fuel data requires a supported OBD-II adapter / vehicle connection.
# ============================================================

fuel_level_percent = None
fuel_tank_capacity = None
fuel_economy_mpg = None
fuel_grade = "Not configured"


def draw_fuel():
    clear_content()
    label(content, "Fuel status.", 28, WHITE, "bold", bg=BG).pack(
        anchor="w", pady=(10, 0))
    label(content, "Live vehicle fuel data — read-only.", 12, MUTED, bg=BG).pack(
        anchor="w", pady=(3, 8))

    main = tk.Frame(content, bg=BG)
    main.pack(fill="both", expand=True)
    gauge_panel = tk.Frame(main, bg=PANEL)
    gauge_panel.pack(side="left", fill="both", expand=True, padx=(0, 12))
    details_panel = tk.Frame(main, bg=PANEL)
    details_panel.pack(side="left", fill="both", expand=True)

    label(gauge_panel, "FUEL LEVEL", 10, MUTED, "bold", bg=PANEL).pack(
        anchor="w", padx=24, pady=(24, 8))
    label(gauge_panel, "—", 48, MUTED, "bold", bg=PANEL).pack(
        anchor="w", padx=24, pady=(4, 0))
    label(gauge_panel, "NO LIVE FUEL SENSOR DATA", 11, ORANGE, "bold",
          bg=PANEL).pack(anchor="w", padx=24, pady=(12, 8))
    label(gauge_panel,
          "Fuel level cannot be read from this computer yet. The display will not invent a percentage or let you manually change the fuel amount.",
          10, MUTED, bg=PANEL, justify="left", wraplength=430).pack(
              anchor="w", padx=24, pady=(4, 18))
    label(gauge_panel, "CONNECT A COMPATIBLE OBD-II ADAPTER", 9, CYAN,
          "bold", bg=PANEL).pack(anchor="w", padx=24, pady=(10, 6))
    label(gauge_panel,
          "A vehicle connection and a supported fuel-level PID are required for actual readings. Some vehicles do not expose fuel level or tank capacity through generic OBD-II.",
          9, MUTED, bg=PANEL, justify="left", wraplength=430).pack(
              anchor="w", padx=24, pady=(0, 24))

    label(details_panel, "VEHICLE FUEL DATA", 10, MUTED, "bold",
          bg=PANEL).pack(anchor="w", padx=24, pady=(24, 12))
    for title_text, value_text in [
        ("FUEL REMAINING", "Unavailable — sensor not connected"),
        ("TANK CAPACITY", "Not identified"),
        ("AVERAGE ECONOMY", "Unavailable — live data required"),
        ("FUEL TYPE", "Not identified"),
        ("ESTIMATED RANGE", "Unavailable — live data required"),
    ]:
        row = tk.Frame(details_panel, bg=PANEL2)
        row.pack(fill="x", padx=20, pady=5)
        label(row, title_text, 9, MUTED, "bold", bg=PANEL2).pack(
            anchor="w", padx=14, pady=(10, 2))
        label(row, value_text, 11, WHITE, "bold", bg=PANEL2,
              wraplength=350, justify="left").pack(
                  anchor="w", padx=14, pady=(0, 10))

    note = tk.Frame(content, bg=PANEL2)
    note.pack(fill="x", pady=(14, 0))
    label(note,
          "ACCURACY NOTICE  •  No simulated fuel values or manual fuel controls are used. Actual fuel level, tank size, fuel type, and range will appear only when the vehicle provides supported data.",
          9, MUTED, bg=PANEL2, justify="left", wraplength=900).pack(
              anchor="w", padx=16, pady=12)


# ============================================================
# AURORA BOOT SEQUENCE
# Visual startup screens only; no real vehicle sensors are read.
# ============================================================

def show_boot_sequence():
    boot = tk.Frame(root, bg=BG)
    boot.place(relx=0, rely=0, relwidth=1, relheight=1)
    boot.lift()

    # Centered startup layout
    center = tk.Frame(boot, bg=BG)
    center.place(relx=0.5, rely=0.48, anchor="center")

    tk.Label(
        center, text="A U R O R A",
        font=("Segoe UI", 15, "bold"),
        fg=CYAN, bg=BG
    ).pack(pady=(0, 8))

    title = tk.Label(
        center, text="WELCOME BACK, DRIVER",
        font=("Segoe UI", 28, "bold"),
        fg=WHITE, bg=BG
    )
    title.pack(pady=(0, 10))

    subtitle = tk.Label(
        center, text="Preparing your drive experience...",
        font=("Segoe UI", 11),
        fg=MUTED, bg=BG
    )
    subtitle.pack(pady=(0, 25))

    status = tk.Label(
        center, text="",
        font=("Segoe UI", 11, "bold"),
        fg=CYAN, bg=BG
    )
    status.pack(pady=(0, 12))

    sensor_frame = tk.Frame(center, bg=BG)
    sensor_frame.pack(pady=(0, 15))

    progress = tk.Canvas(
        center, width=360, height=5,
        bg="#172A43", highlightthickness=0
    )
    progress.pack(pady=(8, 0))

    progress_bar = progress.create_rectangle(
        0, 0, 0, 5, fill=CYAN, outline=""
    )

    steps = [
        {
            "title": "WELCOME BACK, DRIVER",
            "subtitle": "AURORA DRIVE OS is getting ready.",
            "status": "INITIALIZING INTERFACE"
        },
        {
            "title": "BOOTING UP",
            "subtitle": "Loading your dashboard and drive tools...",
            "status": "STARTING SYSTEM COMPONENTS"
        },
        {
            "title": "CHECKING SENSORS",
            "subtitle": "Running a visual startup checklist.",
            "status": "DISPLAY CHECK  •  AUDIO CHECK  •  WEATHER CHECK"
        },
        {
            "title": "DRIVE SAFE",
            "subtitle": "Your journey starts with a safe drive.",
            "status": "STAY ALERT  •  KEEP YOUR EYES ON THE ROAD"
        },
        {
            "title": "SEATBELT REMINDER",
            "subtitle": "Please fasten your seatbelt before moving.",
            "status": "BUCKLE UP. EVERY TRIP. EVERY TIME."
        }
    ]

    sensor_lines = [
        "DISPLAY SYSTEM             READY",
        "AUDIO INTERFACE            READY",
        "WEATHER CONNECTION        READY"
    ]

    def render_step(index):
        if not widget_alive(boot):
            return

        step = steps[index]
        title.config(text=step["title"])
        subtitle.config(text=step["subtitle"])
        status.config(text=step["status"])

        for child in sensor_frame.winfo_children():
            child.destroy()

        if index == 2:
            for line in sensor_lines:
                tk.Label(
                    sensor_frame, text="✓  " + line,
                    font=("Consolas", 10),
                    fg=GREEN, bg=BG
                ).pack(anchor="w", pady=3)
        elif index == 4:
            tk.Label(
                sensor_frame, text="🔒  FASTEN YOUR SEATBELT",
                font=("Segoe UI", 14, "bold"),
                fg=ORANGE, bg=BG
            ).pack(pady=5)

        width = int(360 * (index + 1) / len(steps))
        progress.coords(progress_bar, 0, 0, width, 5)

        # Briefly display each startup screen, then continue.
        if index + 1 < len(steps):
            delay = 650 if index < 3 else 800
            root.after(delay, lambda: render_step(index + 1))
        else:
            root.after(900, finish_boot)

    def finish_boot():
        if widget_alive(boot):
            boot.destroy()

    render_step(0)


# ============================================================
# STARTUP
# ============================================================

def on_close():
    close_audio()
    root.destroy()


root.protocol("WM_DELETE_WINDOW", on_close)

update_clock()
nav_to("HOME")
update_audio_progress()
show_boot_sequence()

root.mainloop()