# LSTM Model Training - Quick Reference Guide

## 📊 Training Results

**Model:** LSTM for SPY Price Prediction  
**Training Date:** 2025-12-23 10:51:13  
**Status:** ✅ Complete

### Performance Metrics
- **Accuracy:** 55.56%
- **Precision:** 1.00 (100%)  
- **Recall:** 0.24 (24%)
- **F1-Score:** 0.38

### Dataset
- **Training Samples:** 174
- **Test Samples:** 36
- **Lookback Period:** 10 days
- **Features:** open, high, low, close, volume, SMA_5, SMA_20, RSI_14

### Training Configuration
- **Epochs:** 50 (stopped early at epoch 44)
- **Batch Size:** 16
- **Validation Split:** 10%
- **Early Stopping:** Enabled (patience=10)
- **Checkpointing:** Enabled (saves best model)

## 📁 Generated Files

```
models/
├── lstm_spy_model.keras (165KB) - Main trained model
├── checkpoint_best.keras (165KB) - Best checkpoint during training
├── model_metadata.json (445B) - Model configuration & metrics
└── training_history.png (70KB) - Training/validation loss & accuracy plots
```

## 🚀 Usage

### Train a New Model
```bash
cd '/Users/pro/Desktop/work space'
python3 train_model.py
```

This will:
1. Fetch 1 year of SPY data from Alpaca
2. Engineer features (SMAs, RSI)
3. Train LSTM model for 50 epochs (or until early stopping)
4. Save model to `models/lstm_spy_model.keras`
5. Send completion notification to Telegram

### Load Trained Model
```python
from tensorflow import keras
import json

# Load model
model = keras.models.load_model('models/lstm_spy_model.keras')

# Load metadata
with open('models/model_metadata.json', 'r') as f:
    metadata = json.load(f)
    
print(f"Model trained on: {metadata['training_date']}")
print(f"Accuracy: {metadata['metrics']['accuracy']:.2%}")
```

### Make Predictions
```python
import numpy as np
import pandas as pd

# Prepare your data (must match training features)
# Shape: (lookback, n_features) = (10, 8)
X_new = np.array([...])  # Your sequence data

# Predict
prediction = model.predict(X_new)
will_go_up = prediction[0][0] > 0.5

print(f"Prediction: {'📈 UP' if will_go_up else '📉 DOWN'}")
print(f"Confidence: {prediction[0][0]:.2%}")
```

## 📈 Model Architecture

```
Layer (type)                Output Shape              Param #
================================================================
lstm (LSTM)                 (None, 50)                11,800
dropout (Dropout)           (None, 50)                0
dense (Dense)               (None, 1)                 51
================================================================
Total params: 11,851
Trainable params: 11,851
```

## 🔄 Retrain Model

To retrain with fresh data:

```bash
# Simply run the training script again
python3 train_model.py

# The old model will be overwritten
# Previous checkpoint is saved as checkpoint_best.keras
```

## 📊 View Training History

The training plots are saved to `models/training_history.png` showing:
- Training vs Validation Loss
- Training vs Validation Accuracy

## ⚙️ Customization

Edit `train_model.py` to modify:
- `EPOCHS`: Number of training epochs (default: 50)
- `BATCH_SIZE`: Batch size (default: 16)
- `LOOKBACK`: Sequence length (default: 10)
- `SYMBOL`: Stock to trade (default: 'SPY')

## 🔍 Model Interpretation

- **High Precision (1.0)**: When model predicts "up", it's usually correct
- **Low Recall (0.24)**: Model is conservative, only predicts "up" when very confident
- **Moderate Accuracy (55.56%)**: Slightly better than random (50%)

This conservative approach reduces false positives, which is good for trading!

## 🎯 Next Steps

1. **Integrate with trading bot** - Use predictions in `implement_strategy()`
2. **Backtest strategy** - Test on historical data before live trading
3. **Monitor performance** - Track model accuracy over time
4. **Retrain periodically** - Update model with fresh data monthly

## 📞 Support

- Training logs are printed to console
- Telegram notifications sent on completion
- Check `models/model_metadata.json` for detailed metrics
