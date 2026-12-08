@ -1875,6 +1875,138 @@ def draw_vehicle():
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
@ -1889,5 +2021,6 @@ root.protocol("WM_DELETE_WINDOW", on_close)
update_clock()
nav_to("HOME")
update_audio_progress()
show_boot_sequence()

root.mainloop()