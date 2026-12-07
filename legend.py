from matplotlib import pyplot as plt
import matplotlib as mpl
from matplotlib import cm
import sys
import json
import numpy as np
import math
from scipy.interpolate import make_interp_spline

def n_orders(sorted_vals):
    min_ = np.min(sorted_vals)
    max_ = np.max(sorted_vals)
    if min_ <= 0:
        print(f'WARNING: values are not strictly positive, min={min_}')
    return math.log10(min_), math.log10(max_)

class SizeLegend:
    def __init__(self, values, sizes, decade_step=1, nstops=None, log_scale=True,
             verbose=False, shape='o', spacing=0.5, ax=None,
             facecolor='white', edgecolor='black', title=None):
        self.verbose = verbose
        self.shape = shape
        self.spacing = spacing
        self.ax = ax
        self.facecolor = facecolor
        self.edgecolor = edgecolor
        self.title = title

        # plain arrays, so a filtered pandas Series can't cause label/position mix-ups
        values = np.asarray(values, dtype=float)
        sizes = np.asarray(sizes, dtype=float)
        ok = np.isfinite(values) & np.isfinite(sizes) & (values > 0)
        self.uvals, idx = np.unique(values[ok], return_index=True)
        self.usizes = sizes[ok][idx]

        # same shape as normalization(): size is linear in log1p(acres)
        self.val_to_size = lambda x: np.interp(np.log1p(x),
                                            np.log1p(self.uvals), self.usizes)

        # round stops: powers of 10 that fall inside the data range
        lo = math.ceil(math.log10(self.uvals[0]))
        hi = math.floor(math.log10(self.uvals[-1]))
        self.stops = 10.0 ** np.arange(lo, hi + 1, decade_step)

        if len(self.stops) < 2:   # data spans less than one power of 10: use the endpoints
            self.stops = np.unique([self.uvals[0], self.uvals[-1]])

        # always include the exact largest fire as the final stop
        top = self.uvals[-1]
        if top > self.stops[-1] * 1.5:
            self.stops = np.append(self.stops, top)
        else:
            self.stops[-1] = top   # too close to the last round stop: replace it

        self.size_stops = self.val_to_size(self.stops)

        if self.verbose:
            print(f'stops: {self.stops}')
            print(f'size stops: {self.size_stops}')

        self.make_size_labels()
        self.make_size_legend()

    def make_size_labels(self):
        self.labels = [f'{s:,.0f}' for s in self.stops]
        return self.labels

    def make_size_legend(self):
        custom_circles = [ plt.Line2D(range(1), range(1), markersize=math.sqrt(s),
                                    color='white', marker=self.shape,
                                    markerfacecolor=self.facecolor,
                                    markeredgecolor=self.edgecolor)
                        for s in self.size_stops ]
        heights = np.sqrt(self.size_stops)
        if self.verbose: print(f'maxsize = {heights}')
        # spacing will be multiplied by fontsize = 10
        dist = heights[-1] if len(heights) < 2 else 0.5 * (heights[-2] + heights[-1])
        if self.verbose: print(f'distance is {dist}')
        spacing = 0.8*(dist)/10

        if self.ax is None:
            self.size_legend = plt.legend(custom_circles,
                            [ f"{s}" for s in self.labels ],
                            title=self.title, title_fontproperties={'weight': 'bold'},loc='upper right',
                            bbox_to_anchor=(1, 1), handletextpad=2.0,
                            labelspacing=spacing)
        else:
            self.size_legend = self.ax.legend(custom_circles,
                            [ f"{s}" for s in self.labels ],
                            title=self.title, title_fontproperties={'weight': 'bold'},loc='upper right',
                            bbox_to_anchor=(1, 1), handletextpad=2.0,
                            labelspacing=spacing)
        if self.verbose: print(f'fontsize = {self.size_legend._fontsize}')
        return self.size_legend

if __name__ == '__main__':
    data = np.random.random((100, 4)) # x, y, size variable, color variable
    sizes = 500*data[:,2]
    acmap = plt.get_cmap('viridis')
    fig, axes = plt.subplots(1,1,figsize=(12,6))
    axes.scatter(x=data[:,0], y=data[:,1], s=sizes, c=[acmap(v) for v in data[:,3]], edgecolor='black')

    legend = SizeLegend(data[:,2], sizes, nstops=4, log_scale=True, verbose=True, 
                 shape='o', spacing=1.5, ax=None, facecolor='white',
                 edgecolor='black', title='Size')
    axes.add_artist(legend.size_legend)
    plt.title('Bubble chart of random dataset')

    plt.show()
