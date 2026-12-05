"""
Trains and evaluates the models on the committed dataset.

By default this only runs train.py on data/processed/titled_tuesday_dataset.csv.
It never downloads games or rebuilds the dataset unless you pass --rebuild.

Usage:
    python3 run.py                       train on the existing CSV (takes seconds)
    python3 run.py --rebuild             fetch games, rebuild the CSV, then train ("quick" profile)
    python3 run.py --rebuild <profile>   same, with another profile from config.json
"""

import os
import subprocess
import sys

dataset_file = "data/processed/titled_tuesday_dataset.csv"


def run_step(script, args=[]):
    print("\n=== Running", script, "===", flush=True)
    result = subprocess.run([sys.executable, script] + args)
    if result.returncode != 0:
        print("\n" + script, "failed, stopping.")
        sys.exit(result.returncode)


def main():
    args = sys.argv[1:]

    if args and args[0] == "--rebuild":
        profile_args = args[1:2]
        run_step("fetch.py", profile_args)
        run_step("build_dataset.py")
    elif args:
        print("Unknown argument:", args[0])
        print("Usage: python3 run.py [--rebuild [profile]]")
        sys.exit(2)
    elif not os.path.exists(dataset_file):
        print("Missing", dataset_file)
        print("Run 'python3 run.py --rebuild' once to create it.")
        sys.exit(1)

    run_step("train.py")

    print("\nDone. Results saved in results/results.csv")


if __name__ == "__main__":
    main()
