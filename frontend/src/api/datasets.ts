import apiClient from "./client";
import type { Dataset } from "../types/dataset";

// ============================================================
// DATASETS
// ============================================================

export const getProjectDatasets = async (
  projectId: number,
): Promise<Dataset[]> => {
  const response = await apiClient.get<Dataset[]>(
    `datasets/?project=${projectId}`,
  );

  return response.data;
};

export const createDataset = async (
  projectId: number,
  file: File,
): Promise<Dataset> => {
  const formData = new FormData();

  formData.append("project", String(projectId));
  formData.append("file", file);

  const response = await apiClient.post<Dataset>(
    "datasets/",
    formData,
    {
      headers: {
        "Content-Type": "multipart/form-data",
      },
    },
  );

  return response.data;
};

export const deleteDataset = async (
  datasetId: number,
): Promise<void> => {
  await apiClient.delete(`datasets/${datasetId}/`);
};

// ============================================================
// DATASET PROFILE
// ============================================================

export interface NumericStatistics {
  min: number;
  max: number;
  mean: number;
  median: number;
  std: number;
}

export interface QualitativeStatistics {
  most_frequent: string | null;
  most_frequent_count: number;
  top_values: {
    value: string;
    count: number;
  }[];
}

export interface ProfileColumn {
  name: string;
  data_type: string;
  semantic_type: SemanticType;
  missing_values: number;
  missing_percentage: number;
  unique_values: number;
  statistics: NumericStatistics | QualitativeStatistics | null;
}

export interface DatasetColumnType {
  id: number;
  column_name: string;
  semantic_type: SemanticType;
}

export interface DatasetProfile {
  dataset_id: number;
  dataset_name: string;
  rows: number;
  columns_count: number;
  duplicate_rows: number;
  columns: ProfileColumn[];
}

export interface DatasetPreview {
  dataset_id: number;
  dataset_name: string;
  columns: string[];
  rows: Record<string, unknown>[];
  preview_rows: number;
}

export const getDatasetProfile = async (
  datasetId: number,
): Promise<DatasetProfile> => {
  const response = await apiClient.get<DatasetProfile>(
    `datasets/${datasetId}/profile/`,
  );

  return response.data;
};

export const getDatasetPreview = async (
  datasetId: number,
): Promise<DatasetPreview> => {
  const response = await apiClient.get<DatasetPreview>(
    `datasets/${datasetId}/preview/`,
  );

  return response.data;
};

// ============================================================
// CHARTS
// ============================================================

export interface DistributionChartData {
  type: "histogram" | "bar";
  column: string;
  data: {
    bin?: string;
    category?: string;
    count: number;
  }[];
}

export interface BoxplotData {
  type: "boxplot";
  column: string;
  count: number;
  q1: number;
  median: number;
  q3: number;
  whisker_min: number;
  whisker_max: number;
  outliers: number[];
  outliers_count: number;
}

type ChartType = "histogram" | "bar" | "boxplot";
type DistributionChartType = "histogram" | "bar";

export function getDatasetChart(
  datasetId: number,
  type: DistributionChartType,
  column: string,
): Promise<DistributionChartData>;

export function getDatasetChart(
  datasetId: number,
  type: "boxplot",
  column: string,
): Promise<BoxplotData>;

export async function getDatasetChart(
  datasetId: number,
  type: ChartType,
  column: string,
): Promise<DistributionChartData | BoxplotData> {
  const response = await apiClient.get<
    DistributionChartData | BoxplotData
  >(`datasets/${datasetId}/chart/`, {
    params: {
      type,
      column,
    },
  });

  return response.data;
}

// ============================================================
// COLUMN TYPES
// ============================================================

export type SemanticType = "quantitative" | "qualitative";

export const updateDatasetColumnType = async (
  datasetId: number,
  columnName: string,
  semanticType: SemanticType,
): Promise<DatasetColumnType> => {
  const response = await apiClient.put<DatasetColumnType>(
    `datasets/${datasetId}/column-types/${encodeURIComponent(columnName)}/`,
    {
      column_name: columnName,
      semantic_type: semanticType,
    },
  );

  return response.data;
};

export const getDatasetColumnTypes = async (
  datasetId: number,
): Promise<DatasetColumnType[]> => {
  const response = await apiClient.get<DatasetColumnType[]>(
    `datasets/${datasetId}/column-types/`,
  );

  return response.data;
};

// ============================================================
// TARGET VARIABLE
// ============================================================

export interface DatasetTarget {
  dataset_id: number;
  target_column: string | null;
}

export const getDatasetTarget = async (
  datasetId: number,
): Promise<DatasetTarget> => {
  const response = await apiClient.get<DatasetTarget>(
    `datasets/${datasetId}/target/`,
  );

  return response.data;
};

export const updateDatasetTarget = async (
  datasetId: number,
  targetColumn: string,
): Promise<DatasetTarget> => {
  const response = await apiClient.put<DatasetTarget>(
    `datasets/${datasetId}/target/`,
    {
      target_column: targetColumn,
    },
  );

  return response.data;
};

// ============================================================
// CORRELATIONS
// ============================================================

export interface CorrelationMatrix {
  columns: string[];
  matrix: (number | null)[][];
}

export type TargetCorrelationMethod =
  | "pearson"
  | "cramers_v"
  | "correlation_ratio";

export interface TargetCorrelation {
  column: string;
  correlation: number | null;
  method: TargetCorrelationMethod;
}

export interface TargetCorrelations {
  target: string;
  target_type: SemanticType;
  method: "mixed";
  correlations: TargetCorrelation[];
}

export const getDatasetCorrelations = async (
  datasetId: number,
): Promise<CorrelationMatrix> => {
  const response = await apiClient.get<CorrelationMatrix>(
    `datasets/${datasetId}/correlations/`,
  );

  return response.data;
};

export const getDatasetTargetCorrelations = async (
  datasetId: number,
): Promise<TargetCorrelations> => {
  const response = await apiClient.get<TargetCorrelations>(
    `datasets/${datasetId}/target-correlations/`,
  );

  return response.data;
};

// ============================================================
// DATA PREPARATION
// ============================================================

export interface PreparationSummary {
  type: string;
  [key: string]: unknown;
}

export interface PreparationResult {
  dataset_id: number;
  saved: boolean;
  columns: string[];
  rows: Record<string, unknown>[];
  preview_rows: number;
  summary: PreparationSummary;
}

export type MissingValueMethod = "mean" | "median" | "mode";

// ------------------------------------------------------------
// Usuwanie kolumn
// ------------------------------------------------------------

export const removeDatasetColumns = async (
  datasetId: number,
  columns: string[],
  save: boolean,
): Promise<PreparationResult> => {
  const response = await apiClient.post<PreparationResult>(
    `datasets/${datasetId}/preparation/remove-columns/`,
    {
      columns,
      save,
    },
  );

  return response.data;
};

// ------------------------------------------------------------
// Usuwanie całkowicie pustych wierszy
// ------------------------------------------------------------

export const removeEmptyDatasetRows = async (
  datasetId: number,
  save: boolean,
): Promise<PreparationResult> => {
  const response = await apiClient.post<PreparationResult>(
    `datasets/${datasetId}/preparation/remove-empty-rows/`,
    {
      save,
    },
  );

  return response.data;
};

// ------------------------------------------------------------
// Usuwanie duplikatów
// ------------------------------------------------------------

export const removeDuplicateDatasetRows = async (
  datasetId: number,
  save: boolean,
): Promise<PreparationResult> => {
  const response = await apiClient.post<PreparationResult>(
    `datasets/${datasetId}/preparation/remove-duplicates/`,
    {
      save,
    },
  );

  return response.data;
};

// ------------------------------------------------------------
// Uzupełnianie brakujących wartości
// ------------------------------------------------------------

export const fillDatasetMissingValues = async (
  datasetId: number,
  methods: Record<string, MissingValueMethod>,
  save: boolean,
): Promise<PreparationResult> => {
  const response = await apiClient.post<PreparationResult>(
    `datasets/${datasetId}/preparation/fill-missing-values/`,
    {
      methods,
      save,
    },
  );

  return response.data;
};

// ------------------------------------------------------------
// Tworzenie zmiennej syntetycznej
// ------------------------------------------------------------

export type SyntheticColumnOperator = "+" | "-" | "*" | "/";

export interface CreateSyntheticColumnPayload {
  name: string;
  left_column: string;
  operator: SyntheticColumnOperator;
  right_column: string;
  save: boolean;
}

export const createDatasetSyntheticColumn = async (
  datasetId: number,
  payload: CreateSyntheticColumnPayload,
): Promise<PreparationResult> => {
  const response = await apiClient.post<PreparationResult>(
    `datasets/${datasetId}/preparation/create-synthetic-column/`,
    payload,
  );

  return response.data;
};

// ------------------------------------------------------------
// Usuwanie wartości odstających
// ------------------------------------------------------------

export type OutlierOperator =
  | "eq"
  | "ne"
  | "lt"
  | "lte"
  | "gt"
  | "gte";

export interface CustomOutlierRule {
  column: string;
  operator: OutlierOperator;
  value: string | number;
}

export interface RemoveOutliersPayload {
  columns: string[];
  std_threshold: number | null;
  custom_rules: {
    column: string;
    operator: OutlierOperator;
    value: number;
  }[];
  save: boolean;
}

export const removeDatasetOutliers = async (
  datasetId: number,
  payload: RemoveOutliersPayload,
): Promise<PreparationResult> => {
  const response = await apiClient.post<PreparationResult>(
    `datasets/${datasetId}/preparation/remove-outliers/`,
    payload,
  );

  return response.data;
};


// ============================================================
// PIPELINE HISTORY
// ============================================================

export interface PipelineOperation {
  id: string;
  created_at: string;
  summary: Record<string, unknown>;
}

export interface DatasetPipelineHistory {
  dataset_id: number;
  dataset_name?: string;
  operations_count: number;
  operations: PipelineOperation[];
  can_undo?: boolean;
}

export interface DatasetPipelineActionResult {
  dataset_id: number;
  detail: string;
  operations?: PipelineOperation[];
  operations_count?: number;
  can_undo?: boolean;
  undone_operation?: PipelineOperation;
}

export const getDatasetPipelineHistory = async (
  datasetId: number,
): Promise<DatasetPipelineHistory> => {
  const response = await apiClient.get<DatasetPipelineHistory>(
    `datasets/${datasetId}/pipeline/`,
  );

  return response.data;
};

export const undoDatasetPipeline = async (
  datasetId: number,
): Promise<DatasetPipelineActionResult> => {
  const response = await apiClient.post<DatasetPipelineActionResult>(
    `datasets/${datasetId}/pipeline/undo/`,
  );

  return response.data;
};

export const resetDatasetPipeline = async (
  datasetId: number,
): Promise<DatasetPipelineActionResult> => {
  const response = await apiClient.post<DatasetPipelineActionResult>(
    `datasets/${datasetId}/pipeline/reset/`,
  );

  return response.data;
};

// ============================================================
// MODELING
// ============================================================

export type ModelingTaskType = "regression" | "classification";

export type RegressionModelType =
  | "linear_regression"
  | "ridge"
  | "lasso"
  | "xgboost";

export type ClassificationModelType =
  | "logistic_regression"
  | "random_forest"
  | "xgboost";

export type ModelingModelType =
  | RegressionModelType
  | ClassificationModelType;

export type ModelingParameterValue =
  | string
  | number
  | boolean
  | null;

export type ModelingParameters = Record<
  string,
  ModelingParameterValue
>;

export interface ModelingPayload {
  task_type: ModelingTaskType;
  model_type: ModelingModelType;
  excluded_features: string[];
  model_params?: ModelingParameters;
}

export const runDatasetModeling = async (
  datasetId: number,
  payload: ModelingPayload,
): Promise<Record<string, unknown>> => {
  const response = await apiClient.post<Record<string, unknown>>(
    `datasets/${datasetId}/modeling/`,
    payload,
  );

  return response.data;
};

// ============================================================
// REPORTING
// ============================================================

export const downloadDatasetReport = async (
  datasetId: number,
  modelResult: Record<string, unknown>,
): Promise<Blob> => {
  const response = await apiClient.post<Blob>(
    `datasets/${datasetId}/report/`,
    {
      model_result: modelResult,
    },
    {
      responseType: "blob",
    },
  );

  return response.data;
};