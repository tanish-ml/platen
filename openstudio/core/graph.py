"""Versioned copy-on-write state graph and atomic transaction lifecycle manager."""

from __future__ import annotations

import copy
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

from openstudio.core.errors import InvalidTransactionError

StateT = TypeVar("StateT")


@dataclass(frozen=True, slots=True)
class StateDiff:
    """Represent structural node changes produced by a committed state transaction.

    Parameters
    ----------
    added : tuple[str, ...], default=()
        Identifiers of nodes added during the transaction.
    modified : tuple[str, ...], default=()
        Identifiers of nodes mutated during the transaction.
    removed : tuple[str, ...], default=()
        Identifiers of nodes deleted during the transaction.
    """

    added: tuple[str, ...] = ()
    modified: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()

    @property
    def is_empty(self) -> bool:
        """Return ``True`` when no nodes were added, modified, or removed."""
        return not (self.added or self.modified or self.removed)

    def to_dict(self) -> dict[str, list[str]]:
        """Return a JSON-compatible dictionary of the diff.

        Returns
        -------
        dict[str, list[str]]
            Mapping with ``added``, ``modified`` and ``removed`` lists.
        """
        return {
            "added": list(self.added),
            "modified": list(self.modified),
            "removed": list(self.removed),
        }


@dataclass(frozen=True, slots=True)
class TransactionRecord:
    """Record metadata and structural diffs for a single committed transaction.

    Parameters
    ----------
    version : int
        Monotonically increasing state version number after commit.
    label : str
        Human- or agent-supplied transaction description.
    timestamp : float
        UTC Unix epoch timestamp at commit time.
    diff : StateDiff
        Structural node additions, modifications, and removals.
    """

    version: int
    label: str
    timestamp: float
    diff: StateDiff

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-compatible dictionary of the record.

        Returns
        -------
        dict[str, Any]
            Serialized record including the nested diff dictionary.
        """
        return {
            "version": self.version,
            "label": self.label,
            "timestamp": self.timestamp,
            "diff": self.diff.to_dict(),
        }


class VersionedStateGraph(Generic[StateT]):
    """Manage copy-on-write snapshots, invariant checks, and atomic rollback for ``StateT``.

    Parameters
    ----------
    initial_state : StateT
        Initial root state value managed by the graph.
    clone_fn : Callable[[StateT], StateT] or None, default=None
        Optional custom deep-copy function used before opening a transaction.
    diff_fn : Callable[[StateT, StateT], StateDiff] or None, default=None
        Optional structural diff computer comparing pre- and post-transaction states.
    """

    def __init__(
        self,
        initial_state: StateT,
        *,
        clone_fn: Callable[[StateT], StateT] | None = None,
        diff_fn: Callable[[StateT, StateT], StateDiff] | None = None,
    ) -> None:
        self._state: StateT = initial_state
        self._clone_fn: Callable[[StateT], StateT] | None = clone_fn
        self._diff_fn: Callable[[StateT, StateT], StateDiff] | None = diff_fn
        self._version: int = 0
        self._in_transaction: bool = False
        self._history: list[TransactionRecord] = []
        self._snapshots: dict[int, StateT] = {}
        self._undo_stack: list[tuple[int, StateT]] = []
        self._redo_stack: list[tuple[int, StateT]] = []

    def _clone(self, state: StateT) -> StateT:
        """Clone ``state`` using the configured ``clone_fn`` or ``copy.deepcopy``."""
        if self._clone_fn is not None:
            return self._clone_fn(state)
        return copy.deepcopy(state)

    @property
    def state(self) -> StateT:
        """Return the active state instance."""
        return self._state

    def restore_state(self, snapshot: StateT) -> None:
        """Restore the active state directly from a cloned snapshot."""
        self._state = self._clone(snapshot)

    @property
    def version(self) -> int:
        """Return the current committed state version counter."""
        return self._version

    @property
    def in_transaction(self) -> bool:
        """Return ``True`` while an atomic transaction block is active."""
        return self._in_transaction

    @property
    def history(self) -> tuple[TransactionRecord, ...]:
        """Return an immutable tuple of committed transaction records."""
        return tuple(self._history)

    @contextmanager
    def transaction(
        self,
        label: str = "edit",
        *,
        validator: Callable[[StateT], None] | None = None,
        on_commit: Callable[[TransactionRecord, StateT], None] | None = None,
        on_rollback: Callable[[BaseException, StateT], None] | None = None,
    ) -> Iterator[StateT]:
        """Execute mutations inside an atomic copy-on-write transaction context.

        Parameters
        ----------
        label : str, default="edit"
            Descriptive label recorded in transaction history and IPC diffs.
        validator : Callable[[StateT], None] or None, default=None
            Post-mutation invariant hook; raising any exception rolls back the snapshot.
        on_commit : Callable[[TransactionRecord, StateT], None] or None, default=None
            Callback invoked immediately after a validated transaction commits.
        on_rollback : Callable[[BaseException, StateT], None] or None, default=None
            Telemetry callback invoked after rollback; its own errors are suppressed.

        Yields
        ------
        StateT
            Mutable working state for the duration of the ``with`` block.

        Raises
        ------
        InvalidTransactionError
            Raised when attempting to nest transactions on the same state graph.
        """
        if self._in_transaction:
            raise InvalidTransactionError(
                "Nested transaction detected on the same state graph.",
                remediation=(
                    "Do not nest `with proj.transaction():` blocks; combine mutations "
                    "into a single transaction or execute sequentially."
                ),
                details={"version": self._version},
            )
        snapshot = self._clone(self._state)
        self._in_transaction = True
        try:
            yield self._state
            if validator is not None:
                validator(self._state)
        except BaseException as exc:
            self._state = snapshot
            self._in_transaction = False
            if on_rollback is not None:
                with suppress(Exception):
                    on_rollback(exc, self._state)
            raise
        if self._version not in self._snapshots:
            self._snapshots[self._version] = snapshot
        self._undo_stack.append((self._version, snapshot))
        self._redo_stack.clear()
        diff = self._compute_diff(snapshot, self._state)
        self._version += 1
        self._snapshots[self._version] = self._clone(self._state)
        record = TransactionRecord(
            version=self._version, label=label, timestamp=time.time(), diff=diff
        )
        self._history.append(record)
        self._in_transaction = False
        if on_commit is not None:
            on_commit(record, self._state)

    def undo(self) -> bool:
        """Revert the active state to the immediately preceding committed snapshot.

        Returns
        -------
        bool
            ``True`` if an undo step was applied, ``False`` when already at the initial state.

        Raises
        ------
        InvalidTransactionError
            Raised if called while a transaction is currently open.
        """
        if self._in_transaction:
            raise InvalidTransactionError(
                "Cannot call undo() while a transaction is active.",
                remediation="Exit the `with proj.transaction():` block before calling undo().",
            )
        if not self._undo_stack:
            return False
        self._redo_stack.append((self._version, self._clone(self._state)))
        prev_version, prev_state = self._undo_stack.pop()
        self._version = prev_version
        self._state = self._clone(prev_state)
        return True

    def redo(self) -> bool:
        """Re-apply the most recently undone state snapshot.

        Returns
        -------
        bool
            ``True`` if a redo step was applied, ``False`` when no undone snapshots exist.

        Raises
        ------
        InvalidTransactionError
            Raised if called while a transaction is currently open.
        """
        if self._in_transaction:
            raise InvalidTransactionError(
                "Cannot call redo() while a transaction is active.",
                remediation="Exit the `with proj.transaction():` block before calling redo().",
            )
        if not self._redo_stack:
            return False
        self._undo_stack.append((self._version, self._clone(self._state)))
        next_version, next_state = self._redo_stack.pop()
        self._version = next_version
        self._state = self._clone(next_state)
        return True

    def diff_versions(self, v1: int, v2: int) -> StateDiff:
        """Compute the structural ``StateDiff`` between two committed version snapshots.

        Parameters
        ----------
        v1 : int
            Baseline version number (for example ``0``).
        v2 : int
            Target version number to compare against ``v1``.

        Returns
        -------
        StateDiff
            Added, modified, and removed node identifiers from ``v1`` to ``v2``.

        Raises
        ------
        KeyError
            Raised when either version number has no recorded snapshot.
        """
        if v1 not in self._snapshots:
            raise KeyError(
                f"Version {v1} not found in snapshot history (available: {sorted(self._snapshots)})"
            )
        if v2 not in self._snapshots:
            raise KeyError(
                f"Version {v2} not found in snapshot history (available: {sorted(self._snapshots)})"
            )
        return self._compute_diff(self._snapshots[v1], self._snapshots[v2])

    def _compute_diff(self, before: StateT, after: StateT) -> StateDiff:
        """Compute the structural diff between two states."""
        if self._diff_fn is not None:
            return self._diff_fn(before, after)
        if isinstance(before, Mapping) and isinstance(after, Mapping):
            added = tuple(sorted(str(k) for k in after if k not in before))
            removed = tuple(sorted(str(k) for k in before if k not in after))
            modified = tuple(sorted(str(k) for k in after if k in before and before[k] != after[k]))
            return StateDiff(added=added, modified=modified, removed=removed)
        return StateDiff()

    def inspect_history(self) -> list[dict[str, Any]]:
        """Serialize committed transaction history into JSON-compatible dictionaries.

        Returns
        -------
        list[dict[str, Any]]
            Ordered list of serialized ``TransactionRecord`` dictionaries.
        """
        return [record.to_dict() for record in self._history]


__all__ = ["StateDiff", "TransactionRecord", "VersionedStateGraph"]
