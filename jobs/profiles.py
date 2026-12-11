from dataclasses import dataclass


@dataclass(frozen=True)
class Profile:
    per_store_category: int
    history_days: int
    train_origins: int
    boosting_rounds: int
    gru_epochs: int


PROFILES = {
    "smoke": Profile(1, 392, 6, 24, 2),
    "development": Profile(8, 560, 10, 40, 4),
    "expanded": Profile(40, 728, 10, 50, 5),
    "scale": Profile(100, 728, 8, 50, 4),
}
