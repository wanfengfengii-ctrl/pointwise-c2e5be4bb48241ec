"""Run the preserved regression suite and the source-change joint exercise."""

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent

CHECKS = (
    [sys.executable, '-B', 'check_project.py'],
    [sys.executable, '-B', '-m', 'examples.exercise_source_change'],
)


def main():
    for command in CHECKS:
        completed = subprocess.run(command, cwd=ROOT, check=False)
        if completed.returncode != 0:
            return completed.returncode
    print('DELIVERY VERIFY PASS: original regression and source-change exercise')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
