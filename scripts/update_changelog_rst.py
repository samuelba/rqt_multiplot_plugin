#!/usr/bin/env python3
"""Write the notes of a release-please pull request to CHANGELOG.rst.

bloom reads CHANGELOG.rst only, and release-please writes Markdown only.
"""

import argparse
import re
import subprocess
from pathlib import Path
from typing import NamedTuple

NOTES_HEADING = re.compile(
    r'^## (?:\[(?P<linked>\d+\.\d+\.\d+)\]\([^)]*\)|(?P<plain>\d+\.\d+\.\d+)) '
    r'\((?P<date>\d{4}-\d{2}-\d{2})\)\s*$', re.MULTILINE)
RELEASE_TITLE = re.compile(r'^(\d+\.\d+\.\d+) \(\d{4}-\d{2}-\d{2}\)\n-+$', re.MULTILINE)
COMMIT_LINK = re.compile(r'\s*\(\[[0-9a-f]{7,40}\]\([^)]*/commit/([0-9a-f]{7,40})\)\)')
AUTHOR_LOGIN = re.compile(r'\s*\((?:@[\w-]+(?:\[bot\])?|\[@[^()]+\]\([^)]*\))\)')
LINK = re.compile(r'\[([^\]]+)\]\([^)]+\)')
CODE = re.compile(r'(`[^`]+`)')


class Release(NamedTuple):
    version: str
    date: str
    items: list
    shas: list


def parse_notes(text):
    heading = NOTES_HEADING.search(text)
    if not heading:
        raise ValueError('the notes have no release heading')
    items = []
    prefix = ''
    for line in text[heading.end():].splitlines():
        if line.startswith('---'):
            break
        if line.startswith('#'):
            prefix = 'Breaking: ' if 'BREAKING CHANGES' in line else ''
        elif line.startswith('* '):
            items.append(prefix + line[2:].strip())
        elif line.strip() and items:
            items[-1] += ' ' + line.strip()
    if not items:
        raise ValueError('the release has no entries')
    return Release(
        version=heading['linked'] or heading['plain'],
        date=heading['date'],
        items=[plain_text(item) for item in items],
        shas=[sha for item in items for sha in COMMIT_LINK.findall(item)],
    )


def plain_text(markdown):
    text = AUTHOR_LOGIN.sub('', COMMIT_LINK.sub('', markdown))
    return LINK.sub(r'\1', text).replace('**', '')


def to_rst(text):
    return ''.join(
        f'`{part}`' if CODE.fullmatch(part) else re.sub(r'([\\`*_|])', r'\\\1', part)
        for part in CODE.split(text))


def update_changelog(changelog, release, contributors):
    titles = list(RELEASE_TITLE.finditer(changelog))
    if not titles:
        raise ValueError('the changelog has no releases')
    start = end = titles[0].start()
    if titles[0][1] == release.version:
        end = titles[1].start() if len(titles) > 1 else len(changelog)

    title = f'{release.version} ({release.date})'
    lines = [title, '-' * len(title), *(f'* {to_rst(item)}' for item in release.items)]
    if contributors:
        lines.append(f'* Contributors: {", ".join(contributors)}')
    return changelog[:start] + '\n'.join(lines) + '\n\n' + changelog[end:]


def commit_authors(shas, repo):
    if not shas:
        return []
    output = subprocess.run(
        ['git', 'show', '-s', '--format=%aN', *shas],
        cwd=repo, check=True, stdout=subprocess.PIPE, text=True).stdout
    return list(dict.fromkeys(output.splitlines()))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('notes', type=Path, help='body of the release pull request')
    parser.add_argument('changelog', type=Path, help='CHANGELOG.rst to update')
    args = parser.parse_args(argv)

    release = parse_notes(args.notes.read_text(encoding='utf-8'))
    contributors = commit_authors(release.shas, args.changelog.resolve().parent)
    changelog = args.changelog.read_text(encoding='utf-8')
    args.changelog.write_text(update_changelog(changelog, release, contributors), encoding='utf-8')


if __name__ == '__main__':
    main()
