"""Application version and release identity without Git or network access."""
import json
from importlib import metadata, resources
from pathlib import Path
import tomllib

def bundled_build_info():
    """goco/_build_info.json of a release, or None when it is missing or not valid."""
    try:
        resource = resources.files('goco').joinpath('_build_info.json')
        value = json.loads(resource.read_text(encoding='utf-8'))
    except (OSError, ValueError, TypeError):
        return None
    if (isinstance(value, dict) and isinstance(value.get('version'), str)
            and isinstance(value.get('build_id'), str)):
        return value
    return None

def development_version():
    project = Path(__file__).resolve().parents[2] / 'pyproject.toml'
    try:
        version = tomllib.loads(project.read_text(encoding='utf-8'))['project']['version']
        if isinstance(version, str):
            return version
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        return metadata.version('goco-autoinvoices')
    except metadata.PackageNotFoundError:
        return 'development'

def build_info():
    return bundled_build_info() or dict(version=development_version(), build_id='development')

def version_label():
    info = build_info()
    return f'goco invoice {info["version"]} (Build {info["build_id"]})'
