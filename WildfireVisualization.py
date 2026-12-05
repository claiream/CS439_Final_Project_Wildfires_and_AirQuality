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
from PyQt6.QtWidgets import QGridLayout, QComboBox, QSlider, QLabel, QTableWidget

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
        #self.main_widget = QtWidgets.QWidget()
        self.tabs = QtWidgets.QTabWidget()
        self.setCentralWidget(self.tabs)
        

        #read in wildfire data frame
        self.fireDf =pd.read_parquet(filename1)
        self.aqiDf = pd.read_parquet(filename2)

        self.aqiDf["fips"] = self.aqiDf["fips"].astype(str).str.zfill(5)
        self.aqiDf["Date"] = pd.to_datetime(self.aqiDf["Date"])
        #add avg aqi per fire into df
        self.fireDf = add_avg_aqi(self.fireDf, self.aqiDf)

        #changes column to DateTime and drops the time part
        self.fireDf['Fire Discovery Date Time'] = pd.to_datetime(self.fireDf['Fire Discovery Date Time'],
                                                             format='%m/%d/%Y %H:%M:%S %p').dt.normalize()
        #subsets data to at least 1 acre to improve runtime
        #MASSIVELY helps (still slow when slider is around 1)
        self.fireDf = self.fireDf[self.fireDf['Incident Size'] >=1]
        self.fireDf = self.fireDf.dropna(subset=['avg_aqi'])

        self.county_stats = self.fireDf.groupby("fips")["avg_aqi"].agg(["mean", "count"])

        #adding the marker size to each wildfire so the sizes stay consistent when filtering
        self.fireDf["Marker Size"] = normalization(self.fireDf["Incident Size"], 5, 285)

        #read in county map data
        self.mapDf = gpd.read_parquet("./data/counties_clean.parquet").set_index("fips")
        #self.mapDf = self.mapDf[self.mapDf["iso_a3"].isin(["USA", "CAN"])] 

        self.create_map_tab()
        self.tabs.addTab(self.map_tab, "Base Map")
        self.clp_tab = None

        self.update_data()



    def create_map_tab(self):
        self.map_tab = QtWidgets.QWidget()

        self.mpl_canvas = FigureCanvas(Figure(figsize=(14,8)))
        self.ax = self.mpl_canvas.figure.subplots()

        #create slider, adds min, max, and beginning values
        self.fireSize = QSlider(self.map_tab)
        self.fireSize.setOrientation(QtCore.Qt.Orientation.Horizontal)
        self.fireSize.setMinimum(int(self.fireDf["Incident Size"].min()))
        self.fireSize.setMaximum(int(self.fireDf["Incident Size"].max()))
        self.fireSize.setValue(15000)
        self.fireSizeLabel = QLabel(f"{self.fireSize.value():,}")

        self.startbox = QtWidgets.QLineEdit()
        self.startbox.setPlaceholderText("Enter Start Date (YYYY-MM-DD)")

        self.endbox = QtWidgets.QLineEdit()
        self.endbox.setPlaceholderText("Enter End Date (YYYY-MM-DD)")

        self.dateButton = QtWidgets.QPushButton('Submit Date Range')
 

        layout = QGridLayout(self.map_tab)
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
        


    def create_clp_tab(self):
        self.clp_tab = QtWidgets.QWidget()
        layout = QGridLayout(self.clp_tab)

        self.choro_canvas = FigureCanvas(Figure(figsize=(14,8)))
        self.choro_ax = self.choro_canvas.figure.subplots()

        layout.addWidget(NavigationToolbar(self.choro_canvas, self), 0, 0, 1, 6)
        layout.addWidget(self.choro_canvas,                          1, 0, 4, 6)

        #layout.addWidget(QLabel('YAY TAB 2 IS HERE'),    0,0,1,1)
        self.create_choro_plot(self.filtered)
        
        
    def create_plot(self, df):
        aqi_cmap = mcolors.ListedColormap(["green", "yellow", "orange", "red", "purple", "maroon"])
        
        aqi_norm = mcolors.BoundaryNorm([0, 50, 100, 150, 200, 300, 500], aqi_cmap.N)


        self.mapDf.plot(ax=self.ax, color="lightgray", edgecolor="black", linewidth=0.5)
        
        self.plot = self.ax.scatter(df["Initial Longitude"], df["Initial Latitude"], s=df['Marker Size'], alpha=0.5,
                                c=df["avg_aqi"], cmap=aqi_cmap, norm=aqi_norm)
        self.mpl_canvas.figure.colorbar(self.plot, ax=self.ax, label="Avg AQI during fire")
    
        self.ax.set_xlim(-170, -50)
        self.ax.set_ylim(15, 75)
        self.ax.xaxis.set_visible(False)
        self.ax.yaxis.set_visible(False)
        self.mpl_canvas.draw()
        #adds legend using legend file from class
        s_norm = df["Marker Size"].to_numpy()
        size_legend = legend.SizeLegend(df['Incident Size'], s_norm, nstops=4, log_scale=True, ax=self.ax, title="Wildfire Size")
        self.ax.add_artist(size_legend.size_legend)
        return self.plot

    def create_choro_plot(self, df):
        self.county_layer = None
        self.county_range = None

        self.caqi_cmap = mcolors.ListedColormap(["green", "yellow", "orange", "red", "purple", "maroon"] ) 
        self.caqi_norm = mcolors.BoundaryNorm([0, 50, 100, 150, 200, 300, 500], self.caqi_cmap.N)

        self.mapDf.plot(ax=self.choro_ax, color="lightgray", edgecolor="black", linewidth=0.5)
        self.choro_ax.set_xlim(-170, -50)
        self.choro_ax.set_ylim(15, 75)
        self.choro_ax.xaxis.set_visible(False)
        self.choro_ax.yaxis.set_visible(False)

        self.choro_plot = self.choro_ax.scatter(df["Initial Longitude"], df["Initial Latitude"], s=df['Marker Size'], alpha=0.5, c='blue', zorder=10)
        self.choro_canvas.figure.colorbar(
            mpl.cm.ScalarMappable(norm=self.caqi_norm, cmap=self.caqi_cmap),
            ax=self.choro_ax, label="Avg AQI over date range")
        self.draw_counties()

    def draw_counties(self):
        if self.county_range == (self.startDate, self.endDate):
            return 
        self.county_range = (self.startDate, self.endDate)  

        xlim, ylim = self.choro_ax.get_xlim(), self.choro_ax.get_ylim()

        #remove the previous colored layer
        if self.county_layer is not None:
            self.county_layer.remove()
            self.county_layer = None

        in_range = self.aqiDf[self.aqiDf["Date"].between(self.startDate, self.endDate)]
        daily = in_range.groupby(["fips", "Date"])["AQI"].mean()
        self.county_aqi = daily.groupby("fips").mean()
        data = self.mapDf.join(self.county_aqi, how="inner") 

        if not data.empty:
            data.plot(ax=self.choro_ax, column="AQI", cmap=self.caqi_cmap, norm=self.caqi_norm,
                      edgecolor="black", linewidth=0.3, zorder=2)
            self.county_layer = self.choro_ax.collections[-1]

        #keep the current zoom
        self.choro_ax.set_xlim(xlim)
        self.choro_ax.set_ylim(ylim)     
        

                
  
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
    

    def update_data(self):
        self.fireSizeLabel.setText(f"{self.fireSize.value():,}")
        self.filtered = self.fireDf[self.fireDf["Incident Size"] >= self.fireSize.value()]
        #only works if both the start date and end date have a value
        dates =  bool(self.startbox.text()) & bool(self.endbox.text())
        if dates:
            self.startDate = datetime.strptime(self.startbox.text(), "%Y-%m-%d")
            self.endDate = datetime.strptime(self.endbox.text(), "%Y-%m-%d")
            #filters the data on that range to only include those value
            self.filtered = self.filtered[(self.filtered['Fire Discovery Date Time'] >= self.startDate) & 
                                (self.filtered['Fire Discovery Date Time'] <= self.endDate)]
            

        ### for tooltip implementation
        self.hover_ring.set_offsets(np.empty((0, 2)))
        self.annot.set_visible(False)
        ###

        # swap point positions instead of clearing the axes
        self.plot.set_offsets(self.filtered[["Initial Longitude", "Initial Latitude"]].to_numpy())
        self.plot.set_array(self.filtered["avg_aqi"].to_numpy())
        self.plot.set_sizes(self.filtered["Marker Size"].to_numpy())
        self.mpl_canvas.draw_idle()

        #creating second tab
        if dates:
            if self.clp_tab is None:
                self.create_clp_tab()
                self.tabs.addTab(self.clp_tab, "Choropleth and AQI Line Plot")
            else:
                self.choro_plot.set_offsets(self.filtered[["Initial Longitude", "Initial Latitude"]].to_numpy())
                self.choro_plot.set_sizes(self.filtered["Marker Size"].to_numpy()) 
                self.choro_canvas.draw_idle()           

if __name__ == "__main__":
    app = QtWidgets.QApplication([])
    window = WildfireWindow("./data/fire_clean.parquet", "./data/aqi_clean.parquet")

    window.show()
    app.exec()
