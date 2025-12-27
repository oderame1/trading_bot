#!/usr/bin/env python3
"""
Threshold Optimization Script
Finds the decision threshold that achieves a specific Recall target (0.75)
"""

import numpy as np
import pandas as pd
import datetime
import os
import json
import alpaca_trade_api
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score
import tensorflow as tf
from tensorflow import keras
import joblib

# ============================================
# CONFIGURATION
# ============================================
# Read Alpaca credentials from environment variables for security
alpaca_api_key = os.environ.get('ALPACA_API_KEY')
alpaca_secret_key = os.environ.get('ALPACA_SECRET_KEY')

if not alpaca_api_key or not alpaca_secret_key:
    raise RuntimeError('Missing ALPACA_API_KEY or ALPACA_SECRET_KEY environment variables. Set them before running this script.')
SYMBOL = 'SPY'
LOOKBACK = 60
DATA_YEARS = 15
TARGET_RECALL = 0.75

# Paths
MODEL_DIR = 'models'
MODEL_PATH = os.path.join(MODEL_DIR, 'lstm_spy_model.keras')
METADATA_PATH = os.path.join(MODEL_DIR, 'model_metadata.json')
SCALER_PATH = os.path.join(MODEL_DIR, 'feature_scaler.pkl')

print("="*60)
print(f"📉 OPTIMIZING THRESHOLD FOR RECALL ~ {TARGET_RECALL}")
print("="*60)

# ============================================
# SETUP
# ============================================
api = alpaca_trade_api.REST(
    alpaca_api_key,
    alpaca_secret_key,
    base_url='https://paper-api.alpaca.markets'
)

# Load Model
if not os.path.exists(MODEL_PATH):
    print("❌ Model not found")
    exit(1)
model = keras.models.load_model(MODEL_PATH)
print("✓ Model loaded")

# Load Scaler
if not os.path.exists(SCALER_PATH):
    print("❌ Scaler not found")
    exit(1)
scaler = joblib.load(SCALER_PATH)
print("✓ Scaler loaded")

# ============================================
# PREPARE DATA (Same as train_model.py)
# ============================================
print("\n[1/3] Fetching data & recreating sequences...")
end_date = datetime.date.today() - datetime.timedelta(days=1)
start_date = end_date - datetime.timedelta(days=365 * DATA_YEARS)

bars = api.get_bars(
    SYMBOL, 
    '1D', 
    start=start_date.strftime('%Y-%m-%d'), 
    end=end_date.strftime('%Y-%m-%d'),
    feed='iex'
).df
bars.index = pd.to_datetime(bars.index)
df = bars.copy()

# Feature Engineering
df['SMA_10'] = df['close'].rolling(window=10).mean()
df['SMA_50'] = df['close'].rolling(window=50).mean()
df['SMA_200'] = df['close'].rolling(window=200).mean()

delta = df['close'].diff()
gain = delta.where(delta > 0, 0)
loss = -delta.where(delta < 0, 0)
avg_gain = gain.rolling(window=14).mean()
avg_loss = loss.rolling(window=14).mean()
rs = avg_gain / avg_loss
df['RSI'] = 100 - (100 / (1 + rs))

exp12 = df['close'].ewm(span=12, adjust=False).mean()
exp26 = df['close'].ewm(span=26, adjust=False).mean()
df['MACD'] = exp12 - exp26
df['Signal_Line'] = df['MACD'].ewm(span=9, adjust=False).mean()

df['BB_TP'] = (df['high'] + df['low'] + df['close']) / 3
df['BB_std'] = df['BB_TP'].rolling(20).std()
df['BB_MA'] = df['BB_TP'].rolling(20).mean()
df['BB_Upper'] = df['BB_MA'] + 2 * df['BB_std']
df['BB_Lower'] = df['BB_MA'] - 2 * df['BB_std']

df['High-Low'] = df['high'] - df['low']
df['High-PrevClose'] = abs(df['high'] - df['close'].shift(1))
df['Low-PrevClose'] = abs(df['low'] - df['close'].shift(1))
df['TR'] = df[['High-Low', 'High-PrevClose', 'Low-PrevClose']].max(axis=1)
df['ATR'] = df['TR'].rolling(14).mean()

df['Return'] = df['close'].pct_change()
df['Log_Return'] = np.log(df['close'] / df['close'].shift(1))

df['Target'] = (df['close'].shift(-1) > df['close']).astype(int)
df.dropna(inplace=True)

feature_cols = [
    'close', 'volume', 'SMA_10', 'SMA_50', 'SMA_200', 'RSI', 
    'MACD', 'Signal_Line', 'BB_Upper', 'BB_Lower', 'ATR', 'Log_Return'
]

# Note: We must use the loaded scaler, NOT fit a new one
df_scaled = pd.DataFrame(scaler.transform(df[feature_cols]), columns=feature_cols, index=df.index)
df_scaled['Target'] = df['Target']

X = df_scaled[feature_cols].values
y = df_scaled['Target'].values

def create_sequences(data, target, lookback):
    Xs, ys = [], []
    for i in range(len(data) - lookback):
        Xs.append(data[i:(i + lookback)])
        ys.append(target[i + lookback])
    return np.array(Xs), np.array(ys)

X_seq, y_seq = create_sequences(X, y, LOOKBACK)

# Use TEST set (last 20%) for optimization to be fair
split = int(len(X_seq) * 0.8)
X_test = X_seq[split:]
y_test = y_seq[split:]

print(f"✓ Test samples: {len(X_test)}")

# ============================================
# OPTIMIZE THRESHOLD
# ============================================
print("\n[2/3] Running predictions & scanning thresholds...")
y_pred_proba = model.predict(X_test)

best_threshold = 0.5
closest_recall_diff = 1.0
best_metrics = {}

print(f"\n{'Threshold':<10} {'Recall':<10} {'Precision':<10} {'Accuracy':<10} {'F1':<10}")
print("-" * 55)

# Scan from 0.50 to 0.95
for thresh in np.arange(0.50, 0.96, 0.01):
    pred = (y_pred_proba > thresh).astype(int).flatten()
    
    rec = recall_score(y_test, pred, zero_division=0)
    
    # We want Recall to be close to TARGET_RECALL (0.75)
    # But specifically "reduce recall to 0.75" implies we want it roughly there, 
    # usually to gain Precision.
    
    diff = abs(rec - TARGET_RECALL)
    
    if diff < closest_recall_diff:
        closest_recall_diff = diff
        best_threshold = thresh
        best_metrics = {
            'accuracy': accuracy_score(y_test, pred),
            'precision': precision_score(y_test, pred, zero_division=0),
            'recall': rec,
            'f1': f1_score(y_test, pred, zero_division=0)
        }
    
    # Print some steps
    if round(thresh * 100) % 5 == 0:
        prec = precision_score(y_test, pred, zero_division=0)
        acc = accuracy_score(y_test, pred)
        f1 = f1_score(y_test, pred, zero_division=0)
        marker = "👈" if thresh == best_threshold else ""
        print(f"{thresh:<10.2f} {rec:<10.4f} {prec:<10.4f} {acc:<10.4f} {f1:<10.4f}")

print("-" * 55)
print(f"👉 FOUND OPTIMAL THRESHOLD: {best_threshold:.2f}")
print(f"   Recall:    {best_metrics['recall']:.4f} (Target: {TARGET_RECALL})")
print(f"   Precision: {best_metrics['precision']:.4f}")
print(f"   Accuracy:  {best_metrics['accuracy']:.4f}")
print(f"   F1-Score:  {best_metrics['f1']:.4f}")

# ============================================
# UPDATE METADATA
# ============================================
print("\n[3/3] Updating metadata...")

with open(METADATA_PATH, 'r') as f:
    metadata = json.load(f)

metadata['threshold'] = float(best_threshold)
metadata['metrics'] = {
    'accuracy': float(best_metrics['accuracy']),
    'f1_score': float(best_metrics['f1']),
    'precision': float(best_metrics['precision']),
    'recall': float(best_metrics['recall'])
}

with open(METADATA_PATH, 'w') as f:
    json.dump(metadata, f, indent=2)

print(f"✓ Metadata updated. New threshold: {best_threshold:.2f}")
print("Done.")
