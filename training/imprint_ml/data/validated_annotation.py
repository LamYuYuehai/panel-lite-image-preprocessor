"""Private runtime ownership for one fully validated annotation snapshot.

Only dataset preparation creates these capabilities. Ordinary public dictionaries
still take the renderer's full per-call validator. A JSON flag is never trusted.
This is an ownership boundary, not a sandbox against hostile Python introspection.
"""
from __future__ import annotations
import copy
import weakref

from imprint_ml.contracts.learning_workspace import AnnotationError, validate_annotation


def _capability_api():
    snapshots = weakref.WeakKeyDictionary()

    class ValidatedAnnotation:
        __slots__ = ('__weakref__',)

        def __new__(cls):
            raise TypeError('Validated annotations require the validating factory')

    def seal(annotation):
        # The caller's mutable dict is never the trusted snapshot. In prepare's
        # path-input loop the old parsed dict is released as soon as this returns.
        snapshot = copy.deepcopy(annotation)
        validate_annotation(snapshot)
        token = object.__new__(ValidatedAnnotation)
        snapshots[token] = (snapshot, snapshot['photo_id'], snapshot['source_pixel_sha256'])
        return token

    def is_capability(value):
        return type(value) is ValidatedAnnotation

    def read(token, photo=None):
        if not is_capability(token):
            raise AnnotationError('Expected an opaque validated annotation capability')
        record = snapshots.get(token)
        if record is None:
            raise AnnotationError('Unregistered validated annotation capability')
        snapshot, photo_id, pixel_sha256 = record
        if photo is not None:
            # The original renderer passed both frame arguments on every call.
            # They remain mandatory checks even after full structural validation.
            if photo['photo_id'] != photo_id or photo['source']['pixel_sha256'] != pixel_sha256:
                raise AnnotationError('Validated annotation photo/source frame mismatch')
        return snapshot

    return seal, is_capability, read


validated_annotation, _is_validated_annotation, _read_validated_annotation = _capability_api()
