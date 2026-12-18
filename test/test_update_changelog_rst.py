#!/usr/bin/env python3

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from catkin_pkg.changelog import get_changelog_from_path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import update_changelog_rst as ucr  # noqa: E402

REPO_URL = 'https://github.com/samuelba/rqt_multiplot_plugin'
SHA_A = 'a' * 40
SHA_B = 'b' * 40

CHANGELOG = """\
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
Changelog for package rqt_multiplot
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

0.1.0 (2026-10-15)
------------------
* Migrate to ROS 2
* Contributors: Samuel Bachmann

0.0.12 (2021-01-13)
-------------------
* Older entry
"""


def commit_link(sha):
    return f'([{sha[:7]}]({REPO_URL}/commit/{sha}))'


def notes(*lines, version='0.2.0', date='2026-12-17'):
    return '\n'.join([
        ':robot: I have created a release *beep* *boop*',
        '---',
        '',
        '',
        f'## [{version}]({REPO_URL}/compare/0.1.0...{version}) ({date})',
        '',
        *lines,
        '',
        '---',
        'This PR was generated with [Release Please](https://example.com).',
    ])


class ParseNotesTest(unittest.TestCase):
    def test_reads_version_date_items_and_shas(self):
        release = ucr.parse_notes(notes(
            '### Features', '',
            f'* log scale (@samuelba) {commit_link(SHA_A)}', '',
            '### Bug Fixes', '',
            f'* bag import {commit_link(SHA_B)}',
        ))

        self.assertEqual((release.version, release.date), ('0.2.0', '2026-12-17'))
        self.assertEqual(release.items, ['log scale', 'bag import'])
        self.assertEqual(release.shas, [SHA_A, SHA_B])

    def test_reads_heading_without_compare_link(self):
        release = ucr.parse_notes('## 0.2.0 (2026-12-17)\n\n* first\n')

        self.assertEqual(release.version, '0.2.0')
        self.assertEqual(release.items, ['first'])

    def test_marks_breaking_changes_and_joins_wrapped_lines(self):
        release = ucr.parse_notes(notes(
            '### ⚠ BREAKING CHANGES', '',
            '* drop Jazzy', '  and Qt 5', '',
            '### Features', '',
            f'* Qt 6 only {commit_link(SHA_A)}',
        ))

        self.assertEqual(release.items, ['Breaking: drop Jazzy and Qt 5', 'Qt 6 only'])

    def test_keeps_scope_and_issue_number(self):
        release = ucr.parse_notes(notes(
            f'* **ui:** fix legend ([#97]({REPO_URL}/issues/97)) (@a-b[bot]) {commit_link(SHA_A)}',
        ))

        self.assertEqual(release.items, ['ui: fix legend (#97)'])

    def test_drops_linked_author(self):
        release = ucr.parse_notes(notes(
            f'* log scale ([@samuelba](https://github.com/samuelba)) (@samuelba) {commit_link(SHA_A)}',
        ))

        self.assertEqual(release.items, ['log scale'])

    def test_rejects_notes_without_release_heading(self):
        with self.assertRaises(ValueError):
            ucr.parse_notes('nothing to see here')

    def test_rejects_release_without_entries(self):
        with self.assertRaises(ValueError):
            ucr.parse_notes(notes())


class UpdateChangelogTest(unittest.TestCase):
    def parse(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'CHANGELOG.rst'
            path.write_text(text, encoding='utf-8')
            parsed = get_changelog_from_path(str(path))
            return [
                (version, [line for item in changes for line in str(item).splitlines()])
                for version, _, changes in parsed.foreach_version(reverse=True)
            ]

    def update(self, changelog, *lines, **kwargs):
        release = ucr.parse_notes(notes(*lines, **kwargs))
        return ucr.update_changelog(changelog, release, ['Samuel Bachmann', 'Jane Doe'])

    def test_bloom_reads_new_release_first_and_keeps_old_ones(self):
        entries = self.parse(self.update(CHANGELOG, '* log scale'))

        self.assertEqual([version for version, _ in entries], ['0.2.0', '0.1.0', '0.0.12'])
        self.assertEqual(entries[0][1], ['* log scale', '* Contributors: Samuel Bachmann, Jane Doe'])
        self.assertEqual(entries[1:], self.parse(CHANGELOG))

    def test_escapes_rst_markup(self):
        entries = self.parse(self.update(CHANGELOG, r'* read `a_b` from trailing_ and 2*3 |x| C:\tmp'))

        self.assertEqual(entries[0][1][0], r'* read ``a_b`` from trailing_ and 2*3 |x| C:\tmp')

    def test_running_twice_changes_nothing(self):
        once = self.update(CHANGELOG, '* log scale')

        self.assertEqual(self.update(once, '* log scale'), once)

    def test_replaces_entry_of_same_version(self):
        once = self.update(CHANGELOG, '* log scale')

        entries = self.parse(self.update(once, '* log scale', '* filters', date='2026-12-18'))

        self.assertEqual([version for version, _ in entries], ['0.2.0', '0.1.0', '0.0.12'])
        self.assertEqual(entries[0][1][:2], ['* log scale', '* filters'])

    def test_rejects_changelog_without_releases(self):
        with self.assertRaises(ValueError):
            self.update('no releases\n', '* log scale')


class MainTest(unittest.TestCase):
    def test_lists_commit_authors_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            def git(*args):
                return subprocess.run(
                    ['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.com',
                     '-c', 'commit.gpgsign=false', *args],
                    cwd=root, check=True, capture_output=True, text=True).stdout.strip()

            git('init', '-q')
            shas = []
            for author in ('Jane Doe', 'Samuel Bachmann', 'Jane Doe'):
                git('commit', '-q', '--allow-empty', '-m', 'x', '--author', f'{author} <a@example.com>')
                shas.append(git('rev-parse', 'HEAD'))
            changelog = root / 'CHANGELOG.rst'
            changelog.write_text(CHANGELOG, encoding='utf-8')
            body = root / 'body.md'
            body.write_text(notes(*(f'* change {i} {commit_link(sha)}' for i, sha in enumerate(shas))))

            ucr.main([str(body), str(changelog)])

            self.assertIn('* change 2\n* Contributors: Jane Doe, Samuel Bachmann\n\n0.1.0',
                          changelog.read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
