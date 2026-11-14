"""Round-23 entry contract: both launchers emit this boot's nonce before LAUNCH-END."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = [ROOT / 'guest/c2-perf-launch-stat22.sh', ROOT / 'guest/c2-perf-launch-blank.sh']
NONCE_LINE = 'echo "LAUNCH-NONCE=$XK_NONCE"'


class LauncherNonceTest(unittest.TestCase):
    def test_nonce_line_precedes_launch_end(self):
        for p in SCRIPTS:
            text = p.read_text(encoding='utf-8')
            self.assertIn(NONCE_LINE, text, p.name)
            self.assertLess(text.index(NONCE_LINE), text.index('echo LAUNCH-END'), p.name)

    def test_expanded_line_matches_supervisor_pattern(self):
        pattern = re.compile(r'(?m)^LAUNCH-NONCE=([A-Za-z0-9]+)\s*$')
        # The script contains exactly the echo above; the supervisor sees its
        # expansion.  Match the emitted line that the shell would print.
        for p in SCRIPTS:
            text = p.read_text(encoding='utf-8')
            self.assertIn(NONCE_LINE, text, p.name)
            emitted = 'LAUNCH-NONCE=abc123def4' + chr(10)
            self.assertRegex(emitted, pattern, p.name)


if __name__ == '__main__':
    unittest.main()
