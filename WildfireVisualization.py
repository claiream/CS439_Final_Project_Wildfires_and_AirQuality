import numpy as np
import pandas as pd
import matplotlib as mpl
import geopandas
import matplotlib.pyplot as plt
import argparse as ap
import legend
from matplotlib.lines import Line2D
import matplotlib.colors as mcolors
import sys

from matplotlib.backends.backend_qtagg import FigureCanvas
from matplotlib.backends.backend_qtagg import \
    NavigationToolbar2QT as NavigationToolbar

from matplotlib.figure import Figure

from PyQt6 import QtCore, QtWidgets
from PyQt6.QtWidgets import QGridLayout, QComboBox, QSlider, QLabel

from geographiclib.geodesic import Geodesic