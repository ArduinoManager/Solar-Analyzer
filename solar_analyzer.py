
#!/usr/bin/env python3

import argparse
import sys
from pathlib import Path

import pandas as pd

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt


REQUIRED_COLUMNS = [
    "Timestamp",
    "panel/v",
    "battery/v",
    "load/v",
    "panel/c",
    "battery/c",
    "load/c",
]


def load_data(filename):
    df = pd.read_csv(filename)

    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise ValueError(f"Missing CSV columns: {', '.join(missing)}")

    df["Timestamp"] = pd.to_datetime(df["Timestamp"], utc=True, errors="coerce")

    for column in REQUIRED_COLUMNS[1:]:
        df[column] = pd.to_numeric(df[column], errors="coerce")

    df = df.dropna(subset=REQUIRED_COLUMNS)
    df = df.sort_values("Timestamp").drop_duplicates("Timestamp")
    df = df.set_index("Timestamp")

    if len(df) < 2:
        raise ValueError("At least two valid measurements are required.")

    # Calculate instantaneous power.
    df["panel/w"] = df["panel/v"] * df["panel/c"]
    df["battery/w"] = df["battery/v"] * df["battery/c"]
    df["load/w"] = df["load/v"] * df["load/c"].abs()

    return df


def integrate_positive(a, b, seconds):
    """Integrate the positive part of a linearly interpolated signal."""
    if a >= 0 and b >= 0:
        return (a + b) * 0.5 * seconds

    if a <= 0 and b <= 0:
        return 0.0

    crossing = -a / (b - a)

    if a > 0:
        return 0.5 * a * crossing * seconds

    return 0.5 * b * (1.0 - crossing) * seconds


def analyze_data(df):
    channels = ["panel/w", "battery/w", "load/w"]
    hourly = {}

    total_charge = 0.0
    total_discharge = 0.0
    total_energy = {c: 0.0 for c in channels}

    for i in range(len(df) - 1):
        t0 = df.index[i]
        t1 = df.index[i + 1]
        seconds = (t1 - t0).total_seconds()

        if seconds <= 0:
            continue

        row0 = df.iloc[i]
        row1 = df.iloc[i + 1]

        # Split each measurement interval at hour boundaries.
        position = t0

        while position < t1:
            next_hour = position.floor("h") + pd.Timedelta(hours=1)
            end = min(next_hour, t1)

            fraction0 = (position - t0).total_seconds() / seconds
            fraction1 = (end - t0).total_seconds() / seconds

            dt = (end - position).total_seconds()

            entry = hourly.setdefault(position.floor("h"), {
                "seconds": 0.0,
                "panel_energy": 0.0,
                "battery_energy": 0.0,
                "load_energy": 0.0,
                "battery_charge": 0.0,
                "battery_discharge": 0.0,
            })

            entry["seconds"] += dt

            for channel in channels:
                v0 = row0[channel] + (row1[channel] - row0[channel]) * fraction0
                v1 = row0[channel] + (row1[channel] - row0[channel]) * fraction1

                energy = (v0 + v1) * 0.5 * dt / 3600.0

                entry[channel.replace("/w", "_energy")] += energy
                total_energy[channel] += energy

            # Battery current: positive = charging, negative = discharging.
            c0 = row0["battery/c"] + (row1["battery/c"] - row0["battery/c"]) * fraction0
            c1 = row0["battery/c"] + (row1["battery/c"] - row0["battery/c"]) * fraction1

            entry["battery_charge"] += integrate_positive(c0, c1, dt) / 3600.0
            entry["battery_discharge"] += integrate_positive(-c0, -c1, dt) / 3600.0

            position = end

    total_charge = sum(x["battery_charge"] for x in hourly.values())
    total_discharge = sum(x["battery_discharge"] for x in hourly.values())

    records = []

    for timestamp, values in sorted(hourly.items()):
        hours = values["seconds"] / 3600.0

        records.append({
            "Hour": timestamp,
            "Duration (min)": values["seconds"] / 60.0,
            "Panel Avg (W)": values["panel_energy"] / hours,
            "Battery Avg (W)": values["battery_energy"] / hours,
            "Load Avg (W)": values["load_energy"] / hours,
            "Panel Energy (Wh)": values["panel_energy"],
            "Battery Energy (Wh)": values["battery_energy"],
            "Load Energy (Wh)": values["load_energy"],
            "Battery Charge (Ah)": values["battery_charge"],
            "Battery Discharge (Ah)": values["battery_discharge"],
        })

    hourly_df = pd.DataFrame(records).set_index("Hour")

    return hourly_df, total_charge, total_discharge, total_energy


def print_summary(df, hourly, charge, discharge, energy):
    duration = (df.index[-1] - df.index[0]).total_seconds() / 3600.0

    print("\n" + "=" * 55)
    print("              SOLAR MONITORING REPORT")
    print("=" * 55)

    print(f"\nStart:                 {df.index[0]}")
    print(f"End:                   {df.index[-1]}")
    print(f"Duration:              {duration:.3f} hours")
    print(f"Measurements:          {len(df)}")

    print("\nPOWER AND ENERGY")
    print("-" * 55)

    for name, key in [
        ("Panel", "panel/w"),
        ("Battery", "battery/w"),
        ("Load", "load/w"),
    ]:
        average = energy[key] / duration if duration > 0 else 0
        print(f"{name + ' average power:':25s} {average:10.3f} W")
        print(f"{name + ' total energy:':25s} {energy[key]:10.3f} Wh")

    net = charge - discharge

    print("\nBATTERY BALANCE")
    print("-" * 55)
    print(f"Total charged:         {charge:.5f} Ah ({charge * 1000:.2f} mAh)")
    print(f"Total discharged:      {discharge:.5f} Ah ({discharge * 1000:.2f} mAh)")
    print(f"Net balance:           {net:+.5f} Ah ({net * 1000:+.2f} mAh)")

    if net > 0:
        print("\nRESULT: Battery CHARGED during the measurement period.")
    elif net < 0:
        print("\nRESULT: Battery DISCHARGED during the measurement period.")
    else:
        print("\nRESULT: Battery charge was balanced.")

    print("=" * 55)



def plot_power(hourly, output):
    fig, ax = plt.subplots(figsize=(13, 6))

    ax.plot(hourly.index, hourly["Panel Avg (W)"], marker="o", label="Panel")
    ax.plot(hourly.index, hourly["Load Avg (W)"], marker="o", label="Load")
    ax.plot(hourly.index, hourly["Battery Avg (W)"], marker="o", label="Battery")

    ax.axhline(0, linewidth=0.8)
    ax.set_title("Hourly Solar System Power")
    ax.set_xlabel("Time (UTC)")
    ax.set_ylabel("Average Power (W)")
    ax.grid(True, alpha=0.3)
    ax.legend()

    fig.autofmt_xdate()
    fig.tight_layout()

    fig.savefig(output, dpi=150, bbox_inches="tight")
    plt.close(fig)

    print(f"\nGraph saved: {Path(output).resolve()}")



def main():
    parser = argparse.ArgumentParser(description="MQTT Manager Solar CSV Analyzer")
    parser.add_argument("csv", nargs="?", help="MQTT Manager CSV file")
    parser.add_argument("--output", default="solar_power.png", help="Graph output PNG")
    parser.add_argument("--hourly-csv", default="solar_hourly.csv", help="Hourly report CSV")
    args = parser.parse_args()

    filename = args.csv

    if not filename:
        try:
            import tkinter as tk
            from tkinter import filedialog

            root = tk.Tk()
            root.withdraw()
            filename = filedialog.askopenfilename(
                title="Select MQTT Manager CSV",
                filetypes=[("CSV files", "*.csv"), ("All files", "*.*")]
            )
            root.destroy()
        except ImportError:
            pass

    if not filename:
        print("No CSV file selected.")
        sys.exit(1)

    try:
        df = load_data(filename)
        hourly, charge, discharge, energy = analyze_data(df)

        print_summary(df, hourly, charge, discharge, energy)

        hourly.to_csv(args.hourly_csv)
        print(f"Hourly report saved: {args.hourly_csv}")

        plot_power(hourly, args.output)

    except Exception as error:
        print(f"\nError: {error}")
        sys.exit(1)


if __name__ == "__main__":
    main()
