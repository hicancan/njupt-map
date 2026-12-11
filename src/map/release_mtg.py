"""Resolve the exact public Minetest Game source for a release build."""
from contextlib import contextmanager
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

MTG_URL = 'https://github.com/luanti-org/minetest_game.git'


def _public_git_env(sandbox: Path):
    # Rebuild, do not filter, the environment: Actions' repository extraheader,
    # GIT_CONFIG_*, GH tokens, credential helpers, traces and askpass must not
    # reach the public fetch. CWD, HOME and repository are temporary as well.
    env = {name: os.environ[name] for name in
           ('PATH', 'SystemRoot', 'WINDIR', 'TEMP', 'TMP', 'TMPDIR', 'SSL_CERT_FILE', 'SSL_CERT_DIR',
            'NO_PROXY', 'no_proxy') if name in os.environ}
    for name in ('HTTPS_PROXY', 'https_proxy', 'HTTP_PROXY', 'http_proxy', 'ALL_PROXY', 'all_proxy'):
        value = os.environ.get(name, '')
        try:
            url = urlsplit(value)
            if (not any(char.isspace() or ord(char) < 32 for char in value)
                    and url.scheme in ('http', 'https') and url.hostname and url.username is None
                    and url.password is None and url.path in ('', '/') and not url.query and not url.fragment):
                env[name] = value
        except ValueError:
            pass
    env.update(HOME=str(sandbox), USERPROFILE=str(sandbox), XDG_CONFIG_HOME=str(sandbox),
               GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_SYSTEM=os.devnull, GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0')
    return env


@contextmanager
def release_mtg(root: Path):
    """Use an offline checkout if supplied; otherwise fetch the pinned public commit."""
    if override := os.environ.get('MTG'):
        # Relative to the invoking editor/shell, not the build subprocess CWD.
        yield Path(override).resolve()
        return
    pin = (root / 'world' / 'minetest-game.rev').read_text(encoding='ascii').strip()
    if not re.fullmatch(r'[0-9a-f]{40}', pin):
        raise ValueError('world/minetest-game.rev must contain a full lowercase Git SHA-1')
    with TemporaryDirectory(prefix='njupt-mtg-') as tmp:
        sandbox = Path(tmp)
        source = sandbox / 'source.git'
        env = _public_git_env(sandbox)
        options = ['-c', 'protocol.allow=never', '-c', 'protocol.https.allow=always',
                   '-c', 'http.followRedirects=false', '-c', 'http.sslVerify=true',
                   '-c', 'credential.helper=', '-c', 'credential.interactive=false',
                   '-c', f'core.hooksPath={os.devnull}']

        def git(*args, cwd=sandbox, **kwargs):
            return subprocess.run(['git', *options, *args], cwd=cwd, env=env, check=True, timeout=180, **kwargs)

        try:
            git('init', '--bare', '--quiet', '--object-format=sha1', '--template=', str(source))
            git('fetch', '--quiet', '--depth=1', '--no-tags', '--no-recurse-submodules', MTG_URL, pin, cwd=source)
            saved = git('rev-parse', '--verify', 'FETCH_HEAD^{commit}', cwd=source, capture_output=True,
                        text=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise RuntimeError('could not fetch the pinned public Minetest Game; '
                               'set MTG to a local checkout containing the pinned commit') from exc
        if saved != pin:
            raise ValueError(f'public Minetest Game resolved to {saved!r}, expected {pin}')
        yield source
