"""
Name:        Logan Petraglia
CS230:       Section 5
Data:        Manhattan coffee shop inspections (NYC DOHMH Restaurant Inspection
             Results, NYC Open Data), saved as man.csv
URL:         <add your Streamlit Community Cloud link here>

Description:
This app helps a Manhattan office worker decide where to buy coffee before
work. It answers three questions using health inspection data:
  1. Which coffee shops have a chosen grade in chosen zip codes, and where are they?
  2. What are the most common violations in a zip code over a range of years?
  3. How do shops compare over time on a chosen violation, and which are the worst?

LLM(s) used: Claude (Anthropic) <add any others you used>
References:  Streamlit docs (docs.streamlit.io), PyDeck docs (deckgl.readthedocs.io),
             Matplotlib docs (matplotlib.org), NYC DOHMH inspection grading guide
"""
DATA_FILE = "man.csv"
import csv
import math
import os

import matplotlib.pyplot as plt
import pandas as pd
import pydeck as pdk
import streamlit as st

DATA_FILE = "man.csv"
FAVORITES_FILE = "favorites.csv"

st.set_page_config(page_title="Manhattan Coffee Inspections", page_icon="☕", layout="wide")


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

# Grade letter -> label, map/legend color (hex for text, RGB for PyDeck), and meaning
GRADE_INFO = {
    "A": {"label": "A - Best", "hex": "#2e7d32", "rgb": [46, 125, 50], "description": "Scored 0-13 points. Few problems found."},
    "B": {"label": "B - OK", "hex": "#f9a825", "rgb": [249, 168, 37], "description": "Scored 14-27 points. Some problems found."},
    "C": {"label": "C - Poor", "hex": "#c62828", "rgb": [198, 40, 40], "description": "Scored 28+ points. Many problems found."},
    "N": {"label": "Not yet graded", "hex": "#757575", "rgb": [117, 117, 117], "description": "Inspected but no grade given yet."},
    "Z": {"label": "Grade pending", "hex": "#6a1b9a", "rgb": [106, 27, 154], "description": "Shop is contesting its grade."},
}
NO_GRADE_RGB = [158, 158, 158]

# Radio label -> value stored in the critical_flag column
CRITICAL_CHOICES = {
    "All violations": None,
    "Critical only (can make people sick)": "Critical",
    "Not critical only": "Not Critical",
}

# Chain names that appear two ways in the data
NAME_FIXES = {
    "Starbucks Coffee": "Starbucks",
    "Blank Street Coffee": "Blank Street",
}


# ---------------------------------------------------------------------------
# Loading and cleaning
# ---------------------------------------------------------------------------

def clean_street(street):
    if not isinstance(street, str):
        return "Unknown street"
    words = street.strip().split()
    return " ".join(words).title()


def clean_shop_name(name):
    if not isinstance(name, str):
        return "Unknown shop"
    name = " ".join(name.strip().split()).title()
    name = name.replace("'S", "'s")
    name = name.replace("&Amp;", "&")
    words = [word.lower() if word[0].isdigit() else word for word in name.split()]
    name = " ".join(words)
    return NAME_FIXES.get(name, name)


@st.cache_data
def load_data(path):
    df = pd.read_csv(path)
    df["shop"] = df["dba"].apply(clean_shop_name)
    df["street_clean"] = df["street"].apply(clean_street)
    df["building"] = df["building"].fillna("").astype(str).str.strip()
    df["address"] = df["building"] + " " + df["street_clean"]
    df["inspection_date"] = pd.to_datetime(df["inspection_date"], errors="coerce")
    df["year"] = df["inspection_date"].dt.year
    df = df.dropna(subset=["zipcode"])
    df["zipcode"] = df["zipcode"].astype(int)
    df["shop_label"] = df["shop"] + " - " + df["address"]
    return df


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def filter_data(df, zips=None, grade=None, years=None, critical=None, shop_label=None):
    result = df
    if zips:
        result = result[result["zipcode"].isin(zips)]
    if grade:
        result = result[result["grade"] == grade]
    if years:
        start, end = years
        result = result[(result["year"] >= start) & (result["year"] <= end)]
    if critical:
        result = result[result["critical_flag"] == critical]
    if shop_label:
        result = result[result["shop_label"] == shop_label]
    return result


def latest_inspections(df):
    """One row per shop: its most recent inspection."""
    return df.sort_values("inspection_date").groupby("camis").tail(1)


def check_zip_text(text, valid_zips):
    """Returns (zip_or_None, message_type, message)."""
    text = text.strip()
    if text == "":
        return None, "info", "Optional: type your office zip code to pre-select it."
    try:
        zip_code = int(text)
    except ValueError:
        return None, "error", f"'{text}' is not a number. A zip code looks like 10001."
    if len(text) != 5:
        return None, "error", f"Zip codes have 5 digits; you typed {len(text)}."
    if zip_code not in valid_zips:
        closest = sorted(valid_zips, key=lambda z: abs(z - zip_code))[:3]
        return None, "warning", (f"No coffee shops in {zip_code} in this dataset. "
                                 f"Closest zip codes with data: {', '.join(str(z) for z in closest)}.")
    return zip_code, "success", f"Using zip code {zip_code}."


def read_favorites():
    favorites = []
    if not os.path.exists(FAVORITES_FILE):
        return favorites
    try:
        with open(FAVORITES_FILE, "r", newline="", encoding="utf-8") as file:
            for row in csv.DictReader(file):
                favorites.append(row)
    except (OSError, csv.Error):
        st.sidebar.warning("Could not read your saved favorites file.")
    return favorites


def write_favorites(favorites):
    try:
        with open(FAVORITES_FILE, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=["shop_label", "zipcode", "note"])
            writer.writeheader()
            writer.writerows(favorites)
    except OSError:
        st.error("Could not save favorites. Your change only lasts until you close the app.")


# ---------------------------------------------------------------------------
# Page 1: map
# ---------------------------------------------------------------------------

def page_map(df, selected_zips):
    """Question 1: Which coffee shops have a <grade> in <zip codes>, and where are they?"""
    st.write("Each dot is a coffee shop, colored by the grade from its **most recent** inspection. "
             "Hover over a dot to see the shop's name, address, grade, and score.")

    grade_labels = ["Any grade"] + [info["label"] for info in GRADE_INFO.values()]
    choice = st.radio("Grade", grade_labels, horizontal=True)
    grade = None
    for letter, info in GRADE_INFO.items():
        if info["label"] == choice:
            grade = letter

    shops = latest_inspections(filter_data(df, zips=selected_zips))
    shops = filter_data(shops, grade=grade)
    shops = shops.dropna(subset=["latitude", "longitude"])
    shops = shops[shops["latitude"] != 0]

    if shops.empty:
        st.warning("No shops match those choices. Try another grade or add more zip codes.")
        return

    # Columns the PyDeck layer and tooltip read from
    shops = shops.copy()
    shops["color"] = shops["grade"].map(lambda g: GRADE_INFO.get(g, {}).get("rgb", NO_GRADE_RGB))
    shops["grade_text"] = shops["grade"].fillna("No grade yet")
    shops["score_text"] = shops["score"].map(lambda s: "not scored" if pd.isna(s) else f"{s:.0f} points")
    shops["date_text"] = shops["inspection_date"].dt.strftime("%b %d, %Y")

    layer = pdk.Layer(
        "ScatterplotLayer",
        data=shops[["longitude", "latitude", "color", "shop", "address", "grade_text", "score_text", "date_text"]],
        get_position=["longitude", "latitude"],
        get_fill_color="color",
        get_line_color=[255, 255, 255],
        line_width_min_pixels=1,
        stroked=True,
        get_radius=45,
        radius_min_pixels=5,
        pickable=True,
    )
    view = pdk.ViewState(latitude=shops["latitude"].mean(), longitude=shops["longitude"].mean(), zoom=13)
    tooltip = {
        "html": "<b>{shop}</b><br/>{address}<br/>Grade: <b>{grade_text}</b><br/>"
                "Score: {score_text}<br/>Last inspected: {date_text}",
        "style": {"backgroundColor": "#3e2723", "color": "white", "fontSize": "13px"},
    }
    st.pydeck_chart(pdk.Deck(layers=[layer], initial_view_state=view, tooltip=tooltip,
                             map_style="light"))
    st.caption(f"{len(shops)} shops shown.")

    # Legend built from the same grade settings the map uses
    if grade:
        st.info(GRADE_INFO[grade]["description"])
    else:
        legend = " &nbsp; ".join(
            f"<span style='color:{info['hex']}'>●</span> {info['label']}" for info in GRADE_INFO.values()
        )
        st.markdown(legend + " &nbsp; <span style='color:#9e9e9e'>●</span> No grade", unsafe_allow_html=True)

    st.dataframe(shops[["shop", "address", "zipcode", "grade", "score"]].sort_values("score"),
                 hide_index=True, width="stretch")

    st.caption("⚠️ A grade only reflects the day of the inspection. Shops are inspected about once a year, "
               "so conditions may have changed since. Lower scores are better.")

    st.subheader("Best picks in these zip codes")
    show_best_picks(df, selected_zips)


def show_best_picks(df, selected_zips):
    """Ranked list of A-grade shops to try."""
    latest = latest_inspections(filter_data(df, zips=selected_zips))
    critical_counts = filter_data(df, zips=selected_zips, critical="Critical").groupby("camis").size()

    shop_cards = []
    for _, row in latest.iterrows():
        shop_cards.append({
            "name": row["shop"],
            "label": row["shop_label"],
            "zipcode": row["zipcode"],
            "grade": row["grade"] if isinstance(row["grade"], str) else "?",
            "score": row["score"],
            "critical": int(critical_counts.get(row["camis"], 0)),
        })

    picks = []
    for card in shop_cards:
        if card["grade"] != "A" or pd.isna(card["score"]):
            continue
        card["rank_value"] = card["score"] + 2 * card["critical"]
        picks.append(card)
    picks.sort(key=lambda card: card["rank_value"])

    if not picks:
        st.warning("No A-grade shops in these zip codes.")
        return

    st.write(f"{len(picks)} A-grade shops found. Ranked by latest score plus 2 points for every "
             "critical violation on record (lower is better):")
    for number, card in enumerate(picks[:10], start=1):
        st.markdown(f"**{number}. {card['name']}** ({card['zipcode']}): score {card['score']:.0f}, "
                    f"{card['critical']} critical violation(s) on record")

    st.subheader("Save a favorite")
    top_labels = [card["label"] for card in picks[:10]]
    to_save = st.selectbox("Shop", top_labels, key="fav_pick")
    note = st.text_input("Note (optional)", max_chars=80, placeholder="e.g. good oat latte")
    if st.button("Save to favorites"):
        favorites = read_favorites()
        already_saved = [fav["shop_label"] for fav in favorites]
        if to_save in already_saved:
            st.info("That shop is already in your favorites.")
        else:
            zip_for_shop = next(card["zipcode"] for card in picks if card["label"] == to_save)
            favorites.append({"shop_label": to_save, "zipcode": zip_for_shop, "note": note.strip()})
            write_favorites(favorites)
            st.success(f"Saved {to_save}.")


# ---------------------------------------------------------------------------
# Page 2: common violations
# ---------------------------------------------------------------------------

def page_violations(df, selected_zips):
    """Question 2: What are the most common violations in <zip code> over <years>?"""
    st.write("Each inspection can cite several violations. This chart counts how often each "
             "violation was cited in the zip code and years you choose.")

    min_year, max_year = int(df["year"].min()), int(df["year"].max())
    years = st.slider("Inspection years", min_year, max_year, (max(min_year, max_year - 1), max_year))
    critical_label = st.radio("Violation type", list(CRITICAL_CHOICES.keys()), horizontal=True)
    zip_labels = ["All selected zip codes"] + [str(z) for z in selected_zips]
    zip_choice = st.selectbox("Zip code", zip_labels)
    zips = selected_zips if zip_choice == "All selected zip codes" else [int(zip_choice)]

    rows = filter_data(df, zips=zips, years=years, critical=CRITICAL_CHOICES[critical_label])
    rows = rows.dropna(subset=["violation_description"])
    if rows.empty:
        st.warning("No violations match. Try widening the year range or choosing another zip code.")
        return

    # Count each violation and remember whether it is critical (for bar color)
    summary = (rows.groupby("violation_description")
                   .agg(count=("camis", "size"), critical=("critical_flag", "first"))
                   .sort_values("count", ascending=False)
                   .head(10)
                   .iloc[::-1])  # reversed so the most common bar is on top
    labels = [d if len(d) <= 55 else d[:55] + "..." for d in summary.index]
    colors = ["#c62828" if flag == "Critical" else "#8d6e63" for flag in summary["critical"]]

    fig, ax = plt.subplots(figsize=(10, 5.5))
    bars = ax.barh(labels, summary["count"], color=colors)
    ax.bar_label(bars, padding=3, fontsize=9)
    place = "all selected zip codes" if zip_choice == "All selected zip codes" else f"zip code {zip_choice}"
    ax.set_title(f"Top violations in {place}, {years[0]}-{years[1]}", fontsize=13, fontweight="bold")
    ax.set_xlabel("Number of times cited")
    ax.set_ylabel("Violation")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color="#c62828"),
                       plt.Rectangle((0, 0), 1, 1, color="#8d6e63")],
              labels=["Critical", "Not critical"], loc="lower right", title="Violation type")
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)

    st.caption(f"Based on {len(rows)} violations from {rows['camis'].nunique()} shops. "
               "⚠️ Zip codes with more shops will have more violations, so compare zip codes with care. "
               "Critical violations are the ones most likely to make people sick.")

    with st.expander("Check: critical violations per zip code (loop vs Pandas)"):
        show_loop_vs_pandas(df, selected_zips)


def show_loop_vs_pandas(df, selected_zips):
    """Counts critical violations per zip code two ways and checks they match."""
    loop_counts = {}
    for _, row in filter_data(df, zips=selected_zips).iterrows():
        if row["critical_flag"] == "Critical":
            zip_code = row["zipcode"]
            loop_counts[zip_code] = loop_counts.get(zip_code, 0) + 1

    critical_rows = filter_data(df, zips=selected_zips, critical="Critical")
    pandas_counts = critical_rows.groupby("zipcode").size().to_dict()

    if loop_counts == pandas_counts:
        st.success("The loop and Pandas give the same counts for every zip code.")
    else:
        st.error("The loop and Pandas disagree.")
    table = pd.DataFrame({"Loop count": pd.Series(loop_counts), "Pandas count": pd.Series(pandas_counts)})
    table.index.name = "Zip code"
    st.dataframe(table.sort_values("Pandas count", ascending=False), width="stretch")


# ---------------------------------------------------------------------------
# Page 3: compare shops
# ---------------------------------------------------------------------------

def page_compare(df, selected_zips):
    """Question 3: How do shops compare over time on a <violation>, and which are the worst?"""
    st.write("Pick a violation to compare only the shops that were cited for it, then pick a shop "
             "to see how its inspection score changed over time.")

    rows = filter_data(df, zips=selected_zips).dropna(subset=["score"])
    if rows.empty:
        st.warning("No scored inspections in these zip codes.")
        return

    top_violations = rows["violation_description"].value_counts().head(15).index
    violation_options = ["Any violation"] + list(top_violations)
    violation = st.selectbox("Violation", violation_options,
                             format_func=lambda v: v if len(v) <= 80 else v[:80] + "...")
    if violation != "Any violation":
        cited_shops = rows.loc[rows["violation_description"] == violation, "camis"].unique()
        rows = rows[rows["camis"].isin(cited_shops)]
        st.caption(f"{len(cited_shops)} shops were cited for this violation.")

    shop_options = sorted(rows["shop_label"].unique())
    shop_label = st.selectbox("Shop", shop_options)
    history = filter_data(rows, shop_label=shop_label)
    by_date = history.groupby("inspection_date")["score"].max()

    # Line chart with grade bands so the user can read A/B/C at a glance
    fig, ax = plt.subplots(figsize=(10, 4.5))
    top = max(40, by_date.max() + 5)
    ax.axhspan(0, 13.5, color=GRADE_INFO["A"]["hex"], alpha=0.12, label="A range (0-13)")
    ax.axhspan(13.5, 27.5, color=GRADE_INFO["B"]["hex"], alpha=0.15, label="B range (14-27)")
    ax.axhspan(27.5, top, color=GRADE_INFO["C"]["hex"], alpha=0.10, label="C range (28+)")
    ax.plot(by_date.index, by_date.values, color="#3e2723", marker="o", linewidth=2, label="Inspection score")
    for date, score in by_date.items():
        ax.annotate(f"{score:.0f}", (date, score), textcoords="offset points", xytext=(0, 7),
                    ha="center", fontsize=9)
    ax.set_ylim(0, top)
    ax.set_title(f"Inspection scores for {shop_label}", fontsize=13, fontweight="bold")
    ax.set_xlabel("Inspection date")
    ax.set_ylabel("Score (points, lower is better)")
    ax.spines[["top", "right"]].set_visible(False)
    ax.legend(loc="upper left", fontsize=8)
    fig.autofmt_xdate()
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)

    if len(by_date) == 1:
        st.info("This shop has only one scored inspection, so there is no trend to show yet.")

    scores = list(by_date.values)
    total = 0
    worst = scores[0]
    for score in scores:
        total += score
        if score > worst:
            worst = score
    my_average = total / len(scores)

    pandas_average = by_date.mean()
    pandas_worst = by_date.max()
    average_matches = math.isclose(my_average, pandas_average)
    worst_matches = math.isclose(worst, pandas_worst)

    col1, col2 = st.columns(2)
    col1.metric("Average score", f"{my_average:.1f} pts")
    col2.metric("Worst score", f"{worst:.0f} pts")
    with st.expander("Check: loop vs Pandas"):
        st.write(f"Loop average {my_average:.3f} vs .mean() {pandas_average:.3f} -> match: {average_matches}")
        st.write(f"Loop max {worst} vs .max() {pandas_worst} -> match: {worst_matches}")

    st.subheader("Worst shops")
    cutoff = st.slider("Show shops whose latest score is at least", 0, 100, 28,
                       help="28 or more points is a C grade.")
    latest = latest_inspections(rows)
    worst_shops = latest[latest["score"] >= cutoff].sort_values("score", ascending=False)
    if worst_shops.empty:
        st.success(f"No shop here has a latest score of {cutoff} or more.")
    else:
        st.dataframe(worst_shops[["shop", "address", "score", "grade", "inspection_date"]],
                     hide_index=True, width="stretch")
    st.caption("⚠️ Re-inspections often score lower than first inspections because the shop has "
               "fixed the problems, so one high score does not mean a shop is always bad.")


# Sidebar page name -> page heading and the function that draws it
PAGES = {
    "Shop map": {"title": "Where are the shops with the grade I want?", "draw": page_map},
    "Common violations": {"title": "What problems do inspectors find most?", "draw": page_violations},
    "Compare shops": {"title": "How do shops compare over time?", "draw": page_compare},
}


# ---------------------------------------------------------------------------
# Main app
# ---------------------------------------------------------------------------

def main():
    try:
        df = load_data(DATA_FILE)
    except FileNotFoundError:
        st.error(f"Could not find {DATA_FILE}. Put it in the same folder as app.py.")
        st.stop()

    st.title("☕ Manhattan Coffee Shop Inspections")
    st.write("Planning your morning coffee run? This app uses NYC Health Department inspection "
             "results to show which Manhattan coffee shops near you keep the cleanest kitchens. "
             "Start by choosing your zip codes in the sidebar.")
    with st.expander("How to read inspection scores"):
        st.write("Inspectors add points for every violation they find, so **a lower score is better**. "
                 "0-13 points earns an A, 14-27 a B, and 28 or more a C. A shop may show 'Not yet "
                 "graded' (N) or 'Grade pending' (Z) while it waits for a re-inspection or contests a grade. "
                 f"This dataset has {df['camis'].nunique()} shops, mostly inspected in 2025-2026.")

    st.sidebar.header("Choose")
    page_name = st.sidebar.radio("Page", list(PAGES.keys()))

    zip_options = sorted(df["zipcode"].unique().tolist())

    typed = st.sidebar.text_input("Your office zip code", placeholder="10001")
    office_zip, kind, message = check_zip_text(typed, zip_options)
    getattr(st.sidebar, kind)(message)

    default_zips = [office_zip] if office_zip else zip_options[:3]
    selected_zips = st.sidebar.multiselect("Zip codes", zip_options, default=default_zips)

    favorites = read_favorites()
    if favorites:
        st.sidebar.subheader("Your favorites")
        for fav in favorites:
            note = f" - {fav['note']}" if fav.get("note") else ""
            st.sidebar.write(f"⭐ {fav['shop_label']}{note}")
        if st.sidebar.button("Clear favorites"):
            write_favorites([])
            st.rerun()

    if not selected_zips:
        st.warning("Pick one or more zip codes in the sidebar.")
        st.stop()

    page = PAGES[page_name]
    st.header(page["title"])
    page["draw"](df, selected_zips)


main()