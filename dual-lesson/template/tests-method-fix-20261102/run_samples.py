"""Run the current gates on untouched sample copies; retain command logs.

content_check uses the pre-change builder's final HTML saved in test-results/before.
The current build must reject both samples and must not emit a new page.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / 'test-results'


def counts(text):
    lines = text.splitlines()
    return {'errors': sum(x.startswith('ERROR ') for x in lines),
            'warnings': sum(x.startswith('WARN ') for x in lines),
            'P4-TERM': sum(x.startswith('WARN P4-TERM:') for x in lines),
            'P5-QUAL-error': sum(x.startswith('ERROR P5-QUAL:') for x in lines),
            'P5-QUAL-warning': sum(x.startswith('WARN P5-QUAL:') for x in lines),
            'last_line': lines[-1] if lines else ''}


def main():
    after = RESULTS / 'after'
    after.mkdir(exist_ok=True)
    env = dict(os.environ, XT=str(ROOT/'xuexi-template'), PYTHONDONTWRITEBYTECODE='1')
    summary = {}
    with tempfile.TemporaryDirectory(dir=ROOT) as temporary:
        for name, label in [('holon', 'holon'), ('cs329a-L03', 'l03')]:
            folder = Path(temporary)/name
            shutil.copytree(ROOT/'samples'/name, folder, symlinks=True)
            args = ['--source', str(folder/'source/source.md'), '--coverage', str(folder/'lesson/coverage.json')]
            output = folder/'new.html'
            commands = [
                ('build', [str(ROOT/'xuexi-template/build.py'), str(folder/'lesson/lesson.html'), str(output), label, *args]),
                ('cc', [str(ROOT/'verify/content_check.py'), '--page', str(RESULTS/'before'/f'{label}.html'), *args]
                 + (['--review', str(folder/'lesson/semantic-review.json')] if name == 'holon' else [])),
            ]
            for kind, command in commands:
                run = subprocess.run([sys.executable, *command], cwd=folder, env=env, capture_output=True, text=True)
                text = run.stdout+run.stderr
                (after/f'{label}-{kind}.txt').write_text(text)
                assert run.returncode == 1, (label, kind, run.returncode, text)
                assert not output.exists(), 'Rejected build emitted a page'
                before = counts((RESULTS/'before'/f'{label}-{kind}.txt').read_text())
                summary[f'{label}-{kind}'] = {'before': before, 'after': counts(text), 'exit_code': run.returncode,
                                              'command': [sys.executable, *command]}
                if label == 'holon':
                    assert 'P5-QUAL: p0018' in text and '必须组 原文' in text
                    if kind == 'cc':
                        assert 'ERROR SEMANTIC-OPEN: I23' in text
                        for ident in ['I09', 'I10', 'I14', 'I18', 'I20']:
                            assert f'WARN SEMANTIC-OPEN: {ident} 添加' in text
                else:
                    assert 'ERROR P4-EMPTY:' in text
                    assert counts(text)['P4-TERM'] < 80
                    for term in ['SymPy', 'Pareto', 'MATH500']:
                        assert any(term in line for line in text.splitlines() if 'WARN P4-TERM:' in line)
    manifest = json.loads((RESULTS/'before/samples-sha256.json').read_text())
    for path, expected in manifest.items():
        assert hashlib.sha256((ROOT/path).read_bytes()).hexdigest() == expected, path+' changed'
    summary['samples_unchanged'] = len(manifest)
    (RESULTS/'sample-summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
    for key, value in summary.items():
        if isinstance(value, dict):
            print(key, 'before', value['before'], 'after', value['after'])
    print('Sample files unchanged:', len(manifest))


if __name__ == '__main__':
    main()
