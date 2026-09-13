"""Account for the pinned graph's visual input populations without changing them."""
from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pyarrow.feather as feather

ROOT = Path(__file__).resolve().parents[1]


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def counts(values: np.ndarray) -> dict[str, int]:
    return dict(sorted(Counter(str(value) if value is not None else 'unknown'
                               for value in values).items()))


def main() -> None:
    files = {
        'graph': ROOT / '.runtime/brain/source/outputs/doom/malecns_v1/graph.npz',
        'annotations': ROOT / '.runtime/brain/data/annotations.feather',
        'builder': ROOT / '.runtime/brain/source/doom/prepare.py',
        'script': Path(__file__),
    }
    before = {name: digest(path) for name, path in files.items()}
    table = feather.read_table(files['annotations'], columns=[
        'bodyId', 'type', 'rootSide', 'somaSide', 'assignedOlHex1', 'assignedOlHex2'
    ]).to_pandas().set_index('bodyId')
    if not table.index.is_unique:
        raise ValueError('Source body IDs are not unique')
    with np.load(files['graph'], allow_pickle=False) as source:
        graph = {name: source[name] for name in (
            'ids', 'ptr', 'post', 'weight', 'retina', 'uv', 'hexes', 'confidence', 'lamina'
        )}
    ids = graph['ids']
    if len(np.unique(ids)) != len(ids):
        raise ValueError('Graph source IDs are not unique')
    aligned = table.loc[ids]
    types = aligned['type'].to_numpy()
    roots = aligned['rootSide'].to_numpy()
    somas = aligned['somaSide'].to_numpy()
    retina = graph['retina']
    lamina = graph['lamina']
    all_receptors = np.flatnonzero(types == 'R1-R6')
    expected_lamina = np.flatnonzero(np.isin(types, ['L1', 'L2', 'L3', 'L5']))
    if len(np.unique(retina)) != len(retina) or not np.all(types[retina] == 'R1-R6'):
        raise ValueError('Retinal mapping is not a unique R1-R6 subset')
    np.testing.assert_array_equal(lamina, expected_lamina)
    if graph['uv'].shape != (len(retina), 2) or graph['hexes'].shape != (len(retina), 2):
        raise ValueError('Retinal arrays are not aligned')
    receptor_records = {}
    for side in ['L', 'R']:
        mask = roots[retina] == side
        subset = retina[mask]
        distinct, per_column = np.unique(graph['hexes'][mask], axis=0, return_counts=True)
        signs = Counter()
        target_classes = Counter()
        for index in subset:
            start, end = graph['ptr'][index:index + 2]
            weight = graph['weight'][start:end]
            signs.update({'negative': int(np.count_nonzero(weight < 0)),
                          'zero': int(np.count_nonzero(weight == 0)),
                          'positive': int(np.count_nonzero(weight > 0))})
            targets = graph['post'][start:end]
            target_classes.update(str(value) for value in types[targets])
        receptor_records[side] = {
            'all_source_R1_R6': int(np.count_nonzero(roots[all_receptors] == side)),
            'mapped_R1_R6': len(subset),
            'unique_inferred_hex_columns': len(distinct),
            'receptors_per_inferred_column': counts(per_column),
            'uv_min': graph['uv'][mask].min(axis=0).tolist(),
            'uv_max': graph['uv'][mask].max(axis=0).tolist(),
            'outgoing_edge_sign_counts': dict(signs),
            'outgoing_edge_target_types': dict(target_classes.most_common()),
        }
    population_records = {}
    for cell_type in ['L1', 'L2', 'L3', 'L4', 'L5',
                      'T4a', 'T4b', 'T4c', 'T4d', 'T5a', 'T5b', 'T5c', 'T5d']:
        indices = np.flatnonzero(types == cell_type)
        population_records[cell_type] = {
            'total': len(indices), 'somaSide': counts(somas[indices]),
            'rootSide': counts(roots[indices]),
            'receives_imposed_lamina_current': int(np.count_nonzero(np.isin(indices, lamina))),
        }
    after = {name: digest(path) for name, path in files.items()}
    if before != after:
        raise RuntimeError('Inputs changed during audit')
    record = {
        'schema': 'flybrain.visual_interface_audit.v1', 'status': 'completed',
        'neuron_count': len(ids), 'edge_count': len(graph['post']),
        'mapped_receptors': len(retina), 'all_R1_R6': len(all_receptors),
        'unmapped_R1_R6': ids[np.setdiff1d(all_receptors, retina)].tolist(),
        'lamina_injected_count': len(lamina),
        'retina_lamina_overlap': np.intersect1d(retina, lamina).tolist(),
        'retinal_sides': receptor_records, 'visual_populations': population_records,
        'source_hashes': before, 'source_stable': True,
        'claim_boundary': (
            'Counts are coverage of one retained reconstruction and its input selection. '
            'Inferred columns/UV are not calibrated eye fields. Unequal counts do not '
            'identify the cause of behavioral bias or justify gain normalization. '
            'Type labels and signed edges do not validate neuronal physiology.'
        ),
    }
    run = ROOT / 'outputs/visual-interface-audit' / datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ')
    run.mkdir(parents=True, exist_ok=False)
    (run / 'audit.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({'output': str(run / 'audit.json'),
                      'retinal_sides': {side: {key: value for key, value in data.items()
                                             if key != 'outgoing_edge_target_types'}
                                        for side, data in receptor_records.items()},
                      'lamina_injected_count': len(lamina),
                      'visual_populations': population_records}, indent=2))


if __name__ == '__main__':
    main()
