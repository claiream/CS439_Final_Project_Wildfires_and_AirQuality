import numpy as np
import pandas as pd
import matplotlib as mpl
import geopandas as gpd
import matplotlib.pyplot as plt
import argparse as ap
from matplotlib.lines import Line2D
import matplotlib.colors as mcolors
from datetime import datetime

from matplotlib.backends.backend_qtagg import FigureCanvas
from matplotlib.backends.backend_qtagg import \
    NavigationToolbar2QT as NavigationToolbar

from matplotlib.figure import Figure

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtWidgets import QGridLayout, QComboBox, QSlider, QLabel

from geographiclib.geodesic import Geodesic


class WildfireWindow(QtWidgets.QMainWindow):
    def __init__(self, filename):
        super().__init__()
        self.main_widget = QtWidgets.QWidget()
        self.setCentralWidget(self.main_widget)

        self.mpl_canvas = FigureCanvas(Figure(figsize=(14,8)))
        self.ax = self.mpl_canvas.figure.subplots()

        #read in wildfire data frame
        self.df =pd.read_parquet(filename)
        #changes column to DateTime and drops the time part
        self.df['Fire Discovery Date Time'] = pd.to_datetime(self.df['Fire Discovery Date Time'],
                                                             format='%m/%d/%Y %H:%M:%S %p').dt.normalize()

        #read in world map data
        self.mapDf = gpd.read_file("./data/world.json")
        self.mapDf = self.mapDf[self.mapDf["iso_a3"].isin(["USA", "CAN"])] 

        #create slider
        self.fireSize = QSlider(self.main_widget)
        self.fireSize.setOrientation(QtCore.Qt.Orientation.Horizontal)
        self.fireSize.setMinimum(int(self.df["Incident Size"].min()))
        self.fireSize.setMaximum(int(self.df["Incident Size"].max()))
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
        self.filtered = self.df
        self.create_plot(self.df)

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
        self.mapDf.plot(ax=self.ax, color="lightgray", edgecolor="black")
        self.plot = self.ax.scatter(df["Initial Longitude"], df["Initial Latitude"], s=5)
        self.ax.set_xlim(-170, -50)
        self.ax.set_ylim(15, 75)
        self.mpl_canvas.draw()

        return self.plot

    # tooltip implementation
    def on_hover(self, event):
        if event.inaxes != self.ax:
            return
        hit, info = self.plot.contains(event)
        if hit and len(self.filtered):
            row = self.filtered.iloc[info["ind"][0]]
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
        filtered = self.df[self.df["Incident Size"] >= value]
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
        self.mpl_canvas.draw_idle()

if __name__ == "__main__":
    app = QtWidgets.QApplication([])
    window = WildfireWindow("./data/fire_clean.parquet")


    window.show()
    app.exec()
