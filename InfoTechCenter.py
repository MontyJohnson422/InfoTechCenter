
import tkinter as tk
from tkinter import filedialog, messagebox
import os
import sys
import json
import math
import random
import threading
import urllib.request
import urllib.parse
import ctypes
import platform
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

WEATHER_CITY = "Grand Rapids"

root = tk.Tk()
root.title(APP_NAME)
root.geometry("1440x900")
root.minsize(1100, 700)
root.configure(bg=BG)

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


def format_time(seconds):
    seconds = max(0, int(seconds))
    return f"{seconds // 60}:{seconds % 60:02d}"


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

label(
    sidebar, "AURORA INTERFACE",
    8, MUTED, "bold", bg=BG
).pack(anchor="w", padx=12, pady=(35, 8))

label(
    sidebar,
    "Connected\nReady for the road",
    10, GREEN, bg=BG, justify="left"
).pack(anchor="w", padx=12)

label(
    sidebar, "VERSION 2.1",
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
    ).pack(anchor="w", pady=(3, 22))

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
    ).pack(anchor="w", pady=(3, 20))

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
    global map_canvas
    global destination_entry
    global route_info

    clear_content()

    label(
        content, "Navigation.",
        28, WHITE, "bold", bg=BG
    ).pack(anchor="w", pady=(10, 0))

    label(
        content, "Explore your route.",
        12, MUTED, bg=BG
    ).pack(anchor="w", pady=(3, 18))

    main = tk.Frame(content, bg=BG)
    main.pack(fill="both", expand=True)

    map_area = tk.Frame(main, bg="#0B1727")
    map_area.pack(
        side="left",
        fill="both",
        expand=True,
        padx=(0, 14)
    )

    map_canvas = tk.Canvas(
        map_area,
        bg="#0B1727",
        highlightthickness=0
    )
    map_canvas.pack(fill="both", expand=True)

    controls = tk.Frame(
        main,
        bg=PANEL,
        width=265
    )
    controls.pack(side="left", fill="y")
    controls.pack_propagate(False)

    label(
        controls, "DESTINATION",
        10, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=18, pady=(22, 8))

    destination_entry = tk.Entry(
        controls,
        bg=PANEL2,
        fg=WHITE,
        insertbackground=WHITE,
        relief="flat",
        font=("Segoe UI", 11)
    )
    destination_entry.pack(
        fill="x",
        padx=18,
        ipady=10
    )

    destination_entry.insert(0, route_destination)

    button(
        controls, "Find Route",
        find_route,
        accent=True
    ).pack(fill="x", padx=18, pady=12)

    route_info = label(
        controls,
        "No route selected.",
        10, MUTED,
        bg=PANEL,
        wraplength=220,
        justify="left"
    )
    route_info.pack(
        anchor="w",
        padx=18,
        pady=(12, 18)
    )

    label(
        controls, "ROUTE OPTIONS",
        9, MUTED, "bold", bg=PANEL
    ).pack(anchor="w", padx=18, pady=(8, 6))

    button(
        controls, "Fastest route",
        lambda: choose_route("Fastest")
    ).pack(fill="x", padx=18, pady=4)

    button(
        controls, "Scenic route",
        lambda: choose_route("Scenic")
    ).pack(fill="x", padx=18, pady=4)

    button(
        controls, "Start navigation",
        start_route,
        accent=True
    ).pack(fill="x", padx=18, pady=(22, 8))

    button(
        controls, "Clear route",
        clear_route
    ).pack(fill="x", padx=18, pady=4)

    zoom_row = tk.Frame(controls, bg=PANEL)
    zoom_row.pack(fill="x", padx=18, pady=15)

    button(
        zoom_row, "−",
        lambda: change_zoom(-0.1)
    ).pack(side="left", expand=True)

    button(
        zoom_row, "+",
        lambda: change_zoom(0.1)
    ).pack(side="left", expand=True)

    draw_map()


def draw_map():
    if not widget_alive(map_canvas):
        return

    map_canvas.delete("all")

    w = max(map_canvas.winfo_width(), 500)
    h = max(map_canvas.winfo_height(), 400)

    map_canvas.create_rectangle(
        0, 0, w, h,
        fill="#0B1727",
        outline=""
    )

    spacing = max(20, int(55 * zoom))

    for x in range(0, w + 100, spacing):
        map_canvas.create_line(
            x, 0, x, h,
            fill="#102238",
            width=1
        )

    for y in range(0, h + 100, spacing):
        map_canvas.create_line(
            0, y, w, y,
            fill="#102238",
            width=1
        )

    parks = [
        (.10, .12, .16, .18),
        (.67, .10, .20, .14),
        (.70, .67, .18, .19),
        (.12, .68, .19, .15)
    ]

    for x, y, rw, rh in parks:
        map_canvas.create_oval(
            w*x, h*y,
            w*(x+rw), h*(y+rh),
            fill="#123B3A",
            outline=""
        )

    roads = [
        [(0, .25), (.25, .28), (.48, .22), (.70, .30), (1, .25)],
        [(0, .55), (.25, .48), (.50, .56), (.75, .48), (1, .55)],
        [(0, .82), (.22, .75), (.50, .80), (.76, .72), (1, .80)],
        [(.22, 0), (.28, .28), (.25, .50), (.32, .78), (.28, 1)],
        [(.52, 0), (.48, .25), (.55, .50), (.50, .76), (.54, 1)],
        [(.82, 0), (.76, .25), (.82, .50), (.75, .75), (.80, 1)]
    ]

    for road in roads:
        coords = []

        for x, y in road:
            coords.extend([w*x, h*y])

        map_canvas.create_line(
            *coords,
            fill="#243D57",
            width=15 * zoom,
            smooth=True
        )

        map_canvas.create_line(
            *coords,
            fill="#38536F",
            width=2,
            smooth=True
        )

    if route_destination:
        route_points = [
            (w*.16, h*.80),
            (w*.29, h*.70),
            (w*.45, h*.57),
            (w*.55, h*.42),
            (w*.72, h*.32),
            (w*.85, h*.17)
        ]

        coords = []

        for point in route_points:
            coords.extend(point)

        map_canvas.create_line(
            *coords,
            fill="#075C9B",
            width=13,
            smooth=True
        )

        map_canvas.create_line(
            *coords,
            fill=CYAN,
            width=4,
            smooth=True
        )

        for x, y in [
            route_points[0],
            route_points[-1]
        ]:
            map_canvas.create_oval(
                x-9, y-9,
                x+9, y+9,
                fill=CYAN,
                outline=WHITE,
                width=2
            )

        map_canvas.create_text(
            route_points[-1][0] + 5,
            route_points[-1][1] - 25,
            text=route_destination[:24],
            fill=WHITE,
            font=("Segoe UI", 10, "bold")
        )

    cx, cy = w*.16, h*.80

    map_canvas.create_oval(
        cx-16, cy-16,
        cx+16, cy+16,
        outline="#2B8EFF",
        width=2
    )

    map_canvas.create_oval(
        cx-7, cy-7,
        cx+7, cy+7,
        fill=CYAN,
        outline=""
    )

    map_canvas.create_text(
        20, 20,
        anchor="nw",
        text="AURORA MAP  •  SIMULATED",
        fill=MUTED,
        font=("Segoe UI", 9, "bold")
    )


def find_route():
    global route_destination

    destination = destination_entry.get().strip()

    if not destination:
        messagebox.showinfo(
            "Navigation",
            "Enter a destination first."
        )
        return

    route_destination = destination

    route_info.config(
        text=(
            f"Route to {destination}\n\n"
            "Estimated distance: 8.4 mi\n"
            "Estimated time: 19 min\n\n"
            "Choose a route option below."
        )
    )

    draw_map()


def choose_route(mode):
    if not route_destination:
        messagebox.showinfo(
            "Navigation",
            "Find a destination first."
        )
        return

    details = (
        "8.4 mi  •  19 min"
        if mode == "Fastest"
        else "10.2 mi  •  25 min"
    )

    route_info.config(
        text=(
            f"{mode} route\n\n"
            f"To: {route_destination}\n"
            f"{details}\n\n"
            "Route preview is ready."
        )
    )


def start_route():
    if not route_destination:
        messagebox.showinfo(
            "Navigation",
            "Find a destination first."
        )
        return

    messagebox.showinfo(
        "Navigation",
        f"Navigation preview started for {route_destination}.\n\n"
        "This demo does not provide live GPS or turn-by-turn guidance."
    )


def clear_route():
    global route_destination

    route_destination = ""

    if widget_alive(destination_entry):
        destination_entry.delete(0, tk.END)

    if widget_alive(route_info):
        route_info.config(text="No route selected.")

    draw_map()


def change_zoom(amount):
    global zoom

    zoom = max(.7, min(1.5, zoom + amount))
    draw_map()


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
    ).pack(anchor="w", pady=(3, 22))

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
