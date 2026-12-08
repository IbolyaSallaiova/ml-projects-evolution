
import argparse
import collections
import csv
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse


SOURCE_EXT = {
    ".py", ".ipynb", ".cpp", ".cc", ".c", ".h",
    ".hpp", ".java", ".js", ".jsx", ".ts", ".tsx",
    ".rs", ".go", ".jl", ".r", ".scala"
}

MODEL_RE = re.compile(
    r"(^|/)(models?|training|trainers?|inference|"
    r"predictors?|networks?|architectures?|pipelines?)"
    r"(/|_|\.|$)|(^|/)(train|predict|infer|model)_[^/]+\.",
    re.I
)

MANIFESTS = {
    "requirements.txt", "pyproject.toml",
    "environment.yml", "environment.yaml",
    "conda.yml", "setup.cfg", "package.json",
    "pipfile"
}

FRAMEWORKS = {
    "torch": "pytorch",
    "pytorch": "pytorch",
    "tensorflow": "tensorflow",
    "tensorflow-cpu": "tensorflow",
    "keras": "keras",
    "scikit-learn": "scikit-learn",
    "sklearn": "scikit-learn",
    "transformers": "transformers",
    "jax": "jax",
    "flax": "flax",
    "xgboost": "xgboost",
    "lightgbm": "lightgbm",
    "catboost": "catboost",
    "pytorch-lightning": "pytorch-lightning",
    "lightning": "pytorch-lightning",
    "spacy": "spacy",
    "opencv-python": "opencv",
    "ultralytics": "ultralytics",
    "mlflow": "mlflow",
    "optuna": "optuna",
    "datasets": "datasets",
    "sentence-transformers": "sentence-transformers"
}


def run_git(repo, *args, check=True):
    p = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace"
    )
    if check and p.returncode:
        raise RuntimeError(p.stderr.strip()[:1000])
    return p.stdout


def save_csv(path, rows, columns):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(
            f, fieldnames=columns, extrasaction="ignore"
        )
        writer.writeheader()
        writer.writerows(rows)


def load_repos(path):
    repos = []
    seen = set()

    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames or "url" not in reader.fieldnames:
            raise ValueError("CSV must contain a url column")

        for row in reader:
            url = row.get("url", "").strip()
            if not url:
                continue

            parsed = urlparse(url)
            parts = parsed.path.strip("/").removesuffix(".git").split("/")

            if (
                parsed.scheme != "https"
                or parsed.hostname not in {"github.com", "www.github.com"}
                or len(parts) != 2
                or not all(re.fullmatch(r"[\w.-]+", x) for x in parts)
            ):
                raise ValueError(f"Invalid GitHub URL: {url}")

            name = "/".join(parts)
            if name.lower() not in seen:
                repos.append((name, f"https://github.com/{name}.git"))
                seen.add(name.lower())

    return repos


def clone_repo(name, url, root):
    target = root / name.replace("/", "__")

    if (target / ".git").exists():
        return target

    if target.exists():
        raise RuntimeError(
            f"Incomplete clone directory: {target}"
        )

    print("  Cloning repository...", flush=True)

    p = subprocess.run(
        [
            "git", "-c", "pack.threads=1",
            "clone", "--quiet",
            "--filter=blob:none",
            "--single-branch",
            "--no-checkout",
            url, str(target)
        ],
        timeout=600
    )

    if p.returncode:
        raise RuntimeError("Git clone failed")

    return target


def get_history(repo):
    # Read commit metadata, without calculating every diff.
    raw = run_git(
        repo, "log", "--first-parent", "--reverse",
        "--format=%H%x09%aI%x09%aE%x09%s"
    )

    history = []

    for line in raw.splitlines():
        parts = line.split("\t", 3)
        if len(parts) == 4:
            sha, date, author, message = parts
            history.append({
                "sha": sha,
                "date": date,
                "month": date[:7],
                "author": author,
                "message": message
            })

    return history


def choose_samples(history, per_month):
    by_month = collections.defaultdict(list)

    for commit in history:
        by_month[commit["month"]].append(commit)

    selected = []
    monthly = []

    for month, commits in sorted(by_month.items()):
        n = len(commits)
        k = min(per_month, n)

        if k == 1:
            indices = [n // 2]
        else:
            indices = [
                round(i * (n - 1) / (k - 1))
                for i in range(k)
            ]

        selected.extend(commits[i] for i in indices)

        monthly.append({
            "month": month,
            "total_commits": n,
            "sampled_commits": k,
            "sampling_fraction": round(k / n, 6)
        })

    return selected, monthly, by_month


def classify_file(path):
    p = path.lower()
    base = Path(p).name

    if base in MANIFESTS or p.endswith(
        (".toml", ".yaml", ".yml", ".lock")
    ):
        return "configuration"

    if p.endswith((".md", ".rst", ".txt", ".adoc")):
        return "documentation"

    if Path(p).suffix not in SOURCE_EXT:
        return "other"

    if MODEL_RE.search(p):
        return "model"

    return "non_model"


def classify_commit(message, paths):
    m = message.lower()

    patterns = [
        ("bug_fix", r"\b(fix|bug|repair|patch|hotfix)\b"),
        ("refactoring", r"\b(refactor|cleanup|restructure|lint)\b"),
        ("testing", r"\b(test|tests|testing|coverage)\b"),
        ("documentation", r"\b(doc|docs|readme|documentation)\b"),
        ("dependency", r"\b(upgrade|bump|dependencies|version)\b"),
        ("feature", r"\b(add|implement|feature|support|introduce)\b")
    ]

    for category, pattern in patterns:
        if re.search(pattern, m):
            return category

    if any(Path(p).name.lower() in MANIFESTS for p in paths):
        return "dependency"

    return "other_uncertain"


def inspect_commit(repo, commit):
    # Only sampled commits receive a detailed diff.
    raw = run_git(
        repo, "show",
        "--first-parent",
        "--root",
        "--format=",
        "--numstat",
        "--no-renames",
        commit["sha"]
    )

    paths = []
    counts = collections.Counter()

    for line in raw.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue

        added, deleted, path = parts
        category = classify_file(path)

        paths.append(path)
        counts[f"{category}_files"] += 1

        a = int(added) if added.isdigit() else 0
        d = int(deleted) if deleted.isdigit() else 0

        counts["lines_added"] += a
        counts["lines_deleted"] += d
        counts[f"{category}_lines_added"] += a
        counts[f"{category}_lines_deleted"] += d

    return {
        **commit,
        "change_type": classify_commit(commit["message"], paths),
        "files_changed": len(paths),
        "model_files_changed": counts["model_files"],
        "non_model_files_changed": counts["non_model_files"],
        "lines_added": counts["lines_added"],
        "lines_deleted": counts["lines_deleted"],
        "model_lines_added": counts["model_lines_added"],
        "model_lines_deleted": counts["model_lines_deleted"],
        "non_model_lines_added": counts["non_model_lines_added"],
        "non_model_lines_deleted": counts["non_model_lines_deleted"],
        "model_and_non_model": int(
            counts["model_files"] > 0
            and counts["non_model_files"] > 0
        )
    }


def normalize_dep(name):
    return re.sub(r"[-_.]+", "-", name.strip().lower())


def parse_manifest(path, content):
    result = {}
    base = Path(path).name.lower()

    if base == "package.json":
        try:
            data = json.loads(content)
            for section in ("dependencies", "devDependencies"):
                for key, value in data.get(section, {}).items():
                    result[normalize_dep(key)] = str(value)
        except (ValueError, AttributeError):
            pass

    elif base == "pyproject.toml":
        try:
            import tomllib
            data = tomllib.loads(content)

            entries = list(
                data.get("project", {}).get("dependencies", []) or []
            )

            for values in data.get(
                "project", {}
            ).get("optional-dependencies", {}).values():
                entries.extend(values)

            for item in entries:
                match = re.match(r"\s*([\w.-]+)\s*(.*)", item)
                if match:
                    result[normalize_dep(match.group(1))] = (
                        match.group(2)
                    )

            poetry = data.get(
                "tool", {}
            ).get("poetry", {}).get("dependencies", {})

            for key, value in poetry.items():
                result[normalize_dep(key)] = str(value)

        except (ValueError, ImportError, TypeError, AttributeError):
            pass

    else:
        # Approximate parsing of requirements / YAML / setup files.
        for line in content.splitlines():
            line = line.strip().lstrip("- ").strip()

            match = re.match(
                r"^([A-Za-z][\w.-]*)(.*)$", line
            )

            if match:
                name = normalize_dep(match.group(1))
                if name in FRAMEWORKS:
                    result[name] = match.group(2).strip()

    return {
        FRAMEWORKS[key]: value
        for key, value in result.items()
        if key in FRAMEWORKS
    }


def dependency_snapshot(repo, sha):
    # Monthly snapshot, not every commit.
    paths = run_git(
        repo, "ls-tree", "-r", "--name-only", sha
    ).splitlines()

    combined = collections.defaultdict(set)

    for path in paths:
        if Path(path).name.lower() not in MANIFESTS:
            continue

        content = run_git(
            repo, "show", f"{sha}:{path}", check=False
        )

        for framework, version in parse_manifest(
            path, content
        ).items():
            combined[framework].add(version)

    return {
        framework: " | ".join(sorted(versions))
        for framework, versions in combined.items()
    }


def analyze_repository(name, url, root, samples_per_month):
    repo = clone_repo(name, url, root)
    history = get_history(repo)

    if not history:
        raise RuntimeError("No commits found")

    print(
        f"  Total commits: {len(history)}",
        flush=True
    )

    sampled, monthly, by_month = choose_samples(
        history, samples_per_month
    )

    print(
        f"  Sampled commits: {len(sampled)}",
        flush=True
    )

    details = []

    for i, commit in enumerate(sampled, 1):
        item = inspect_commit(repo, commit)
        item["repository"] = name
        details.append(item)

        if i % 25 == 0 or i == len(sampled):
            print(
                f"  Detailed analysis: {i}/{len(sampled)}",
                flush=True
            )

    dependency_events = []
    previous = {}

    months = sorted(by_month)

    for i, month in enumerate(months, 1):
        # Last first-parent commit in each month.
        sha = by_month[month][-1]["sha"]
        current = dependency_snapshot(repo, sha)

        for framework in sorted(set(previous) | set(current)):
            old = previous.get(framework)
            new = current.get(framework)

            if old == new:
                continue

            event = (
                "added" if old is None
                else "removed" if new is None
                else "changed"
            )

            dependency_events.append({
                "repository": name,
                "commit": sha,
                "date": by_month[month][-1]["date"],
                "month": month,
                "framework": framework,
                "event": event,
                "old_version": old or "",
                "new_version": new or ""
            })

        previous = current

        if i % 12 == 0 or i == len(months):
            print(
                f"  Dependency snapshots: {i}/{len(months)}",
                flush=True
            )

    for item in monthly:
        item["repository"] = name

    change_counts = collections.Counter(
        item["change_type"] for item in details
    )

    changes = [
        {
            "repository": name,
            "change_type": category,
            "sampled_commits": count
        }
        for category, count in sorted(change_counts.items())
    ]

    model_count = sum(
        x["model_files_changed"] > 0 for x in details
    )
    non_model_count = sum(
        x["non_model_files_changed"] > 0 for x in details
    )
    both_count = sum(
        x["model_and_non_model"] for x in details
    )

    n = len(details)

    summary = {
        "repository": name,
        "url": url.removesuffix(".git"),
        "first_commit": history[0]["date"],
        "last_commit": history[-1]["date"],
        "total_commits": len(history),
        "sampled_commits": n,
        "months": len(months),
        "unique_author_emails": len({
            c["author"].lower() for c in history
        }),
        "sampled_model_commits": model_count,
        "sampled_non_model_commits": non_model_count,
        "sampled_both_commits": both_count,
        "model_commit_share": round(model_count / n, 4),
        "non_model_commit_share": round(non_model_count / n, 4),
        "cochange_commit_share": round(both_count / n, 4),
        "dependency_snapshot_events": len(dependency_events),
        "sampling_method": "monthly_evenly_spaced",
        "samples_per_month": samples_per_month
    }

    return {
        "repository_summary.csv": [summary],
        "commit_details.csv": details,
        "monthly_activity.csv": monthly,
        "change_types.csv": changes,
        "framework_changes.csv": dependency_events
    }


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--input", required=True)
    parser.add_argument(
        "--output-dir", default="ml_results_sampled"
    )
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument(
        "--samples-per-month", type=int, default=3
    )

    args = parser.parse_args()

    if args.samples_per_month < 1:
        parser.error("--samples-per-month must be >= 1")

    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)

    root = output / "clones"
    root.mkdir(exist_ok=True)

    repos = load_repos(args.input)

    if args.limit:
        repos = repos[:args.limit]

    completed_file = output / "completed_repositories.txt"

    completed = set(
        completed_file.read_text(
            encoding="utf-8"
        ).splitlines()
    ) if completed_file.exists() else set()

    for i, (name, url) in enumerate(repos, 1):
        if name in completed:
            print(
                f"[{i}/{len(repos)}] SKIP {name}",
                flush=True
            )
            continue

        print(
            f"[{i}/{len(repos)}] START {name}",
            flush=True
        )

        try:
            result = analyze_repository(
                name, url, root, args.samples_per_month
            )

            for filename, rows in result.items():
                if not rows:
                    continue

                path = output / filename
                exists = path.exists() and path.stat().st_size > 0

                with open(
                    path, "a", newline="",
                    encoding="utf-8" if exists else "utf-8-sig"
                ) as f:
                    writer = csv.DictWriter(
                        f,
                        fieldnames=list(rows[0].keys()),
                        extrasaction="ignore"
                    )

                    if not exists:
                        writer.writeheader()

                    writer.writerows(rows)

            with open(
                completed_file, "a", encoding="utf-8"
            ) as f:
                f.write(name + "\n")

            completed.add(name)

            print(
                f"  SAVED ({len(completed)}/{len(repos)})",
                flush=True
            )

        except (
            RuntimeError,
            OSError,
            subprocess.SubprocessError
        ) as exc:
            print(f"  ERROR: {exc}", flush=True)

            with open(
                output / "errors.csv",
                "a", newline="", encoding="utf-8"
            ) as f:
                writer = csv.writer(f)
                writer.writerow([name, str(exc)])

    notes = output / "methodology_notes.txt"
    notes.write_text(
        "RQ1: Monthly commit counts from complete first-parent "
        "commit metadata.\n"
        "RQ2: Framework changes inferred from monthly dependency "
        "manifest snapshots; intermediate changes may be missed.\n"
        "RQ3/RQ4: Detailed changes from evenly spaced monthly "
        "commit samples, not all commits.\n"
        "Sampling is deterministic but not random. "
        "Commit proportions may not represent project-wide "
        "frequencies without weighting.\n"
        "Model classification is heuristic and requires "
        "manual validation.\n"
        "Dependency parsing is approximate and does not "
        "cover every package format.\n",
        encoding="utf-8"
    )

    print(
        f"Finished: {len(completed)}/{len(repos)} repositories",
        flush=True
    )


if __name__ == "__main__":
    main()
