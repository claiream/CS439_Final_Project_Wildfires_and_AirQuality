# Analysis of the Relationship Between Wildfires and Air Quality Index

CS 43900 Final Project, Fall 2026
Brady Hurd, Claire Mui, Lauren Ellis, Nathan Walsh, Tyson Brack

An interactive desktop app (PyQt6 + Matplotlib) for exploring how US wildfires relate to county-level air quality.

Repository: https://github.com/claiream/CS439_Final_Project_Wildfires_and_AirQuality

## Setup

Requires Python 3.12 or newer.(Tested with 3.14.7)

```bash
git clone https://github.com/claiream/CS439_Final_Project_Wildfires_and_AirQuality.git
cd CS439_Final_Project_Wildfires_and_AirQuality
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

Run all commands from the repository root, since the data paths are relative.

```bash
python WildfireVisualization.py
```

The cleaned data is included, so no preprocessing is needed first.

## Using the app

**Base Map tab**
- Each circle is a wildfire at its starting location. Size shows acres burned, and color shows the average AQI in its origin county while it burned.
- The minimum fire size slider **starts at 15,000 acres**. Lower it to see smaller fires (values near 1 acre are slower).
- Filter by fire cause: All, Natural, Undetermined or Human.
- Hover over a fire for its details, or over a county for its name and number of fires shown.

**Choropleth and AQI Line Plot tab**
- This tab appears after you enter both a start and end date (`YYYY-MM-DD`) and click **Submit Date Range**.
- Counties are colored by average AQI over the date range. The fires shown are those discovered in that range that match the other filters.
- Click a county to open a line plot of its daily AQI. You can open several at once.

**Example:** enter `2020-09-05` to `2020-09-15`, zoom in on California, then click Fresno and Mono counties.

Only fires of at least 1 acre with a usable containment date and AQI data for their county are displayed.

## Files

| File | Purpose |
|---|---|
| `WildfireVisualization.py` | Main application |
| `data_processing.py` | Cleans the raw data and writes the cleaned files |
| `legend.py` | Fire size legend |
| `finding_firecause.py` | Exploratory script used to check fire cause codes; not needed to run the app |
| `requirements.txt` | Python dependencies |

## Data

| Path in `data/` | Contents |
|---|---|
| `daily_aqi_by_county_all/` | Raw daily AQI by county, one CSV per year (2000–2025) |
| `fire_occurrence.parquet` | Wildfire records, stored as Parquet to reduce size |
| `US-counties.geojson` | County boundaries |
| `aqi_clean.parquet`, `fire_clean.parquet`, `counties_clean.parquet` | Cleaned files made by `data_processing.py` |

**Sources**
- EPA AirData, daily AQI by county: https://aqs.epa.gov/aqsweb/airdata/download_files.html
- NIFC InFORM Fire Occurrence Data Records: https://data-nifc.opendata.arcgis.com/datasets/nifc::inform-fire-occurrence-data-records

## Regenerating the cleaned data (optional)

```bash
python data_processing.py
```

This overwrites the three cleaned files and may take a while. It:
1. Combines the yearly AQI files
2. Adds 5-digit county FIPS codes to both datasets, using fire coordinates where the code is missing
3. Calculates each county's AQI change from its trailing 30-day median
4. Drops empty or all-zero fire columns and keeps only wildfires (`WF`)