# Titled Tuesday Outcome Model

Predicts the result of a Chess.com Titled Tuesday blitz game (White win, draw, or Black win) using only information available before the game starts: player ratings, current tournament score, and games played.

## How to run

```bash
pip install -r requirements.txt
python3 run.py
```

(On Windows, use `python` instead of `python3`.)

`run.py` trains and evaluates the models on the committed dataset (`data/processed/titled_tuesday_dataset.csv`) and finishes in a few seconds without downloading anything.

To download the games again and rebuild the dataset before training (takes about an hour, since each player's pre-tournament rating is looked up from their game archive):

```bash
python3 run.py --rebuild full
```

The `full` profile in `config.json` lists the 12 tournaments used for the results below.

## Files

| File | What it does |
|---|---|
| `fetch.py` | Finds Titled Tuesday events through the Chess.com public API and caches tournament and round data in `data/raw` |
| `build_dataset.py` | Turns cached games into one row per game using only pre-game data and writes the CSV |
| `train.py` | Splits by date (holding out the last 2 tournaments for testing), runs baselines and models, and saves `results/results.csv` |
| `run.py` | Runs the pipeline end-to-end with one command |

## Data

The dataset covers 3 months of early Titled Tuesday events (January to March 2026): 12 tournaments and 22,652 games. Using 12 tournaments instead of the 2 suggested provides more variety and enough games for a solid train/test split. One event per Tuesday was used: the tournament search (through regular players' tournament histories) found one event per date.

Outcomes across the dataset: White wins 48.2%, Black wins 43.5%, draws 8.3%.

Only the processed dataset is committed to the repository; raw tournament and player archive downloads remain local.

**Known gaps:**

- **Feb 10, Round 11:** Missing because the Chess.com API returns an internal error for that round.
- **Mar 24:** Not in the dataset, because the tournament search didn't pick it up.
- **Byes:** Not counted in a player's running score, as they do not appear as game records.

## Avoiding data leakage

Every feature is strictly restricted to information knowable before the first move:

- **Pre-game ratings:** The API stores post-game ratings that already reflect the game's outcome (verified across ~5,800 consecutive game pairs). A player's pre-game rating is pulled from their previous round, or, for Round 1, from their last rated blitz game in their monthly archive before the tournament started.
- **Running scores:** The API's `points` field reflects final tournament scores even in Round 1, so it is ignored. Running scores are calculated strictly by summing earlier rounds.
- **Excluded fields:** In-game and post-game data (`pgn`, `fen`, `eco`, and `end_time`) are dropped.
- **Pipeline isolation:** Imputers, scalers, and the fitted Elo White-move bonus are fit exclusively on the training set.

## Train/test split

The first 10 tournaments form the training set (19,400 games) and the final 2 tournaments (March 17 and March 31) form the test set (3,252 games). Splitting chronologically ensures every test game occurs after the training window, preventing same-night tournament leakage and mimicking real-world forecasting.

## Features

| Feature | Meaning |
|---|---|
| `rating_diff` | White's pre-game rating minus Black's |
| `avg_rating` | Average of both players' ratings (higher-rated pairings may draw more) |
| `abs_rating_diff` | Magnitude of the rating gap, regardless of color |
| `score_diff` | Difference in tournament score entering the round |
| `games_played_diff` | Difference in games played so far (accounts for byes or late joins) |
| `round` | Current round number (1–11) |
| `rating_missing` | Indicator (1 or 0) if either player's pre-game rating could not be found |

## Models and baselines

Each model builds incrementally on the previous one to isolate the value of each added signal:

| Model | Purpose |
|---|---|
| Class frequencies | Predicts base training outcome rates for every game; the "knowing nothing" baseline |
| Elo | Standard rating expectation formula applied to `rating_diff` |
| Elo + white bonus | Adds a fitted rating bonus to account for White's first-move advantage |
| Logistic: `score_diff` only | Tests whether current tournament form has predictive power without ratings |
| Logistic: `rating_diff` only | Learns the win/draw/loss probability curves directly from rating differences |
| Logistic: all features | Linear model incorporating all pre-game features |
| Gradient boosting: all features | Captures non-linear interactions (e.g., high-rated, close matches drawing more) and handles missing values natively |

## Results

```
=== Running train.py ===
Train tournaments: 10 - 19400 games
Test tournaments:  2 - 3252 games
    titled-tuesday-blitz-march-17-2026-6282783
    titled-tuesday-blitz-march-31-2026-6322539
White win rate - train: 0.4831  test: 0.4779
Fitted white bonus: 20 rating points
                          model  log_loss  brier  accuracy
Gradient boosting: all features    0.8055 0.4711    0.6688
         Logistic: all features    0.8128 0.4729    0.6685
     Logistic: rating_diff only    0.8154 0.4734    0.6682
    Baseline: Elo + white bonus    0.8417 0.4823    0.6685
                  Baseline: Elo    0.8441 0.4832    0.6697
    Baseline: class frequencies    0.9369 0.5787    0.4779
      Logistic: score_diff only    0.9369 0.5787    0.4846
```

(Lower log loss and Brier score are better; higher accuracy is better.)

### Key takeaways

- **Ratings drive almost all predictive power:** `rating_diff` alone drops log loss from 0.937 to 0.815. Adding all remaining features trims another ~0.01, with Gradient Boosting achieving the best overall score (0.806).
- **Tournament score adds no standalone signal:** `score_diff` alone performs identically to the class-frequency baseline. Because Swiss pairings match players on identical scores, `score_diff` is almost always 0.
- **Log loss is the primary metric:** Every rating-based model achieves roughly 67% accuracy because they all favor the higher-rated player. Log loss scores the predicted probabilities, making it the right metric for separating model quality.
- **Draws are captured probabilistically:** Draws are only 8.3% of games and almost never the single most likely outcome, so they are reflected in the predicted probabilities rather than in hard predictions.
- **First-move advantage:** Fitting the Elo baseline puts White's first-move advantage at roughly 20 rating points.
- **Sanity check:** The class-frequency baseline accuracy (0.4779) matches the test set's White win rate, as expected when always predicting the majority class.
- **Overall assessment:** The model delivers a modest, real improvement over raw Elo, though top-level blitz outcomes remain heavily governed by rating gaps and natural variance.

## Debugging highlight: outcome ordering

The trickiest issue during development involved class label ordering. scikit-learn orders probability columns alphabetically (`black_win`, `draw`, `white_win`), and `log_loss` expects that exact alignment. When my outcome list used a different order, White and Black win probabilities were inverted.

Sanity checks flagged the issue:

- Standard Elo produced a log loss of 1.69, worse than the class-frequency baseline (0.937) and even worse than random guessing (1.099).
- The class-frequency baseline's accuracy did not match the White win rate.
- Top models scored around 0.24 accuracy and ranked in reverse order.

Aligning the outcome order alphabetically across all modules resolved the discrepancies.

## Time spent

Roughly 5 to 6 hours total, including API download and processing time:

| Task | Time |
|---|---|
| Reading API docs and mapping endpoints | ~20 mins |
| Building `fetch.py` | 45–60 mins |
| Building `build_dataset.py` | 1–1.5 hours |
| Building and debugging `train.py` | ~2 hours |
| Data collection and processing | ~1 hour 15 mins |

## Why Option A

I chose Option A because it was the more interesting option to me, and it's the kind of work I would like to pursue as a career.

## Future improvements

- Expand the dataset to include late Titled Tuesday events, additional months, and missing dates like Mar 24.
- Engineer historical head-to-head records between specific opponents.
- Incorporate player titles (GM, IM, FM, etc.) as features.
- Experiment with a neural network architecture in PyTorch.

## AI usage

Claude (desktop app and VS Code extension) was used as a development assistant throughout the project—helping brainstorm the pipeline structure, explore Chess.com API endpoints, troubleshoot data leakage and label-ordering bugs, and refine the documentation. All code was reviewed, tested, and kept modular for readability.

(Development transcripts are saved in `transcripts.txt`.)

## Contact

Add me on Chess.com: **VinnyElBadazz**
