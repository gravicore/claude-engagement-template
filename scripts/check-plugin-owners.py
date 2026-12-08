#!/usr/bin/env python3
"""Check that every plugin has a named owner (multi-plugin ownership).

For each directory under plugins/:
  - CODEOWNERS has a line whose pattern is that plugin directory itself. The catch-all and a plugins/*
    wildcard do not count: a plugin without its own line has no owner anyone chose.
  - plugins/<plugin>/references/OWNERS.md exists and fills in its required fields.
  - Every @handle on the OWNERS.md "Owner team" line is an owner on that plugin's CODEOWNERS line, so the
    two records cannot drift apart.

Standard library only. Exits 1 on any error.
"""
import os
import re
import sys

CODEOWNERS = '.github/CODEOWNERS'
# Plugin lines must sit above this marker: the last matching pattern wins, and the block below it gives the
# executable and permission-bearing paths to the security owners.
SECURITY_MARKER = '# --- 3. Security-owned paths'
REQUIRED_FIELDS = ('Owner team', 'Skill requests', 'Bug reports')
FIELD_RE = re.compile(r'^\*\*(?P<key>[^*:]+):\*\*\s*(?P<value>.*)$')
HANDLE_RE = re.compile(r'@[^\s,;]+')


def listdirs(path):
    if not os.path.isdir(path):
        return []
    return sorted(d for d in os.listdir(path) if os.path.isdir(os.path.join(path, d)) and not d.startswith('.'))


def normalize(pattern):
    """Reduce a CODEOWNERS pattern to a bare path, or None when it contains a wildcard."""
    p = pattern.lstrip('/')
    for suffix in ('/**', '/*', '/'):
        if p.endswith(suffix):
            p = p[: -len(suffix)]
            break
    return None if '*' in p else p


def read_codeowners():
    owners = {}
    with open(CODEOWNERS) as f:
        for raw in f:
            line = raw.split('#', 1)[0].strip()
            if not line:
                continue
            parts = line.split()
            path = normalize(parts[0])
            if path is not None:
                owners[path] = parts[1:]
    return owners


def plugin_lines_below_marker():
    """Plugin directory lines that come after the security-owned marker, where they would override it.

    Returns None when the marker is not in the file: without it nothing can tell which block a line is in.
    """
    below, seen = [], False
    with open(CODEOWNERS) as f:
        for raw in f:
            if raw.startswith(SECURITY_MARKER):
                seen = True
                continue
            line = raw.split('#', 1)[0].strip()
            if not seen or not line:
                continue
            path = normalize(line.split()[0])
            if path is not None and path.startswith('plugins/') and path.count('/') == 1:
                below.append(path)
    return below if seen else None


def read_fields(path):
    fields = {}
    with open(path) as f:
        for raw in f:
            m = FIELD_RE.match(raw.strip())
            if m:
                fields[m.group('key').strip()] = m.group('value').strip()
    return fields


def main():
    if not os.path.exists(CODEOWNERS):
        print(f'ERROR: {CODEOWNERS} file missing')
        return 1

    plugins = listdirs('plugins')
    if not plugins:
        print('OK: no plugin directories found - nothing to verify')
        return 0

    owners = read_codeowners()
    errors = []
    below = plugin_lines_below_marker()
    if below is None:
        errors.append(
            f'CODEOWNERS: the marker line "{SECURITY_MARKER}" is missing from {CODEOWNERS}. This check and '
            f'scripts/new-plugin.py find the security-owned block by that exact text; restore it above the block'
        )
    for path in below or []:
        errors.append(
            f'CODEOWNERS: the /{path}/ line is below the security-owned marker, where it would take that '
            f"plugin's hooks, manifest and scripts back from the security owners; move it into the plugins block"
        )
    for plugin in plugins:
        line_owners = owners.get(f'plugins/{plugin}')
        if line_owners is None:
            errors.append(
                f'CODEOWNERS: no line for /plugins/{plugin}/ - every plugin needs its own line; '
                f'the catch-all and plugins/* do not count'
            )
        elif not line_owners:
            errors.append(f'CODEOWNERS: the /plugins/{plugin}/ line names no owner')

        owners_md = f'plugins/{plugin}/references/OWNERS.md'
        if not os.path.exists(owners_md):
            errors.append(f'MISSING: {owners_md}')
            continue
        fields = read_fields(owners_md)
        for key in REQUIRED_FIELDS:
            if not fields.get(key):
                errors.append(f'OWNERS: {owners_md} has no value for "**{key}:**"')
        handles = HANDLE_RE.findall(fields.get('Owner team', ''))
        if fields.get('Owner team') and not handles:
            errors.append(f'OWNERS: {owners_md} "Owner team" names no @handle')
        for handle in handles:
            if line_owners is not None and handle not in line_owners:
                errors.append(
                    f'OWNER DRIFT: {owners_md} names {handle}, which is not on the /plugins/{plugin}/ line in {CODEOWNERS}'
                )

    if errors:
        for e in errors:
            print(f'ERROR: {e}')
        print('See docs/PLUGIN-TAXONOMY.md ("Ownership"). scripts/new-plugin.py creates both records for a new plugin.')
        return 1
    print(f'OK: {len(plugins)} plugin(s) each have their own CODEOWNERS line and a complete OWNERS.md')
    return 0


if __name__ == '__main__':
    sys.exit(main())
