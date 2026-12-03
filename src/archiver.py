"""Archive previous test runs inside data/archive/seed_<N>/ before generating a new run."""
import json
import shutil
from datetime import datetime
from pathlib import Path


def archive_previous_run(out_dir: Path) -> Path | None:
    """Move all active run artifacts (including files/ and results/) into out_dir/archive/seed_<N>/."""
    if not out_dir.exists():
        return None

    items_to_move = [p for p in out_dir.iterdir() if p.name != "archive"]
    if not items_to_move:
        return None

    archive_root = out_dir / "archive"
    archive_root.mkdir(exist_ok=True)

    # Determine folder name from previous run's seed in run_meta.json
    meta_file = out_dir / "run_meta.json"
    if meta_file.exists():
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            base_name = f"seed_{meta['seed']}"
        except Exception:
            base_name = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    else:
        base_name = f"run_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

    run_archive = archive_root / base_name
    counter = 1
    while run_archive.exists():
        run_archive = archive_root / f"{base_name}_{counter}"
        counter += 1

    run_archive.mkdir(parents=True)
    for item in items_to_move:
        shutil.move(str(item), str(run_archive / item.name))

    return run_archive