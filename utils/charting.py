import matplotlib
matplotlib.use('Agg')  # Force non-interactive backend for background threads
import mplfinance as mpf
import pandas as pd
import os

def generate_chart(df: pd.DataFrame, symbol: str, interval: str = '1D'):
    """
    Generate a candlestick chart with SMA overlays and RSI panel.
    Saves to 'chart.png' and returns absolute path.
    """
    try:
        # Make a copy to avoid modifying original
        df = df.copy()
        
        # Preprocessing: Ensure data is indexed by DateTime
        if not isinstance(df.index, pd.DatetimeIndex):
            # Try to find a date column or assume 'timestamp'
            if 'timestamp' in df.columns:
                df['index'] = pd.to_datetime(df['timestamp'])
                df.set_index('index', inplace=True)
            elif 'date' in df.columns:
                df['index'] = pd.to_datetime(df['date'])
                df.set_index('index', inplace=True)
            else:
                # Try to convert index to datetime
                df.index = pd.to_datetime(df.index)
        
        # Ensure we have required columns (OHLCV)
        required_cols = ['open', 'high', 'low', 'close', 'volume']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")
        
        # Limit to last 60 candles for clarity
        plot_df = df.tail(60).copy()
        
        # Remove NaN values that might cause issues
        plot_df = plot_df.dropna(subset=['open', 'high', 'low', 'close', 'volume'])
        
        if plot_df.empty:
            raise ValueError("No valid data to plot after cleaning")

        # Create plots for overlays
        apds = []
        
        # SMA 50 - check both naming conventions
        sma50_col = None
        if 'SMA50' in plot_df.columns:
            sma50_col = 'SMA50'
        elif 'SMA_50' in plot_df.columns:
            sma50_col = 'SMA_50'
        
        if sma50_col:
            sma50_clean = plot_df[sma50_col].dropna()
            if not sma50_clean.empty:
                apds.append(mpf.make_addplot(plot_df[sma50_col], color='orange', width=1.5, alpha=0.7))
        
        # SMA 200 - check both naming conventions
        sma200_col = None
        if 'SMA200' in plot_df.columns:
            sma200_col = 'SMA200'
        elif 'SMA_200' in plot_df.columns:
            sma200_col = 'SMA_200'
        
        if sma200_col:
            sma200_clean = plot_df[sma200_col].dropna()
            if not sma200_clean.empty:
                apds.append(mpf.make_addplot(plot_df[sma200_col], color='blue', width=1.5, alpha=0.7))

        
        output_path = os.path.abspath("chart.png")
        
        # Ensure output directory exists
        output_dir = os.path.dirname(output_path)
        if output_dir and not os.path.exists(output_dir):
            os.makedirs(output_dir, exist_ok=True)
        
        # Style - use a simpler style if nightclouds fails
        try:
            s = mpf.make_mpf_style(base_mpf_style='nightclouds', rc={'font.size': 10})
        except:
            s = mpf.make_mpf_style(base_mpf_style='classic', rc={'font.size': 10})
        
        # Generate the plot - only include addplot if we have overlays
        plot_kwargs = {
            'type': 'candle',
            'style': s,
            'title': f"{symbol} ({interval})",
            'volume': True,
            'savefig': dict(fname=output_path, dpi=100, bbox_inches='tight'),
            'tight_layout': True,
            'show_nontrading': False
        }
        
        # Only add addplot if we have overlays (can't pass None)
        if apds:
            plot_kwargs['addplot'] = apds
        
        mpf.plot(
            plot_df[['open', 'high', 'low', 'close', 'volume']],
            **plot_kwargs
        )
        
        # Verify file was created
        if os.path.exists(output_path) and os.path.getsize(output_path) > 0:
            return output_path
        else:
            raise ValueError("Chart file was not created or is empty")
        
    except Exception as e:
        print(f"Chart gen error: {e}")
        import traceback
        print(f"Chart gen traceback: {traceback.format_exc()}")
        return None
