#!/usr/bin/env python3
import os
import matplotlib.pyplot as plt
import numpy as np

# Create output dir if not exist
os.makedirs("results/remeasure/kb1b/img", exist_ok=True)

# Datasets (x-axis: houses and corresponding input message rates)
houses = np.array([1, 5, 10, 20, 40])
msg_in = np.array([10, 50, 100, 200, 400])

# 1. Monolithic data (from BAO_CAO_TONG_HOP_MONOLITHIC.md / plot.py)
mono_thru = np.array([9.5, 44.0, 100.0, 113.5, 94.5])
mono_wan = np.array([49.0, 245.0, 490.0, 980.0, 1960.0])
mono_lat = np.array([48.0, 48.0, 48.0, 167.0, 779.0])
mono_cap = np.array([2.5, 13.5, 34.1, 59.2, 64.1])

# 2. Fog 8-Gateway (KB1-A) data (from BAO_CAO_KB1A_FOG.md)
fog_8gw_thru = np.array([6.8, 32.4, 64.6, 127.5, 248.6])
fog_8gw_wan = np.array([16.6, 51.7, 97.0, 190.4, 390.8])
fog_8gw_lat = np.array([20.4, 15.2, 12.9, 13.5, 18.6]) # sliceGap=1 latency from report
fog_8gw_cap = np.array([7.0, 7.0, 7.0, 20.0, 20.0])     # cloud capacity
fog_8gw_gwcap = np.array([0.06, 0.19, 0.19, 0.21, 0.25]) # gateway capacity

# 3. Fog 1-Gateway (KB1-B) data (mean values from Run 1-4)
fog_1gw_thru = np.array([6.65, 32.75, 64.47, 125.58, 248.82])
fog_1gw_wan = np.array([15.40, 51.55, 99.33, 189.43, 413.65])
# Let's plot flat lines for E2E average p50 latencies across the whole run for clarity
fog_8gw_flat_lat = 16.12 # average of 8gw (20.4, 15.2, 12.9, 13.5, 18.6)
fog_1gw_flat_lat = 14.80 # average of 1gw (12.32, 30.76, 8.13, 8.00)
fog_1gw_cap = np.array([2.0, 2.0, 0.0, 2.0, 5.0])       # cloud capacity for 1gw (cap_max_mean * 100)
fog_1gw_gwcap = np.array([0.00, 0.00, 0.00, 1.00, 1.00]) # gateway capacity for 1gw (gwcap_max_mean * 100)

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
C_8GW = '#0984e3'  # Blue (8 Gateways)
C_1GW = '#2ed573'  # Green (1 Gateway)

# 1. Throughput Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, msg_in * 0.5, '--', color='#b2bec3', label='Expect Raw Load readings (50% property==1)')
plt.plot(houses, mono_thru, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic')
plt.plot(houses, fog_8gw_thru, 's-', color=C_8GW, linewidth=2.5, label='Fog (8 Gateways)')
plt.plot(houses, fog_1gw_thru, '^--', color=C_1GW, linewidth=2.5, label='Fog (1 Gateway)')
plt.title('Throughput Processing Comparison (property==1)')
plt.xlabel('Number of Houses')
plt.ylabel('Processed Rate (msg/s)')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1b/img/analysis_throughput.png', dpi=150)
plt.close()

# 2. WAN Bandwidth Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, mono_wan, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic')
plt.plot(houses, fog_8gw_wan, 's-', color=C_8GW, linewidth=2.5, label='Fog (8 Gateways)')
plt.plot(houses, fog_1gw_wan, '^--', color=C_1GW, linewidth=2.5, label='Fog (1 Gateway)')
plt.title('WAN Bandwidth Usage Comparison')
plt.xlabel('Number of Houses')
plt.ylabel('Bandwidth (KB/minute)')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1b/img/analysis_wan.png', dpi=150)
plt.close()

# 3. E2E Latency Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, mono_lat, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic (E2E p50)')
plt.axhline(y=fog_8gw_flat_lat, color=C_8GW, linestyle='-', linewidth=2.5, label='Fog (8 Gateways, Avg p50 = 16.1s)')
plt.axhline(y=fog_1gw_flat_lat, color=C_1GW, linestyle='--', linewidth=2.5, label='Fog (1 Gateway, Avg p50 = 14.8s)')
plt.title('End-to-End Latency Comparison')
plt.xlabel('Number of Houses')
plt.ylabel('Latency (seconds)')
plt.yscale('log')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1b/img/analysis_latency.png', dpi=150)
plt.close()

# 4. CPU Capacity Plot (Cloud)
plt.figure(figsize=(8, 5))
plt.plot(houses, mono_cap, 'o-', color=C_MONO, linewidth=2.5, label='Monolithic Cloud Bolt')
plt.plot(houses, fog_8gw_cap, 's-', color=C_8GW, linewidth=2.5, label='Fog (8 Gateways) Cloud Bolt')
plt.plot(houses, fog_1gw_cap, '^--', color=C_1GW, linewidth=2.5, label='Fog (1 Gateway) Cloud Bolt')
plt.title('Cloud Processor Capacity Usage')
plt.xlabel('Number of Houses')
plt.ylabel('Executor Capacity (%)')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1b/img/analysis_capacity.png', dpi=150)
plt.close()

# 5. Gateway Capacity Plot
plt.figure(figsize=(8, 5))
plt.plot(houses, fog_8gw_gwcap * 100, 's-', color=C_8GW, linewidth=2.5, label='Fog (8 Gateways) Max Gateway CPU')
plt.plot(houses, fog_1gw_gwcap, '^--', color=C_1GW, linewidth=2.5, label='Fog (1 Gateway) Single Gateway CPU')
plt.title('Edge Gateway Capacity Usage')
plt.xlabel('Number of Houses')
plt.ylabel('Gateway CPU Capacity (%)')
plt.xticks(houses)
plt.legend(frameon=True)
plt.tight_layout()
plt.savefig('results/remeasure/kb1b/img/analysis_gw_capacity.png', dpi=150)
plt.close()

print("[plot_compare] Generated all 5 comparison charts in results/remeasure/kb1b/img/")
