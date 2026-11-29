"""Read packaged UI assets; keep classic-script execution and cascade order explicit."""
from importlib.resources import files
import json

from towr.adapters._local_ui_inventory import _talent_metadata


_PACKAGE = 'towr.adapters.ui_assets'
_STYLE_FILES = ('theme.css', 'base.css', 'visual.css', 'inventory.css',
    'progress.css', 'tooltip.css', 'character-files.css')
_SCRIPT_FILES = ('base.js', 'planning.js', 'tooltip.js', 'character-files.js',
    'visual.js', 'inventory.js', 'progress.js', 'theme.js')
# A single classic script preserves the old execution boundary: even a fast
# initial /api/request response cannot run before every dependency is defined.
UI_ASSET_PATHS = ('/assets/theme-init.js', '/assets/ui.css', '/assets/ui.js')


def read_ui_asset(path: str) -> tuple[bytes, str] | None:
    """Return bytes and media type for an exact public asset route, or None."""
    if path not in UI_ASSET_PATHS:
        return None
    resource = files(_PACKAGE)
    if path == '/assets/theme-init.js':
        return resource.joinpath('theme-init.js').read_bytes(), 'text/javascript; charset=utf-8'
    if path == '/assets/ui.css':
        source = '\n' + ''.join(resource.joinpath(name).read_text(encoding='utf-8')
            for name in _STYLE_FILES) + '\n'
        return source.encode('utf-8'), 'text/css; charset=utf-8'
    if path == '/assets/ui.js':
        sources = []
        for name in _SCRIPT_FILES:
            source = resource.joinpath(name).read_text(encoding='utf-8')
            if name == 'inventory.js':
                source = source.replace('__TALENT_METADATA__', json.dumps(
                    _talent_metadata(), ensure_ascii=False, separators=(',', ':')))
            sources.append(source)
        return '\n'.join(sources).encode('utf-8'), 'text/javascript; charset=utf-8'
    return None


def read_default_request() -> bytes:
    """The shipped default is independent of the repository and working directory."""
    return files(_PACKAGE).joinpath('default-request.json').read_bytes()


PAGE = files(_PACKAGE).joinpath('index.html').read_text(encoding='utf-8')
