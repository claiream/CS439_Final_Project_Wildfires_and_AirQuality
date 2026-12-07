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
from matplotlib.collections import LineCollection
from matplotlib.backends.backend_qtagg import FigureCanvas
from matplotlib.backends.backend_qtagg import \
    NavigationToolbar2QT as NavigationToolbar

from matplotlib.figure import Figure

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtWidgets import QGridLayout, QComboBox, QSlider, QLabel, QTableWidget, QDialog, QVBoxLayout

from geographiclib.geodesic import Geodesic

# shared AQI color set so the bars match. Base Map was inhereting opacity from the bubbles
AQI_COLORS = ["green", "yellow", "orange", "red", "purple", "maroon"]
AQI_BOUNDS = [0, 50, 100, 150, 200, 300, 500]
AQI_CMAP = mcolors.ListedColormap(AQI_COLORS)
AQI_NORM = mcolors.BoundaryNorm(AQI_BOUNDS, AQI_CMAP.N)

def add_aqi_colorbar(fig, ax, label):
    sm = mpl.cm.ScalarMappable(norm=AQI_NORM, cmap=AQI_CMAP)
    return fig.colorbar(sm, ax=ax, label=label, ticks=AQI_BOUNDS)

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
    aqi["Date"] = pd.to_datetime(aqi["Date"]).astype("datetime64[us]")

    fmt = "%m/%d/%Y %I:%M:%S %p"
    fireDf["Start"] = pd.to_datetime(fireDf["Fire Discovery Date Time"], format=fmt, errors="coerce").dt.normalize().astype("datetime64[us]")
    fireDf["End"] = pd.to_datetime(fireDf["Containment Date Time"], format=fmt, errors="coerce").dt.normalize().astype("datetime64[us]")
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


STATE_ABBR = { # used in county tooltip
    "01": "AL", "02": "AK", "04": "AZ", "05": "AR", "06": "CA", "08": "CO",
    "09": "CT", "10": "DE", "11": "DC", "12": "FL", "13": "GA", "15": "HI",
    "16": "ID", "17": "IL", "18": "IN", "19": "IA", "20": "KS", "21": "KY",
    "22": "LA", "23": "ME", "24": "MD", "25": "MA", "26": "MI", "27": "MN",
    "28": "MS", "29": "MO", "30": "MT", "31": "NE", "32": "NV", "33": "NH",
    "34": "NJ", "35": "NM", "36": "NY", "37": "NC", "38": "ND", "39": "OH",
    "40": "OK", "41": "OR", "42": "PA", "44": "RI", "45": "SC", "46": "SD",
    "47": "TN", "48": "TX", "49": "UT", "50": "VT", "51": "VA", "53": "WA",
    "54": "WV", "55": "WI", "56": "WY", "72": "PR",
}
CAUSE_LABELS = {1: "Natural", 2: "Undetermined", 3: "Human"} # dict for translating fire cause codes

def county_segments(geom): # used for ease of outlines for county hover tooltip thingy
    parts = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
    return [np.asarray(p.exterior.coords) for p in parts]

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
        self.fireDf = self.fireDf.dropna(subset=['avg_aqi']).sort_values('avg_aqi', kind='stable')

        self.county_stats = self.fireDf.groupby("fips")["avg_aqi"].agg(["mean", "count"])

        #adding the marker size to each wildfire so the sizes stay consistent when filtering
        self.fireDf["Marker Size"] = normalization(self.fireDf["Incident Size"], 5, 285)

        #read in county map data
        self.mapDf = gpd.read_parquet("./data/counties_clean.parquet").set_index("fips")
        #self.mapDf = self.mapDf[self.mapDf["iso_a3"].isin(["USA", "CAN"])] 

        self.create_map_tab()
        self.county_outline = LineCollection([], colors="black", linewidths=1.5,
                                             zorder=4, animated=True)
        self.ax.add_collection(self.county_outline)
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

        self.fireCauseFilter = QComboBox(self.map_tab)
        self.fireCauseFilter.addItem("All")
        self.fireCauseFilter.addItems(list(CAUSE_LABELS.values()))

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
        layout.addWidget(QLabel('Fire Cause'),                     6, 1, 1, 1)   
        layout.addWidget(self.fireCauseFilter,                     6, 3, 1, 2)   
        layout.addWidget(QLabel('Start Date'),                     7, 1, 1, 1)   
        layout.addWidget(self.startbox,                            7, 3, 1, 2)   
        layout.addWidget(QLabel('End Date'),                       8, 1, 1, 1)   
        layout.addWidget(self.endbox,                              8, 3, 1, 2)   
        layout.addWidget(self.dateButton,                          8, 5, 1, 1)   

        yr_min = int(self.fireDf["Fire Discovery Date Time"].dt.year.min())
        yr_max = int(self.fireDf["Fire Discovery Date Time"].dt.year.max())
        dateNote = QLabel(f"Note: data spans {yr_min} to {yr_max}. "
                        f"Enter both dates to update the Choropleth tab.")
        dateNote.setStyleSheet("color: #999; font-style: italic;")
        layout.addWidget(dateNote, 9, 1, 1, 5)

        self.fireSize.valueChanged.connect(self.update_data)

        self.dateButton.clicked.connect(self.update_data)

        self.fireCauseFilter.currentIndexChanged.connect(self.update_data)

        ### tooltip implementation
        self.filtered = self.fireDf
        self.valid = self.fireDf["avg_aqi"].notna().to_numpy()
        self.hover_idx = None
        self.hover_county = None
        self.background = None
        self.create_plot(self.fireDf)

 

        
        self.annot = self.ax.annotate(
            "", xy=(0, 0), xytext=(20, 20), textcoords="offset points",
            bbox=dict(boxstyle="round", fc="mistyrose", alpha=0.9),
            arrowprops=dict(arrowstyle="->"), fontsize=8, family='monospace',
            zorder=10, visible=False)
        self.hover_ring = self.ax.scatter([], [], s=[], facecolors="none",
                                          edgecolors="red", linewidths=2, zorder=5)
        self.plot.set_pickradius(5)
        self.annot.set_animated(True)
        self.hover_ring.set_animated(True)
        self.mpl_canvas.mpl_connect("draw_event", self.on_draw)
        self.mpl_canvas.mpl_connect("motion_notify_event", self.on_hover)
        ###



    def create_clp_tab(self):
        self.clp_tab = QtWidgets.QWidget()
        layout = QGridLayout(self.clp_tab)

        self.choro_canvas = FigureCanvas(Figure(figsize=(14,8)))
        self.choro_ax = self.choro_canvas.figure.subplots()

        # line chart pop up 
        # keep a reference so on_choro_click can check whether zoom/pan is active
        self.choro_toolbar = NavigationToolbar(self.choro_canvas, self)
        layout.addWidget(self.choro_toolbar,                         0, 0, 1, 6)
        layout.addWidget(self.choro_canvas,                          1, 0, 1, 6)

        hint = QLabel('👆 Click any county on the map to see a line plot of its AQI over the date range')
        hint.setAlignment(QtCore.Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        hint.setMinimumHeight(60)
        hint.setStyleSheet("""
            background-color: gray;
            color: black;
            font-size: 20px;
            font-weight: bold;
            padding: 16px;
            border-radius: 6px;
        """)
        hint.setFixedWidth(1100)
        hint.setSizePolicy(QtWidgets.QSizePolicy.Policy.Fixed,
                        QtWidgets.QSizePolicy.Policy.Fixed)
        layout.addWidget(hint, 2, 0, 1, 6, alignment=QtCore.Qt.AlignmentFlag.AlignCenter)
        
        layout.setRowStretch(1, 1)   # the map gets all the spare vertical space

        self.county_popups = []

        #layout.addWidget(QLabel('YAY TAB 2 IS HERE'),    0,0,1,1)
        self.create_choro_plot(self.filtered)
        
        ### choropleth tooltip implementation!!
        self.choro_hover_idx = None
        self.choro_hover_county = None
        self.choro_background = None
        self.choro_annot = self.choro_ax.annotate(
            "", xy=(0, 0), xytext=(20, 20), textcoords="offset points",
            bbox=dict(boxstyle="round", fc="mistyrose", alpha=0.9),
            arrowprops=dict(arrowstyle="->"), fontsize=8, family='monospace',
            zorder=20, visible=False)
        self.choro_ring = self.choro_ax.scatter([], [], s=[], facecolors="none",
                                                edgecolors="red", linewidths=2, zorder=15)
        self.choro_outline = LineCollection([], colors="black", linewidths=1.5,
                                            zorder=12, animated=True)
        self.choro_ax.add_collection(self.choro_outline)
        self.choro_annot.set_animated(True)
        self.choro_ring.set_animated(True)
        self.choro_canvas.mpl_connect("draw_event", self.on_choro_draw)
        self.choro_canvas.mpl_connect("motion_notify_event", self.on_choro_hover)
        self.choro_canvas.mpl_connect("button_press_event", self.on_choro_click)        
        ###
        
        
    def create_plot(self, df):
        self.mapDf.plot(ax=self.ax, color="lightgray", edgecolor="black", linewidth=0.5)

        self.plot = self.ax.scatter(df["Initial Longitude"], df["Initial Latitude"],
                                    s=df['Marker Size'], alpha=0.5,
                                    c=df["avg_aqi"], cmap=AQI_CMAP, norm=AQI_NORM)
        add_aqi_colorbar(self.mpl_canvas.figure, self.ax, "Avg AQI during fire")

        self.ax.set_title("US Wildfires with Acreage and Average AQI During the Fire",
                        fontsize=12, fontweight="bold")
        self.ax.set_xlim(-170, -50)
        self.ax.set_ylim(15, 75)
        self.ax.xaxis.set_visible(False)
        self.ax.yaxis.set_visible(False)
        self.mpl_canvas.draw()
        #adds legend using legend file from class
        s_norm = df["Marker Size"].to_numpy()
        size_legend = legend.SizeLegend(df['Incident Size'], s_norm, decade_step=2,
                                        ax=self.ax, title="Wildfire Size (Acres)")
        self.ax.add_artist(size_legend.size_legend)
        return self.plot

    def create_choro_plot(self, df):
        self.county_layer = None
        self.county_range = None

        self.caqi_cmap = AQI_CMAP
        self.caqi_norm = AQI_NORM

        self.mapDf.plot(ax=self.choro_ax, color="lightgray", edgecolor="black", linewidth=0.5)
        self.choro_ax.set_xlim(-170, -50)
        self.choro_ax.set_ylim(15, 75)
        self.choro_ax.xaxis.set_visible(False)
        self.choro_ax.yaxis.set_visible(False)

        self.choro_plot = self.choro_ax.scatter(df["Initial Longitude"], df["Initial Latitude"], s=df['Marker Size'], alpha=0.6, c='blue', zorder=10)
        add_aqi_colorbar(self.choro_canvas.figure, self.choro_ax, "Avg AQI over selected date range")
        self.choro_ax.set_title("US Wildfires and Average AQI by County",
                                fontsize=12, fontweight="bold")
        s_norm = self.fireDf["Marker Size"].to_numpy()
        size_legend = legend.SizeLegend(self.fireDf['Incident Size'], s_norm, decade_step=2,
                                        ax=self.choro_ax, title="Wildfire Size (Acres)")
        size_legend.size_legend.set_zorder(11)
        size_legend.size_legend.get_frame().set_alpha(0.8)
        self.choro_ax.add_artist(size_legend.size_legend)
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
    def on_draw(self, event):
        self.background = self.mpl_canvas.copy_from_bbox(self.mpl_canvas.figure.bbox)

    def blit_overlay(self): # for faster rendering
        if self.background is None:
            self.mpl_canvas.draw_idle()
            return
        c = self.mpl_canvas
        c.restore_region(self.background)
        self.ax.draw_artist(self.county_outline)
        self.ax.draw_artist(self.hover_ring)
        self.ax.draw_artist(self.annot)
        c.blit(c.figure.bbox)

    def fmt_date(self, d):
        return "N/A" if pd.isna(d) else f"{d:%Y-%m-%d}"
    
    def fmt_duration(self, start, end):
        if pd.isna(start) or pd.isna(end):
            return "N/A"
        days = (end - start).days
        return f"{days:,} day" + ("" if days == 1 else "s")

    def fire_text(self, row):
        return (f"Incident Size: {row['Incident Size']:,.0f} acres\n"
                f"Duration: {self.fmt_duration(row['Fire Discovery Date Time'], row['End'])}\n"
                f"Fire Cause: {CAUSE_LABELS.get(row['Fire Cause'], 'Unknown')}\n"
                f"Discovered: {self.fmt_date(row['Fire Discovery Date Time'])}\n"
                f"Contained: {self.fmt_date(row['End'])}\n"
                f"Origin County: {row['POO County']}\n"
                f"Origin State: {row['POO State']}")

    def county_title(self, county):
        fips = county.name                      # fips is the index of mapDf
        name = county.get("NAME", fips)
        kind = county.get("LSAD", "")
        kind = kind if kind in ("County", "Parish", "Borough") else ""
        title = f"{name} {kind}".strip()
        state = STATE_ABBR.get(str(fips)[:2], "")
        return f"{title}, {state}" if state else title
    
    def on_hover(self, event):
        if event.inaxes != self.ax:
            return

        # a fire under the mouse wins (fires with no AQI are skipped)
        if len(self.filtered):
            pts = self.ax.transData.transform(self.plot.get_offsets())
            d2 = (pts[:, 0] - event.x) ** 2 + (pts[:, 1] - event.y) ** 2
            d2[~self.valid] = np.inf
            sizes = np.resize(self.plot.get_sizes(), len(d2))
            r = np.maximum(np.sqrt(sizes) / 2 * self.ax.figure.dpi / 72, 5)
            hit = d2 <= r ** 2
            if hit.any():
                i = int(np.where(hit, d2, np.inf).argmin())
                self.hover_county = None
                self.county_outline.set_segments([])
                if i == self.hover_idx:
                    return
                self.hover_idx = i
                row = self.filtered.iloc[i]
                x, y = row["Initial Longitude"], row["Initial Latitude"]
                self.hover_ring.set_offsets([[x, y]])
                self.hover_ring.set_sizes([max(sizes[i] * 1.6, 30)])
                self.annot.xy = (x, y)
                self.annot.set_text(f"Incident Size: {row['Incident Size']:,.0f} acres\n"
                                    f"Duration: {self.fmt_duration(row['Fire Discovery Date Time'], row['End'])}\n"
                                    f"Fire Cause: {CAUSE_LABELS.get(row['Fire Cause'], 'Unknown')}\n"                                    f"Discovered: {self.fmt_date(row['Fire Discovery Date Time'])}\n"
                                    f"Contained: {self.fmt_date(row['End'])}\n"
                                    f"Origin County: {row['POO County']}\n"
                                    f"Origin State: {row['POO State']}")
                self.annot.set_visible(True)
                self.blit_overlay()
                return

        # otherwise show the county under the mouse
        self.hover_idx = None
        self.hover_ring.set_offsets(np.empty((0, 2)))
        pt = gpd.points_from_xy([event.xdata], [event.ydata])[0]
        hits = self.mapDf.sindex.query(pt, predicate="intersects")
        if len(hits) == 0:
            self.hover_county = None
            self.county_outline.set_segments([])
            if self.annot.get_visible():
                self.annot.set_visible(False)
                self.blit_overlay()
            return

        county = self.mapDf.iloc[hits[0]]
        fips = county.name                      # fips is the index now lol 
        if fips != self.hover_county:
            self.hover_county = fips
            name = county.get("NAME", fips)
            kind = county.get("LSAD", "")
            kind = kind if kind in ("County", "Parish", "Borough") else ""
            title = f"{name} {kind}".strip()
            state = STATE_ABBR.get(fips[:2], "")    # first 2 digits of a FIPS code are the state
            if state:
                title += f", {state}"
            in_county = (self.filtered["fips"] == fips) & self.filtered["avg_aqi"].notna()
            n = int(in_county.sum())
            self.annot.set_text(f"{title}\n{n:,} fires shown")
            self.county_outline.set_segments(county_segments(self.mapDf.geometry.iloc[hits[0]]))
        self.annot.xy = (event.xdata, event.ydata)
        self.annot.set_visible(True)
        self.blit_overlay()
    ###

    ### choropleth tooltip for county info
    def on_choro_draw(self, event):
        self.choro_background = self.choro_canvas.copy_from_bbox(self.choro_canvas.figure.bbox)
 
    def blit_choro_overlay(self):
        if self.choro_background is None:
            self.choro_canvas.draw_idle()
            return
        c = self.choro_canvas
        c.restore_region(self.choro_background)
        self.choro_ax.draw_artist(self.choro_outline)
        self.choro_ax.draw_artist(self.choro_ring)
        self.choro_ax.draw_artist(self.choro_annot)
        c.blit(c.figure.bbox)
 
    def on_choro_hover(self, event):
        if event.inaxes != self.choro_ax:
            return
 
        # a fire (blue dot) under the mouse wins over the county underneath it
        if len(self.filtered):
            pts = self.choro_ax.transData.transform(self.choro_plot.get_offsets())
            d2 = (pts[:, 0] - event.x) ** 2 + (pts[:, 1] - event.y) ** 2
            sizes = self.filtered["Marker Size"].to_numpy()
            r = np.maximum(np.sqrt(sizes) / 2 * self.choro_ax.figure.dpi / 72, 5)
            hit = d2 <= r ** 2
            if hit.any():
                i = int(np.where(hit, d2, np.inf).argmin())
                self.choro_hover_county = None
                self.choro_outline.set_segments([])
                if i == self.choro_hover_idx:
                    return
                self.choro_hover_idx = i
                row = self.filtered.iloc[i]
                x, y = row["Initial Longitude"], row["Initial Latitude"]
                self.choro_ring.set_offsets([[x, y]])
                self.choro_ring.set_sizes([max(sizes[i] * 1.6, 30)])
                self.choro_annot.xy = (x, y)
                self.choro_annot.set_text(self.fire_text(row))
                self.choro_annot.set_visible(True)
                self.blit_choro_overlay()
                return
 
        # otherwise show the county under the mouse, with its average AQI for the date range
        self.choro_hover_idx = None
        self.choro_ring.set_offsets(np.empty((0, 2)))
        pt = gpd.points_from_xy([event.xdata], [event.ydata])[0]
        hits = self.mapDf.sindex.query(pt, predicate="intersects")
        if len(hits) == 0:
            self.choro_hover_county = None
            self.choro_outline.set_segments([])
            if self.choro_annot.get_visible():
                self.choro_annot.set_visible(False)
                self.blit_choro_overlay()
            return
 
        county = self.mapDf.iloc[hits[0]]
        fips = county.name
        if fips != self.choro_hover_county:
            self.choro_hover_county = fips
            aqi = self.county_aqi.get(fips)
            aqi_text = "No AQI data" if aqi is None or pd.isna(aqi) else f"{aqi:.1f}"
            n = int((self.filtered["fips"] == fips).sum())
            self.choro_annot.set_text(f"{self.county_title(county)}\n"
                                      f"Avg AQI: {aqi_text}\n"
                                      f"{n:,} fires shown")
            self.choro_outline.set_segments(county_segments(self.mapDf.geometry.iloc[hits[0]]))
        self.choro_annot.xy = (event.xdata, event.ydata)
        self.choro_annot.set_visible(True)
        self.blit_choro_overlay()
        ###
    
    # on_choro_click is called when the user clicks on the choropleth map. It opens a popup window with a line chart of daily AQI for the selected county over the selected date range.
    # It ignores clicks outside the map, non-left clicks, and clicks while zoom/pan
    def on_choro_click(self, event):
        # ignore clicks outside the map, non-left clicks, and clicks while zoom/pan is active
        if event.inaxes != self.choro_ax or event.button != 1:
            return
        if self.choro_toolbar.mode != "":
            return

        # find the county under the click (same lookup the hover uses)
        pt = gpd.points_from_xy([event.xdata], [event.ydata])[0]
        hits = self.mapDf.sindex.query(pt, predicate="intersects")
        if len(hits) == 0:
            return

        county = self.mapDf.iloc[hits[0]]
        self.show_county_popup(county.name, self.county_title(county))

    # show_county_popup opens a QDialog window with a line chart of daily AQI for the selected county over the selected date range. It is called by on_choro_click when the user clicks on a county in the choropleth map.
    # It also keeps track of open popups so they can be closed when the main window
    def show_county_popup(self, fips, title):
        # daily AQI for this county over the selected date range
        in_range = self.aqiDf[(self.aqiDf["fips"] == fips) &
                              (self.aqiDf["Date"].between(self.startDate, self.endDate))]
        daily = in_range.groupby("Date")["AQI"].mean()

        # a QDialog is a separate window with its own X button;
        # show() (instead of exec()) keeps the main window usable
        dialog = QDialog(self)
        dialog.setWindowTitle(title)
        dialog.resize(600, 400)
        dialog.setAttribute(QtCore.Qt.WidgetAttribute.WA_DeleteOnClose)

        canvas = FigureCanvas(Figure(figsize=(6, 4)))
        ax = canvas.figure.subplots()

        if daily.empty:
            ax.text(0.5, 0.5, "No AQI data for this date range",
                    ha="center", va="center", transform=ax.transAxes)
            ax.set_axis_off()
        else:
            ax.plot(daily.index, daily.values, color="steelblue")
            ax.set_title(title)
            ax.set_xlabel("Date")
            ax.set_ylabel("AQI")
            canvas.figure.autofmt_xdate()   # tilt date labels so they don't overlap
        canvas.figure.tight_layout()

        layout = QVBoxLayout(dialog)
        layout.addWidget(canvas)

        # remember the window while open, forget it when closed
        self.county_popups.append(dialog)
        dialog.finished.connect(lambda _: self.county_popups.remove(dialog))
        dialog.show()

    def update_data(self):
        self.fireSizeLabel.setText(f"{self.fireSize.value():,}")
        self.filtered = self.fireDf[self.fireDf["Incident Size"] >= self.fireSize.value()]

        self.filtered = self.fireDf[self.fireDf["Incident Size"] >= self.fireSize.value()]

        # functionality for fire cause drop down
        cause = self.fireCauseFilter.currentText()
        if cause != "All":
            codes = [k for k, v in CAUSE_LABELS.items() if v == cause]
            self.filtered = self.filtered[self.filtered["Fire Cause"].isin(codes)]

        #only works if both the start date and end date have a value
        dates =  bool(self.startbox.text()) & bool(self.endbox.text())
        if dates:
            self.startDate = datetime.strptime(self.startbox.text(), "%Y-%m-%d")
            self.endDate = datetime.strptime(self.endbox.text(), "%Y-%m-%d")
            #filters the data on that range to only include those value
            self.filtered = self.filtered[(self.filtered['Fire Discovery Date Time'] >= self.startDate) & 
                                (self.filtered['Fire Discovery Date Time'] <= self.endDate)]
            

        ### for tooltip implementation
        # self.filtered = filtered
        self.valid = self.filtered["avg_aqi"].notna().to_numpy()
        self.hover_idx = None
        self.hover_county = None
        self.hover_ring.set_offsets(np.empty((0, 2)))
        self.annot.set_visible(False)
        self.county_outline.set_segments([])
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
                self.draw_counties() # for redraw after change in avg aqi from sliders and stuff
                self.choro_canvas.draw_idle()          
                self.choro_outline.set_segments([])
if __name__ == "__main__":
    app = QtWidgets.QApplication([])
    window = WildfireWindow("./data/fire_clean.parquet", "./data/aqi_clean.parquet")

    window.show()
    app.exec()
