import numpy as np
import pandas as pd
import matplotlib as mpl
import geopandas
import matplotlib.pyplot as plt
import argparse as ap
from matplotlib.lines import Line2D
import matplotlib.colors as mcolors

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

        self.startbox = QtWidgets.QLineEdit()
        self.startbox.setPlaceholderText("Enter Start Date (MM/DD/YYYY)")

        self.endbox = QtWidgets.QLineEdit()
        self.endbox.setPlaceholderText("Enter End Date (MM/DD/YYYY)")


        layout = QGridLayout(self.main_widget)
        layout.addWidget(NavigationToolbar(self.mpl_canvas, self), 0, 0, 1, 6)
        layout.addWidget(self.mpl_canvas,                          1, 0, 4, 6)
        layout.addWidget(QLabel('Start Date'),                     5, 1, 1, 1)
        layout.addWidget(self.startbox,                            5, 3, 1, 2)
        layout.addWidget(QLabel('End Date'),                       6, 1, 1, 1)
        layout.addWidget(self.endbox,                              6, 3, 1, 2)