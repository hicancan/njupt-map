"""Exercise public-source selection without relying on the network in unit tests."""
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.map.release_mtg import MTG_URL, release_mtg


class ReleaseMinetestGameTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.pin = self.root / 'world' / 'minetest-game.rev'
        self.pin.parent.mkdir()
        self.pin.write_text('a' * 40 + '\n', encoding='ascii')

    def test_offline_override_never_runs_git_provider(self):
        with patch.dict(os.environ, {'MTG': str(self.root)}), patch('subprocess.run') as git:
            with release_mtg(self.root) as source:
                self.assertEqual(source, self.root.resolve())
        git.assert_not_called()

    def test_invalid_pin_fails_before_git(self):
        self.pin.write_text('--upload-pack=untrusted', encoding='ascii')
        with patch.dict(os.environ, {'MTG': ''}), patch('subprocess.run') as git:
            with self.assertRaisesRegex(ValueError, 'full lowercase Git SHA-1'), release_mtg(self.root):
                self.fail('untrusted source was made available')
        git.assert_not_called()

    def test_public_provider_fetches_only_the_verified_commit_and_uses_isolated_configuration(self):
        checkout = self.root / 'upstream'
        git = subprocess.run
        fixture_env = os.environ.copy()
        for key in list(fixture_env):
            if key.startswith('GIT_'):
                fixture_env.pop(key)
        fixture_env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
        git(['git', 'init', '--quiet', '--object-format=sha1', '--template=', str(checkout)],
            check=True, env=fixture_env)
        (checkout / 'fixture.txt').write_text('exact pinned source\n', encoding='ascii')
        git(['git', 'add', 'fixture.txt'], cwd=checkout, check=True, env=fixture_env)
        git(['git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.org', 'commit',
             '--quiet', '-m', 'fixture source'], cwd=checkout, check=True, env=fixture_env)
        pin = git(['git', 'rev-parse', 'HEAD'], cwd=checkout, check=True, text=True, capture_output=True,
                  env=fixture_env).stdout.strip()
        self.pin.write_text(pin + '\n', encoding='ascii')

        calls = []

        def fixture_transport(argv, **kwargs):
            calls.append(argv)
            env = kwargs['env']
            self.assertNotIn('GH_TOKEN', env)
            self.assertNotIn('GITHUB_TOKEN', env)
            self.assertNotIn('GIT_TRACE', env)
            self.assertNotIn('GIT_TRACE_CURL', env)
            self.assertNotIn('GIT_ASKPASS', env)
            self.assertNotIn('GIT_CONFIG_COUNT', env)
            self.assertNotIn('GIT_CONFIG_KEY_0', env)
            self.assertNotIn('GIT_CONFIG_VALUE_0', env)
            self.assertNotIn('HTTP_PROXY', env)
            self.assertNotIn('http_proxy', env)
            self.assertEqual(env['HTTPS_PROXY'], 'http://proxy.example.org:8080')
            self.assertEqual(env['GIT_CONFIG_GLOBAL'], os.devnull)
            self.assertEqual(env['GIT_CONFIG_NOSYSTEM'], '1')
            self.assertEqual(env['GIT_TERMINAL_PROMPT'], '0')
            self.assertNotEqual(Path(env['HOME']), self.root)
            self.assertFalse(kwargs['cwd'].is_relative_to(self.root))
            for setting in ('protocol.allow=never', 'protocol.https.allow=always', 'http.followRedirects=false',
                            'http.sslVerify=true', 'credential.helper=', f'core.hooksPath={os.devnull}'):
                self.assertIn(setting, argv)
            if 'fetch' in argv:
                self.assertEqual(argv[-2:], [MTG_URL, pin])
                self.assertIn('--no-recurse-submodules', argv)
                # Only the mandated HTTPS transport is stubbed. Git still
                # fetches, resolves and verifies an actual object database.
                argv = [argv[0], '-c', 'protocol.file.allow=always', *argv[1:-2], str(checkout), pin]
            return git(argv, **kwargs)

        with patch.dict(os.environ, {
            'MTG': '', 'HOME': str(self.root), 'GH_TOKEN': 'fixture', 'GITHUB_TOKEN': 'fixture',
            'GIT_TRACE': '1', 'GIT_TRACE_CURL': '1', 'GIT_ASKPASS': 'unused',
            'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'http.extraHeader', 'GIT_CONFIG_VALUE_0': 'fixture',
            'HTTP_PROXY': 'http://user:password@proxy.example.org:8080',
            'http_proxy': 'http://user@proxy.example.org:8080', 'HTTPS_PROXY': 'http://proxy.example.org:8080',
        }), patch('subprocess.run', side_effect=fixture_transport):
            with release_mtg(self.root) as source:
                self.assertTrue(source.is_dir())
                raw = git(['git', 'show', f'{pin}:fixture.txt'], cwd=source, check=True, capture_output=True,
                          env=fixture_env).stdout
                self.assertEqual(raw, b'exact pinned source\n')
            self.assertFalse(source.parent.exists())
        self.assertEqual(len(calls), 3)

    def test_wrong_pin_is_rejected_and_temp_checkout_removed(self):
        wrong = subprocess.CompletedProcess([], 0, stdout='b' * 40 + '\n')
        with patch.dict(os.environ, {'MTG': ''}), patch('subprocess.run', side_effect=[None, None, wrong]) as git:
            with self.assertRaisesRegex(ValueError, 'expected ' + 'a' * 40), release_mtg(self.root):
                self.fail('incorrect minetest source was made available')
        self.assertFalse(git.call_args_list[0].kwargs['cwd'].exists())

    def test_git_failure_points_to_offline_override_and_removes_temp_checkout(self):
        fail = subprocess.CalledProcessError(128, 'git fetch')
        with patch.dict(os.environ, {'MTG': ''}), patch('subprocess.run', side_effect=[None, fail]) as git:
            with self.assertRaisesRegex(RuntimeError, 'set MTG to a local checkout'), release_mtg(self.root):
                self.fail('unfetched source was made available')
        self.assertFalse(git.call_args_list[0].kwargs['cwd'].exists())
