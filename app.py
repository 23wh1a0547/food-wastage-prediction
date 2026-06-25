from flask import Flask, render_template, request, redirect, session, flash, send_file
import pandas as pd
import sqlite3
import os
import io
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from email_alert import send_email

app = Flask(__name__)
app.secret_key = "secret123"

UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

prepared_data = []
consumed_data = []
waste_data = []
dashboard_payload = {}


def generate_future_forecast(waste_values, days=7):
    if not waste_values:
        return []

    numeric_waste = [float(value) for value in waste_values]

    if len(numeric_waste) == 1:
        forecast = [max(0, round(numeric_waste[0], 2)) for _ in range(days)]
        return forecast

    x = np.arange(len(numeric_waste))
    y = np.array(numeric_waste)

    slope, intercept = np.polyfit(x, y, 1)
    future_x = np.arange(len(numeric_waste), len(numeric_waste) + days)
    forecast = slope * future_x + intercept

    return [max(0, round(value, 2)) for value in forecast.tolist()]


def clear_alert_session():
    session.pop("total_waste", None)
    session.pop("avg_waste", None)
    session.pop("alert_status", None)
    session.pop("alert_color", None)
    session.pop("future_forecast", None)
    session.pop("prediction_alert", None)
    session.pop("prediction_message", None)
    session.pop("prediction_color", None)
    session.pop("prediction_quantity", None)
    session.pop("dashboard_payload", None)


def default_dashboard_payload():
    return {
        "has_data": False,
        "dataset_type": "",
        "source_name": "",
        "record_count": 0,
        "alert": {
            "message": "Upload your food waste dataset to generate a compact dashboard.",
            "tone": "neutral"
        },
        "cards": [],
        "distribution": {
            "enabled": False,
            "headline": "",
            "details": ""
        },
        "chart_titles": {
            "trend": "Trend",
            "forecast": "Forecast",
            "category": "Breakdown"
        },
        "table_title": "Top Records",
        "table_subtitle": "",
        "table_headers": [],
        "trend_labels": [],
        "trend_values": [],
        "forecast_labels": [],
        "forecast_values": [],
        "category_labels": [],
        "category_values": [],
        "country_rows": [],
        "insight_rows": [],
        "table_rows": []
    }


def find_column(df, keywords):
    for column in df.columns:
        normalized = "".join(ch.lower() if ch.isalnum() else " " for ch in column)
        if all(keyword in normalized for keyword in keywords):
            return column
    return None


def build_waste_dashboard_payload(df, source_name):
    country_col = find_column(df, ["country"])
    year_col = find_column(df, ["year"])
    category_col = find_column(df, ["food", "category"])
    waste_col = find_column(df, ["total", "waste"])
    loss_col = find_column(df, ["economic", "loss"])
    per_capita_col = find_column(df, ["waste", "capita"])
    population_col = find_column(df, ["population"])
    household_col = find_column(df, ["household", "waste"])

    required_columns = [country_col, year_col, category_col, waste_col]
    if not all(required_columns):
        raise ValueError(
            "This file needs columns for Country, Year, Food Category, and Total Waste."
        )

    working_df = df.copy()
    numeric_columns = [waste_col, loss_col, per_capita_col, population_col, household_col]
    for column in numeric_columns:
        if column:
            working_df[column] = pd.to_numeric(working_df[column], errors="coerce")

    working_df[year_col] = pd.to_numeric(working_df[year_col], errors="coerce")
    working_df = working_df.dropna(subset=[country_col, year_col, category_col, waste_col])

    if working_df.empty:
        raise ValueError("The uploaded file does not contain usable food waste rows.")

    working_df[year_col] = working_df[year_col].astype(int)
    total_waste = round(float(working_df[waste_col].sum()), 2)
    total_loss = round(float(working_df[loss_col].sum()), 2) if loss_col else 0.0
    avg_per_capita = round(float(working_df[per_capita_col].mean()), 2) if per_capita_col else None
    avg_household = round(float(working_df[household_col].mean()), 2) if household_col else None
    countries_covered = int(working_df[country_col].nunique())
    records_count = int(len(working_df))

    yearly_totals = (
        working_df.groupby(year_col)[waste_col]
        .sum()
        .sort_index()
    )
    trend_labels = [str(year) for year in yearly_totals.index.tolist()]
    trend_values = [round(float(value), 2) for value in yearly_totals.tolist()]

    forecast_values = generate_future_forecast(trend_values)
    last_year = int(yearly_totals.index.max())
    forecast_labels = [str(last_year + step) for step in range(1, len(forecast_values) + 1)]

    category_totals = (
        working_df.groupby(category_col)[waste_col]
        .sum()
        .sort_values(ascending=False)
        .head(5)
    )
    category_labels = [str(label) for label in category_totals.index.tolist()]
    category_values = [round(float(value), 2) for value in category_totals.tolist()]

    country_totals = (
        working_df.groupby(country_col)[waste_col]
        .sum()
        .sort_values(ascending=False)
        .head(5)
    )
    country_rows = []
    for country, value in country_totals.items():
        share = round((float(value) / total_waste) * 100, 1) if total_waste else 0
        country_rows.append({
            "label": str(country),
            "value": round(float(value), 2),
            "share": share
        })

    latest_year_total = round(float(yearly_totals.iloc[-1]), 2)
    top_category_name = category_labels[0] if category_labels else "N/A"
    top_category_share = round((category_values[0] / total_waste) * 100, 1) if total_waste and category_values else 0
    top_country_name = country_rows[0]["label"] if country_rows else "N/A"
    top_country_share = country_rows[0]["share"] if country_rows else 0

    if avg_per_capita is not None and avg_per_capita >= 140:
        alert_message = "Red alert: the uploaded dataset shows very high food waste pressure per person."
        alert_tone = "danger"
    elif avg_per_capita is not None and avg_per_capita >= 90:
        alert_message = "Warning: food waste levels are elevated and should be monitored closely."
        alert_tone = "warning"
    else:
        alert_message = "Stable outlook: the uploaded food waste levels appear comparatively controlled."
        alert_tone = "success"

    cards = [
        {
            "title": "Total Food Waste",
            "value": f"{total_waste:,.0f} tons",
            "note": f"{records_count} records analyzed",
            "tone": "rose"
        },
        {
            "title": "Economic Loss",
            "value": f"${total_loss:,.0f}M" if total_loss else "Not available",
            "note": "Estimated financial impact",
            "tone": "amber"
        },
        {
            "title": "Avg Waste Per Capita",
            "value": f"{avg_per_capita:,.1f} kg" if avg_per_capita is not None else "Not available",
            "note": "Average across all rows",
            "tone": "mint"
        },
        {
            "title": "Countries Covered",
            "value": str(countries_covered),
            "note": "Geographies represented",
            "tone": "sky"
        }
    ]

    insight_rows = [
        {
            "title": "Top Waste Category",
            "value": f"{top_category_name} ({top_category_share}%)"
        },
        {
            "title": "Highest Waste Country",
            "value": f"{top_country_name} ({top_country_share}%)"
        },
        {
            "title": "Latest Year Total",
            "value": f"{latest_year_total:,.0f} tons in {last_year}"
        },
        {
            "title": "Average Household Waste",
            "value": f"{avg_household:,.1f}%" if avg_household is not None else "Not available"
        }
    ]

    table_columns = [country_col, year_col, category_col, waste_col]
    if loss_col:
        table_columns.append(loss_col)

    top_rows_df = (
        working_df[table_columns]
        .sort_values(by=waste_col, ascending=False)
        .head(8)
    )

    table_rows = []
    for _, row in top_rows_df.iterrows():
        table_rows.append({
            "country": str(row[country_col]),
            "year": int(row[year_col]),
            "category": str(row[category_col]),
            "waste": round(float(row[waste_col]), 2),
            "loss": round(float(row[loss_col]), 2) if loss_col and pd.notna(row[loss_col]) else None
        })

    return {
        "has_data": True,
        "dataset_type": "global",
        "source_name": source_name,
        "record_count": records_count,
        "alert": {
            "message": alert_message,
            "tone": alert_tone
        },
        "distribution": {
            "enabled": False,
            "headline": "Distribution planning is not based on single-day prepared food in this dataset.",
            "details": "This file is best for trend and impact analysis across countries, years, and categories."
        },
        "chart_titles": {
            "trend": "Yearly Food Waste Trend",
            "forecast": "Future Waste Prediction",
            "category": "Food Waste by Category"
        },
        "table_title": "Highest Waste Records",
        "table_subtitle": f"Source file: {source_name} | {records_count} rows analyzed",
        "table_headers": ["Country", "Year", "Category", "Total Waste (Tons)", "Economic Loss (Million $)"],
        "cards": cards,
        "trend_labels": trend_labels,
        "trend_values": trend_values,
        "forecast_labels": forecast_labels,
        "forecast_values": forecast_values,
        "category_labels": category_labels,
        "category_values": category_values,
        "country_rows": country_rows,
        "insight_rows": insight_rows,
        "table_rows": table_rows
    }


def build_prepared_consumed_payload(df, source_name):
    date_col = find_column(df, ["date"])
    prepared_col = find_column(df, ["food", "prepared"]) or find_column(df, ["prepared"])
    consumed_col = find_column(df, ["food", "consumed"]) or find_column(df, ["consumed"])
    leftover_col = find_column(df, ["leftover"]) or find_column(df, ["waste"])

    required_columns = [date_col, prepared_col, consumed_col]
    if not all(required_columns):
        raise ValueError("This daily file needs Date, Food_Prepared, and Food_Consumed columns.")

    working_df = df.copy()
    working_df[prepared_col] = pd.to_numeric(working_df[prepared_col], errors="coerce")
    working_df[consumed_col] = pd.to_numeric(working_df[consumed_col], errors="coerce")
    if leftover_col:
        working_df[leftover_col] = pd.to_numeric(working_df[leftover_col], errors="coerce")

    working_df = working_df.dropna(subset=[date_col, prepared_col, consumed_col])
    if working_df.empty:
        raise ValueError("The uploaded daily file does not contain usable rows.")

    working_df["parsed_date"] = pd.to_datetime(working_df[date_col], errors="coerce", dayfirst=True)
    working_df["display_date"] = np.where(
        working_df["parsed_date"].notna(),
        working_df["parsed_date"].dt.strftime("%d %b %Y"),
        working_df[date_col].astype(str)
    )

    if leftover_col:
        working_df["computed_leftover"] = working_df[leftover_col].fillna(
            working_df[prepared_col] - working_df[consumed_col]
        )
    else:
        working_df["computed_leftover"] = working_df[prepared_col] - working_df[consumed_col]

    working_df["computed_leftover"] = working_df["computed_leftover"].clip(lower=0)

    prepared_values = working_df[prepared_col].round(2).tolist()
    consumed_values = working_df[consumed_col].round(2).tolist()
    leftover_values = working_df["computed_leftover"].round(2).tolist()
    labels = working_df["display_date"].tolist()

    total_prepared = round(float(working_df[prepared_col].sum()), 2)
    total_consumed = round(float(working_df[consumed_col].sum()), 2)
    total_leftover = round(float(working_df["computed_leftover"].sum()), 2)
    avg_leftover = round(float(working_df["computed_leftover"].mean()), 2)
    latest_leftover = round(float(working_df["computed_leftover"].iloc[-1]), 2)
    latest_date = labels[-1]
    est_meals = int(round(total_leftover / 0.45)) if total_leftover > 0 else 0

    forecast_values = generate_future_forecast(leftover_values)
    forecast_labels = [f"Next {i}" for i in range(1, len(forecast_values) + 1)]

    if latest_leftover >= 30 or avg_leftover >= 20:
        alert_message = f"Red alert: {latest_leftover:.0f} kg leftover on {latest_date}. This is enough food to plan NGO distribution."
        alert_tone = "danger"
    elif latest_leftover >= 15 or avg_leftover >= 10:
        alert_message = f"Warning: {latest_leftover:.0f} kg leftover on {latest_date}. Distribution planning is recommended."
        alert_tone = "warning"
    else:
        alert_message = f"Stable day pattern: only {latest_leftover:.0f} kg leftover on {latest_date}."
        alert_tone = "success"

    table_rows = []
    for _, row in working_df.sort_values(by="computed_leftover", ascending=False).head(8).iterrows():
        table_rows.append({
            "country": row["display_date"],
            "year": f"{float(row[prepared_col]):.2f}",
            "category": f"{float(row[consumed_col]):.2f}",
            "waste": round(float(row["computed_leftover"]), 2),
            "loss": None
        })

    return {
        "has_data": True,
        "dataset_type": "daily",
        "source_name": source_name,
        "record_count": int(len(working_df)),
        "alert": {
            "message": alert_message,
            "tone": alert_tone
        },
        "distribution": {
            "enabled": total_leftover > 0,
            "headline": f"{total_leftover:,.0f} kg surplus can be routed to NGOs from this uploaded daily file.",
            "details": f"Estimated meal support: about {est_meals} meals. Latest day surplus: {latest_leftover:,.0f} kg on {latest_date}."
        },
        "chart_titles": {
            "trend": "Prepared vs Consumed vs Leftover",
            "forecast": "Leftover Forecast",
            "category": "Daily Food Split"
        },
        "table_title": "Highest Leftover Days",
        "table_subtitle": f"Source file: {source_name} | {len(working_df)} days analyzed",
        "table_headers": ["Date", "Prepared (kg)", "Consumed (kg)", "Leftover (kg)", "Distribution"],
        "cards": [
            {
                "title": "Total Food Prepared",
                "value": f"{total_prepared:,.0f} kg",
                "note": "Across uploaded days",
                "tone": "sky"
            },
            {
                "title": "Total Food Consumed",
                "value": f"{total_consumed:,.0f} kg",
                "note": "Used for daily operations",
                "tone": "mint"
            },
            {
                "title": "Total Surplus Food",
                "value": f"{total_leftover:,.0f} kg",
                "note": "Available for NGO distribution",
                "tone": "rose"
            },
            {
                "title": "Meals That Could Be Served",
                "value": f"{est_meals}",
                "note": "Approx. 450g per meal",
                "tone": "amber"
            }
        ],
        "trend_labels": labels,
        "trend_values": [
            {"label": "Prepared", "data": prepared_values, "color": "rgba(37, 99, 235, 0.78)"},
            {"label": "Consumed", "data": consumed_values, "color": "rgba(34, 197, 94, 0.76)"},
            {"label": "Leftover", "data": leftover_values, "color": "rgba(239, 68, 68, 0.75)"}
        ],
        "forecast_labels": forecast_labels,
        "forecast_values": forecast_values,
        "category_labels": ["Consumed", "Leftover"],
        "category_values": [total_consumed, total_leftover],
        "country_rows": [
            {
                "label": latest_date,
                "value": latest_leftover,
                "share": round((latest_leftover / total_leftover) * 100, 1) if total_leftover else 0
            },
            {
                "label": "Average Surplus / Day",
                "value": avg_leftover,
                "share": round((avg_leftover / total_leftover) * 100, 1) if total_leftover else 0
            }
        ],
        "insight_rows": [
            {"title": "Latest Surplus Day", "value": f"{latest_date} ({latest_leftover:,.0f} kg)"},
            {"title": "Average Leftover", "value": f"{avg_leftover:,.1f} kg per day"},
            {"title": "Distribution Ready", "value": "Yes" if total_leftover > 0 else "No"},
            {"title": "Best Action", "value": "Send NGO alert when leftovers rise above demand"}
        ],
        "table_rows": table_rows
    }


def build_seasonal_payload(df, source_name):
    date_col = find_column(df, ["date"])
    hotel_col = find_column(df, ["hotel", "type"])
    item_col = find_column(df, ["food", "item"])
    waste_col = find_column(df, ["waste"])
    season_col = find_column(df, ["season"])

    required_columns = [date_col, hotel_col, item_col, waste_col, season_col]
    if not all(required_columns):
        raise ValueError("This seasonal file needs Date, Hotel_Type, Food_Item, Waste_kg, and Season columns.")

    working_df = df.copy()
    working_df[waste_col] = pd.to_numeric(working_df[waste_col], errors="coerce")
    working_df = working_df.dropna(subset=[date_col, hotel_col, item_col, season_col, waste_col])
    if working_df.empty:
        raise ValueError("The uploaded seasonal file does not contain usable rows.")

    working_df["parsed_date"] = pd.to_datetime(working_df[date_col], errors="coerce")
    working_df["display_date"] = np.where(
        working_df["parsed_date"].notna(),
        working_df["parsed_date"].dt.strftime("%d %b"),
        working_df[date_col].astype(str)
    )

    season_totals = working_df.groupby(season_col)[waste_col].sum().sort_values(ascending=False)
    item_totals = working_df.groupby(item_col)[waste_col].sum().sort_values(ascending=False).head(5)
    hotel_totals = working_df.groupby(hotel_col)[waste_col].sum().sort_values(ascending=False)
    daily_trend = working_df.groupby("display_date")[waste_col].sum()

    trend_labels = daily_trend.index.tolist()[:12]
    trend_values = [round(float(v), 2) for v in daily_trend.tolist()[:12]]
    forecast_values = generate_future_forecast(trend_values)
    forecast_labels = [f"Next {i}" for i in range(1, len(forecast_values) + 1)]

    total_waste = round(float(working_df[waste_col].sum()), 2)
    peak_season = str(season_totals.index[0])
    peak_item = str(item_totals.index[0])
    peak_hotel = str(hotel_totals.index[0])
    avg_waste = round(float(working_df[waste_col].mean()), 2)

    alert_tone = "danger" if avg_waste >= 25 else "warning" if avg_waste >= 15 else "success"
    alert_message = (
        f"{peak_season} is the highest-waste season in this file. "
        f"Average waste is {avg_waste:.1f} kg per record, so seasonal planning should guide NGO alerts."
    )

    table_rows = []
    for _, row in working_df.sort_values(by=waste_col, ascending=False).head(8).iterrows():
        table_rows.append({
            "country": str(row["display_date"]),
            "year": str(row[hotel_col]),
            "category": str(row[item_col]),
            "waste": round(float(row[waste_col]), 2),
            "loss": str(row[season_col])
        })

    return {
        "has_data": True,
        "dataset_type": "seasonal",
        "source_name": source_name,
        "record_count": int(len(working_df)),
        "alert": {
            "message": alert_message,
            "tone": alert_tone
        },
        "distribution": {
            "enabled": True,
            "headline": "Seasonal waste data can support NGO planning, but not exact same-day pickup quantities.",
            "details": f"Use the highest-waste season ({peak_season}) and hotel type trends to prepare distribution capacity."
        },
        "chart_titles": {
            "trend": "Daily Seasonal Waste Trend",
            "forecast": "Expected Seasonal Waste",
            "category": "Waste by Food Item"
        },
        "table_title": "Highest Waste Entries",
        "table_subtitle": f"Source file: {source_name} | {len(working_df)} rows analyzed",
        "table_headers": ["Date", "Hotel Type", "Food Item", "Waste (kg)", "Season"],
        "cards": [
            {
                "title": "Total Seasonal Waste",
                "value": f"{total_waste:,.0f} kg",
                "note": "Across the uploaded season file",
                "tone": "rose"
            },
            {
                "title": "Peak Season",
                "value": peak_season,
                "note": "Season with the highest waste",
                "tone": "amber"
            },
            {
                "title": "Top Food Item",
                "value": peak_item,
                "note": "Largest waste contributor",
                "tone": "mint"
            },
            {
                "title": "Top Hotel Type",
                "value": peak_hotel,
                "note": "Operational source of most waste",
                "tone": "sky"
            }
        ],
        "trend_labels": trend_labels,
        "trend_values": trend_values,
        "forecast_labels": forecast_labels,
        "forecast_values": forecast_values,
        "category_labels": [str(label) for label in item_totals.index.tolist()],
        "category_values": [round(float(v), 2) for v in item_totals.tolist()],
        "country_rows": [
            {
                "label": str(label),
                "value": round(float(value), 2),
                "share": round((float(value) / total_waste) * 100, 1) if total_waste else 0
            }
            for label, value in hotel_totals.head(5).items()
        ],
        "insight_rows": [
            {"title": "Highest Waste Season", "value": peak_season},
            {"title": "Average Waste", "value": f"{avg_waste:,.1f} kg per row"},
            {"title": "Most Affected Hotel Type", "value": peak_hotel},
            {"title": "Operational Use", "value": "Plan NGO pickups for periods with repeated spikes"}
        ],
        "table_rows": table_rows
    }


def build_dashboard_payload(df, source_name):
    normalized_columns = {"".join(ch.lower() if ch.isalnum() else " " for ch in col) for col in df.columns}

    if any("food prepared" in col for col in normalized_columns) and any("food consumed" in col for col in normalized_columns):
        return build_prepared_consumed_payload(df, source_name)

    if any("hotel type" in col for col in normalized_columns) and any("season" in col for col in normalized_columns):
        return build_seasonal_payload(df, source_name)

    return build_waste_dashboard_payload(df, source_name)


# ---------------- DATABASE ---------------- #

def init_db():

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    cur.execute("""
    CREATE TABLE IF NOT EXISTS users(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT,
        password TEXT
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ngos(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL,
        phone TEXT NOT NULL,
        location TEXT NOT NULL,
        password TEXT NOT NULL
    )
    """)

    cur.execute("""
    CREATE TABLE IF NOT EXISTS ngo_alerts(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ngo_email TEXT NOT NULL,
        location TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Pending'
    )
    """)

    conn.commit()
    conn.close()


init_db()


# ---------------- HOME ---------------- #

@app.route("/")
def home():
    return render_template("index.html")


# ---------------- REGISTER ---------------- #

@app.route("/register", methods=["GET","POST"])
def register():

    if request.method == "POST":

        email = request.form["email"]
        password = request.form["password"]

        conn = sqlite3.connect("users.db")
        cur = conn.cursor()

        cur.execute("SELECT * FROM users WHERE email=?", (email,))
        existing = cur.fetchone()

        if existing:
            flash("Email already registered!", "warning")
            return redirect("/register")

        cur.execute("INSERT INTO users(email,password) VALUES(?,?)",(email,password))

        conn.commit()
        conn.close()

        flash("Registration Successful! Please login.", "success")

        return redirect("/login")

    return render_template("register.html")


# ---------------- NGO REGISTER ---------------- #

@app.route("/ngo/register", methods=["GET", "POST"])
def ngo_register():

    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip()
        phone = request.form["phone"].strip()
        location = request.form["location"].strip()
        password = request.form["password"]

        conn = sqlite3.connect("users.db")
        cur = conn.cursor()

        cur.execute("SELECT id FROM ngos WHERE email=?", (email,))
        existing = cur.fetchone()

        if existing:
            conn.close()
            flash("NGO email already registered! Please login.", "warning")
            return redirect("/ngo/register")

        cur.execute(
            "INSERT INTO ngos(name, email, phone, location, password) VALUES(?, ?, ?, ?, ?)",
            (name, email, phone, location, password)
        )

        conn.commit()
        conn.close()

        flash("NGO registration successful! Please login.", "success")
        return redirect("/ngo/login")

    return render_template("ngo_register.html")


# ---------------- LOGIN ---------------- #

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request.form["email"]
    password = request.form["password"]

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    cur.execute("SELECT * FROM users WHERE email=? AND password=?", (email, password))
    user = cur.fetchone()

    conn.close()

    if user:
        session["email"] = email
        session.pop("ngo_email", None)
        session.pop("ngo_name", None)
        clear_alert_session()
        flash("Login Successful!", "success")
        return redirect("/dashboard")

    else:
        flash("Invalid login! Try again with correct details.", "danger")
        return redirect("/login")


# ---------------- NGO LOGIN ---------------- #

@app.route("/ngo/login", methods=["GET", "POST"])
def ngo_login():
    if request.method == "GET":
        return render_template("ngo_login.html")

    email = request.form["email"].strip()
    password = request.form["password"]

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    cur.execute(
        "SELECT name, email, phone, location FROM ngos WHERE email=? AND password=?",
        (email, password)
    )
    ngo = cur.fetchone()
    conn.close()

    if ngo:
        session["ngo_name"] = ngo[0]
        session["ngo_email"] = ngo[1]
        session["ngo_phone"] = ngo[2]
        session["ngo_location"] = ngo[3]
        session.pop("email", None)
        flash("NGO login successful!", "success")
        return redirect("/ngo/dashboard")

    flash("Invalid NGO login details.", "danger")
    return redirect("/ngo/login")


# ---------------- DASHBOARD ---------------- #

@app.route("/dashboard")
def dashboard():

    if "email" not in session:
        return redirect("/")

    status_filter = request.args.get("status", "").strip()
    conn = sqlite3.connect("users.db")
    cur = conn.cursor()

    dashboard_query = """
        SELECT ngo_alerts.ngo_email, ngos.name, ngos.phone, ngo_alerts.location, ngo_alerts.status
        FROM ngo_alerts
        LEFT JOIN ngos ON ngos.email = ngo_alerts.ngo_email
    """
    params = []

    if status_filter in ["Pending", "Accepted", "Rejected"]:
        dashboard_query += " WHERE ngo_alerts.status = ?"
        params.append(status_filter)

    dashboard_query += " ORDER BY ngo_alerts.id DESC LIMIT 10"
    cur.execute(dashboard_query, params)
    recent_ngo_alerts = cur.fetchall()
    conn.close()

    return render_template(
        "dashboard.html",
        dashboard_data=session.get("dashboard_payload", default_dashboard_payload()),
        recent_ngo_alerts=recent_ngo_alerts,
        status_filter=status_filter
    )


# ---------------- NGO DASHBOARD ---------------- #

@app.route("/ngo/dashboard")
def ngo_dashboard():
    if "ngo_email" not in session:
        return redirect("/ngo/login")

    return render_template(
        "ngo_dashboard.html",
        ngo_name=session.get("ngo_name"),
        ngo_email=session.get("ngo_email"),
        ngo_phone=session.get("ngo_phone"),
        ngo_location=session.get("ngo_location")
    )


# ---------------- CSV UPLOAD ---------------- #

@app.route("/upload", methods=["POST"])
def upload():

    global prepared_data, consumed_data, waste_data, dashboard_payload

    file = request.files["file"]

    if not file or not file.filename:
        flash("Please choose a CSV or Excel file to upload.", "warning")
        return redirect("/dashboard")

    path = os.path.join(UPLOAD_FOLDER, file.filename)
    file.save(path)

    filename = file.filename

    if filename.endswith(".csv"):
        df = pd.read_csv(path, encoding="latin1")

    elif filename.endswith(".xlsx"):
        df = pd.read_excel(path)

    else:
        flash("Upload CSV or Excel file only.", "danger")
        return redirect("/dashboard")

    try:
        dashboard_payload = build_dashboard_payload(df, file.filename)
    except ValueError as exc:
        flash(str(exc), "danger")
        return redirect("/dashboard")

    session["dashboard_payload"] = dashboard_payload

    return redirect("/dashboard")


# ---------------- SEND ALERT PAGE ---------------- #

@app.route("/send_alert_page")
def send_alert_page():
    conn = sqlite3.connect("users.db")
    cur = conn.cursor()
    cur.execute("SELECT name, email, phone, location FROM ngos ORDER BY name")
    ngos = cur.fetchall()
    cur.execute("SELECT ngo_email, location, status FROM ngo_alerts ORDER BY id DESC LIMIT 10")
    recent_alerts = cur.fetchall()
    conn.close()

    return render_template("send_alert.html", ngos=ngos, recent_alerts=recent_alerts)


# ---------------- SEND EMAIL ALERT ---------------- #

@app.route("/send_alert", methods=["POST"])
def send_alert():

    global prepared_data, consumed_data, waste_data

    receiver = request.form.get("receiver")
    details = request.form.get("details")

    location = details

    if not receiver:
        flash("Please select or enter an NGO email.", "warning")
        return redirect("/send_alert_page")

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()
    cur.execute(
        "INSERT INTO ngo_alerts(ngo_email, location, status) VALUES(?, ?, ?)",
        (receiver, location, "Pending")
    )
    alert_id = cur.lastrowid
    conn.commit()
    conn.close()

    base_url = request.host_url.rstrip("/")
    accept_link = f"{base_url}/ngo/alert-response/{alert_id}/accept"
    reject_link = f"{base_url}/ngo/alert-response/{alert_id}/reject"

    message = send_email(receiver, location, accept_link, reject_link)

    if "success" in message.lower():
        clear_alert_session()
        prepared_data = []
        consumed_data = []
        waste_data = []
        flash("Email sent successfully!", "success")
        return redirect("/dashboard")
    else:
        conn = sqlite3.connect("users.db")
        cur = conn.cursor()
        cur.execute("DELETE FROM ngo_alerts WHERE id=?", (alert_id,))
        conn.commit()
        conn.close()
        flash("Email Failed!", "danger")
        return redirect("/dashboard")


@app.route("/ngo/alert-response/<int:alert_id>/<action>")
def ngo_alert_response(alert_id, action):
    if action not in ["accept", "reject"]:
        flash("Invalid response link.", "danger")
        return redirect("/")

    status = "Accepted" if action == "accept" else "Rejected"

    conn = sqlite3.connect("users.db")
    cur = conn.cursor()
    cur.execute("""
        SELECT ngo_alerts.ngo_email, ngo_alerts.location, ngo_alerts.status, ngos.name, ngos.phone
        FROM ngo_alerts
        LEFT JOIN ngos ON ngos.email = ngo_alerts.ngo_email
        WHERE ngo_alerts.id=?
    """, (alert_id,))
    alert = cur.fetchone()

    if not alert:
        conn.close()
        flash("This alert request was not found.", "warning")
        return render_template("ngo_response.html", response_status="Not Found", alert=None)

    if alert[2] == "Pending":
        cur.execute("UPDATE ngo_alerts SET status=? WHERE id=?", (status, alert_id))
        conn.commit()

    cur.execute("""
        SELECT ngo_alerts.ngo_email, ngo_alerts.location, ngo_alerts.status, ngos.name, ngos.phone
        FROM ngo_alerts
        LEFT JOIN ngos ON ngos.email = ngo_alerts.ngo_email
        WHERE ngo_alerts.id=?
    """, (alert_id,))
    updated_alert = cur.fetchone()
    conn.close()

    return render_template("ngo_response.html", response_status=updated_alert[2], alert=updated_alert)


@app.route("/download_report")
def download_report():

    if "email" not in session:
        return redirect("/")

    payload = session.get("dashboard_payload", default_dashboard_payload())

    if not payload.get("has_data"):
        flash("Upload food data before downloading the report.", "warning")
        return redirect("/dashboard")

    pdf_buffer = io.BytesIO()

    with PdfPages(pdf_buffer) as pdf:
        fig, axes = plt.subplots(2, 1, figsize=(8.27, 11.69))

        if payload.get("dataset_type") == "daily":
            series = payload["trend_values"]
            x = np.arange(len(payload["trend_labels"]))
            width = 0.25
            colors = ["#2563eb", "#22c55e", "#ef4444"]
            for idx, dataset in enumerate(series):
                axes[0].bar(
                    x + ((idx - 1) * width),
                    dataset["data"],
                    width=width,
                    label=dataset["label"],
                    color=colors[idx % len(colors)]
                )
            axes[0].set_xticks(x)
            axes[0].set_xticklabels(payload["trend_labels"], rotation=30, ha="right")
            axes[0].legend()
            axes[0].set_ylabel("Quantity (kg)")
        else:
            axes[0].bar(payload["trend_labels"], payload["trend_values"], color="#4f46e5")
            axes[0].set_ylabel("Waste Quantity")
        axes[0].set_title(payload["chart_titles"]["trend"])
        axes[0].set_xlabel("Period")
        axes[0].grid(True, alpha=0.3)

        if payload["forecast_values"]:
            axes[1].plot(
                payload["forecast_labels"],
                payload["forecast_values"],
                marker="o",
                linestyle="--",
                color="#9333ea"
            )
            axes[1].set_title("Future Waste Forecast")
            axes[1].set_xlabel("Year")
            axes[1].set_ylabel("Predicted Waste (Tons)")
            axes[1].grid(True, alpha=0.3)
        else:
            axes[1].text(0.5, 0.5, "No forecast data available", ha="center", va="center")
            axes[1].set_axis_off()

        fig.suptitle("Food Waste Report", fontsize=16, fontweight="bold")
        fig.text(0.1, 0.96, f"Source file: {payload['source_name']}", fontsize=11)
        fig.text(0.1, 0.94, f"Records analyzed: {payload['record_count']}", fontsize=11)
        fig.text(0.1, 0.92, f"Status: {payload['alert']['message']}", fontsize=11)
        fig.tight_layout(rect=[0, 0, 1, 0.90])

        pdf.savefig(fig)
        plt.close(fig)

    pdf_buffer.seek(0)

    return send_file(
        pdf_buffer,
        as_attachment=True,
        download_name="food_waste_report.pdf",
        mimetype="application/pdf"
    )


@app.route("/predict", methods=["POST"])
def predict():

    quantity = int(request.form["quantity"])

    if quantity < 100:
        alert = "Green"
        message = "Low Food Waste - Everything is under control"
        color = "green"

    elif quantity < 150:
        alert = "Orange"
        message = "Medium Food Waste - Monitor the situation"
        color = "orange"

    else:
        alert = "Red"
        message = "High Food Waste - Immediate Action Required!"
        color = "red"

    session["prediction_alert"] = alert
    session["prediction_message"] = message
    session["prediction_color"] = color
    session["prediction_quantity"] = quantity

    return redirect("/dashboard")


# ---------------- LOGOUT ---------------- #

@app.route("/logout")
def logout():

    clear_alert_session()
    session.pop("email",None)
    session.pop("ngo_name", None)
    session.pop("ngo_email", None)
    session.pop("ngo_phone", None)
    session.pop("ngo_location", None)

    return redirect("/")


# ---------------- RUN ---------------- #

if __name__ == "__main__":
    app.run(debug=True)
