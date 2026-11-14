"""Source-level contract for the navigation entry.

This does not start a guest.  It proves the host entry really forwards the
expected URL and a bounded wait to the navigation tool, instead of relying on
the tool's default URL silently.
"""
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST = ROOT / 'host' / 'xkwin.ps1'
TOOL = ROOT / 'tests' / 'cdp_navigation_trace_v3.py'
WRAPPER = Path(os.environ.get(
    'NAV_WRAPPER_PATH',
    ROOT / 'experiments/FINALS-RUNS/20261107T1543Z/continue-v45-nav-gate/run-nav-v3.ps1'))


def text(path):
    return path.read_text(encoding='utf-8')


def read_page_evidence_block(source):
    start = source.index('function Read-PageEvidence')
    end = source.index('function Send-QmpMouseRel', start)
    return source[start:end]


def main():
    errors = []
    host = text(HOST)
    tool = text(TOOL)
    if not WRAPPER.is_file():
        errors.append(f'wrapper missing: {WRAPPER}')
        wrapper = ''
    else:
        wrapper = text(WRAPPER)

    block = read_page_evidence_block(host)
    for needle in ("'--expected-url'", "'--expected-title'", "'--expected-h1'",
                   "'--deadline'", '$ExpectedPageUrl', '$ExpectedPageTitle',
                   '$ExpectedPageH1', '$NavDeadlineSec'):
        if needle not in block:
            errors.append(f'Read-PageEvidence nav block does not pass {needle}')
    if 'if ($NavigationRecover) { \'recover\' }' not in block:
        errors.append('Read-PageEvidence does not select recover mode from -NavigationRecover')

    for needle in ("'-ExpectedPageUrl'", "'-ExpectedPageTitle'", "'-ExpectedPageH1'",
                   "'-NavDeadlineSec'", "'-NavigationRecover'",
                   '$ExpectedPageUrl', '$ExpectedPageTitle', '$ExpectedPageH1'):
        if needle not in wrapper:
            errors.append(f'wrapper does not pass {needle}')
    # The wrapper may hard-code the bounded navigation deadline or bind it to a
    # variable, but it must pass an explicit numeric -NavDeadlineSec value.
    if not re.search(r"'-NavDeadlineSec'\s*,\s*(?:'[0-9]+'|\$NavDeadlineSec)", wrapper):
        errors.append('wrapper does not pass an explicit numeric -NavDeadlineSec')

    # The wrapper's explicit page identity must not drift from the navigation
    # tool's official-index constants.  This catches a future edit that changes
    # one side only while the call still "passes" the parameter name.
    for const, var in (('EXPECTED_TITLE', '$ExpectedPageTitle'),
                       ('EXPECTED_H1', '$ExpectedPageH1')):
        match = re.search(const + r"\s*=\s*'([^']*)'", tool)
        if not match:
            errors.append(f'navigation tool has no {const} literal')
            continue
        expected_line = f"{var} = '{match.group(1)}'"
        if expected_line not in wrapper:
            errors.append(f'wrapper {var} does not match the navigation tool {const}')
    if '--expected-url' not in tool or '--expected-title' not in tool or '--expected-h1' not in tool:
        errors.append('navigation tool CLI is missing expected-url/title/h1')
    if 'reply arrived after deadline' not in tool or "'TIMEOUT'" not in tool:
        errors.append('navigation tool has no late-reply timeout classification')
    if 'identity_verdict' not in tool or "'UNVERIFIED'" not in tool:
        errors.append('navigation tool has no SAME/CHANGED/UNVERIFIED identity verdict')
    if 'navigation_commit' not in tool:
        errors.append('navigation tool has no same-main-frame loader-commit check')

    # The host gate must still fail the run when pageCheck.ok is false, and
    # must additionally reject an explicit recovery failure.
    if 'if (-not $pageCheck -or -not $pageCheck.ok)' not in host:
        errors.append('host page gate no longer checks pageCheck.ok')
    if "$pageCheck.recovery" not in host:
        errors.append('host does not inspect pageCheck.recovery')

    if errors:
        for error in errors:
            print('FAIL: ' + error)
        return 1
    print('PASS: host entry forwards expected URL, expected title/h1 and a bounded deadline; '
          'tool exposes identity verdict, loader-commit and timeout gates')
    return 0


if __name__ == '__main__':
    sys.exit(main())
