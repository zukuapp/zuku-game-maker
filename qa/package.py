"""Build a reproducible public plugin and standalone skills using only Python 3."""
import argparse
import ast
import hashlib
import io
import json
from pathlib import Path
import re
import stat
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / 'plugins/zuku-game-maker'
SKILL = 'skills/zuku-zwf/'
CLI = 'skills/zuku-cli/'
SERVER = 'https://git.zuku.kr/cli/mcp'
SCHEMA = 'https://agent-plugins.org/schemas/1.0.0/plugin.schema.json'
EXPECTED = {
    'plugin.json', '.codex-plugin/plugin.json', 'assets/zuku.png', 'mcp.json', '.mcp.json',
    *(CLI + item for item in ('SKILL.md', 'agents/openai.yaml', 'references/commands.md',
        'references/chat.md', 'references/publishing.md', 'scripts/cli.py', 'scripts/jump.mjs')),
    *(SKILL + item for item in (
        'SKILL.md', 'agents/openai.yaml', 'assets/index.html',
        'references/jump.md', 'references/publish.md', 'references/account.md',
        'scripts/account.py', 'scripts/publish.py', 'scripts/zwf.py',
        'scripts/refs.py', 'scripts/deploy.py', 'scripts/zuku.py')),
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


REVIEW_TOOLS = {'zuku_create_game', 'zuku_package_game', 'zuku_validate_game', 'zuku_check_files'}


def check_review(manifest):
    review = manifest.get('extensions', {}).get('com.openai', {}).get('review')
    require(isinstance(review, dict), 'missing OpenAI review in root plugin.json')
    cases = review.get('test_cases')
    require(isinstance(cases, dict) and set(cases) == {'positive', 'negative'}, 'review.test_cases')
    seen = set()
    coverage = set()
    for kind, count in (('positive', 5), ('negative', 3)):
        rows = cases[kind]
        require(isinstance(rows, list) and len(rows) == count, f'expected {count} {kind} cases')
        fields = ['description', 'prompt']
        if kind == 'positive':
            fields += ['tools_triggered', 'expected_behavior']
        for i, row in enumerate(rows, 1):
            require(isinstance(row, dict), f'{kind} case {i}')
            for field in fields:
                value = row.get(field)
                require(isinstance(value, str) and value.strip(), f'{kind} case {i} {field}')
            prompt = ' '.join(row['prompt'].casefold().split())
            require(prompt not in seen, 'duplicate review prompt')
            seen.add(prompt)
            if kind == 'positive':
                coverage.update(t.strip() for t in row['tools_triggered'].split(','))
    require(coverage == REVIEW_TOOLS, 'unknown or uncovered MCP tool')
    return cases


def verify_submission(payload):
    # Inspect the bytes going to the directory, not a sidecar or a source template.
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        files = {name for name in EXPECTED if not name.startswith('.')}
        require(sorted(z.namelist()) == sorted(files), 'expected the ChatGPT ZIP with one root manifest')
        require(sum(item.file_size for item in z.infolist()) <= 8 * 1024**2, 'unexpected ZIP size')
        require(not z.testzip(), 'directory package CRC')
        manifest = json.loads(z.read('plugin.json'))
        remote = json.loads(z.read('mcp.json'))
        require(remote == {'$schema': SCHEMA.replace('plugin.schema', 'mcp.schema'),
                           'mcpServers': {'zuku-cli': {
                               'type': 'streamable-http', 'url': SERVER,
                               'extensions': {'com.openai': {'auth': {'type': 'none'}}}
                           }}}, 'expected one public MCP server without per-server cases')
        require(manifest.get('name') == 'zuku-game-maker' and 'mcpServers' not in manifest, 'wrong plugin')
        check_review(manifest)
        return manifest


def bundle(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, 'w') as output:
        for name, content in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 12, 28, 0, 0, 0))
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o644) << 16
            output.writestr(info, content, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    with zipfile.ZipFile(data) as z:
        require(z.namelist() == sorted(files) and not z.testzip(), 'ZIP inventory')
        require(all(z.read(n) == v for n, v in files.items()), 'ZIP reread')
    return data.getvalue()


def check(files):
    require(set(files) == EXPECTED, 'unexpected file or missing dependency')
    portable = json.loads(files['plugin.json'])
    codex = json.loads(files['.codex-plugin/plugin.json'])
    require(portable['$schema'] == SCHEMA, 'schema')
    for obj in (portable, codex):
        require(obj['name'] == 'zuku-game-maker' and obj['author']['name'] == 'ZUKU', 'publisher')
        require(not {'apps', 'hooks'}.intersection(obj), 'unexpected binding')
        require('apps' not in obj.get('extensions', {}).get('com.openai', {}), 'app binding')
    require('mcpServers' not in portable and codex['mcpServers'] == './.mcp.json', 'MCP discovery')
    remote = json.loads(files['mcp.json'])
    require(remote == {'$schema': SCHEMA.replace('plugin.schema','mcp.schema'),
        'mcpServers': {'zuku-cli': {'type': 'streamable-http', 'url': SERVER}}}, 'CLI server binding')
    require(json.loads(files['.mcp.json']) == {'mcpServers': {'zuku-cli': {'type': 'http',
            'url': SERVER}}}, 'Codex server binding')
    version = portable['version']
    require(re.fullmatch(r'\d+\.\d+\.\d+', version) and codex['version'] == version, 'version')
    op = portable['extensions']['com.openai']
    info = op['interface']
    require(info == codex['interface'] and codex['skills'] == './skills', 'interface')
    require(info['displayName'] == info['developerName'] == 'ZUKU', 'identity')
    require(info['category'] == 'Developer Tools', 'category')
    require(op['publication']['countries'] == [] and op['publication']['release_notes'], 'publication')
    require(op['review']['commerce'] is False and op['review']['commerce_description'], 'commerce')
    check_review(portable)
    prompts = info['defaultPrompt']
    require(1 <= len(prompts) == len(set(' '.join(s.split()) for s in prompts)) <= 3, 'examples')
    require(all(s.strip() and len(s) <= 128 and '\n' not in s and '@' not in s for s in prompts), 'examples')
    require(1 <= len(op['review']['prompts']) <= 20 and
            all(0 < len(s.strip()) <= 4000 for s in op['review']['prompts']), 'review')
    ko = op['publication']['translations']['ko-KR']
    for subtitle, desc in [(info['shortDescription'], info['longDescription']), (ko['subtitle'], ko['description'])]:
        require(0 < len(subtitle) <= 30 and 0 < len(desc) <= 4000, 'listing length')
    for field in ('websiteURL', 'supportURL', 'privacyPolicyURL', 'termsOfServiceURL'):
        url = info[field]
        require(url.startswith(('https://zuku.kr/', 'https://github.com/zukuapp/')) and len(url) <= 1024, field)
    for field in ('composerIcon', 'logo'):
        png = files[info[field].removeprefix('./')]
        w, h = struct.unpack('>II', png[16:24])
        require(png[:8] == b'\x89PNG\r\n\x1a\n' and 256 <= w == h and len(png) < 5 * 1024**2, 'icon')
    for f, data in files.items():
        if f.endswith('.py'):
            ast.parse(data, filename=f)
        if f.endswith('.md'):
            for name in re.findall(r'\]\(([^)]+)\)', data.decode()):
                require(name.startswith('https://') or str(Path(f).parent / name) in files, 'local link in ' + f)
    return version


def artifacts():
    for path in PACK.rglob('*'):
        require(not path.is_symlink() and (path.is_file() or path.is_dir()), 'ordinary files only')
    files = {p.relative_to(PACK).as_posix(): p.read_bytes() for p in PACK.rglob('*') if p.is_file()}
    version = check(files)
    result = {'ZUKU-' + version + '.zip': bundle(files)}
    # The generic 1.0.0 schema forbids per-server extensions. OpenAI requires
    # auth.type on the remote server for Directory intake. Ship distinct ZIPs.
    portal = {k: v for k, v in files.items() if not k.startswith('.')}
    remote = json.loads(portal['mcp.json'])
    remote['mcpServers']['zuku-cli']['extensions'] = {'com.openai': {'auth': {'type': 'none'}}}
    portal['mcp.json'] = (json.dumps(remote, ensure_ascii=False, indent=2) + '\n').encode()
    submitted = bundle(portal)
    require(verify_submission(submitted) == json.loads(files['plugin.json']), 'submission manifest drift')
    result['ZUKU-ChatGPT-' + version + '.zip'] = submitted
    for path in (SKILL, CLI):
        folder = path.split('/')[1]
        skill = {folder + '/' + k[len(path):]: b for k, b in files.items() if k.startswith(path)}
        for label in ('LICENSE', 'NOTICE'):
            skill[folder + '/' + label] = (ROOT / label).read_bytes()
        result[folder + '-skill.zip'] = bundle(skill)
    with zipfile.ZipFile(io.BytesIO(result['ZUKU-' + version + '.zip'])) as z:
        require(check({k: z.read(k) for k in z.namelist()}) == version, 'public package')
    return result


if __name__ == '__main__':
    args = argparse.ArgumentParser()
    action = args.add_mutually_exclusive_group(required=True)
    action.add_argument('output', type=Path, nargs='?', help='new directory for built ZIPs')
    action.add_argument('--verify', type=Path, metavar='CHATGPT_ZIP', help='read back a directory upload')
    opts = args.parse_args()
    if opts.verify:
        payload = opts.verify.read_bytes()
        manifest = verify_submission(payload)
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            for item in archive.namelist():
                if item != 'mcp.json':
                    require(archive.read(item) == (PACK/item).read_bytes(), 'different from this checkout: ' + item)
        print('ZUKU', manifest['version'], '5 positive, 3 negative, 4 tools, 1 MCP', hashlib.sha256(payload).hexdigest())
        raise SystemExit(0)
    directory = opts.output
    directory.mkdir(exist_ok=True, parents=True)
    for filename, data in artifacts().items():
        with (directory/filename).open('xb') as output:
            output.write(data)
        print(hashlib.sha256(data).hexdigest(), ' ', filename, sep='')
