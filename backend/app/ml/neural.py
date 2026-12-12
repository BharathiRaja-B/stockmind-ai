"""Optional PyTorch LSTM/GRU sequence regressors for return forecasting."""
from __future__ import annotations

import numpy as np


class TorchSequenceRegressor:
    def __init__(self, architecture: str = "lstm", sequence_length: int = 30,
                 hidden_size: int = 32, epochs: int = 30, learning_rate: float = 1e-3):
        if architecture not in {"lstm", "gru"}:
            raise ValueError("architecture must be 'lstm' or 'gru'")
        if sequence_length < 2 or hidden_size < 1 or epochs < 1:
            raise ValueError("Invalid neural model configuration")
        self.architecture, self.sequence_length = architecture, sequence_length
        self.hidden_size, self.epochs, self.learning_rate = hidden_size, epochs, learning_rate
        self.model = self.scaler_mean = self.scaler_std = None
        self.input_size = None

    def _torch(self):
        try:
            import torch
            from torch import nn
        except ImportError as exc:
            raise RuntimeError("Install the 'deep-learning' extra (PyTorch) for LSTM/GRU") from exc
        return torch, nn

    def fit(self, X, y):
        torch, nn = self._torch()
        values = np.asarray(X, dtype=np.float32)
        target = np.asarray(y, dtype=np.float32).reshape(-1)
        if len(values) != len(target) or len(values) <= self.sequence_length:
            raise ValueError("Not enough aligned rows for the configured sequence length")
        self.scaler_mean = values.mean(axis=0)
        self.scaler_std = values.std(axis=0)
        self.scaler_std[self.scaler_std < 1e-8] = 1.0
        scaled = (values - self.scaler_mean) / self.scaler_std
        sequences = np.stack([scaled[i-self.sequence_length:i] for i in range(self.sequence_length, len(scaled))])
        labels = target[self.sequence_length:]
        cell = nn.LSTM if self.architecture == "lstm" else nn.GRU
        class Network(nn.Module):
            def __init__(network_self, input_size, hidden_size):
                super().__init__()
                network_self.recurrent = cell(input_size, hidden_size, batch_first=True)
                network_self.output = nn.Linear(hidden_size, 1)
            def forward(network_self, batch):
                output, _ = network_self.recurrent(batch)
                return network_self.output(output[:, -1, :]).squeeze(-1)
        torch.manual_seed(42)
        self.model = Network(values.shape[1], self.hidden_size)
        optimizer = torch.optim.Adam(self.model.parameters(), lr=self.learning_rate)
        loss_fn = nn.MSELoss()
        tensor_x = torch.tensor(sequences)
        tensor_y = torch.tensor(labels)
        self.model.train()
        for _ in range(self.epochs):
            optimizer.zero_grad()
            loss = loss_fn(self.model(tensor_x), tensor_y)
            loss.backward()
            optimizer.step()
        self.input_size = values.shape[1]
        return self

    def predict(self, X):
        if self.model is None:
            raise RuntimeError("Sequence model must be fitted before prediction")
        torch, _ = self._torch()
        values = np.asarray(X, dtype=np.float32)
        if len(values) < self.sequence_length or values.shape[1] != self.input_size:
            raise ValueError("Prediction input does not satisfy the trained sequence shape")
        scaled = (values - self.scaler_mean) / self.scaler_std
        sequences = np.stack([scaled[i-self.sequence_length:i] for i in range(self.sequence_length, len(scaled)+1)])
        self.model.eval()
        with torch.no_grad():
            return self.model(torch.tensor(sequences)).cpu().numpy()


class LSTMRegressor(TorchSequenceRegressor):
    def __init__(self, **kwargs):
        super().__init__(architecture="lstm", **kwargs)


class GRURegressor(TorchSequenceRegressor):
    def __init__(self, **kwargs):
        super().__init__(architecture="gru", **kwargs)
