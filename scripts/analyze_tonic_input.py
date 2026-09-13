"""Independently audit recorded tonic trials and summarize anatomical populations."""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import UTC, datetime
import hashlib
import json
from pathlib import Path

import numpy as np
import pyarrow.feather as feather

ROOT = Path(__file__).resolve().parents[1]


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def sha_array(array: np.ndarray) -> str:
    array = np.ascontiguousarray(array)
    h = hashlib.sha256()
    h.update(str(array.dtype).encode('ascii'))
    h.update(str(tuple(array.shape)).encode('ascii'))
    h.update(memoryview(array).cast('B'))
    return h.hexdigest()


def require(value: bool, message: str) -> None:
    if not value:
        raise ValueError(message)


def main(run_dir: Path) -> None:
    run = json.loads((run_dir / 'run.json').read_text())
    require(run['status'] == 'completed' and len(run['conditions']) == 24, 'Incomplete run')
    manifest = json.loads((run_dir / 'evidence-manifest.json').read_text())
    for item in manifest['files']:
        path = (run_dir / item['path']).resolve()
        require(path.is_relative_to(run_dir.resolve()), 'Evidence path escapes run')
        require(sha_file(path) == item['sha256'], f'Evidence hash mismatch: {path}')
    with np.load(run_dir / 'inputs.npz', allow_pickle=False) as bundle:
        inputs = {name: bundle[name] for name in bundle.files}
    annotation_path = ROOT / '.runtime/brain/data/annotations.feather'
    require(sha_file(annotation_path) == run['provenance']['before']['annotations']['sha256'],
            'Annotation source differs from experiment')
    table = feather.read_table(annotation_path, columns=['bodyId', 'type']).to_pandas().set_index('bodyId')
    require(table.index.is_unique, 'Source IDs not unique')
    ids = inputs['graph_root_ids']
    types = table.loc[ids, 'type'].fillna('unknown').to_numpy()
    groups = {'R1-R6': ['R1-R6'], 'injected_lamina': ['L1', 'L2', 'L3', 'L5'],
              'T4': ['T4a', 'T4b', 'T4c', 'T4d'], 'T5': ['T5a', 'T5b', 'T5c', 'T5d']}
    groups.update({name: [name] for name in [
        'L1', 'L2', 'L3', 'L4', 'L5', 'DNa02', 'DNp09', 'MDN', 'MN9', 'DNp20', 'DNpe017']})
    records, stable, totals = [], {}, {}
    checked_steps = 0
    for condition in run['conditions']:
        trace = json.loads((run_dir / condition['raw_trace']['path']).read_text())
        observations = trace['observations']
        require(len(observations) == 50, 'Wrong observation count')
        light = inputs['luminance_' + trace['stimulus_id']]
        require(light.dtype == np.float32 and sha_array(light) == trace['input_luminance_sha256'],
                'Recorded input differs from exact saved array')
        for index, observation in enumerate(observations):
            require(abs(observation['sim_time_s'] - (index + 1) * .02) < 1e-9,
                    'Wrong observation time')
            steps = observation['applied_input_steps']
            require(len(steps) == 4, 'Missing 5 ms input')
            for offset, step in enumerate(steps):
                require(step['retina_luminance_sha256'] == sha_array(light), 'Input hash mismatch')
                require(abs(step['start_sim_time_s'] - (index * 4 + offset) * .005) < 1e-9,
                        'Wrong input timing')
                require(step['lamina_bias_requested_model_units'] == trace['lamina_bias_model_units'],
                        'Wrong declared intervention')
                checked_steps += 1
        with np.load(run_dir / trace['per_cell_counts']['path'], allow_pickle=False) as saved:
            total, late = saved['total_spike_counts'], saved['late_window_spike_counts']
            require(np.array_equal(saved['graph_root_id'], ids), 'Cell identity mismatch')
            require(np.array_equal(saved['graph_index'], np.arange(len(ids))), 'Cell index mismatch')
        require(sha_array(total) == trace['per_cell_counts']['total_counts_sha256'], 'Total count hash')
        require(sha_array(late) == trace['per_cell_counts']['late_counts_sha256'], 'Late count hash')
        require(int(total.sum()) == sum(obs['spikes_interval'] for obs in observations), 'Total conservation')
        require(int(late.sum()) == sum(obs['spikes_interval'] for obs in observations if obs['sim_time_s'] > .5),
                'Late-window conservation')
        populations = {}
        for name, labels in groups.items():
            selected = late[np.isin(types, labels)]
            populations[name] = {'cells': len(selected), 'late_spikes': int(selected.sum()),
                                 'late_spiking_cells': int(np.count_nonzero(selected)),
                                 'mean_rate_hz': float(selected.sum() / (.5 * len(selected)))}
        records.append({'condition': trace['name'], 'bias': trace['lamina_bias_model_units'],
                        'stimulus': trace['stimulus_id'], 'repeat_of': trace['repeat_of'],
                        'populations': populations,
                        'adapter_turn': float(np.mean([obs['decoder']['adapter_turn'] for obs in observations
                                                       if obs['sim_time_s'] > .5]))})
        comparison = deepcopy(observations)
        for obs in comparison:
            obs.pop('kernel_wall_seconds')
            for step in obs['applied_input_steps']:
                step.pop('kernel_wall_seconds')
        stable[trace['name']] = comparison
        totals[trace['name']] = (total, late)
        if trace['repeat_of']:
            base = trace['repeat_of']
            require(comparison == stable[base], 'Repeated full observations differ')
            require(all(np.array_equal(a, b) for a, b in zip(totals[base], (total, late))), 'Repeat cells differ')
    zero_six = {}
    for name in ['dark', 'annotation_left', 'annotation_right', 'bilateral', 'world_beacon_neg90', 'world_beacon_pos90']:
        zero_six[name] = all(np.array_equal(a, b) for a, b in zip(totals['bias_0_' + name], totals['bias_6_' + name]))
    report = {'schema': 'flybrain.tonic_population_audit.v1', 'run_id': run_dir.name,
              'checked_evidence_files': len(manifest['files']), 'checked_5ms_inputs': checked_steps,
              'exact_repeats': 6, 'bias_0_6_exact_total_and_late_cell_counts': zero_six,
              'conditions': records, 'analysis_source_sha256': sha_file(Path(__file__)),
              'run_manifest_sha256': sha_file(run_dir / 'evidence-manifest.json'),
              'claim_boundary': 'Post hoc anatomical aggregation; descriptive, not new held-out physiology evidence.'}
    output = run_dir / ('population-audit-' + datetime.now(UTC).strftime('%Y%m%dT%H%M%S%fZ') + '.json')
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    print(json.dumps({'output': str(output), 'checked_inputs': checked_steps, 'bias_0_6_equal': zero_six,
                      'rates_at_bias12': [{'stimulus': row['stimulus'], 'turn': row['adapter_turn'],
                                           **{name: row['populations'][name]['mean_rate_hz']
                                              for name in ['R1-R6', 'injected_lamina', 'T4', 'T5']}}
                                          for row in records if row['bias'] == 12 and not row['repeat_of']]}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir', type=Path)
    main(parser.parse_args().run_dir)
