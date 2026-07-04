#!/usr/bin/env python3
import os
import matplotlib.pyplot as plt
import numpy as np

# Create output dir if not exist
os.makedirs("results/remeasure/kb1a/img", exist_ok=True)

# Datasets
houses = np.array([1, 5, 10, 20, 40])
msg_in = np.array([10, 50, 100, 200, 400])

# Monolithic data (from BAO_CAO_TONG_HOP_MONOLITHIC.md)
mono_thru = np.array([9.5, 44.0, 100.0, 113.5, 94.5])
mono_wan = np.array([49.0, 245.0, 490.0, 980.0, 1960.0]) # linear ~4.9 KB/min per msg/s
mono_lat = np.array([48.0, 48.0, 48.0, 167.0, 779.0])
mono_cap = np.array([2.5, 13.5, 34.1, 59.2, 64.1])

# Fog data (mean values from agg_runs.py)
fog_thru = np.array([6.8, 32.36, 64.64, 127.52, 248.6])
fog_wan = np.array([16.56, 51.7, 97.02, 190.4, 390.8])
fog_lat = np.array([22.48, 22.48, 22.48, 22.48, 22.48]) # Flat average over 5 runs (approx 22.5s)
fog_cap = np.array([8.0, 7.0, 7.0, 26.0, 36.0]) # in percent (cap_max_mean * 100)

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
C_MONO = '#e056fd' # Purple
C_FOG = '#0984e3'  # Blue

# 1. Throughput Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, msg_in * 0.65, '--', color='#b2bec3', label='Expect Raw Load readings (65% due to status filter)')
plt.plot(houses, mono_thru, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic (Throughput)')
plt.plot(houses, fog_thru, 's-', color=C_FOG, linewidth=2.5, label='Fog (Throughput)')
plt.title('Throughput Processing Comparison')
plt.xlabel('Number of Houses')
plt.ylabel('Processed Rate (msg/s)')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1a/img/analysis_throughput.png', dpi=150)
plt.close()

# 2. WAN Bandwidth Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, mono_wan, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic (WAN Broker rx)')
plt.plot(houses, fog_wan, 's-', color=C_FOG, linewidth=2.5, label='Fog (WAN Broker rx)')
plt.title('WAN Bandwidth Usage Comparison')
plt.xlabel('Number of Houses')
plt.ylabel('Bandwidth (KB/minute)')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1a/img/analysis_wan.png', dpi=150)
plt.close()

# 3. E2E Latency Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, mono_lat, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic (E2E p50)')
plt.plot(houses, np.full_like(houses, 18.4), 's-', color=C_FOG, linewidth=2.5, label='Fog (E2E p50 - Flat Expectation)')
plt.title('End-to-End Latency Comparison')
plt.xlabel('Number of Houses')
plt.ylabel('Latency (seconds)')
plt.yscale('log')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1a/img/analysis_latency.png', dpi=150)
plt.close()

# 4. CPU Capacity Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, mono_cap, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic Cloud Bolt')
plt.plot(houses, fog_cap, 's-', color=C_FOG, linewidth=2.5, label='Fog Cloud Bolt')
plt.title('Cloud Processor Capacity Usage')
plt.xlabel('Number of Houses')
plt.ylabel('Executor Capacity (%)')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1a/img/analysis_capacity.png', dpi=150)
plt.close()

print("[plot] Generated all 4 comparison charts in results/remeasure/kb1a/img/")
