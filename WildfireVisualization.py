import numpy as np
import pandas as pd
import matplotlib as mpl
import geopandas as gpd
import matplotlib.pyplot as plt
import argparse as ap
from matplotlib.lines import Line2D
import matplotlib.colors as mcolors
from datetime import datetime
import legend

from matplotlib.backends.backend_qtagg import FigureCanvas
from matplotlib.backends.backend_qtagg import \
    NavigationToolbar2QT as NavigationToolbar

from matplotlib.figure import Figure

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtWidgets import QGridLayout, QComboBox, QSlider, QLabel

from geographiclib.geodesic import Geodesic


def normalization(v, minval, maxval):
    v = np.asarray(v, dtype=float)
    v = np.log1p(np.clip(v, 0, None))
    vmin, vmax = np.nanmin(v), np.nanmax(v)
    if vmax == vmin:
        return np.full_like(v, (minval + maxval) / 2)
    out = minval + (maxval - minval) * (v - vmin) / (vmax - vmin)
    return np.nan_to_num(out, nan=minval)

def add_avg_aqi(fireDf, aqiDf):
    fireDf = fireDf.copy()
    aqi = aqiDf.copy()

    fireDf["fips"] = fireDf["fips"].astype(str).str.zfill(5)
    aqi["fips"] = aqi["fips"].astype(str).str.zfill(5)
    aqi["Date"] = pd.to_datetime(aqi["Date"])

    fmt = "%m/%d/%Y %I:%M:%S %p"
    fireDf["Start"] = pd.to_datetime(fireDf["Fire Discovery Date Time"], format=fmt, errors="coerce").dt.normalize()
    fireDf["End"] = pd.to_datetime(fireDf["Containment Date Time"], format=fmt, errors="coerce").dt.normalize()
    fireDf.loc[fireDf["End"] < fireDf["Start"], "End"] = pd.NaT

    # one AQI value per county per day, with running totals per county
    daily = (aqi.groupby(["fips", "Date"], as_index=False)["AQI"].mean()
                .sort_values("Date"))
    g = daily.groupby("fips")
    daily["cum_sum"] = g["AQI"].cumsum()
    daily["cum_n"] = g.cumcount() + 1
    daily = daily[["fips", "Date", "cum_sum", "cum_n"]]

    valid = fireDf["Start"].notna() & fireDf["End"].notna()
    left = (fireDf.loc[valid, ["fips", "Start", "End"]]
            .rename_axis("fire_id").reset_index())
    left["Before"] = left["Start"] - pd.Timedelta(days=1)

    # running totals as of the End date, and as of the day before Start
    at_end = (pd.merge_asof(left.sort_values("End"), daily,
                            left_on="End", right_on="Date",
                            by="fips", direction="backward")
              .set_index("fire_id"))
    at_start = (pd.merge_asof(left.sort_values("Before"), daily,
                              left_on="Before", right_on="Date",
                              by="fips", direction="backward")
                .set_index("fire_id"))

    n = at_end["cum_n"].fillna(0) - at_start["cum_n"].reindex(at_end.index).fillna(0)
    total = at_end["cum_sum"].fillna(0) - at_start["cum_sum"].reindex(at_end.index).fillna(0)

    fireDf["avg_aqi"] = (total / n).where(n > 0)
    return fireDf

class WildfireWindow(QtWidgets.QMainWindow):
    def __init__(self, filename1, filename2):
        super().__init__()
        self.main_widget = QtWidgets.QWidget()
        self.setCentralWidget(self.main_widget)

        self.mpl_canvas = FigureCanvas(Figure(figsize=(14,8)))
        self.ax = self.mpl_canvas.figure.subplots()

        #read in wildfire data frame
        self.fireDf =pd.read_parquet(filename1)
        self.aqiDf = pd.read_parquet(filename2)
        #add avg aqi per fire into df
        self.fireDf = add_avg_aqi(self.fireDf, self.aqiDf)

        #changes column to DateTime and drops the time part
        self.fireDf['Fire Discovery Date Time'] = pd.to_datetime(self.fireDf['Fire Discovery Date Time'],
                                                             format='%m/%d/%Y %H:%M:%S %p').dt.normalize()
        #subsets data to at least 1 acre to improve runtime
        #MASSIVELY helps (still slow when slider is around 1)
        self.fireDf = self.fireDf[self.fireDf['Incident Size'] >=1]

        #read in county map data
        self.mapDf = gpd.read_file("./data/US-counties.geojson")
        #self.mapDf = self.mapDf[self.mapDf["iso_a3"].isin(["USA", "CAN"])] 

        #create slider, adds min, max, and beginning values
        self.fireSize = QSlider(self.main_widget)
        self.fireSize.setOrientation(QtCore.Qt.Orientation.Horizontal)
        self.fireSize.setMinimum(int(self.fireDf["Incident Size"].min()))
        self.fireSize.setMaximum(int(self.fireDf["Incident Size"].max()))
        self.fireSize.setValue(5000)
        self.fireSizeLabel = QLabel(f"{self.fireSize.value():,}")

        self.startbox = QtWidgets.QLineEdit()
        self.startbox.setPlaceholderText("Enter Start Date (YYYY-MM-DD)")

        self.endbox = QtWidgets.QLineEdit()
        self.endbox.setPlaceholderText("Enter End Date (YYYY-MM-DD)")

        self.dateButton = QtWidgets.QPushButton('Submit Date Range')
 

        layout = QGridLayout(self.main_widget)
        layout.addWidget(NavigationToolbar(self.mpl_canvas, self), 0, 0, 1, 6)
        layout.addWidget(self.mpl_canvas,                          1, 0, 4, 6)
        layout.addWidget(QLabel('Min Fire Size (acres)'),          5, 1, 1, 1)
        layout.addWidget(self.fireSizeLabel,                       5, 5, 1, 1)
        layout.addWidget(self.fireSize,                            5, 3, 1, 2)
        layout.addWidget(QLabel('Start Date'),                     6, 1, 1, 1)
        layout.addWidget(self.startbox,                            6, 3, 1, 2)
        layout.addWidget(QLabel('End Date'),                       7, 1, 1, 1)
        layout.addWidget(self.endbox,                              7, 3, 1, 2)
        layout.addWidget(self.dateButton,                          7, 5, 1, 1)

        self.fireSize.valueChanged.connect(self.update_data)

        self.dateButton.clicked.connect(self.update_data)



        ### tooltip implementation
        self.filtered = self.fireDf
        self.create_plot(self.fireDf)

        self.annot = self.ax.annotate(
            "", xy=(0, 0), xytext=(20, 20), textcoords="offset points",
            bbox=dict(boxstyle="round", fc="mistyrose", alpha=0.9),
            arrowprops=dict(arrowstyle="->"), fontsize=8, family='monospace',
            zorder=10, visible=False)
        self.hover_ring = self.ax.scatter([], [], s=[], facecolors="none",
                                          edgecolors="red", linewidths=2, zorder=5)
        self.plot.set_pickradius(5)
        self.mpl_canvas.mpl_connect("motion_notify_event", self.on_hover)
        ###




    def create_plot(self, df):
        aqi_cmap = mcolors.ListedColormap(["maroon", "purple", "red", "orange", "yellow", "green"]) 
        aqi_norm = mcolors.BoundaryNorm([0, 50, 100, 150, 200, 300, 500], aqi_cmap.N)


        self.mapDf.plot(ax=self.ax, color="lightgray", edgecolor="black")
        #normalizing values
        s_norm = normalization(df['Incident Size'],5, 285)
        self.plot = self.ax.scatter(df["Initial Longitude"], df["Initial Latitude"], s=s_norm, alpha=0.5,
                                c=df["avg_aqi"], cmap=aqi_cmap, norm=aqi_norm)
        self.mpl_canvas.figure.colorbar(self.plot, ax=self.ax, label="Avg AQI during fire")
    
        self.ax.set_xlim(-170, -50)
        self.ax.set_ylim(15, 75)
        self.ax.xaxis.set_visible(False)
        self.ax.yaxis.set_visible(False)
        self.mpl_canvas.draw()
        #adds legend using legend file from class
        size_legend = legend.SizeLegend(df['Incident Size'], s_norm, nstops=4, log_scale=True, ax=self.ax, title="Wildfire Size")
        self.ax.add_artist(size_legend.size_legend)
        return self.plot

    # tooltip implementation
    def on_hover(self, event):
        if event.inaxes != self.ax:
            return
        hit, info = self.plot.contains(event)
        row = None
        if hit and len(self.filtered):
            for i in info["ind"]:
                candidate = self.filtered.iloc[i]
                if pd.notna(candidate["avg_aqi"]):
                    row = candidate
                    break

        if row is not None:
            x, y = row["Initial Longitude"], row["Initial Latitude"]
            self.hover_ring.set_offsets([[x, y]])
            self.hover_ring.set_sizes([60])
            self.annot.xy = (x, y)
            self.annot.set_text(f"Incident Size: {row['Incident Size']:,.0f}\n"
                                f"Wildfire Duration: {row['Fire Discovery Date Time']:%Y-%m-%d}" # - {row['Fire Out Date Time']:%Y-%m-%d}\n
                                f"\nFire Cause: {row['Fire Cause']}"
                                f"\nOrigin County: {row['POO County']}"
                                f"\nOrigin State: {row['POO State']}")
            self.annot.set_visible(True)
            self.mpl_canvas.draw_idle()
        elif self.annot.get_visible():
            self.hover_ring.set_offsets(np.empty((0, 2)))
            self.annot.set_visible(False)
            self.mpl_canvas.draw_idle()
    ###
    

    def update_data(self, value):
        self.fireSizeLabel.setText(f"{value:,}")
        filtered = self.fireDf[self.fireDf["Incident Size"] >= value]
        #only works if both the start date and end date have a value
        if bool(self.startbox.text()) & bool(self.endbox.text()):
            startDate = datetime.strptime(self.startbox.text(), "%Y-%m-%d")
            endDate = datetime.strptime(self.endbox.text(), "%Y-%m-%d")
            #filters the data on that range to only include those value
            filtered = filtered[(filtered['Fire Discovery Date Time'] >= startDate) & 
                                (filtered['Fire Discovery Date Time'] <= endDate)]

        ### for tooltip implementation
        self.filtered = filtered
        self.hover_ring.set_offsets(np.empty((0, 2)))
        self.annot.set_visible(False)
        ###

        # swap point positions instead of clearing the axes
        self.plot.set_offsets(filtered[["Initial Longitude", "Initial Latitude"]].to_numpy())
        self.plot.set_array(filtered["avg_aqi"].to_numpy())
        self.mpl_canvas.draw_idle()

if __name__ == "__main__":
    app = QtWidgets.QApplication([])
    window = WildfireWindow("./data/fire_clean.parquet", "./data/aqi_clean.parquet")

    window.show()
    app.exec()
