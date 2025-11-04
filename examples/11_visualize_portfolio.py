"""
Visualize portfolio performance from factor analysis.

This script reads the exported portfolio returns CSV and creates
visualizations of portfolio value, returns, and drawdowns.
"""
import pandas as pd
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

print("=" * 70)
print("Portfolio Performance Visualization")
print("=" * 70)

# Load portfolio returns
portfolio = pd.read_csv('examples/factor_portfolio_returns.csv')
portfolio['timestamp'] = pd.to_datetime(portfolio['timestamp'])

print(f"\nLoaded {len(portfolio):,} periods")
print(f"Date range: {portfolio['timestamp'].min()} to {portfolio['timestamp'].max()}")

# Create figure with subplots
fig, axes = plt.subplots(3, 1, figsize=(12, 10))
fig.suptitle('Factor Portfolio Performance (Momentum-10)', fontsize=14, fontweight='bold')

# Plot 1: Portfolio Value
ax1 = axes[0]
ax1.plot(portfolio['timestamp'], portfolio['portfolio_value'], linewidth=1.5, color='#2E86AB')
ax1.set_title('Portfolio Value Over Time')
ax1.set_ylabel('Portfolio Value ($)')
ax1.grid(True, alpha=0.3)
ax1.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
plt.setp(ax1.xaxis.get_majorticklabels(), rotation=45, ha='right')

# Add horizontal line at initial capital
ax1.axhline(y=100000, color='gray', linestyle='--', alpha=0.5, label='Initial Capital')
ax1.legend()

# Plot 2: Cumulative Returns
ax2 = axes[1]
ax2.plot(portfolio['timestamp'], portfolio['cumulative_return'], linewidth=1.5, color='#A23B72')
ax2.set_title('Cumulative Returns (%)')
ax2.set_ylabel('Return (%)')
ax2.grid(True, alpha=0.3)
ax2.axhline(y=0, color='gray', linestyle='--', alpha=0.5)
ax2.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
plt.setp(ax2.xaxis.get_majorticklabels(), rotation=45, ha='right')

# Color the area
ax2.fill_between(
    portfolio['timestamp'],
    portfolio['cumulative_return'],
    0,
    where=(portfolio['cumulative_return'] >= 0),
    alpha=0.3,
    color='green',
    label='Profit'
)
ax2.fill_between(
    portfolio['timestamp'],
    portfolio['cumulative_return'],
    0,
    where=(portfolio['cumulative_return'] < 0),
    alpha=0.3,
    color='red',
    label='Loss'
)
ax2.legend()

# Plot 3: Drawdown
ax3 = axes[2]
# Calculate drawdown
portfolio_values = portfolio['portfolio_value'].values
cummax = pd.Series(portfolio_values).cummax()
drawdown = (portfolio_values - cummax) / cummax * 100

ax3.fill_between(
    portfolio['timestamp'],
    drawdown,
    0,
    alpha=0.5,
    color='red'
)
ax3.plot(portfolio['timestamp'], drawdown, linewidth=1, color='darkred')
ax3.set_title('Drawdown (%)')
ax3.set_ylabel('Drawdown (%)')
ax3.set_xlabel('Date')
ax3.grid(True, alpha=0.3)
ax3.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
plt.setp(ax3.xaxis.get_majorticklabels(), rotation=45, ha='right')

plt.tight_layout()

# Save figure
output_file = 'examples/portfolio_performance.png'
plt.savefig(output_file, dpi=150, bbox_inches='tight')
print(f"\n✓ Saved visualization: {output_file}")

# Show plot
plt.show()

print("\n" + "=" * 70)
print("Visualization Complete!")
print("=" * 70)
