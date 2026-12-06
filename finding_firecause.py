import numpy as np
import pandas as pd

clean = pd.read_parquet("./data/fire_clean.parquet")
print("codes in clean data:", sorted(clean["Fire Cause"].dropna().unique()))

# (lat, lon, cause text) copied from the NIFC table
known = [
    (32.956, -110.752, "Human"),          # Arroyo
    (33.358, -110.46,  "Human"),          # Zeus
    (35.54,  -101.126, "Human"),          # CC
    (36.006, -115.597, "Human"),          # Mile 27 Fire
    (48.322, -114.33,  "Human"),          # Cougar Trail
    (37.955, -105.685, "Undetermined"),   # Powderhorn Trail Pile
    (32.344, -95.166,  "Undetermined"),   # Smith 13:49
    (45.517, -108.879, "Undetermined"),   # 10087 US Hwy 212
    (37.079, -122.267, "Undetermined"),   # Rock
    (38.792, -120.937, "Undetermined"),   # Oak
]

for lat, lon, text in known:
    hit = clean[np.isclose(clean["Initial Latitude"], lat, atol=0.0006) &
                np.isclose(clean["Initial Longitude"], lon, atol=0.0006)]
    print(f"{text:13s} ({lat}, {lon}) -> codes {hit['Fire Cause'].tolist()}  rows found: {len(hit)}")

import pandas as pd
clean = pd.read_parquet("./data/fire_clean.parquet")
cols = ["Initial Latitude", "Initial Longitude", "Incident Size", "Fire Discovery Date Time", "POO State"]
print(clean[clean["Fire Cause"] == 1].sort_values("Incident Size", ascending=False)[cols].head(8))