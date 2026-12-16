#!/usr/bin/env python3
import os
import matplotlib.pyplot as plt
import numpy as np

# Ensure output dir exists
os.makedirs("results/remeasure/img", exist_ok=True)

# Datasets
houses = np.array([1, 5, 10, 20, 40])
msg_in = np.array([10, 50, 100, 200, 400])

# Latency data (p50 in seconds)
mono_lat = np.array([48.0, 48.0, 48.0, 167.0, 779.0])
fog_lat_first = np.array([22.5, 22.5, 22.5, 22.5, 22.5]) # first-write (comparable window start)
fog_lat_last = np.array([82.5, 82.5, 82.5, 82.5, 92.5])  # last-write (updatedAt, symmetric to mono reg_date)

# Style configurations
plt.style.use('seaborn-v0_8-whitegrid' if 'seaborn-v0_8-whitegrid' in plt.style.available else 'default')
plt.rcParams.update({
    'font.family': 'sans-serif',
    'font.size': 11,
    'axes.labelsize': 12,
    'axes.titlesize': 14,
    'xtick.labelsize': 10,
    'ytick.labelsize': 10,
    'figure.titlesize': 16
})

# Colors
C_MONO = '#e056fd'        # Purple
C_FOG_FIRST = '#00aec9'   # Cyan
C_FOG_LAST = '#0984e3'    # Deep Blue

plt.figure(figsize=(9, 6))

# Plot lines
plt.plot(houses, mono_lat, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic (Last-Write via reg_date)')
plt.plot(houses, fog_lat_first, 's--', color=C_FOG_FIRST, linewidth=2.0, label='Fog First-Write (firstWrittenAt - baseline 22.5s)')
plt.plot(houses, fog_lat_last, 'd-', color=C_FOG_LAST, linewidth=2.5, label='Fog Last-Write (updatedAt - symmetric to Mono)')

# Titles and labels
plt.title('End-to-End Latency Comparison (Symmetric Last-Write vs First-Write)', pad=15)
plt.xlabel('Number of Houses (Scale)')
plt.ylabel('e2e p50 Latency (seconds, log scale)')
plt.yscale('log') # Log scale because Monolithic latency shoots up by orders of magnitude
plt.xticks(houses)

# Set custom ticks for clarity in log scale
plt.gca().yaxis.set_major_formatter(plt.FuncFormatter(lambda y, _: '{:g}s'.format(y)))
plt.gca().yaxis.set_major_locator(plt.LogLocator(base=10.0, subs=(1.0, 2.0, 5.0)))

plt.grid(True, which="both", ls="--", color='#dfe6e9')
plt.legend(frameon=True, facecolor='white', edgecolor='#b2bec3')
plt.tight_layout()

# Save image
plt.savefig('results/remeasure/img/latency_comparison_symmetric.png', dpi=150)
plt.close()
print("[plot] Created results/remeasure/img/latency_comparison_symmetric.png successfully.")
