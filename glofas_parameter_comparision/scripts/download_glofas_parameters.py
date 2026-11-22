"""Download a pinned public GloFAS parameter comparison dataset, atomically.

Only writes under glofas_parameter_comparision/data. Does not touch model inputs.
Local SHA-256 hashes record downloaded bytes; no publisher checksum is assumed.
"""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import argparse
import ipaddress
import subprocess
import json
import zipfile
import requests
import netCDF4

ROOT = Path(__file__).resolve().parents[1]
RELEASE = 'v2.1.1_OS-LISFLOOD-v5.x'
BASE = 'https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/CEMS-GLOFAS/LISFLOOD_static_and_parameter_maps_for_GloFAS/'
OUT = ROOT/'data'/RELEASE
PARAMETERS = ('UpperZoneTimeConstant', 'LowerZoneTimeConstant', 'GwPercValue',
              'LZThreshold', 'b_Xinanjiang', 'PowerPrefFlow', 'CalChanMan1')
FILES = [(f'GloFASv5.0_calibrated_parameters/{name}_GloFASv5.nc',
          f'parameters/{name}_GloFASv5.nc', True) for name in PARAMETERS]
FILES += [
    ('GloFASv5.0_intercatchments/GloFASv5_calibrated_regionalized_intercatchments.nc',
     'intercatchments/GloFASv5_calibrated_regionalized_intercatchments.nc', True),
    ('GloFASv5.0_intercatchments/GloFASv5_calibrated_regionalized_catchements_outlets.xlsx',
     'intercatchments/GloFASv5_calibrated_regionalized_catchements_outlets.xlsx', True),
    ('README_v2.1.0_OS-LISFLOOD-v5x.txt', 'metadata/README_v2.1.0_OS-LISFLOOD-v5x.txt', False),
    ('copyright.txt', 'metadata/copyright.txt', False),
    ('../CHANGELOG.txt', 'metadata/CHANGELOG.txt', False),
]


def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def validate(path):
    if path.suffix == '.nc':
        with netCDF4.Dataset(path) as ds:
            return dict(format=ds.data_model,
                        dimensions={k: len(v) for k, v in ds.dimensions.items()},
                        variables={k: dict(dimensions=list(v.dimensions), dtype=str(v.dtype),
                                           units=getattr(v, 'units', None)) for k, v in ds.variables.items()})
    if path.suffix == '.xlsx':
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None or '[Content_Types].xml' not in z.namelist():
                raise ValueError('Invalid Excel workbook archive')
        return dict(format='xlsx', archive_integrity_checked=True)
    if not path.read_text().strip():
        raise ValueError('Empty source metadata')
    return dict(format='text')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resolve-ip', type=ipaddress.ip_address,
                        help='Optional JRC address obtained from a successful DNS lookup; TLS verification remains enabled')
    args = parser.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    mp = OUT/'download_manifest.json'
    manifest = json.loads(mp.read_text()) if mp.exists() else dict(
        dataset_release=RELEASE, glofas_version='5.0', model_compatibility='OS-LISFLOOD v5.x',
        source_base=BASE+RELEASE+'/', files={},
        checksum_scope='Local SHA-256 records the downloaded bytes; publisher checksums were not supplied.')
    manifest['status'] = 'in_progress'
    manifest['last_attempt_at'] = datetime.now(timezone.utc).isoformat()
    def save():
        temporary = mp.with_suffix('.tmp')
        temporary.write_text(json.dumps(manifest, indent=2)+'\n')
        temporary.replace(mp)
    save()
    with requests.Session() as session:
        for remote, local, required in FILES:
            path = OUT/local
            url = requests.compat.urljoin(BASE+RELEASE+'/', remote)
            old = manifest['files'].get(local, {})
            if path.exists() and old.get('status') == 'downloaded' and sha(path) == old.get('sha256'):
                validate(path)
                print('Verified cached file:', local, flush=True)
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(path.suffix+'.part')
            print('Downloading:', local, flush=True)
            try:
                if args.resolve_ip:
                    header_path = part.with_suffix('.headers')
                    address = str(args.resolve_ip)
                    if args.resolve_ip.version == 6:
                        address = '[' + address + ']'
                    subprocess.run(['curl', '--fail', '--show-error', '--silent', '--location',
                                    '--connect-timeout', '20', '--max-time', '900',
                                    '--resolve', f'jeodpp.jrc.ec.europa.eu:443:{address}',
                                    '--dump-header', str(header_path), '--output', str(part), url], check=True)
                    parsed = {}
                    for line in header_path.read_text().splitlines():
                        if ':' in line:
                            key, value = line.split(':', 1)
                            parsed[key.lower()] = value.strip()
                    headers = {key: parsed.get(key.lower()) for key in
                               ('Content-Length', 'Last-Modified', 'ETag', 'Content-Type')}
                    transport = dict(method='curl with per-host DNS override', address=str(args.resolve_ip),
                                     tls_certificate_verification=True,
                                     scope='jeodpp.jrc.ec.europa.eu only; system DNS unchanged')
                else:
                    with session.get(url, stream=True, timeout=(20, 120)) as response:
                        response.raise_for_status()
                        size = 0
                        next_progress = 16*1024*1024
                        with part.open('wb') as f:
                            for block in response.iter_content(1024*1024):
                                if block:
                                    f.write(block)
                                    size += len(block)
                                    if size >= next_progress:
                                        print(f'  {size/1024/1024:.0f} MiB received', flush=True)
                                        next_progress += 16*1024*1024
                        headers = {key: response.headers.get(key) for key in
                                   ('Content-Length', 'Last-Modified', 'ETag', 'Content-Type')}
                    transport = dict(method='requests with system DNS', tls_certificate_verification=True)
                if not part.exists() or part.stat().st_size == 0:
                    raise ValueError('Empty download')
                # Use the intended extension while validating staged bytes.
                if path.suffix == '.nc':
                    with netCDF4.Dataset(part) as ds:
                        assert ds.variables, 'Empty NetCDF dataset'
                elif path.suffix == '.xlsx':
                    with zipfile.ZipFile(part) as z:
                        assert z.testzip() is None
                part.replace(path)
                validation = validate(path)
                manifest['files'][local] = dict(status='downloaded', required=required,
                    url=url, size_bytes=path.stat().st_size, sha256=sha(path),
                    downloaded_at=datetime.now(timezone.utc).isoformat(),
                    response_headers=headers, validation=validation, transport=transport)
                save()
                print(f'  Saved and checked: {path.stat().st_size/1024/1024:.2f} MiB', flush=True)
            except Exception as exc:
                manifest['files'][local] = dict(status='failed', required=required, url=url, error=str(exc))
                manifest['status'] = 'incomplete'
                save()
                if required:
                    raise SystemExit(f'Download failed for {local}: {exc}') from exc
                print(f'  Optional metadata unavailable: {exc}', flush=True)
    manifest['status'] = 'complete' if all(manifest['files'][p].get('status') == 'downloaded' for _, p, req in FILES if req) else 'incomplete'
    manifest['required_file_count'] = sum(req for _, _, req in FILES)
    manifest['completed_at'] = datetime.now(timezone.utc).isoformat()
    save()
    print('Download status:', manifest['status'], flush=True)
    print('Manifest:', mp, flush=True)


if __name__ == '__main__':
    main()
