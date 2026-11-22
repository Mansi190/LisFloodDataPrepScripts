"""Freeze a private LisCal copy with NumPy 2 and staged v5 initialization support."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil


def stage(source, destination):
    source, destination = Path(source).resolve(), Path(destination).resolve()
    destination.mkdir(parents=True, exist_ok=False)
    original = {}
    for folder in ('liscal', 'bin'):
        shutil.copytree(source/folder, destination/folder,
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for path in destination.rglob('*.py'):
        original[str(path.relative_to(destination))] = hashlib.sha256(path.read_bytes()).hexdigest()
        text = path.read_text()
        if 'np.NaN' in text:
            path.write_text(text.replace('np.NaN', 'np.nan'))
    path = destination/'liscal/templates.py'
    text = path.read_text()
    regular, initialization = text.split('    def write_init(', 1)
    for label, value in [('prerun', '0'), ('run', '1')]:
        old = f'        out_xml_{label} = out_xml\n'
        assert regular.count(old) == 1, (label, 'unexpected template source')
        regular = regular.replace(old, f'        out_xml_{label} = out_xml.replace("%ColdStart", "{value}")\n')
    old = '        out_xml = self.template_xml\n'
    assert initialization.count(old) == 1
    initialization = initialization.replace(old, '        out_xml = self.template_xml.replace("%ColdStart", "0")\n')
    path.write_text('V5_COLD_START_SUPPORTED = True\n' + regular + '    def write_init(' + initialization)
    for path in source.glob('LICENSE*'):
        shutil.copy2(path, destination/path.name)
    result = dict(source=str(source), original_sha256=original,
                  patches=['np.NaN → np.nan',
                           '%ColdStart: 0 for prerun and cache-only initialization; 1 for normal simulation'],
                  sha256={str(p.relative_to(destination)): hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in destination.rglob('*.py')})
    (destination/'provenance.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    stage(args.source, args.destination)
    print(f'Private calibration code prepared: {args.destination}')
