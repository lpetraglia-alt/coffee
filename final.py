#[DEPLOY]
# App link https://coffee-ydpfsx8qip9qyn33zejqci.streamlit.app/
# Problem Streamlit Cloud could not run the app at first because it did not know which packages to install
# Fix I added requirements.txt with streamlit pandas matplotlib and pydeck so the server installs them before starting the app - (i did use ai to help me out with this one)

"""
Name:        Logan Petraglia
CS230:       Section 5
Data:        Manhattan coffee shop inspections (NYC DOHMH Restaurant Inspection
             Results, NYC Open Data), saved as man.csv
URL:         https://coffee-ydpfsx8qip9qyn33zejqci.streamlit.app/

Description:
This app helps a Manhattan office worker decide where to buy coffee before
work. It answers three questions using health inspection data:
  1. Which coffee shops have a chosen grade in chosen zip codes, and where are they?
  2. What are the most common violations in a zip code over a range of years?
  3. How do shops compare over time on a chosen violation, and which are the worst?

LLM(s) used: Claude (Anthropic)
References:  Streamlit docs (docs.streamlit.io), PyDeck docs (deckgl.readthedocs.io),
             Matplotlib docs (matplotlib.org), NYC DOHMH inspection grading guide
"""

# Imports and settings
# csv reads and writes the favorites file
# math gives math.isclose to check if twonumbers match
# os gives os.path.exists to check if the favorites file exists and if it was created
# matplotlib.pyplot as plt draws the bar chart and the line chart 
# pandas as pd loads the CSV into a table andsorts it
# pydeck as pdk draws the map with colored dots and hover boxes
# streamlit as st builds the web app the user sees
# DATA_FILE is the dataset the app reads
# FAVORITES_FILE is where saved favorite shops are stored
import csv
import math
import os

import matplotlib.pyplot as plt
import pandas as pd
import pydeck as pdk
import streamlit as st

DATA_FILE = "man.csv"
FAVORITES_FILE = "favorites.csv"

# Page setup
# Sets the browser tab title to Manhattan Coffee Inspections with a coffeee icon and uses the full screen width
#  comes before any other Streamlit command
st.set_page_config(page_title="Manhattan Coffee Inspections", page_icon="☕", layout="wide")


#[DICT_DRIVEN] IDENTIFY & EXPLAIN
# GRADE_INFO stores the label colors and meaning for each grade in one place
# The grade buttons map dots legend info box and line chart bands all read from it
# Changing a color here changes it everywhere in the app
# Example for grade B the button says B OK the map dot is yellow and the info box says it scored 14 to 27 points
GRADE_INFO = {  # Creates the GRADE_INFO dictionary
    "A": {"label": "A - Best", "hex": "#2e7d32", "rgb": [46, 125, 50], "description": "Scored 0-13 points. Few problems found."},
    "B": {"label": "B - OK", "hex": "#f9a825", "rgb": [249, 168, 37], "description": "Scored 14-27 points. Some problems found."},
    "C": {"label": "C - Poor", "hex": "#c62828", "rgb": [198, 40, 40], "description": "Scored 28+ points. Many problems found."},
    "N": {"label": "Not yet graded", "hex": "#757575", "rgb": [117, 117, 117], "description": "Inspected but no grade given yet."},
    "Z": {"label": "Grade pending", "hex": "#6a1b9a", "rgb": [106, 27, 154], "description": "Shop is contesting its grade."},
}
# Each grade key holds a smaller dictionary with four entries
# label is the text on the grade button
# hex is the color as a hex code used for the legend and charts
# rgb is the same color as red green and blue amounts from 0 to 255 used for map dots
# description explains what the grade means
# NO_GRADE_RGB is the gray used for shops with no grade
NO_GRADE_RGB = [158, 158, 158]

# Links each Violation type button to the critical_flag value used to filter
# All violations uses None so nothing is filtered
# Critical only keeps rows marked Critical which can make people sick
# Not critical only keeps rows marked Not Critical
CRITICAL_CHOICES = {
    "All violations": None,
    "Critical only (can make people sick)": "Critical",
    "Not critical only": "Not Critical",
}

# Merges chain names that appear two ways in the data into one shorter name
NAME_FIXES = {
    "Starbucks Coffee": "Starbucks",
    "Blank Street Coffee": "Blank Street",
}

# Loading and cleaning

def clean_street(street):
    if not isinstance(street, str):
        return "Unknown street"
    words = street.strip().split()
    return " ".join(words).title()

# clean_street tidies street names
# Missing values become Unknown street
# split breaks the text into words and drops extra spaces
# join puts the words back with single spaces and title capitalizes each word
# The result looks like West 32 Street

#[AI_REWRITE] REWRITE
# Cleans messy shop names from the dba column so they look the same across the app
# The AI version packed several steps into one line and used a list comprehension
# I rewrote it with one step per line and a plain for loop so each step is easy to follow
# It gives the same results as the original
# Example STARBUCKS COFFEE with extra spaces becomes Starbucks
# Example CAFE ON 44TH ST becomes Cafe On 44th St
# Original AI version commented out
# def clean_shop_name(name):
#     if not isinstance(name, str):
#         return "Unknown shop"
#     name = " ".join(name.strip().split()).title()
#     name = name.replace("'S", "'s")
#     name = name.replace("&Amp;", "&")
#     words = [word.lower() if word[0].isdigit() else word for word in name.split()]
#     name = " ".join(words)
#     return NAME_FIXES.get(name, name)

# My simpler version
def clean_shop_name(name):
    # Step 1 if the name is missing give a placeholder
    if not isinstance(name, str):
        return "Unknown shop"
    # Step 2 split into words which also removes extra spaces
    words = name.split()
    # Step 3 join the words with single spaces
    name = " ".join(words)
    # Step 4 capitalize the first letter of each word
    name = name.title()
    # Step 5 fix what title breaks like a capital S after an apostrophe and the Amp code for an ampersand
    name = name.replace("'S", "'s")
    name = name.replace("&Amp;", "&")
    # Step 6 lowercase words that start with a number so 44Th becomes 44th
    fixed_words = []
    for word in name.split():
        if word[0].isdigit():
            fixed_words.append(word.lower())
        else:
            fixed_words.append(word)
    name = " ".join(fixed_words)
    # Step 7 merge chain names spelled two ways like Starbucks Coffee into Starbucks
    if name in NAME_FIXES:
        name = NAME_FIXES[name]
    return name

# clean_shop_name works like clean_street but for shop names
# Missing names become Unknown shop and NAME_FIXES merges chain names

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


# load_data reads and cleans man.csv
# st.cache_data loads the file once and reuses it instead of rereading 3000 plus rows on every click
# read_csv reads man.csv into a table called df
# shop holds the cleaned name for every row
# street_clean holds the cleaned street
# building fills blanks turns numbers into text and trims spaces
# address joins building and street into one readable address
# to_datetime turns date text into real dates and errors coerce turns bad dates into blanks instead of crashing
# year pulls the year from each date for the year slider
# dropna removes rows with no zip code and astype int turns decimal zip codes into whole numbers
# shop_label joins name and address so shops with the same name can be told apart
# return df sends back the cleaned table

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
# filter_data narrows the table using only the filters that are given
# Every filter defaults to None which means do not filter by it
# result starts as the full table
# zips keeps rows whose zip code is in the list
# grade keeps rows with that grade
# years splits the range into start and end and keeps rows between them where both conditions must be true
# critical keeps rows whose critical_flag matches
# shop_label keeps rows for one shop
# return result gives back the filtered table

def latest_inspections(df):
    """One row per shop: its most recent inspection."""
    return df.sort_values("inspection_date").groupby("camis").tail(1)

# latest_inspections keeps only the most recent inspection for each shop
# sort_values sorts rows from oldest to newest
# groupby camis groups rows by shop since camis is the unique shop ID
# tail 1 takes the last row in each group which is the newest inspection

#[INPUT_CHECK] AUGMENT
# Checks the office zip code box and shows a helpful message instead of crashing
# try except catches letters and the if statements catch the wrong length or a zip with no shops
# I added the isdigit check so plus or minus signs give a clear error instead of a confusing no shops warning
# Example abc shows a red error saying it is not a number
# Example minus 1000 shows a red error saying use digits only where before my change it showed a no shops warning
# Example 10001 shows a green message saying Using zip code 10001
def check_zip_text(text, valid_zips):
    """Returns (zip_or_None, message_type, message)."""
    text = text.strip()
    if text == "":
        return None, "info", "Optional: type your office zip code to pre-select it."
    try:
        zip_code = int(text)
    except ValueError:
        return None, "error", f"'{text}' is not a number. A zip code looks like 10001."
    if not text.isdigit():  # ADDED blocks signed numbers like minus 1000 that int accepts
        return None, "error", "Use digits only, no signs or symbols. A zip code looks like 10001."
    if len(text) != 5:
        return None, "error", f"Zip codes have 5 digits; you typed {len(text)}."
    if zip_code not in valid_zips:
        closest = sorted(valid_zips, key=lambda z: abs(z - zip_code))[:3]
        return None, "warning", (f"No coffee shops in {zip_code} in this dataset. "
                                 f"Closest zip codes with data: {', '.join(str(z) for z in closest)}.")
    return zip_code, "success", f"Using zip code {zip_code}."
# strip removes extra spaces
# An empty box shows a blue tip saying the box is optional
# int tries to turn the text into a number and ValueError catches text like abc
# isdigit blocks signs and symbols
# len checks for exactly 5 digits
# A zip with no coffee shops like 99999 shows a yellow warning
# sorted with abs finds the 3 closest zip codes in the data to suggest instead

#[FILE_IO] IDENTIFY & EXPLAIN
# read_favorites and write_favorites save favorite shops to favorites.csv so the sidebar remembers them between reloads
# Both use try except so a missing or broken file shows a warning instead of crashing
# Example pick a shop add the note good oat latte and click Save
# This adds a row to favorites.csv and the sidebar shows a ⭐ with the shop label and note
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

# read_favorites loads saved favorites from favorites.csv
# favorites starts as an empty list
# os.path.exists returns the empty list if nothing has been saved yet
# with open in r mode reads the file and closes it automatically when done
# DictReader reads one row at a time as a dictionary using the header row as keys
# append adds each row to the list
# except shows a yellow sidebar warning if the file cannot be opened or is broken

def write_favorites(favorites):
    try:
        with open(FAVORITES_FILE, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=["shop_label", "zipcode", "note"])
            writer.writeheader()
            writer.writerows(favorites)
    except OSError:
        st.error("Could not save favorites. Your change only lasts until you close the app.")


# write_favorites saves the favorites list to favorites.csv
# w mode replaces the whole file or creates it if missing
# DictWriter turns each dictionary into a CSV row with the columns shop_label zipcode and note
# writeheader writes the column names and writerows writes one row per favorite
# except shows a red error if the file cannot be saved such as in a read only folder

def page_map(df, selected_zips):
    """Question 1: Which coffee shops have a <grade> in <zip codes>, and where are they?"""
    st.write("Each dot is a coffee shop, colored by the grade from its **most recent** inspection. "
             "Hover over a dot to see the shop's name, address, grade, and score.")

    #[LIST_COMP] IDENTIFY & EXPLAIN
    # Builds the grade button labels with a list comprehension that pulls each label from GRADE_INFO
    # Any grade is added at the front
    # The buttons always match the dictionary so a new grade gets a button automatically
    # Example result Any grade then A Best B OK C Poor Not yet graded and Grade pending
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
    # Shows the grade buttons and finds which shops go on the map
    # st.write shows the intro text above the map
    # st.radio shows the labels as a row of buttons and saves the one clicked
    # The for loop turns the clicked label back into a grade letter and Any grade stays None so nothing is filtered
    # latest_inspections keeps the sidebar zip codes then only the newest inspection per shop
    # filter_data with grade keeps only shops with the chosen grade
    # dropna removes shops with no location and latitude 0 removes bad locations
    # If no shops are left a yellow warning shows and return stops the page
    # Adds the columns the map layer and hover box read from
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
    # Gives each shop a color and text then draws one dot per shop with a hover box
    # copy makes a copy of the table to add columns to
    # color is green for A yellow for B red for C and gray for no grade
    # grade_text score_text and date_text hold readable text like 12 points or Mar 13 2026
    # pdk.Layer sets the position color white outline and size of each dot and pickable allows hovering
    # ViewState centers the map on the shops at neighborhood zoom
    # tooltip sets the hover box text and its dark style
    # st.pydeck_chart shows the map and st.caption shows how many shops are on it
    # Legend uses the same grade settings as the map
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

# Shows everything under the map
# One grade picked shows a blue box explaining that grade
# Any grade shows a color legend with one dot per grade plus a gray No grade dot
# nbsp is a space in web code and unsafe_allow_html lets the colored dots show
# st.dataframe lists the shops from lowest score so the best come first
# hide_index hides row numbers and width stretch fills the page
# st.caption warns that a grade only reflects inspection day and lower scores are better
# show_best_picks lists the top A grade shops and the favorites section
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
# show_best_picks ranks the A grade shops in the chosen zip codes shows the top 10 and lets the user save a favorite
# latest gets the newest inspection for each shop
# critical_counts counts critical violations per shop
# The first loop builds a card for each shop with its name label zip grade score and critical count
# A blank grade becomes a question mark
# The second loop skips shops that are not grade A or have no score
# rank_value is the score plus 2 points per critical violation and lower is better
# picks.sort orders shops from best to worst
# If there are no A grade shops a warning shows and the function stops
# enumerate numbers the top 10 from 1 to 10
# selectbox picks a shop from the top 10 and text_input adds an optional note
# Clicking Save loads current favorites and skips the shop if it is already saved
# Otherwise it finds the shop zip code adds the shop with its note and saves with write_favorites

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

    # Start of the common violations page with the controls and the matching rows
    # min_year and max_year find the earliest and latest years in the data
    # st.slider picks a year range and starts on the last two years
    # st.radio shows the violation type buttons from CRITICAL_CHOICES
    # zip_labels lists All selected zip codes plus each sidebar zip code
    # zips uses every selected zip code or just the one picked
    # filter_data keeps violations matching the zip codes years and type
    # dropna removes rows with no violation written down
    # If nothing matches a yellow warning shows and the page stops

    # Counts each violation and notes if it is critical for the bar color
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

# Counts the 10 most common violations and draws a bar chart with red for critical and brown for the rest
# groupby and agg count how often each violation was cited and note if it is critical
# sort_values and head keep the top 10 and iloc reversed puts the most common bar on top
# labels cuts names longer than 55 characters
# colors makes critical bars red and the rest brown
# subplots creates a blank chart 10 wide and 5 and a half tall
# barh draws horizontal bars and bar_label writes each count at the end of its bar
# place sets the title wording for all zip codes or one zip code
# set_title set_xlabel and set_ylabel add the title and axis labels
# spines hides the top and right borders
# legend explains that red means critical and brown means not critical
# tight_layout keeps labels from getting cut off
# st.pyplot shows the chart and plt.close frees the memory
# st.caption shows how many violations and shops the chart uses plus a caution about comparing zip codes
# st.expander is a collapsible section that runs show_loop_vs_pandas

#[LOOP_VS_PANDAS] IDENTIFY & EXPLAIN
# Counts critical violations per zip code two ways with a for loop that adds to a dictionary and with pandas groupby size
# It then compares the two dictionaries to show both give the same answer
# Example zips 10001 and 10002 give 78 and 66 both ways
# The app then shows a green message saying the counts match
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

# loop_counts starts as an empty dictionary mapping each zip code to its count
# The loop checks every row in the chosen zip codes and adds 1 for each critical violation
# get with 0 starts a zip code at 0 if it is not in the dictionary yet
# critical_rows keeps only critical rows and groupby size to_dict counts them per zip code
# If both dictionaries match a green message shows otherwise a red error shows
# The table puts the loop counts next to the pandas counts sorted from most critical violations to fewest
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
    # Start of the compare shops page
    # Lets the user narrow shops by violation pick one shop and see its score on each inspection date
    # rows keeps the chosen zip codes and drops inspections with no score
    # If nothing is left a warning shows and the page stops
    # value_counts and head find the 15 most common violations
    # The violation dropdown offers Any violation plus those 15 and format_func cuts long names to 80 characters
    # Picking a specific violation keeps only shops cited for it with all of their inspections
    # st.caption shows how many shops were cited
    # shop_options is an alphabetical list of the remaining shops for the shop dropdown
    # history keeps only the chosen shop rows
    # by_date keeps one score per inspection date since each inspection has one row per violation
    # Line chart with grade bands so the user can read A B or C at a glance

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

    #[MANUAL_CALC] IDENTIFY & EXPLAIN
    # Finds the shop average and worst score with my own for loop using a running total and a biggest so far check
    # Compares the results with pandas mean and max using math.isclose to show they match
    # The numbers appear as the Average score and Worst score metrics
    # Example scores 12 25 and 9 give an average of 15 point 3 and a worst of 25 both ways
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

# Draws the shop score over time then checks the loop average and worst score against pandas then lists the worst shops
# top sets the chart height to 40 or higher if the worst score is above that
# The three axhspan lines shade light bands green for A yellow for B and red for C
# plot draws the score line with a dot at each inspection and annotate writes each score above its dot
# set_ylim set_title set_xlabel and set_ylabel set the axis range title and labels
# spines hides the top and right borders and legend explains the bands and the line
# autofmt_xdate tilts the dates so they do not overlap
# st.pyplot shows the chart and plt.close frees the memory
# A shop with only one inspection gets a note that there is no trend yet
# scores lists the shop scores and worst starts as the first score
# The loop adds each score to total and keeps the highest as worst
# my_average divides the total by the number of scores
# mean and max get the same numbers from pandas and math.isclose checks they match
# st.columns and metric show the average and worst score side by side
# The expander shows both versions and whether they match
# The cutoff slider starts at 28 which is the C grade line
# worst_shops keeps the newest inspection for each shop at or above the cutoff sorted worst first
# If none qualify a green message shows otherwise a table lists them
# st.caption warns that one high score does not mean a shop is always bad

# Links each sidebar page name to its heading and the function that draws it
PAGES = {
    "Shop map": {"title": "Where are the shops with the grade I want?", "draw": page_map},
    "Common violations": {"title": "What problems do inspectors find most?", "draw": page_violations},
    "Compare shops": {"title": "How do shops compare over time?", "draw": page_compare},
}

def main():
    try:
        df = load_data(DATA_FILE)
    except FileNotFoundError:
        st.error(f"Could not find {DATA_FILE}. Put it in the same folder as final.py.")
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
# main runs the app
# It loads man.csv and stops with a red error if the file is missing
# st.title and st.write show the title and intro
# The expander explains scores and grades and how many shops are in the data
# The sidebar radio shows the page buttons from PAGES
# zip_options is a sorted list of every zip code in the data
# check_zip_text checks the typed office zip and returns the zip or None plus a message type and message
# getattr shows the message in the right style so an error runs st.sidebar.error
# default_zips selects the typed zip if valid or the first 3 zip codes otherwise
# multiselect is the zip code picker
# Saved favorites are listed with a star and their note
# Clear favorites empties the file and reloads the app with st.rerun
# If no zip codes are picked a warning shows and the app stops
# PAGES looks up the chosen page then st.header shows its heading and draw runs its function