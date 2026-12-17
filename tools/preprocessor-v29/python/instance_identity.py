"""Scoped stable instance identity with gated one-to-one center association.

Appearance mode and physical role never define identity. The caller supplies a
frame key for one consistent coordinate system and retains the returned state.
No sample IDs, reference centers or final polygon sorting are identity inputs.
"""
from __future__ import annotations

import copy
import hashlib
import math
import numpy as np
from scipy.optimize import linear_sum_assignment
from scipy.spatial import cKDTree

VERSION = 'instance-identity-1.0.0'


def _center(c):
    value = c.get('observedCenter', c.get('seed', c.get('center')))
    q = np.asarray(value, np.float64)
    if q.shape != (2,) or not np.all(np.isfinite(q)):
        raise ValueError('Each identity candidate needs a finite observedCenter or seed')
    return q


def _class(c):
    value = c.get('visualClass')
    return 'unknown' if value is None else str(value)


def _pitch(c):
    value = c.get('localPitch', c.get('pitch', 0))
    try:
        value = float(value)
    except (ValueError, TypeError):
        value = 0.
    return value if np.isfinite(value) and value > 0 else 0.


def assign_instance_ids(candidates, prior=None, frame_key=''):
    """Return ``(copied_candidates, state)``.

    ``prior`` is the state returned by this function, or a list of previous
    accepted candidates in the same frame. States from a different frame are
    ignored. Centers must use the same units/frame in both calls; callers that
    change ROI or resolution should key that full frame or use source centers.
    Existing unique instanceId values are retained within the declared frame.
    """
    key = str(frame_key)
    prefix = hashlib.sha256(key.encode('utf-8')).hexdigest()[:12]
    out = [copy.copy(c) for c in candidates]
    centers = [_center(c) for c in out]
    if isinstance(prior, dict):
        same_frame = prior.get('frameKey') == key
        records = list(prior.get('instances', [])) if same_frame else []
        counter = int(prior.get('nextCounter', 1)) if same_frame else 1
    else:
        same_frame = True
        records = list(prior or [])
        counter = 1
    prior_ids = [str(c['instanceId']) for c in records]
    if len(prior_ids) != len(set(prior_ids)):
        raise ValueError('Prior instance identity state contains duplicate IDs')
    previous_centers = [_center(c) for c in records]
    previous_by_id = {identity: i for i, identity in enumerate(prior_ids)}
    used = set()
    reserved = set()
    reassigned_duplicates = []
    # Do not carry foreign-frame IDs through a state/frame change.
    for i, c in enumerate(out):
        identity = c.get('instanceId') if same_frame else None
        if identity is None or not str(identity):
            c.pop('instanceId', None)
            continue
        identity = str(identity)
        if identity in used:
            c.pop('instanceId', None)
            reassigned_duplicates.append(dict(candidateIndex=i, instanceId=identity))
            continue
        c['instanceId'] = identity
        used.add(identity)
        if identity in previous_by_id:
            reserved.add(previous_by_id[identity])

    # Recover the monotonic counter if prior records were provided as a list.
    for identity in used | set(prior_ids):
        start = 'inst-'+prefix+'-'
        if identity.startswith(start):
            try:
                counter = max(counter, int(identity[len(start):])+1)
            except ValueError:
                pass
    unmatched = [i for i, c in enumerate(out) if 'instanceId' not in c]
    eligible_prior = [i for i in range(len(records)) if i not in reserved]
    edges = {}
    reverse = {}
    if unmatched and eligible_prior:
        tree = cKDTree(np.asarray([previous_centers[j] for j in eligible_prior]))
        for i in unmatched:
            gate = float(out[i].get('associationMaxDistance', max(1.5, .35*_pitch(out[i]))))
            if not np.isfinite(gate) or gate <= 0:
                raise ValueError('associationMaxDistance must be finite and positive')
            ci = _class(out[i])
            for local in tree.query_ball_point(centers[i], gate):
                j = eligible_prior[int(local)]
                cj = _class(records[j])
                if ci != 'unknown' and cj != 'unknown' and ci != cj:
                    continue
                distance = float(np.linalg.norm(centers[i]-previous_centers[j]))
                cost = distance/gate + (.02 if ci != cj else 0)
                edges.setdefault(i, {})[j] = cost
                reverse.setdefault(j, []).append(i)

    association = []
    visited = set()
    # Local connected bipartite components keep memory bounded for large arrays;
    # the usual isolated 1:1 association is a 1x2 problem, not an N² matrix.
    for initial in sorted(edges):
        if initial in visited:
            continue
        new_set, old_set = set(), set()
        todo = [initial]
        while todo:
            i = todo.pop()
            if i in new_set:
                continue
            new_set.add(i);visited.add(i)
            for j in edges.get(i, {}):
                old_set.add(j)
                todo.extend(k for k in reverse[j] if k not in new_set)
        order_key = lambda i: (str(out[i].get('candidateId', '')), _class(out[i]), float(centers[i][1]), float(centers[i][0]))
        rows = sorted(new_set, key=order_key)
        cols = sorted(old_set, key=lambda j: prior_ids[j])
        if len(rows)*(len(cols)+len(rows)) > 4_000_000:
            raise ValueError('Ambiguous identity-association component exceeds memory budget; narrow the observed-center association window')
        cost = np.full((len(rows), len(cols)+len(rows)), 1.05, np.float64)
        cost[:, :len(cols)] = 1e6
        for a, i in enumerate(rows):
            for b, j in enumerate(cols):
                if j in edges[i]:
                    cost[a, b] = edges[i][j] + 1e-12*(b+1)
        aa, bb = linear_sum_assignment(cost)
        for a, b in zip(aa, bb):
            if b >= len(cols) or cost[a, b] >= 1.05:
                continue
            i, j = rows[int(a)], cols[int(b)]
            identity = prior_ids[j]
            if identity in used:
                raise AssertionError('One-to-one identity association reused an ID')
            out[i]['instanceId'] = identity
            used.add(identity)
            association.append(dict(instanceId=identity, candidateIndex=i,
                                    centerDistance=float(np.linalg.norm(centers[i]-previous_centers[j])),
                                    normalizedCost=float(edges[i][j])))

    new_order = sorted((i for i, c in enumerate(out) if 'instanceId' not in c),
                       key=lambda i: (_class(out[i]), float(centers[i][1]), float(centers[i][0]), str(out[i].get('candidateId', ''))))
    created = []
    for i in new_order:
        identity = f'inst-{prefix}-{counter:08d}'
        while identity in used or identity in previous_by_id:
            counter += 1
            identity = f'inst-{prefix}-{counter:08d}'
        counter += 1
        out[i]['instanceId'] = identity
        used.add(identity)
        created.append(identity)
    state = dict(version=VERSION, frameKey=key, prefix=prefix, nextCounter=counter,
                 instances=[dict(instanceId=c['instanceId'], observedCenter=centers[i].tolist(),
                                 visualClass=_class(c), localPitch=_pitch(c),
                                 candidateId=c.get('candidateId')) for i, c in enumerate(out)],
                 associationAudit=dict(matched=association, created=created,
                                       duplicateProvidedIds=reassigned_duplicates,
                                       priorFrameMatched=same_frame, centersMoved=False))
    return out, state
