import pandas as pd
from pathlib import Path


if __name__ == '__main__':

    #read in the air quality files and combine them into one big dataframe
    files = sorted(Path("data/daily_aqi_by_county_all").glob("daily_aqi_by_county_*.csv"))

    df = pd.concat(
        (pd.read_csv(f, dtype={"State Code": str, "County Code": str}) for f in files), 
        ignore_index=True,
    )
    print(df.shape) 