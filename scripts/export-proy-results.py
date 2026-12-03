"""Export existing results without fitting models or opening the final test."""
import csv
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
report = json.loads((root / 'evidence/proy_model_comparison.json').read_text(encoding='utf-8'))
out = root / 'evidence/model_tables'
out.mkdir(exist_ok=True)
models = {'baseline_most_frequent': report['baseline']['validation_metrics'], **report['validation_metrics']}
with (out / 'validation_metrics.csv').open('w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    writer.writerow(['evaluation', 'model', 'n', 'accuracy', 'macro_f1'])
    for name, result in models.items():
        writer.writerow(['descriptive_validation_not_final', name, result['count'], result['accuracy'], result['macro_f1']])
for name, result in models.items():
    with (out / f'{name}_confusion.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['actual_predicted', *report['classes_order']])
        writer.writerows([label, *row] for label, row in zip(report['classes_order'], result['confusion_matrix']))
    with (out / f'{name}_per_class.csv').open('w', encoding='utf-8', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['class', 'precision', 'recall', 'f1', 'support'])
        for label, values in result['per_class'].items():
            writer.writerow([label, values['precision'], values['recall'], values['f1-score'], values['support']])
print('Exported descriptive validation tables; independent final test remains pending.')
