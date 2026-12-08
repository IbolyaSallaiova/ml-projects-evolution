import argparse
import csv
import os
import re
import sys
import time
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse, parse_qs

import requests

API = "https://api.github.com"
SEARCHES = [
    '"machine learning" in:name,description,readme',
    '"deep learning" in:name,description,readme',
    '"computer vision" in:name,description,readme',
    '"natural language processing" in:name,description,readme',
    '"speech recognition" in:name,description,readme',
    '"image classification" in:name,description,readme',
    '"object detection" in:name,description,readme',
    '"recommendation system" in:name,description,readme',
    '"generative ai" in:name,description,readme',
    '"reinforcement learning" in:name,description,readme',
    '"pytorch" in:name,description,readme',
    '"tensorflow" in:name,description,readme',
    '"scikit-learn" in:name,description,readme',
    '"transformers" in:name,description,readme',
    '"mlops" in:name,description,readme',
]
ML_PATTERN = re.compile(r'machine[ -]?learning|deep[ -]?learning|neural[ -]?network|computer[ -]?vision|natural[ -]?language|\bnlp\b|speech[ -]?recognition|pytorch|tensorflow|scikit[ -]?learn|\bkeras\b|\bxgboost\b|\btransformers\b|reinforcement[ -]?learning|generative[ -]?ai|object[ -]?detection|recommendation|\bmlops\b|\bllm\b|hugging[ -]?face', re.I)
SOURCE_EXTS = ('.py', '.ipynb', '.cpp', '.cc', '.c', '.h', '.hpp', '.java', '.js', '.ts', '.tsx', '.rs', '.go', '.jl', '.r', '.scala')
DEP_NAMES = {'requirements.txt','pyproject.toml','setup.py','setup.cfg','pipfile','pipfile.lock','poetry.lock','environment.yml','environment.yaml','conda.yml','package.json','package-lock.json','yarn.lock','pnpm-lock.yaml','cargo.toml','cargo.lock','pom.xml','build.gradle','build.gradle.kts','go.mod','project.toml','renv.lock','uv.lock'}
MODEL_PATTERN = re.compile(r'(^|/)(models?|training|trainers?|inference|predictors?|networks?|architectures?|pipelines?)(/|_|\.|$)|(^|/)(train|predict|infer|model)_[^/]+\.(py|cpp|java|ipynb)$', re.I)
EXCLUDED_DIRS = ('vendor/','node_modules/','dist/','build/','docs/','documentation/','.github/','third_party/','third-party/','external/','site-packages/')

class GitHub:
    def __init__(self, token, delay):
        self.s = requests.Session()
        self.s.headers.update({'Accept':'application/vnd.github+json','User-Agent':'academic-ml-repository-screening','X-GitHub-Api-Version':'2022-11-28'})
        if token:
            self.s.headers['Authorization'] = f'Bearer {token}'
        self.delay = delay
    def get(self, path, params=None):
        url = path if path.startswith('https://') else API + path
        for attempt in range(5):
            try:
                r = self.s.get(url, params=params, timeout=30)
            except requests.RequestException as exc:
                if attempt == 4: raise RuntimeError(str(exc)) from exc
                time.sleep(2 ** attempt); continue
            if r.status_code == 200:
                time.sleep(self.delay)
                return r.json(), r.headers
            if r.status_code in (403,429):
                reset = r.headers.get('X-RateLimit-Reset')
                remaining = r.headers.get('X-RateLimit-Remaining')
                if remaining == '0' and reset:
                    wait = max(1, int(reset) - int(time.time()) + 2)
                else:
                    wait = min(60, 2 ** (attempt + 2))
                if wait > 120:
                    raise RuntimeError(f'GitHub API rate limit reached; retry after {wait}s. Set GITHUB_TOKEN. URL: {url}')
                print(f'Rate limit/403: waiting {wait}s', file=sys.stderr)
                time.sleep(wait); continue
            if r.status_code in (404,409,422):
                return None, r.headers
            if 500 <= r.status_code < 600 and attempt < 4:
                time.sleep(2 ** attempt); continue
            raise RuntimeError(f'GitHub API {r.status_code}: {r.text[:180]}')
        raise RuntimeError('API retries exhausted')

def commit_count(api, full_name, branch):
    """Get branch history length using pagination Link:last, not repository size."""
    data, headers = api.get(f'/repos/{full_name}/commits', {'sha':branch,'per_page':1,'page':1})
    if not data: return 0
    link = headers.get('Link','')
    match = re.search(r'<([^>]+)>; rel="last"', link)
    if match:
        return int(parse_qs(urlparse(match.group(1)).query).get('page',['1'])[0])
    return len(data)

def inspect(api, repo, args, cutoff, min_created):
    if repo.get('fork') or repo.get('archived') or repo.get('disabled'):
        return None
    if repo.get('size',0) == 0 or not repo.get('default_branch'):
        return None
    created = datetime.fromisoformat(repo['created_at'].replace('Z','+00:00'))
    if created > min_created: return None
    if args.min_stars and repo.get('stargazers_count',0) < args.min_stars: return None
    full = repo['full_name']
    # Commit date is checked on default branch, not 'pushed_at' (which can reflect tags).
    commits, _ = api.get(f'/repos/{full}/commits', {'sha':repo['default_branch'],'per_page':1})
    if not commits: return None
    last_commit = commits[0]['commit']['committer']['date']
    last_date = datetime.fromisoformat(last_commit.replace('Z','+00:00'))
    if last_date < cutoff: return None
    count = commit_count(api, full, repo['default_branch'])
    if count < args.min_commits: return None
    tree, _ = api.get(f'/repos/{full}/git/trees/{repo["default_branch"]}', {'recursive':'1'})
    if not tree or tree.get('truncated'):
        # Do not misclassify truncated repository trees as complete.
        return None
    paths = [x['path'] for x in tree.get('tree',[]) if x.get('type') == 'blob']
    src = [p for p in paths if p.lower().endswith(SOURCE_EXTS) and not p.lower().startswith(EXCLUDED_DIRS)]
    deps = [p for p in paths if p.lower().split('/')[-1] in DEP_NAMES]
    if len(src) < args.min_source_files or (args.require_dependencies and not deps): return None
    description = ' '.join([repo.get('name') or '',repo.get('description') or '', ' '.join(repo.get('topics') or [])])
    relevant = bool(ML_PATTERN.search(description))
    if not relevant:
        # Additional file-name evidence; still a heuristic, not a verified ML project.
        relevant = any(ML_PATTERN.search(p.replace('_',' ')) for p in paths[:10000])
    if not relevant: return None
    models = [p for p in src if MODEL_PATTERN.search(p)]
    return {
        'repository':full,'url':repo['html_url'],'description':repo.get('description') or '',
        'created_at':repo['created_at'],'last_default_branch_commit':last_commit,
        'commits_default_branch':count,'stars':repo.get('stargazers_count',0),
        'primary_language':repo.get('language') or '', 'source_files':len(src),
        'dependency_files':'; '.join(deps[:20]),'possible_model_files':len(models),
        'model_file_examples':'; '.join(models[:12]),
        'eligible_evolution':'yes','eligible_dependency':'yes' if deps else 'needs_review',
        'eligible_model_comparison':'needs_manual_review' if models else 'uncertain',
        'manual_review_status':'pending',
    }

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--target',type=int,default=100)
    p.add_argument('--output',default='github_ml_projects.csv')
    p.add_argument('--min-commits',type=int,default=100)
    p.add_argument('--min-age-months',type=int,default=6)
    p.add_argument('--active-within-months',type=int,default=12)
    p.add_argument('--min-source-files',type=int,default=3)
    p.add_argument('--min-stars',type=int,default=0)
    p.add_argument('--require-dependencies',action='store_true',help='Require a dependency/build manifest for every accepted repository')
    p.add_argument('--pages-per-query',type=int,default=5)
    p.add_argument('--delay',type=float,default=0.12)
    args = p.parse_args()
    if args.target < 1 or args.pages_per_query < 1 or args.pages_per_query > 10: p.error('target must be positive and pages-per-query between 1 and 10')
    api = GitHub(os.getenv('GITHUB_TOKEN'),args.delay)
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=round(args.active_within_months*30.44))
    min_created = now - timedelta(days=round(args.min_age_months*30.44))
    seen, selected = set(), []
    try:
        for query in SEARCHES:
            if len(selected) >= args.target: break
            print(f'Searching: {query}',flush=True)
            for page in range(1,args.pages_per_query+1):
                results, _ = api.get('/search/repositories',{'q':query+' fork:false archived:false','sort':'stars','order':'desc','per_page':100,'page':page})
                if not results or not results.get('items'): break
                for repo in results['items']:
                    if len(selected) >= args.target: break
                    full = repo['full_name']
                    if full in seen: continue
                    seen.add(full)
                    try:
                        row = inspect(api,repo,args,cutoff,min_created)
                    except RuntimeError as exc:
                        print(f'Skipping {full}: {exc}',file=sys.stderr)
                        continue
                    if row:
                        selected.append(row)
                        print(f'  [{len(selected)}/{args.target}] {full} ({row["commits_default_branch"]} commits)',flush=True)
                if len(selected) >= args.target or len(results['items']) < 100: break
    except (RuntimeError, KeyboardInterrupt) as exc:
        print(f'Search interrupted: {exc}; saving partial results.',file=sys.stderr)
    columns = ['repository','url','description','created_at','last_default_branch_commit','commits_default_branch','stars','primary_language','source_files','dependency_files','possible_model_files','model_file_examples','eligible_evolution','eligible_dependency','eligible_model_comparison','manual_review_status']
    with open(args.output,'w',newline='',encoding='utf-8-sig') as f:
        writer=csv.DictWriter(f,fieldnames=columns); writer.writeheader(); writer.writerows(selected)
    print(f'\nSaved {len(selected)} repositories to {args.output}. Examined {len(seen)} distinct candidates.')
    if len(selected) < args.target:
        print('Fewer than target passed. Increase --pages-per-query, relax criteria, or retry with GITHUB_TOKEN.')
    print('IMPORTANT: Candidate screening is heuristic. Verify project purpose, Git history, model code, and exclusions manually.')

if __name__ == '__main__': main()
