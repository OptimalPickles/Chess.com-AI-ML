import os

import numpy as np
import pandas as pd

from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, log_loss
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.dummy import DummyClassifier
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

dataset_file = "data/processed/titled_tuesday_dataset.csv"
raw_folder = "data/raw"
results_folder = "results"
models_folder = "models"

test_count = 2

# Alphabetical, to match the column order sklearn uses in predict_proba and log_loss
outcomes = ["black_win", "draw", "white_win"]
feature_columns = ["rating_diff", "avg_rating", "abs_rating_diff", "score_diff", "games_played_diff", "round", "rating_missing"]

def add_features(df):

    df = df.copy()
    df["rating_diff"] = df["white_rating_pre"] - df["black_rating_pre"]
    df["avg_rating"] = (df["white_rating_pre"] + df["black_rating_pre"]) / 2
    df["abs_rating_diff"] = df["rating_diff"].abs()
    df["score_diff"] = df["white_score_before"] - df["black_score_before"]
    df["games_played_diff"] = df["white_games_played"] - df["black_games_played"]
    either_missing = df["white_rating_pre"].isna() | df["black_rating_pre"].isna()
    df["rating_missing"] = either_missing.astype(int)
    return df

def date_split(df): 

    tournaments = df[["tournament_id", "start_time"]].drop_duplicates().sort_values("start_time")
    tournament_ids = list(tournaments["tournament_id"])
    
    count = min(test_count, len(tournament_ids) - 1)
    test_ids = tournament_ids[-count:]

    train = df[~df["tournament_id"].isin(test_ids)]
    test = df[df["tournament_id"].isin(test_ids)]

    print("Train tournaments:", len(tournament_ids) - count, "-", len(train), "games")
    print("Test tournaments: ", count, "-", len(test), "games")

    for tournament_id in test_ids:
        print("   ", tournament_id)

    return train, test

def elo(train, test):

    draw_rate = (train["result"] == "draw").mean()
    return elo_probabilities(test["rating_diff"].fillna(0), draw_rate, 0)

def elo_probabilities(rating_diff, draw_rate, white_bonus):
    
    expected = 1 / (1 + 10 ** (-(rating_diff + white_bonus) / 400))
    white_win = (expected - draw_rate / 2).clip(0.01, 0.99)
    black_win = (1 - expected - draw_rate / 2).clip(0.01, 0.99)
    draw = np.full(len(rating_diff), draw_rate)

    probabilities = np.column_stack([black_win, draw, white_win])
    return probabilities / probabilities.sum(axis=1, keepdims=True)

def elo_with_bonus(train, test): #top games white has slight advantage. This trains for that

    draw_rate = (train["result"] == "draw").mean()
    train_diff = train["rating_diff"].fillna(0)

    best_bonus = 0
    best_loss = None
    for bonus in range(-100, 101, 5):
        probabilities = elo_probabilities(train_diff, draw_rate, bonus)
        loss = log_loss(train["result"], probabilities, labels=outcomes)
        if best_loss is None or loss < best_loss:
            best_bonus = bonus
            best_loss = loss

    print("Fitted white bonus:", best_bonus, "rating points")
    return elo_probabilities(test["rating_diff"].fillna(0), draw_rate, best_bonus)

def make_model(model_type):

    if model_type == "frequency":
        # Ignores the features and always predicts the training outcome rates
        return DummyClassifier(strategy="prior")

    if model_type == "logistic":
        return make_pipeline(
            SimpleImputer(strategy="median"),
            StandardScaler(),
            LogisticRegression(max_iter=1000),
        )

    if model_type == "boosting":
        # Handles missing ratings on its own, so no imputer or scaler needed
        return HistGradientBoostingClassifier(max_depth=3, learning_rate=0.05, random_state=0)

    raise ValueError("Unknown model type: " + model_type)

experiments = [
    ("Baseline: class frequencies",     "frequency", feature_columns),
    ("Logistic: rating_diff only",      "logistic",  ["rating_diff"]),
    ("Logistic: score_diff only",       "logistic",  ["score_diff"]),
    ("Logistic: all features",          "logistic",  feature_columns),
    ("Gradient boosting: all features", "boosting",  feature_columns),
]

def evaluate(name, y_true, probabilities):
    
    predicted = [outcomes[i] for i in probabilities.argmax(axis=1)]

    
    actual = np.array([[1 if y == o else 0 for o in outcomes] for y in y_true])
    brier = ((probabilities - actual) ** 2).sum(axis=1).mean()

    return {
        "model": name,
        "log_loss": round(log_loss(y_true, probabilities, labels=outcomes), 4),
        "brier": round(brier, 4),
        "accuracy": round(accuracy_score(y_true, predicted), 4),
    }


def calibration_check(name, probabilities, y_true):

    white_prob = probabilities[:, outcomes.index("white_win")]

    check = pd.DataFrame({
        "predicted": white_prob,
        "actual": (y_true == "white_win").astype(int).values,
    })

    check["bucket"] = pd.cut(check["predicted"], bins=[0, 0.2, 0.4, 0.6, 0.8, 1.0])

    print("Calibration for", name, " average predicted vs actual rate")
    print(check.groupby("bucket", observed=True)[["predicted", "actual"]].mean().round(3))


def main():
    df = pd.read_csv(dataset_file)
    df = add_features(df)

    train, test = date_split(df)

    print("White win rate - train: %.4f  test: %.4f" % (
        (train["result"] == "white_win").mean(),
        (test["result"] == "white_win").mean(),
    ))

    results = []
    results.append(evaluate("Baseline: Elo", test["result"], elo(train, test)))
    results.append(evaluate("Baseline: Elo + white bonus", test["result"], elo_with_bonus(train, test)))

    for name, model_type, columns in experiments:
        model = make_model(model_type)
        model.fit(train[columns], train["result"])
        probabilities = model.predict_proba(test[columns])
        results.append(evaluate(name, test["result"], probabilities))

    results_table = pd.DataFrame(results).sort_values("log_loss")
    print(results_table.to_string(index=False))

    os.makedirs(results_folder, exist_ok=True)
    results_table.to_csv(os.path.join(results_folder, "results.csv"), index=False)


if __name__ == "__main__":
    main()