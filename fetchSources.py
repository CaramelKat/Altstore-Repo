from subprocess import check_output, CalledProcessError, STDOUT
from json import loads, load, dump
from pathlib import Path

from dataclasses import dataclass, fields

@dataclass
class ReleaseInfo:
    createdAt: str
    isDraft: bool
    isLatest: bool
    isPrerelease: bool
    name: str
    publishedAt: str
    tagName: str

    @classmethod
    def from_dict(cls, data):
        return cls(
            *[data.get(fld.name)
              for fld in fields(ReleaseInfo)]
        )

@dataclass
class Asset:
    apiUrl: str
    contentType: str
    createdAt: str
    digest: str
    downloadCount: int
    id: str
    label: str
    name: str
    size: int
    state: str
    updatedAt: str
    url: str

    @classmethod
    def from_dict(cls, data):
        return cls(
            *[data.get(fld.name)
              for fld in fields(Asset)]
        )

# =============== GH CLI Interactions ===============

def system_call(command: str):
    try:
        output = check_output(command.split(" "), stderr=STDOUT).decode()
        success = True
    except CalledProcessError as e:
        output = e.output.decode()
        success = False
    return output, success

def system_call_json(command: str):
    output, success = system_call(command)

    if success:
        try:
            return loads(output)
        except:
            print(f'Failed to parse json for "{command}"!')
    else:
        print(f'Command  "{command}" failed!')
        print(output)
        return {}

def fetch_releases_list(repo_name):
    output = system_call_json(f'gh release list -R {repo_name} --json createdAt,isDraft,isLatest,isPrerelease,name,publishedAt,tagName')
    if not isinstance(output, list):
        print('Release output is not valid!')
        return []

    return [ReleaseInfo.from_dict(x) for x in output]

def fetch_release_info(repo_name, release_tag) -> tuple[list[Asset], str]:
    output = system_call_json(f'gh release view {release_tag} -R {repo_name} --json assets,body')
    if not isinstance(output, dict) or 'assets' not in output or 'body' not in output:
        print('Release output is not valid!')
        return [], ''

    assets: list[dict] | None = output['assets']
    if not isinstance(assets, list):
        print('Assets output is not valid!')
        return [], ''

    return [Asset.from_dict(x) for x in assets], output['body']

def find_ipa(assets: list[Asset]):
    for asset in assets:
        if asset.url.endswith('.ipa'):
            return asset
    return None

# =============== Release Building ===============

def build_app_version(release: ReleaseInfo, asset: Asset, body: str):
    return {
        'version': release.tagName.lstrip('v'),
        'date': release.createdAt,
        'localizedDescription': body,
        "minOSVersion": "16.0",
        'downloadURL': asset.url,
        'size': asset.size
    }

def load_config_file(name: str) -> dict | None:
    try:
        with open(name) as f:
            return load(f)
    except Exception as e:
        print('Failed to load config file!', e)
        return None

# Load the config files in the repo
apps = load_config_file('apps.json')
repo = load_config_file('repo.json')

if not apps or not repo:
    exit(-1)

apps_list = []

# Iter over each app we want to include in the repo
for repo_name, config in apps.items():
    versions = []
    # Fetch all releases with an ipa file included
    for release in fetch_releases_list(repo_name):
        assets, body = fetch_release_info(repo_name, release.tagName)
        ipa = find_ipa(assets)
        if not ipa:
            continue

        release_json = build_app_version(release, ipa, body)
        versions.append(release_json)
    config['versions'] = versions
    apps_list.append(config)

repo['apps'] = apps_list

Path("output").mkdir(exist_ok=True)
with open('output/index.html', 'w') as f:
    dump(repo, f, indent=2)