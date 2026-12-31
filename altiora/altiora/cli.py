"""Run the four published research computations; keep inputs and output external."""
from __future__ import annotations
import argparse
import os
from pathlib import Path
from numba import get_num_threads, set_num_threads

def _cap_cpu_threads(max_threads: int = 4) -> None:
    """Keep local workstation CPU load moderate and polite."""
    if max_threads < 1:
        raise ValueError("threads must be at least 1")
    n = min(max_threads, max(1, os.cpu_count() or 2), get_num_threads())
    set_num_threads(n)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="altiora", description="Four-article Altiora research CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_article = sub.add_parser("article1", help="Reproduce the six Article 1 figures and nine terrain plates")
    p_article.add_argument("--out-dir", type=Path, required=True)
    p_article.add_argument("--mode", choices=["enhanced", "faithful"], default="enhanced")
    p_article.add_argument("--threads", type=int, default=4)
    p_article.add_argument("--only", choices=["charts", "terrain"], help="Regenerate one asset group in a separate output directory")

    p_a2 = sub.add_parser("article2", help="Reproduce the multidimensional Article 2 publication kit")
    p_a2.add_argument("--out-dir", type=Path, required=True)
    p_a2.add_argument("--threads", type=int, default=4)
    p_a2.add_argument("--mode", choices=["enhanced", "faithful"], default="enhanced")
    p_a2.add_argument("--only", choices=["metrics", "charts", "terrain"], help="Partial diagnostic build; checker requires the complete kit")

    p_a3 = sub.add_parser("article3", help="Global two-stage real-settlement scan and publication kit")
    p_a3.add_argument("--out-dir", type=Path, required=True)
    p_a3.add_argument("--threads", type=int, default=4)
    p_a3.add_argument("--mode", choices=["enhanced", "faithful"], default="enhanced")
    p_a3.add_argument("--count", type=int, default=90)
    p_a3.add_argument("--only", choices=["broad", "precision", "abyss", "charts", "terrain", "finalize"])

    p_a4 = sub.add_parser("article4", help="Offline optical diagrams and optional pinned photographs")
    p_a4.add_argument("--out-dir", type=Path, required=True)
    p_a4.add_argument("--threads", type=int, default=4)
    p_a4.add_argument("--with-photos", action="store_true", help="Download and verify twelve public photographs into external cache")

    args = parser.parse_args(argv)
    if args.command == "article4":
        if not 1 <= args.threads <= 4:
            parser.error("Article 4 --threads must be between 1 and 4")
        _cap_cpu_threads(args.threads)
        from altiora.article4_kit import run_article4
        run_article4(args.out_dir, threads=args.threads, with_photos=args.with_photos)
    elif args.command == "article3":
        if args.threads < 1 or not 60 <= args.count <= 100:
            parser.error("threads must be positive; count must be 60–100")
        from altiora.article3 import run_article3
        run_article3(args.out_dir, threads=args.threads, mode=args.mode, only=args.only, count=args.count)
    elif args.command == "article2":
        if args.threads < 1:
            parser.error("--threads must be at least 1")
        from altiora.article2 import run_article2
        run_article2(args.out_dir, mode=args.mode, threads=args.threads, only=args.only)
    elif args.command == "article1":
        if args.threads < 1:
            parser.error("--threads must be at least 1")
        from altiora.article1 import run_article1
        run_article1(args.out_dir, mode=args.mode, threads=args.threads, only=args.only)


if __name__ == "__main__":
    main()
