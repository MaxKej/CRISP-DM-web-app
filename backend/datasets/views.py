import json
from django.http import HttpResponse

from rest_framework import generics, status
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Dataset, DatasetColumnType
from .charts import create_chart

from .serializers import (
    DatasetSerializer,
    DatasetColumnTypeSerializer,
    RemoveColumnsSerializer,
    RemoveRowsSerializer,
    RemoveOutliersSerializer,
    FillMissingValuesSerializer,
    CreateSyntheticColumnSerializer,
    TargetColumnSerializer,
    ModelingSerializer,
)

from .profiling import (
    load_prepared_dataset,
    profile_dataset,
    get_correlation_matrix,
    get_target_correlations,
)

from .preparation import (
    remove_columns,
    remove_empty_rows,
    remove_duplicate_rows,
    remove_outliers,
    fill_missing_values,
    create_synthetic_column,
)

from .pipeline import (
    save_pipeline_operation,
    get_pipeline_history,
    undo_last_pipeline_operation,
    reset_pipeline,
)

from .regression import train_regression_model
from .classification import train_classification_model

from .reporting import generate_model_report

class DatasetListCreateView(generics.ListCreateAPIView):
    serializer_class = DatasetSerializer
    parser_classes = [MultiPartParser, FormParser]

    def get_queryset(self):
        queryset = Dataset.objects.filter(
            project__owner=self.request.user
        ).order_by("-updated_at")

        project_id = self.request.query_params.get("project")

        if project_id:
            queryset = queryset.filter(
                project_id=project_id
            )

        return queryset

    def perform_create(self, serializer):
        project = serializer.validated_data["project"]

        if project.owner != self.request.user:
            raise PermissionDenied(
                "Nie masz dostępu do tego projektu."
            )

        serializer.save()


class DatasetDetailView(generics.RetrieveDestroyAPIView):
    serializer_class = DatasetSerializer

    def get_queryset(self):
        return Dataset.objects.filter(
            project__owner=self.request.user
        )

    def perform_destroy(self, instance: Dataset):
        file = instance.file
        prepared_file = instance.prepared_file

        instance.delete()

        if file:
            file.delete(save=False)

        if prepared_file:
            prepared_file.delete(save=False)

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()

        self.perform_destroy(instance)

        return Response(
            {
                "detail": "Dataset został usunięty."
            },
            status=status.HTTP_200_OK,
        )


class DatasetProfileView(generics.RetrieveAPIView):
    serializer_class = DatasetSerializer

    def get_queryset(self):
        return Dataset.objects.filter(
            project__owner=self.request.user
        )

    def retrieve(self, request, *args, **kwargs):
        dataset = self.get_object()

        profile = profile_dataset(dataset)

        return Response(profile)


class ChartView(generics.RetrieveAPIView):
    def get_queryset(self):
        return Dataset.objects.filter(
            project__owner=self.request.user
        )

    def retrieve(self, request, *args, **kwargs):
        dataset = self.get_object()

        chart_type = request.query_params.get("type")
        x = request.query_params.get("x")
        y = request.query_params.get("y")
        column = request.query_params.get("column")

        if not chart_type:
            raise ValidationError(
                "Parametr 'type' jest wymagany."
            )

        try:
            chart = create_chart(
                dataset=dataset,
                chart_type=chart_type,
                x=x,
                y=y,
                column=column,
            )
        except ValueError as exc:
            raise ValidationError(str(exc)) from exc

        return Response(chart)


class DatasetPreviewView(generics.RetrieveAPIView):
    serializer_class = DatasetSerializer

    def get_queryset(self):
        return Dataset.objects.filter(
            project__owner=self.request.user
        )

    def retrieve(self, request, *args, **kwargs):
        dataset = self.get_object()

        try:
            dataframe = load_prepared_dataset(dataset)
        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        preview = dataframe.head(10)

        rows = json.loads(
            preview.to_json(
                orient="records",
                date_format="iso",
                force_ascii=False,
            )
        )

        return Response({
            "dataset_id": dataset.id,
            "dataset_name": dataset.name,
            "columns": [str(column) for column in dataframe.columns],
            "rows": rows,
            "preview_rows": len(rows),
        })


class DatasetColumnTypeListView(generics.ListAPIView):
    serializer_class = DatasetColumnTypeSerializer

    def get_queryset(self):
        dataset_id = self.kwargs["dataset_id"]

        return DatasetColumnType.objects.filter(
            dataset_id=dataset_id,
            dataset__project__owner=self.request.user,
        )


class DatasetColumnTypeDetailView(generics.GenericAPIView):
    serializer_class = DatasetColumnTypeSerializer

    def get_dataset(self):
        return generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=self.request.user,
            ),
            pk=self.kwargs["dataset_id"],
        )

    def put(self, request, *args, **kwargs):
        dataset = self.get_dataset()
        column_name = self.kwargs["column_name"]

        try:
            dataframe = load_prepared_dataset(dataset)
        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        columns = [str(column) for column in dataframe.columns]

        if column_name not in columns:
            raise ValidationError(
                {"column_name": "Kolumna nie istnieje w tym zbiorze."}
            )

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        if serializer.validated_data.get(
            "column_name", column_name
        ) != column_name:
            raise ValidationError(
                {"column_name": "Nazwa kolumny nie może być zmieniana."}
            )

        column_type, _ = DatasetColumnType.objects.update_or_create(
            dataset=dataset,
            column_name=column_name,
            defaults={
                "semantic_type": serializer.validated_data["semantic_type"],
            },
        )

        return Response(self.get_serializer(column_type).data)


class DatasetRowPreparationView(APIView):
    """Widok bazowy dla operacji usuwania wierszy."""

    operation = None

    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(project__owner=request.user),
            pk=pk,
        )

        serializer = RemoveRowsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        save = serializer.validated_data["save"]

        try:
            dataframe = load_prepared_dataset(dataset)

            result, summary = self.operation(dataframe)

            if save:
                save_pipeline_operation(
                    dataset=dataset,
                    dataframe=result,
                    summary=summary,
                )

        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        preview = json.loads(
            result.head(10).to_json(
                orient="records",
                date_format="iso",
                force_ascii=False,
            )
        )

        return Response({
            "dataset_id": dataset.id,
            "saved": save,
            "columns": [str(column) for column in result.columns],
            "rows": preview,
            "preview_rows": len(preview),
            "summary": summary,
        })


class DatasetRemoveEmptyRowsView(DatasetRowPreparationView):
    operation = staticmethod(remove_empty_rows)


class DatasetRemoveDuplicatesView(DatasetRowPreparationView):
    operation = staticmethod(remove_duplicate_rows)


class DatasetRemoveColumnsView(APIView):
    def get_dataset(self, dataset_id, user):
        return generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=user,
            ),
            pk=dataset_id,
        )

    def post(self, request, pk):
        dataset = self.get_dataset(pk, request.user)

        serializer = RemoveColumnsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        save = request.data.get("save", False)

        if not isinstance(save, bool):
            raise ValidationError({
                "save": "Wartość musi być typu boolean."
            })

        try:
            dataframe = load_prepared_dataset(dataset)

            result, summary = remove_columns(
                dataframe,
                serializer.validated_data["columns"],
            )

            if save:
                save_pipeline_operation(
                    dataset=dataset,
                    dataframe=result,
                    summary=summary,
                )

        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        preview = json.loads(
            result.head(10).to_json(
                orient="records",
                date_format="iso",
                force_ascii=False,
            )
        )

        return Response({
            "dataset_id": dataset.id,
            "saved": save,
            "columns": [str(column) for column in result.columns],
            "rows": preview,
            "preview_rows": len(preview),
            "summary": summary,
        })


class DatasetRemoveOutliersView(APIView):
    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user
            ),
            pk=pk,
        )

        serializer = RemoveOutliersSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data

        try:
            dataframe = load_prepared_dataset(dataset)

            result, summary = remove_outliers(
                dataframe=dataframe,
                columns=data["columns"],
                std_threshold=data["std_threshold"],
                custom_rules=data["custom_rules"],
            )

            if data["save"]:
                save_pipeline_operation(
                    dataset=dataset,
                    dataframe=result,
                    summary=summary,
                )

        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        preview = json.loads(
            result.head(10).to_json(
                orient="records",
                date_format="iso",
                force_ascii=False,
            )
        )

        return Response({
            "dataset_id": dataset.id,
            "saved": data["save"],
            "columns": [str(column) for column in result.columns],
            "rows": preview,
            "preview_rows": len(preview),
            "summary": summary,
        })


class DatasetFillMissingValuesView(APIView):
    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user
            ),
            pk=pk,
        )

        serializer = FillMissingValuesSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        methods = serializer.validated_data["methods"]
        save = serializer.validated_data["save"]

        try:
            dataframe = load_prepared_dataset(dataset)
            result, summary = fill_missing_values(dataframe, methods)

            if save:
                save_pipeline_operation(
                    dataset=dataset,
                    dataframe=result,
                    summary=summary,
                )

        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        preview = json.loads(
            result.head(10).to_json(
                orient="records",
                date_format="iso",
                force_ascii=False,
            )
        )

        return Response({
            "dataset_id": dataset.id,
            "saved": save,
            "columns": [str(column) for column in result.columns],
            "rows": preview,
            "preview_rows": len(preview),
            "summary": summary,
        })


class DatasetCreateSyntheticColumnView(APIView):
    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user
            ),
            pk=pk,
        )

        serializer = CreateSyntheticColumnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data
        save = data["save"]

        try:
            dataframe = load_prepared_dataset(dataset)

            result, summary = create_synthetic_column(
                dataframe=dataframe,
                name=data["name"],
                left_column=data["left_column"],
                operator=data["operator"],
                right_column=data["right_column"],
            )

            if save:
                save_pipeline_operation(
                    dataset=dataset,
                    dataframe=result,
                    summary=summary,
                )

        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        preview = json.loads(
            result.head(10).to_json(
                orient="records",
                date_format="iso",
                force_ascii=False,
            )
        )

        return Response({
            "dataset_id": dataset.id,
            "saved": save,
            "columns": [str(column) for column in result.columns],
            "rows": preview,
            "preview_rows": len(preview),
            "summary": summary,
        })


class DatasetTargetView(APIView):
    def get(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(project__owner=request.user),
            pk=pk,
        )

        return Response({
            "dataset_id": dataset.id,
            "target_column": dataset.target_column or None,
        })

    def put(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(project__owner=request.user),
            pk=pk,
        )

        serializer = TargetColumnSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        target = serializer.validated_data["target_column"]

        if target:
            try:
                dataframe = load_prepared_dataset(dataset)
            except (ValueError, OSError) as exc:
                raise ValidationError(str(exc)) from exc

            if target not in dataframe.columns:
                raise ValidationError({
                    "target_column": f"Nie znaleziono kolumny '{target}'."
                })

        dataset.target_column = target
        dataset.save(update_fields=["target_column", "updated_at"])

        return Response({
            "dataset_id": dataset.id,
            "target_column": dataset.target_column or None,
        })


class DatasetCorrelationMatrixView(APIView):
    def get(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(project__owner=request.user),
            pk=pk,
        )

        try:
            result = get_correlation_matrix(dataset)
        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        return Response(result)


class DatasetTargetCorrelationsView(APIView):
    def get(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(project__owner=request.user),
            pk=pk,
        )

        try:
            result = get_target_correlations(dataset)
        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        return Response(result)


class DatasetModelingView(APIView):
    """Widok uruchamiający trenowanie modelu."""

    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user,
            ),
            pk=pk,
        )

        if not dataset.target_column:
            raise ValidationError({
                "target_column": (
                    "Przed rozpoczęciem modelowania "
                    "wybierz zmienną docelową w Data Understanding."
                )
            })

        serializer = ModelingSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        data = serializer.validated_data

        try:
            dataframe = load_prepared_dataset(dataset)

            if data["task_type"] == "regression":
                result = train_regression_model(
                    dataframe=dataframe,
                    target_column=dataset.target_column,
                    model_type=data["model_type"],
                    excluded_features=data["excluded_features"],
                    model_params=data.get("model_params", {}),
                )
            else:
                result = train_classification_model(
                    dataframe=dataframe,
                    target_column=dataset.target_column,
                    model_type=data["model_type"],
                    excluded_features=data["excluded_features"],
                    model_params=data.get("model_params", {}),
                )

        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        return Response({
            "dataset_id": dataset.id,
            "dataset_name": dataset.name,
            **result,
        })


class DatasetPipelineHistoryView(APIView):
    """
    Zwraca historię operacji Data Preparation.
    """

    def get(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user,
            ),
            pk=pk,
        )

        history = get_pipeline_history(dataset)

        return Response({
            "dataset_id": dataset.id,
            "dataset_name": dataset.name,
            "operations_count": len(history),
            "operations": history,
            "can_undo": len(history) > 0,
        })


class DatasetPipelineUndoView(APIView):
    """
    Cofa ostatnią zapisaną operację Data Preparation.
    """

    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user,
            ),
            pk=pk,
        )

        try:
            undone_operation = undo_last_pipeline_operation(dataset)
        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        history = get_pipeline_history(dataset)

        return Response({
            "dataset_id": dataset.id,
            "detail": "Ostatnia operacja została cofnięta.",
            "undone_operation": undone_operation,
            "operations": history,
            "operations_count": len(history),
            "can_undo": len(history) > 0,
        })


class DatasetPipelineResetView(APIView):
    """
    Przywraca oryginalny zbiór danych i czyści historię.
    """

    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user,
            ),
            pk=pk,
        )

        try:
            reset_pipeline(dataset)
        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        return Response({
            "dataset_id": dataset.id,
            "detail": "Przywrócono oryginalny zbiór danych.",
            "operations": [],
            "operations_count": 0,
            "can_undo": False,
        })


class DatasetReportView(APIView):
    """
    Generuje raport PDF z modelowania i ewaluacji.
    """

    def post(self, request, pk):
        dataset = generics.get_object_or_404(
            Dataset.objects.filter(
                project__owner=request.user,
            ),
            pk=pk,
        )

        model_result = request.data.get("model_result")

        if not isinstance(model_result, dict):
            raise ValidationError({
                "model_result": (
                    "Wynik modelowania jest wymagany "
                    "i musi być obiektem JSON."
                )
            })

        result_dataset_id = model_result.get("dataset_id")

        if (
            result_dataset_id is not None
            and str(result_dataset_id) != str(dataset.pk)
        ):
            raise ValidationError({
                "model_result": (
                    "Wynik modelowania nie należy do tego zbioru danych."
                )
            })

        try:
            pdf_content = generate_model_report(
                dataset=dataset,
                model_result=model_result,
            )

        except (ValueError, OSError) as exc:
            raise ValidationError(str(exc)) from exc

        response = HttpResponse(
            pdf_content,
            content_type="application/pdf",
        )

        response["Content-Disposition"] = (
            f'attachment; filename="raport_crisp_dm_{dataset.pk}.pdf"'
        )

        return response
