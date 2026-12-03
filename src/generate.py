"""Entry point: python -m src.generate --seed 42"""
import argparse
import json
from datetime import datetime
from pathlib import Path

import numpy as np

from .archiver import archive_previous_run
from .baseline import generate_baseline, make_users
from .file_factory import generate_synthetic_files
from .scenarios import bulk_download


def main():
    p = argparse.ArgumentParser(
        description="Generate synthetic M365 audit logs and multi-format breach files."
    )
    p.add_argument("--seed", type=int, required=True, help="Random seed for reproducible test runs")
    p.add_argument("--users", type=int, default=50, help="Number of synthetic users (default: 50)")
    p.add_argument("--days", type=int, default=30, help="Number of simulated days (default: 30)")
    p.add_argument("--attack-files", type=int, default=1200, help="Number of breached files (default: 1200)")
    p.add_argument("--out", default="data", help="Output directory (default: data)")
    args = p.parse_args()

    out = Path(args.out)

    # Archive previous run (including files/ and results/) into data/archive/seed_<N>/
    archived_to = archive_previous_run(out)
    if archived_to:
        print(f"Archived previous run -> {archived_to}/")

    rng = np.random.default_rng(args.seed)
    start = datetime(2026, 9, 1)  # a Tuesday

    users = make_users(args.users, rng)
    records = generate_baseline(users, start, args.days, rng)

    # Inject scenarios (add more here as you build them)
    labels = []
    victim = users[int(rng.integers(len(users)))]
    attack_time = start.replace(day=19, hour=2, minute=14)  # 2:14 AM
    events, label = bulk_download(rng, victim, attack_time, n_files=args.attack_files)
    records += events
    labels.append(label)

    records.sort(key=lambda r: r.CreationTime)

    out.mkdir(exist_ok=True)
    manifest = generate_synthetic_files(records, labels, out, rng, seed=args.seed)

    tier_counts = {}
    for row in manifest:
        if row["is_breached"]:
            tier = row["sensitivity_tier"]
            tier_counts[tier] = tier_counts.get(tier, 0) + 1
    labels[0]["breached_sensitivity_counts"] = tier_counts

    with open(out / "audit_log.jsonl", "w", encoding="utf-8") as f:
        for r in records:
            f.write(r.model_dump_json() + "\n")
    with open(out / "ground_truth.json", "w", encoding="utf-8") as f:
        json.dump(labels, f, indent=2)
    with open(out / "run_meta.json", "w", encoding="utf-8") as f:
        json.dump(
            {
                "seed": args.seed,
                "users": args.users,
                "days": args.days,
                "attack_files": args.attack_files,
                "created_at": datetime.now().isoformat(),
            },
            f,
            indent=2,
        )

    print(
        f"[Seed {args.seed}] {len(users)} users, {len(records)} events "
        f"({sum(len(l['event_ids']) for l in labels)} malicious), "
        f"{len(manifest)} physical files -> {out}/"
    )
    print(f"Breached sensitivity breakdown: {tier_counts}")


if __name__ == "__main__":
    main()