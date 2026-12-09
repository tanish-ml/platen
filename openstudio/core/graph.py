"""Versioned copy-on-write state graph and atomic transaction lifecycle manager."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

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

    @property
    def state(self) -> StateT:
        """Return the active state instance."""
        return self._state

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

        Yields
        ------
        StateT
            Mutable working state for the duration of the ``with`` block.

        Raises
        ------
        InvalidTransactionError
            Raised when attempting to nest transactions on the same state graph.
        """
        if self._version >= 0:
            raise NotImplementedError(
                "Phase 0 stub: VersionedStateGraph.transaction is implemented in Phase 1."
            )
        yield self._state

    def inspect_history(self) -> list[dict[str, Any]]:
        """Serialize committed transaction history into JSON-compatible dictionaries.

        Returns
        -------
        list[dict[str, Any]]
            Ordered list of serialized ``TransactionRecord`` dictionaries.
        """
        raise NotImplementedError(
            "Phase 0 stub: VersionedStateGraph.inspect_history is implemented in Phase 1."
        )


__all__ = ["StateDiff", "TransactionRecord", "VersionedStateGraph"]
