"""Native PyTorch GRU in a process separate from the tree libraries."""
import argparse
from pathlib import Path

import numpy as np
import torch
from torch import nn

from backend.forecast_contract import HORIZON


class DemandGRU(nn.Module):
    def __init__(self, features: int):
        super().__init__()
        self.gru = nn.GRU(1, 24, batch_first=True)
        self.head = nn.Sequential(nn.Linear(24 + features, 48), nn.ReLU(), nn.Linear(48, HORIZON))

    def forward(self, sequence, static):
        _, hidden = self.gru(sequence.unsqueeze(-1))
        return self.head(torch.cat((hidden[-1], static), dim=1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--epochs", type=int, required=True)
    args = parser.parse_args()
    torch.manual_seed(42)
    torch.set_num_threads(2)
    with np.load(args.input, allow_pickle=False) as arrays:
        static, sequence, targets = (torch.from_numpy(arrays[name]) for name in ("static", "sequence", "targets"))
        test_static, test_sequence = (torch.from_numpy(arrays[name]) for name in ("test_static", "test_sequence"))
    mean = static.mean(dim=0)
    scale = static.std(dim=0, unbiased=False).clamp(min=1e-5)
    static = (static - mean) / scale
    model = DemandGRU(static.shape[1])
    optimizer = torch.optim.Adam(model.parameters(), lr=.003)
    loss = nn.SmoothL1Loss()
    for _ in range(args.epochs):
        for indices in torch.randperm(len(static)).split(256):
            optimizer.zero_grad()
            loss(model(sequence[indices], static[indices]), torch.log1p(targets[indices])).backward()
            optimizer.step()
    args.output.mkdir(exist_ok=True)
    model.eval()
    with torch.inference_mode():
        predictions = torch.expm1(model(test_sequence, (test_static - mean) / scale)).clamp(min=0)
    np.save(args.output / "gru-predictions.npy", predictions.numpy(), allow_pickle=False)
    torch.save({"model": model.state_dict(), "mean": mean, "scale": scale}, args.output / "gru.pt")


if __name__ == "__main__":
    main()
