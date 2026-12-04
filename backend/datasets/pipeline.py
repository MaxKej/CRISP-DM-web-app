from copy import deepcopy
from datetime import datetime, timezone
from uuid import uuid4

from django.core.files.base import ContentFile

from .preparation import save_prepared_dataset


def get_pipeline_history(dataset):
    """
    Zwraca historię operacji bez wewnętrznych danych snapshotów.
    """
    state = dataset.preparation_state or {}
    operations = state.get("operations", [])

    return [
        {
            key: value
            for key, value in operation.items()
            if key != "_snapshot"
        }
        for operation in operations
    ]


def create_pipeline_snapshot(dataset):
    """
    Zapisuje kopię aktualnego prepared_file.

    Jeśli dataset nie ma jeszcze przygotowanego pliku,
    zapamiętuje informację, że poprzednim stanem był plik oryginalny.
    """
    if not dataset.prepared_file:
        return {
            "had_prepared_file": False,
            "path": None,
        }

    storage = dataset.prepared_file.storage

    with storage.open(dataset.prepared_file.name, "rb") as file:
        content = file.read()

    snapshot_path = (
        f"datasets/pipeline/{dataset.pk}/{uuid4().hex}.csv"
    )

    saved_path = storage.save(
        snapshot_path,
        ContentFile(content),
    )

    return {
        "had_prepared_file": True,
        "path": saved_path,
    }


def add_pipeline_operation(dataset, summary, snapshot=None):
    """
    Dodaje operację do historii pipeline.
    """
    state = deepcopy(dataset.preparation_state or {})
    operations = state.setdefault("operations", [])

    operation = {
        "id": str(uuid4()),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "summary": summary,
    }

    if snapshot is not None:
        operation["_snapshot"] = snapshot

    operations.append(operation)

    dataset.preparation_state = state
    dataset.save(update_fields=["preparation_state", "updated_at"])

    return operation


def save_pipeline_operation(dataset, dataframe, summary):
    """
    Zapisuje snapshot poprzedniego stanu, a następnie
    nowy przygotowany zbiór danych i operację w historii.
    """
    snapshot = create_pipeline_snapshot(dataset)

    try:
        save_prepared_dataset(dataset, dataframe)
    except Exception:
        # Snapshot pozostaje dostępny, jeśli zapis nowego pliku
        # nie powiedzie się. Nie usuwamy kopii odzyskiwania.
        raise

    add_pipeline_operation(
        dataset=dataset,
        summary=summary,
        snapshot=snapshot,
    )


def undo_last_pipeline_operation(dataset):
    """
    Cofa ostatnią operację Data Preparation.

    Można wywoływać wielokrotnie, aż do stanu oryginalnego pliku.
    """
    state = deepcopy(dataset.preparation_state or {})
    operations = state.get("operations", [])

    if not operations:
        raise ValueError("Brak operacji, które można cofnąć.")

    operation = operations[-1]
    snapshot = operation.get("_snapshot")

    if snapshot is None:
        raise ValueError(
            "Ta operacja pochodzi ze starszej historii i nie ma "
            "zapisanego snapshotu. Możesz użyć resetu danych."
        )

    storage = dataset._meta.get_field("prepared_file").storage

    # Odczytujemy snapshot przed usunięciem aktualnego pliku.
    if snapshot["had_prepared_file"]:
        snapshot_path = snapshot.get("path")

        if not snapshot_path or not storage.exists(snapshot_path):
            raise ValueError(
                "Nie znaleziono pliku snapshotu. "
                "Nie można cofnąć tej operacji."
            )

        with storage.open(snapshot_path, "rb") as file:
            content = file.read()

        if dataset.prepared_file:
            dataset.prepared_file.delete(save=False)

        dataset.prepared_file.save(
            f"dataset_{dataset.pk}_prepared.csv",
            ContentFile(content),
            save=False,
        )

    else:
        # Poprzednim stanem był oryginalny plik.
        if dataset.prepared_file:
            dataset.prepared_file.delete(save=False)

    # Usuwamy cofniętą operację z aktywnej historii.
    operations.pop()
    state["operations"] = operations

    dataset.preparation_state = state
    dataset.save(
        update_fields=[
            "prepared_file",
            "preparation_state",
            "updated_at",
        ]
    )

    # Snapshot nie jest już potrzebny po poprawnym cofnięciu.
    snapshot_path = snapshot.get("path")

    if snapshot_path and storage.exists(snapshot_path):
        storage.delete(snapshot_path)

    return {
        key: value
        for key, value in operation.items()
        if key != "_snapshot"
    }


def clear_pipeline_history(dataset):
    """
    Usuwa snapshoty i czyści historię operacji.
    """
    state = deepcopy(dataset.preparation_state or {})
    operations = state.get("operations", [])

    storage = dataset._meta.get_field("prepared_file").storage

    for operation in operations:
        snapshot = operation.get("_snapshot")

        if not snapshot:
            continue

        snapshot_path = snapshot.get("path")

        if snapshot_path and storage.exists(snapshot_path):
            storage.delete(snapshot_path)

    state["operations"] = []

    dataset.preparation_state = state

    dataset.save(
        update_fields=["preparation_state", "updated_at"]
    )


def reset_pipeline(dataset):
    """
    Przywraca oryginalny plik i usuwa historię przygotowania danych.
    """
    if dataset.prepared_file:
        dataset.prepared_file.delete(save=False)

    clear_pipeline_history(dataset)

    dataset.save(
        update_fields=["prepared_file", "updated_at"]
    )