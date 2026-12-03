"""Package public technical evidence; exclude private conversations and secrets."""
import hashlib
import json
import subprocess
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
target = root.parent / 'DadTv-PROY-handoff.zip'
tracked = subprocess.check_output(['git', 'ls-files'], cwd=root, text=True).splitlines()
prefixes = ('backend/bot/', 'backend/dashboard/', 'backend/tests/', 'docs/', 'scripts/',
            'database/', 'evidence/model_tables/')
exact = {'PROY_HANDOFF.md', 'README.md', 'backend/main.py', 'backend/dashboard_server.py',
         'backend/data/training_data.csv', 'backend/data/DATASET_APF3.md',
         'backend/data/apf3_class_counts_origin.csv', 'evidence/proy_pytest.txt',
         'evidence/proy_model_comparison.json', 'evidence/proy_live_snapshot_2026-12-02.json',
         'evidence/proy_live_controlled_2026-12-02.md', 'evidence/proy_dashboard_demo.json',
         'evidence/receipt_panel_2026-12-02.md'}
selected = [p for p in tracked if p.startswith(prefixes) or p in exact
            or p.startswith('backend/requirements') or p.startswith('backend/train_')]
selected = [p for p in selected if not any(x in p for x in ('.env', '__pycache__', '.sqlite', '.db'))]
manifest = {
    'commit': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
    'status': 'Technical audit package; independent real-data evaluation and complete receipt evidence pending',
    'files': {p: hashlib.sha256((root / p).read_bytes()).hexdigest() for p in selected},
}
with ZipFile(target, 'w', ZIP_DEFLATED) as archive:
    for p in selected:
        archive.write(root / p, p)
    archive.writestr('PACKAGE_MANIFEST.json', json.dumps(manifest, indent=2))
print(target)
