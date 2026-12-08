import os
import requests
import pandas as pd
import time
from datetime import datetime, timezone
from getpass import getpass

TOKEN = os.getenv("GITHUB_TOKEN") or getpass("GitHub token: ")

repos = pd.read_csv("../data/github_ml_projects.csv")

session = requests.Session()
session.headers.update({
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json"
})

results = []
errors = []

for i, repo in enumerate(repos["repository"], 1):
    print(f"[{i}/{len(repos)}] {repo}")

    try:
        response = session.get(
            f"https://api.github.com/repos/{repo}",
            timeout=60
        )
        response.raise_for_status()
        data = response.json()

        languages = session.get(
            data["languages_url"],
            timeout=60
        )
        languages.raise_for_status()
        languages = languages.json()

        results.append({
            "repository": repo,
            "current_name": data["full_name"],
            "primary_language": data["language"],
            "all_languages": ", ".join(languages.keys()),
            "language_count": len(languages),
            "stars": data["stargazers_count"],
            "forks": data["forks_count"],
            "created_at": data["created_at"],
            "last_push": data["pushed_at"],
            "size_kb": data["size"],
            "archived": data["archived"],
            "license": (data.get("license") or {}).get("spdx_id"),
            "topics": ", ".join(data["topics"]),
            "description": data["description"],
            "collected_at": datetime.now(timezone.utc).isoformat()
        })

    except requests.RequestException as e:
        errors.append({
            "repository": repo,
            "error": str(e)
        })

    time.sleep(0.3)

df = pd.DataFrame(results)
df.to_csv("repository_metadata.csv", index=False)

pd.DataFrame(
    errors, columns=["repository", "error"]
).to_csv("../metadata_errors.csv", index=False)

print("\nSuccessfully processed:", len(df))
print("Errors:", len(errors))

if not df.empty:
    print("\nPrimary languages:")
    print(df["primary_language"].value_counts())

    print("\nLicenses:")
    print(df["license"].value_counts())

    print("\nStars:")
    print(df["stars"].describe())

    print("\nForks:")
    print(df["forks"].describe())

    print("\nArchived repositories:")
    print(df["archived"].value_counts())

    print("\nMost popular repositories:")
    print(df.nlargest(10, "stars")[
        ["repository", "stars", "primary_language"]
    ].to_string(index=False))