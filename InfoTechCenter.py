
import tkinter as tk
from datetime import datetime

# Create window
root = tk.Tk()
root.title("Car Welcome Screen")
root.geometry("1000x650")
root.minsize(700, 500)
root.configure(bg="#080e16")

BG = "#080e16"
BLUE = "#36aaff"
WHITE = "#ffffff"
GREY = "#91a5b8"

# Main screen
screen = tk.Frame(root, bg=BG)
screen.pack(fill="both", expand=True)

# Brand
brand = tk.Label(
    screen,
    text="LUXURY DRIVE",
    font=("Arial", 18, "bold"),
    fg=BLUE,
    bg=BG
)
brand.place(relx=0.5, rely=0.12, anchor="center")

# Clock
clock = tk.Label(
    screen,
    text="12:00:00 PM",
    font=("Arial", 65, "bold"),
    fg=WHITE,
    bg=BG
)
clock.place(relx=0.5, rely=0.34, anchor="center")

# Date
date_label = tk.Label(
    screen,
    text="Loading date...",
    font=("Arial", 18),
    fg=GREY,
    bg=BG
)
date_label.place(relx=0.5, rely=0.47, anchor="center")

# Blue divider
divider = tk.Frame(
    screen,
    bg=BLUE,
    width=120,
    height=3
)
divider.place(relx=0.5, rely=0.56, anchor="center")

# Greeting
greeting = tk.Label(
    screen,
    text="Welcome Back",
    font=("Arial", 35),
    fg=WHITE,
    bg=BG
)
greeting.place(relx=0.5, rely=0.66, anchor="center")

# Subtitle
subtitle = tk.Label(
    screen,
    text="READY FOR THE JOURNEY?",
    font=("Arial", 14),
    fg=GREY,
    bg=BG
)
subtitle.place(relx=0.5, rely=0.75, anchor="center")

# Footer
footer = tk.Label(
    screen,
    text="DRIVE SAFE  |  ENJOY THE RIDE",
    font=("Arial", 11),
    fg="#52677b",
    bg=BG
)
footer.place(relx=0.5, rely=0.91, anchor="center")


# Update time, date and greeting
def update_screen():

    now = datetime.now()
    hour = now.hour

    clock.config(text=now.strftime("%I:%M:%S %p"))

    date_label.config(
        text=now.strftime("%A, %B %d, %Y")
    )

    if hour >= 5 and hour < 12:
        message = "Good Morning"

    elif hour >= 12 and hour < 17:
        message = "Good Afternoon"

    elif hour >= 17 and hour < 21:
        message = "Good Evening"

    else:
        message = "Good Night"

    greeting.config(
        text=message + ", Welcome Back"
    )

    root.after(1000, update_screen)


# Start application
update_screen()
root.mainloop()
