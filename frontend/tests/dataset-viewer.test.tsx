import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { DatasetSummaryCard } from "@/components/ml/dataset-viewer";
import type { DatasetColumn } from "@/lib/types";

const SAMPLE_CATALOG: DatasetColumn[] = [
  { name: "eid", label: "Encounter ID", role: "excluded", dtype: "identifier", unit: "", group: "Excluded", db_source: "Admission.id", reason: "Row identifier" },
  { name: "rcount", label: "Prior readmissions (180 days)", role: "feature", dtype: "numeric", unit: "0–5+", group: "Utilization", db_source: "Admissions in prior 180 days" },
  { name: "hematocrit", label: "Hemoglobin / hematocrit index", role: "feature", dtype: "numeric", unit: "g/dL", group: "Laboratory", db_source: "LabReport (HGB)" },
  { name: "discharged", label: "Discharge date", role: "excluded", dtype: "date", unit: "", group: "Excluded", db_source: "Admission.discharged_at", reason: "Direct target leakage" },
  { name: "lengthofstay", label: "Length of stay (target)", role: "target", dtype: "numeric", unit: "days (1–17)", group: "Target", db_source: "Admission.length_of_stay_days" },
];

describe("DatasetSummaryCard", () => {
  it("lists dataset provenance, features used, excluded columns and invokes one-click viewer", async () => {
    const user = userEvent.setup();
    const onInspect = vi.fn();
    render(
      <DatasetSummaryCard
        dataset={{
          id: "microsoft_hospital_los",
          name: "Microsoft Hospital Length of Stay (LengthOfStay.csv)",
          publisher: "Microsoft Machine Learning Server",
          license: "MIT",
          source_url: "https://github.com/microsoft/r-server-hospital-length-of-stay",
          rows_used: 100000,
          sha256: "6c688ccbadf1d74250047ad6d4160886055ccab5edf07d1e014c40f185b9ddcd",
          total_columns: 28,
          feature_columns: 23,
        }}
        catalog={SAMPLE_CATALOG}
        onInspect={onInspect}
      />,
    );

    expect(screen.getAllByText(/Microsoft Hospital Length of Stay/i).length).toBeGreaterThan(0);
    expect(screen.getByText("rcount")).toBeInTheDocument();
    expect(screen.getByText("hematocrit")).toBeInTheDocument();
    expect(screen.getByText("lengthofstay")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /View entire dataset/i }));
    expect(onInspect).toHaveBeenCalledTimes(1);

    await user.click(screen.getByRole("button", { name: /excluded from training/i }));
    expect(screen.getByText(/Direct target leakage/i)).toBeInTheDocument();
  });
});
