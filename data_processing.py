import pandas as pd
from pathlib import Path
import geopandas as gpd
import sys


def load_counties(path="data/US-counties.geojson"):
    """Read the county shapes and add a 5-digit 'fips' column taken from GEO_ID."""
    counties = gpd.read_file(path)
    geo_col = next(c for c in counties.columns if c.lower() == "geo_id")
    counties["fips"] = counties[geo_col].astype(str).str[-5:]
    return counties.to_crs("EPSG:4326").drop_duplicates(subset="fips")


def fill_fips_from_coords(df_fire):
    """Fill missing 'fips' values by finding which county each fire's coordinates fall in."""
    df_fire = df_fire.copy()
    counties = load_counties()[["fips", "geometry"]].rename(columns={"fips": "county_fips"})

    lat = pd.to_numeric(df_fire["Initial Latitude"], errors="coerce")
    lon = pd.to_numeric(df_fire["Initial Longitude"], errors="coerce")
    need = df_fire["fips"].isna() & lat.notna() & lon.notna()

    pts = gpd.GeoDataFrame(
        {"idx": df_fire.index[need]},
        geometry=gpd.points_from_xy(lon[need], lat[need]),
        crs="EPSG:4326",
    )
    joined = gpd.sjoin(pts, counties, how="left", predicate="within")
    joined = joined.drop_duplicates(subset="idx").set_index("idx")

    df_fire.loc[joined.index, "fips"] = joined["county_fips"]
    return df_fire

def add_fips(df_aqi, df_fire):
    """Add a 5-digit 'fips' column to the AQI and fire dataframes so they can be joined."""
    df_aqi = df_aqi.copy()
    df_fire = df_fire.copy()

    # AQI: state (2 digits) + county (3 digits)
    df_aqi["fips"] = (
        df_aqi["State Code"].astype(str).str.zfill(2)
        + df_aqi["County Code"].astype(str).str.zfill(3)
    )

    # Fire: POO Fips may load as a float or int, so convert to a padded string.
    # Blank or invalid values stay missing and just won't join.
    fips_num = pd.to_numeric(df_fire["POO Fips"], errors="coerce").astype("Int64")
    df_fire["fips"] = fips_num.astype(str).str.zfill(5)
    df_fire.loc[fips_num.isna(), "fips"] = pd.NA

    return df_aqi, df_fire

def add_aqi_change(df_aqi, window="30D", min_readings=5):
    # Add AQI change relative to the county's trailing median (past readings only).
    df = df_aqi.copy()
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.sort_values(["fips", "Date"])

    # median of the previous 30 days, excluding the current day (closed="left")
    baseline = (df.set_index("Date").groupby("fips")["AQI"].rolling(window, closed="left", min_periods=min_readings).median())

    df["baseline_aqi"] = baseline.to_numpy()  # same order, df is sorted by fips, then Date

    df["aqi_change"] = df["AQI"] - df["baseline_aqi"]

    # percent change from baseline
    df["aqi_pct_change"] = df["aqi_change"] / df["baseline_aqi"] * 100
    return df

def load_data():
    # read in the air quality files and combine them into one big dataframe
    files = sorted(Path("data/daily_aqi_by_county_all").glob("daily_aqi_by_county_*.csv"))

    airQuality = pd.concat(
        (pd.read_csv(f, dtype={"State Code": str, "County Code": str}) for f in files),
        ignore_index=True,
    )

    # read in wildfire data from parquet
    wildfires = pd.read_parquet("data/fire_occurrence.parquet")

    # add a 5-digit fips column to both
    airQuality, wildfires = add_fips(airQuality, wildfires)
    # add a column for the change in AQI since the previous reading in the same county
    airQuality = add_aqi_change(airQuality) 
    #if there is no county only coords, still create fips but we need to use geojson instead
    wildfires = fill_fips_from_coords(wildfires)

    #remove and clean wildfire data more
    #print(wildfires.head())
    #print(wildfires.columns.tolist())
    #drop cols that are completely empty (first Nans then 0s)
    wildfires = wildfires.dropna(axis=1, how="all")
    wildfires = wildfires.loc[:, ~(wildfires == 0).all()]
    #filter to make sure it wasn't a controlled fire
    wildfires = wildfires[wildfires["Incident Type Category"].isin(["WF"])]
    #print(wildfires.head())
    
    #print(wildfires.columns.tolist())
    

    #see how many fires still do not have fips
    #print("still missing FIPS:", wildfires["fips"].isna().sum())
    #only 771!
    return airQuality, wildfires

def save_clean():
    """Run the slow cleaning once and save the results for fast loading later."""
    airQuality, wildfires = load_data()
    airQuality.to_parquet("data/aqi_clean.parquet", compression="zstd")
    wildfires.to_parquet("data/fire_clean.parquet", compression="zstd")
    load_counties().to_parquet("data/counties_clean.parquet")


def load_clean():
    """Fast loader: reads the already-cleaned files."""
    airQuality = pd.read_parquet("data/aqi_clean.parquet")
    wildfires = pd.read_parquet("data/fire_clean.parquet")
    return airQuality, wildfires

if __name__ == '__main__':
    save_clean()
    
