"""Main CLI entry point for the Cell Network Monitoring & Analytics pipeline."""

import argparse
from pathlib import Path


def parse_args(argv=None):
    """Parse command-line arguments for the pipeline."""
    parser = argparse.ArgumentParser(
        description="Cell Network Monitoring & Analytics streaming pipeline."
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=Path("data"),
        help="Path to the directory containing input CSV files (default: data).",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=4,
        help="Number of parallel worker processes (default: 4).",
    )
    return parser.parse_args(argv)


def main(argv=None):
    """Run the pipeline (placeholder)."""
    args = parse_args(argv)
    print(f"Pipeline configured: data={args.data}, workers={args.workers}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
