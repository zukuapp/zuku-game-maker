"""Exercise the shipped archives and local-only tools without an account."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import os
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from package import artifacts, ROOT, SKILL, CLI, require


def main():
    original = artifacts()
    require(original == artifacts(), 'not reproducible in this environment')
    with TemporaryDirectory() as temp:
        home = Path(temp)
        for name, payload in original.items():
            z = home/name
            z.write_bytes(payload)
            with zipfile.ZipFile(z) as archive:
                if name.startswith('ZUKU-ChatGPT-'):
                    require(not any(f.startswith('.') for f in archive.namelist()), 'portal layout')
                    remote = json.loads(archive.read('mcp.json'))
                    server = remote['mcpServers']['zuku-cli']
                    require(server.pop('extensions') == {'com.openai': {'auth': {'type': 'none'}}}, 'auth')
                    require(remote == json.loads((home/'mcp.json').read_text()), 'transport drift')
                    require(all(archive.read(f) == (home/f).read_bytes() for f in archive.namelist()
                                if f != 'mcp.json'), 'different ChatGPT skill')
                else:
                    archive.extractall(home)
        for item in (home/CLI).rglob('*'):
            if item.is_file():
                require(item.read_bytes() == (home/'zuku-cli'/item.relative_to(home/CLI)).read_bytes(), 'CLI drift')
        require((home/'mcp.json').exists() and (home/'.mcp.json').exists(), 'MCP missing')
        base = home/SKILL
        for f in base.rglob('*'):
            if f.is_file():
                require(f.read_bytes() == (home/'zuku-zwf'/f.relative_to(base)).read_bytes(), 'skill drift')

        def call(script, *args, success=True):
            ps = subprocess.run([sys.executable, '-IBS', str(base/'scripts'/script), *args],
                                cwd=home, env=dict(HOME=temp, PATH=os.defpath), capture_output=True,
                                stdin=subprocess.DEVNULL, timeout=15)
            require((ps.returncode == 0) == success, 'unexpected exit from ' + script)
            if success:
                return json.loads(ps.stdout)

        sample = 'moon.zwf'
        call('zwf.py', 'pack', base/'assets/index.html', sample, '--title', '달의 정원')
        info = call('zwf.py', 'check', sample)
        require(not info['warnings'] and info['entry'] == 'index.html', 'offline sample')
        plan = call('deploy.py', 'plan', sample)
        require(plan['sha256'] == info['sha256'] and plan['status'] == 'planned', 'local plan')
        raw = (home/sample).read_bytes()
        require(info['sha256'] == hashlib.sha256(raw).hexdigest(), 'file digest')
        call('zwf.py', 'unpack', sample, 'playable')
        require((home/'playable/index.html').read_bytes() == (base/'assets/index.html').read_bytes(), 'round trip')
        (home/'damaged.zwf').write_bytes(raw[:-1])
        call('zwf.py', 'check', 'damaged.zwf', success=False)
        call('deploy.py', 'publish', sample, success=False)
        (home/'missing.html').write_text('<img src="missing-asset.png">', encoding='utf-8')
        call('zwf.py', 'pack', 'missing.html', 'missing.zwf', '--title', 'Missing', success=False)
        require(not (home/'missing.zwf').exists(), 'missing asset emitted')
        with zipfile.ZipFile(home/'bad.zip','w') as z:
            z.writestr('../escaped.html', '<p>out of bounds</p>')
            z.writestr('index.html', '<p>start</p>')
        call('zwf.py', 'unpack', 'bad.zip', 'target', success=False)
        require(not (home/'escaped.html').exists(), 'extraction boundary')
        require(not (home/'.zuku-game-maker').exists(), 'unexpected account access')
        print('OK ZIPs, round trip, local plan, negative cases, sample SHA-256', info['sha256'])


if __name__ == '__main__':
    main()
