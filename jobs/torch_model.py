import argparse
from pathlib import Path

import numpy as np

from jobs.forecasting import HISTORY, HORIZON

SEED = 42
HIDDEN = 64
EPOCHS = 12
BATCH_SIZE = 256
LEARNING_RATE = 0.002


def main() -> None:
    import torch
    from torch import nn

    parser = argparse.ArgumentParser(description="Isolated PyTorch CPU model worker.")
    subcommands = parser.add_subparsers(dest="action", required=True)
    fit = subcommands.add_parser("fit")
    predict = subcommands.add_parser("predict")
    for command in (fit, predict):
        command.add_argument("features", type=Path)
        command.add_argument("weights", type=Path)
    predict.add_argument("output", type=Path)
    args = parser.parse_args()

    torch.manual_seed(SEED)
    torch.set_num_threads(2)
    model = nn.Sequential(nn.Linear(HISTORY + 3, HIDDEN), nn.ReLU(), nn.Linear(HIDDEN, HORIZON))
    if args.action == "fit":
        with np.load(args.features, allow_pickle=False) as tensors:
            x = torch.from_numpy(tensors["features"])
            y = torch.from_numpy(np.log1p(tensors["targets"]))
        optimizer = torch.optim.Adam(model.parameters(), lr=LEARNING_RATE)
        loss = nn.SmoothL1Loss()
        for _ in range(EPOCHS):
            for batch in torch.randperm(len(x)).split(BATCH_SIZE):
                optimizer.zero_grad()
                loss(model(x[batch]), y[batch]).backward()
                optimizer.step()
        torch.save(model.state_dict(), args.weights)
    else:
        model.load_state_dict(torch.load(args.weights, map_location="cpu", weights_only=True))
        model.eval()
        x = torch.from_numpy(np.load(args.features, allow_pickle=False))
        with torch.inference_mode():
            np.save(args.output, model(x).numpy())


if __name__ == "__main__":
    main()
