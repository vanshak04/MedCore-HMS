import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useApi } from "../hooks/useApi";

type Medicine = {
  id: string;
  medicine_name: string;
  generic_name: string;
  form: string;
  reorder_level: number;
};

type MedicineBatch = {
  id: string;
  medicine_id: string;
  batch_number: string;
  manufacturing_date: string;
  expiry_date: string;
  quantity: number;
  unit_cost: number;
  mrp: number;
  status: "active" | "quarantined";
};

type LowStockItem = {
  medicine_id: string;
  medicine_name: string;
  available_quantity: number;
  reorder_level: number;
};

type ExpiredBatch = {
  id: string;
  medicine_id: string;
  batch_number: string;
  expiry_date: string;
  quantity: number;
  status: string;
};

type ExpiryReportBatch = {
  batch_id?: string;
  medicine_id?: string;
  medicine_name?: string;
  batch_number?: string;
  expiry_date?: string;
  quantity?: number;
  status?: string;
  [key: string]: unknown;
};

type ExpiryReport = {
  id?: string;
  report_date?: string;
  batches?: ExpiryReportBatch[];
  [key: string]: unknown;
};

type Tab = "medicines" | "batches" | "low-stock" | "expired" | "expiry-report";

const tabs: { id: Tab; label: string }[] = [
  { id: "medicines", label: "Medicines" },
  { id: "batches", label: "Batches" },
  { id: "low-stock", label: "Low Stock" },
  { id: "expired", label: "Expired Batches" },
  { id: "expiry-report", label: "Expiry Report" },
];

function formatDate(value: string | undefined): string {
  if (!value) return "—";

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) return value;

  return date.toLocaleDateString();
}

function formatCurrency(value: number): string {
  return new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR",
  }).format(value);
}

async function getErrorMessage(response: Response): Promise<string> {
  try {
    const data = await response.json();

    if (typeof data.detail === "string") {
      return data.detail;
    }

    if (Array.isArray(data.detail)) {
      return data.detail
        .map((item: { msg?: string }) => item.msg || "Invalid input")
        .join(", ");
    }
  } catch {
    return "The server returned an invalid response.";
  }

  return "Something went wrong.";
}

export default function Pharmacy() {
  const { request } = useApi();

  const [activeTab, setActiveTab] = useState<Tab>("medicines");
  const [medicines, setMedicines] = useState<Medicine[]>([]);
  const [batches, setBatches] = useState<MedicineBatch[]>([]);
  const [lowStock, setLowStock] = useState<LowStockItem[]>([]);
  const [expiredBatches, setExpiredBatches] = useState<ExpiredBatch[]>([]);
  const [expiryReport, setExpiryReport] = useState<ExpiryReport | null>(null);

  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const [showMedicineForm, setShowMedicineForm] = useState(false);
  const [showBatchForm, setShowBatchForm] = useState(false);

  const [medicineForm, setMedicineForm] = useState({
    medicine_name: "",
    generic_name: "",
    form: "tablet",
    reorder_level: "10",
  });

  const [batchForm, setBatchForm] = useState({
    medicine_id: "",
    batch_number: "",
    manufacturing_date: "",
    expiry_date: "",
    quantity: "1",
    unit_cost: "0",
    mrp: "1",
  });

  const loadMedicines = useCallback(async () => {
    const response = await request("/pharmacy/medicines");

    if (!response.ok) {
      throw new Error(await getErrorMessage(response));
    }

    const data = await response.json();
    setMedicines(data);
  }, [request]);

  const loadBatches = useCallback(async () => {
    const response = await request("/pharmacy/batches");

    if (!response.ok) {
      throw new Error(await getErrorMessage(response));
    }

    const data = await response.json();
    setBatches(
      Array.isArray(data)
        ? data.map((batch: MedicineBatch) => ({
            ...batch,
            status: batch.status === "quarantined" ? "quarantined" : "active",
          }))
        : [],
    );
  }, [request]);

  const loadLowStock = useCallback(async () => {
    const response = await request("/pharmacy/low-stock");

    if (!response.ok) {
      throw new Error(await getErrorMessage(response));
    }

    const data = await response.json();
    setLowStock(data);
  }, [request]);

  const loadInitialData = useCallback(async () => {
    setLoading(true);
    setError("");

    try {
      await Promise.all([loadMedicines(), loadBatches(), loadLowStock()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load pharmacy data.",
      );
    } finally {
      setLoading(false);
    }
  }, [loadMedicines, loadBatches, loadLowStock]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (active) void loadInitialData();
    });
    return () => {
      active = false;
    };
  }, [loadInitialData]);

  async function handleCreateMedicine(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");
    setSubmitting(true);

    try {
      const response = await request("/pharmacy/medicines", {
        method: "POST",
        body: JSON.stringify({
          medicine_name: medicineForm.medicine_name.trim(),
          generic_name: medicineForm.generic_name.trim(),
          form: medicineForm.form,
          reorder_level: Number(medicineForm.reorder_level),
        }),
      });

      if (!response.ok) {
        throw new Error(await getErrorMessage(response));
      }

      setMedicineForm({
        medicine_name: "",
        generic_name: "",
        form: "tablet",
        reorder_level: "10",
      });

      setShowMedicineForm(false);
      setSuccess("Medicine added successfully.");

      await Promise.all([loadMedicines(), loadLowStock()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create medicine.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function handleCreateBatch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setSuccess("");

    const today = new Date();
    const todayString = [
      today.getFullYear(),
      String(today.getMonth() + 1).padStart(2, "0"),
      String(today.getDate()).padStart(2, "0"),
    ].join("-");

    if (
      !batchForm.manufacturing_date ||
      !batchForm.expiry_date ||
      batchForm.expiry_date <= batchForm.manufacturing_date
    ) {
      setError("Expiry date must be later than the manufacturing date.");
      return;
    }

    if (batchForm.manufacturing_date > todayString) {
      setError("Manufacturing date cannot be in the future.");
      return;
    }

    if (batchForm.expiry_date <= todayString) {
      setError("Expiry date must be in the future.");
      return;
    }

    setSubmitting(true);

    try {
      const response = await request("/pharmacy/batches", {
        method: "POST",
        body: JSON.stringify({
          medicine_id: batchForm.medicine_id,
          batch_number: batchForm.batch_number.trim(),
          manufacturing_date: batchForm.manufacturing_date,
          expiry_date: batchForm.expiry_date,
          quantity: Number(batchForm.quantity),
          unit_cost: Number(batchForm.unit_cost),
          mrp: Number(batchForm.mrp),
        }),
      });

      if (!response.ok) {
        throw new Error(await getErrorMessage(response));
      }

      setBatchForm({
        medicine_id: "",
        batch_number: "",
        manufacturing_date: "",
        expiry_date: "",
        quantity: "1",
        unit_cost: "0",
        mrp: "1",
      });

      setShowBatchForm(false);
      setSuccess("Medicine batch added successfully.");

      await Promise.all([loadBatches(), loadLowStock()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to create medicine batch.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  async function loadExpiredBatches() {
    const response = await request("/pharmacy/expired-batches");

    if (!response.ok) {
      throw new Error(await getErrorMessage(response));
    }

    const data = await response.json();
    setExpiredBatches(data);
    return data;
  }

  async function loadExpiryReport() {
    setError("");
    setLoading(true);

    try {
      const response = await request("/pharmacy/expiry-report");

      if (response.status === 404) {
        setExpiryReport(null);
        return;
      }

      if (!response.ok) {
        throw new Error(await getErrorMessage(response));
      }

      setExpiryReport(await response.json());
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load expiry report.",
      );
    } finally {
      setLoading(false);
    }
  }

  async function handleTabChange(tab: Tab) {
    setActiveTab(tab);
    setError("");
    setSuccess("");

    if (tab === "expiry-report") {
      await loadExpiryReport();
    }
  }

  async function handleQuarantineExpiredBatches() {
    const confirmed = window.confirm(
      "This action will quarantine all expired medicine batches. Continue?",
    );

    if (!confirmed) return;

    setLoading(true);
    setError("");
    setSuccess("");

    try {
      const response = await request("/pharmacy/expired-batches/quarantine", {
        method: "PATCH",
      });

      if (!response.ok) {
        throw new Error(await getErrorMessage(response));
      }

      const result = await response.json();

      await Promise.all([loadExpiredBatches(), loadBatches(), loadLowStock()]);

      setSuccess(
        `${Number(result.quarantined_count ?? 0)} expired batch(es) quarantined successfully.`,
      );
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Unable to quarantine expired batches.",
      );
    } finally {
      setLoading(false);
    }
  }

  const totalStock = batches.reduce(
    (total, batch) =>
      batch.status === "active" ? total + batch.quantity : total,
    0,
  );

  const statCards = [
    {
      label: "Total Medicines",
      value: medicines.length,
      description: "Registered medicine types",
    },
    {
      label: "Total Stock",
      value: totalStock.toLocaleString(),
      description: "Units across listed batches",
    },
    {
      label: "Low Stock",
      value: lowStock.length,
      description: "Medicines at or below reorder level",
    },
    {
      label: "Medicine Batches",
      value: batches.length,
      description: "Registered inventory batches",
    },
  ];

  if (loading && medicines.length === 0 && batches.length === 0) {
    return (
      <div className="flex min-h-64 items-center justify-center">
        <p className="text-gray-500">Loading pharmacy inventory...</p>
      </div>
    );
  }

  return (
    <section className="space-y-6">
      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">
            Pharmacy Management
          </h1>
          <p className="mt-1 text-sm text-gray-500">
            Manage medicines, inventory batches and stock monitoring.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => {
              setShowMedicineForm(!showMedicineForm);
              setShowBatchForm(false);
            }}
            className="rounded-lg border border-blue-600 px-4 py-2 font-medium text-blue-700 hover:bg-blue-50"
          >
            Add Medicine
          </button>

          <button
            onClick={() => {
              setShowBatchForm(!showBatchForm);
              setShowMedicineForm(false);
            }}
            disabled={medicines.length === 0}
            className="rounded-lg bg-blue-600 px-4 py-2 font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Add Batch
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-700">
          {error}
        </div>
      )}

      {success && (
        <div className="rounded-lg border border-green-200 bg-green-50 p-4 text-sm text-green-700">
          {success}
        </div>
      )}

      {showMedicineForm && (
        <form
          onSubmit={handleCreateMedicine}
          className="space-y-4 rounded-xl border border-gray-200 bg-white p-6 shadow-sm"
        >
          <h2 className="text-lg font-semibold text-gray-900">
            Register New Medicine
          </h2>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <label className="space-y-1 text-sm font-medium text-gray-700">
              Medicine Name
              <input
                required
                minLength={2}
                maxLength={150}
                value={medicineForm.medicine_name}
                onChange={(event) =>
                  setMedicineForm({
                    ...medicineForm,
                    medicine_name: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Generic Name
              <input
                required
                minLength={2}
                maxLength={150}
                value={medicineForm.generic_name}
                onChange={(event) =>
                  setMedicineForm({
                    ...medicineForm,
                    generic_name: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Form
              <select
                value={medicineForm.form}
                onChange={(event) =>
                  setMedicineForm({
                    ...medicineForm,
                    form: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              >
                <option value="tablet">Tablet</option>
                <option value="capsule">Capsule</option>
                <option value="syrup">Syrup</option>
                <option value="injection">Injection</option>
                <option value="topical">Topical</option>
              </select>
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Reorder Level
              <input
                required
                type="number"
                min="0"
                step="1"
                value={medicineForm.reorder_level}
                onChange={(event) =>
                  setMedicineForm({
                    ...medicineForm,
                    reorder_level: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowMedicineForm(false)}
              className="rounded-lg border border-gray-300 px-4 py-2 text-gray-700"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-blue-600 px-5 py-2 font-medium text-white disabled:opacity-50"
            >
              {submitting ? "Saving..." : "Save Medicine"}
            </button>
          </div>
        </form>
      )}

      {showBatchForm && (
        <form
          onSubmit={handleCreateBatch}
          className="space-y-4 rounded-xl border border-gray-200 bg-white p-6 shadow-sm"
        >
          <h2 className="text-lg font-semibold text-gray-900">
            Add Medicine Batch
          </h2>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
            <label className="space-y-1 text-sm font-medium text-gray-700">
              Medicine
              <select
                required
                value={batchForm.medicine_id}
                onChange={(event) =>
                  setBatchForm({
                    ...batchForm,
                    medicine_id: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              >
                <option value="">Select medicine</option>
                {medicines.map((medicine) => (
                  <option key={medicine.id} value={medicine.id}>
                    {medicine.medicine_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Batch Number
              <input
                required
                maxLength={100}
                value={batchForm.batch_number}
                onChange={(event) =>
                  setBatchForm({
                    ...batchForm,
                    batch_number: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Quantity
              <input
                required
                type="number"
                min="1"
                step="1"
                value={batchForm.quantity}
                onChange={(event) =>
                  setBatchForm({
                    ...batchForm,
                    quantity: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Manufacturing Date
              <input
                required
                type="date"
                value={batchForm.manufacturing_date}
                onChange={(event) =>
                  setBatchForm({
                    ...batchForm,
                    manufacturing_date: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Expiry Date
              <input
                required
                type="date"
                min={
                  batchForm.manufacturing_date
                    ? (() => {
                        const date = new Date(
                          `${batchForm.manufacturing_date}T00:00:00`,
                        );
                        date.setDate(date.getDate() + 1);
                        return [
                          date.getFullYear(),
                          String(date.getMonth() + 1).padStart(2, "0"),
                          String(date.getDate()).padStart(2, "0"),
                        ].join("-");
                      })()
                    : undefined
                }
                value={batchForm.expiry_date}
                onChange={(event) =>
                  setBatchForm({
                    ...batchForm,
                    expiry_date: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              Unit Cost
              <input
                required
                type="number"
                min="0"
                step="0.01"
                value={batchForm.unit_cost}
                onChange={(event) =>
                  setBatchForm({
                    ...batchForm,
                    unit_cost: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>

            <label className="space-y-1 text-sm font-medium text-gray-700">
              MRP
              <input
                required
                type="number"
                min="0.01"
                step="0.01"
                value={batchForm.mrp}
                onChange={(event) =>
                  setBatchForm({
                    ...batchForm,
                    mrp: event.target.value,
                  })
                }
                className="w-full rounded-lg border border-gray-300 px-3 py-2"
              />
            </label>
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setShowBatchForm(false)}
              className="rounded-lg border border-gray-300 px-4 py-2 text-gray-700"
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-blue-600 px-5 py-2 font-medium text-white disabled:opacity-50"
            >
              {submitting ? "Saving..." : "Save Batch"}
            </button>
          </div>
        </form>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {statCards.map((stat) => (
          <div
            key={stat.label}
            className="rounded-xl border border-gray-200 bg-white p-5 shadow-sm"
          >
            <p className="text-sm font-medium text-gray-500">{stat.label}</p>
            <p className="mt-2 text-3xl font-bold text-gray-900">
              {stat.value}
            </p>
            <p className="mt-1 text-xs text-gray-500">{stat.description}</p>
          </div>
        ))}
      </div>

      <div className="overflow-x-auto border-b border-gray-200">
        <div className="flex min-w-max gap-2">
          {tabs.map((tab) => (
            <button
              key={tab.id}
              onClick={() => void handleTabChange(tab.id)}
              className={`border-b-2 px-4 py-3 text-sm font-medium ${
                activeTab === tab.id
                  ? "border-blue-600 text-blue-700"
                  : "border-transparent text-gray-500 hover:text-gray-800"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {loading && (
        <p className="py-4 text-center text-sm text-gray-500">
          Loading information...
        </p>
      )}

      {!loading && activeTab === "medicines" && (
        <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-gray-600">
              <tr>
                <th className="px-5 py-3">Medicine</th>
                <th className="px-5 py-3">Generic Name</th>
                <th className="px-5 py-3">Form</th>
                <th className="px-5 py-3">Reorder Level</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {medicines.map((medicine) => (
                <tr key={medicine.id}>
                  <td className="px-5 py-4 font-medium text-gray-900">
                    {medicine.medicine_name}
                  </td>
                  <td className="px-5 py-4 text-gray-600">
                    {medicine.generic_name}
                  </td>
                  <td className="px-5 py-4 capitalize text-gray-600">
                    {medicine.form}
                  </td>
                  <td className="px-5 py-4 text-gray-600">
                    {medicine.reorder_level}
                  </td>
                </tr>
              ))}
              {medicines.length === 0 && (
                <tr>
                  <td
                    colSpan={4}
                    className="px-5 py-8 text-center text-gray-500"
                  >
                    No medicines registered yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {!loading && activeTab === "batches" && (
        <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-gray-600">
              <tr>
                <th className="px-5 py-3">Batch Number</th>
                <th className="px-5 py-3">Medicine</th>
                <th className="px-5 py-3">Quantity</th>
                <th className="px-5 py-3">Manufactured</th>
                <th className="px-5 py-3">Expiry</th>
                <th className="px-5 py-3">Unit Cost</th>
                <th className="px-5 py-3">MRP</th>
                <th className="px-5 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {batches.map((batch) => {
                const medicine = medicines.find(
                  (item) => item.id === batch.medicine_id,
                );

                return (
                  <tr key={batch.id}>
                    <td className="px-5 py-4 font-medium text-gray-900">
                      {batch.batch_number}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {medicine?.medicine_name || "Unknown medicine"}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {batch.quantity}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {formatDate(batch.manufacturing_date)}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {formatDate(batch.expiry_date)}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {formatCurrency(batch.unit_cost)}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {formatCurrency(batch.mrp)}
                    </td>
                    <td className="px-5 py-4">
                      <span
                        className={`rounded-full px-3 py-1 text-xs font-semibold ${
                          batch.status === "quarantined"
                            ? "bg-red-100 text-red-700"
                            : "bg-green-100 text-green-700"
                        }`}
                      >
                        {batch.status}
                      </span>
                    </td>
                  </tr>
                );
              })}
              {batches.length === 0 && (
                <tr>
                  <td
                    colSpan={8}
                    className="px-5 py-8 text-center text-gray-500"
                  >
                    No batches registered yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {!loading && activeTab === "low-stock" && (
        <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 text-gray-600">
              <tr>
                <th className="px-5 py-3">Medicine</th>
                <th className="px-5 py-3">Available Quantity</th>
                <th className="px-5 py-3">Reorder Level</th>
                <th className="px-5 py-3">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {lowStock.map((item) => (
                <tr key={item.medicine_id}>
                  <td className="px-5 py-4 font-medium text-gray-900">
                    {item.medicine_name}
                  </td>
                  <td className="px-5 py-4 text-gray-600">
                    {item.available_quantity}
                  </td>
                  <td className="px-5 py-4 text-gray-600">
                    {item.reorder_level}
                  </td>
                  <td className="px-5 py-4">
                    <span className="rounded-full bg-red-100 px-3 py-1 text-xs font-semibold text-red-700">
                      Reorder required
                    </span>
                  </td>
                </tr>
              ))}
              {lowStock.length === 0 && (
                <tr>
                  <td
                    colSpan={4}
                    className="px-5 py-8 text-center text-gray-500"
                  >
                    No medicines currently require reordering.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      )}

      {!loading && activeTab === "expired" && (
        <div className="space-y-4">
          <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-center">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">
                Expired Medicine Batches
              </h2>
              <p className="text-sm text-gray-500">
                Quarantine expired batches before viewing the updated list.
              </p>
            </div>
            <button
              type="button"
              onClick={() => void handleQuarantineExpiredBatches()}
              disabled={loading}
              className="rounded-lg bg-red-600 px-4 py-2 font-medium text-white hover:bg-red-700 disabled:opacity-50"
            >
              Check and Quarantine Expired Batches
            </button>
          </div>
          <div className="overflow-x-auto rounded-xl border border-gray-200 bg-white shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="bg-gray-50 text-gray-600">
                <tr>
                  <th className="px-5 py-3">Batch Number</th>
                  <th className="px-5 py-3">Medicine ID</th>
                  <th className="px-5 py-3">Expiry Date</th>
                  <th className="px-5 py-3">Quantity</th>
                  <th className="px-5 py-3">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {expiredBatches.map((batch) => (
                  <tr key={batch.id}>
                    <td className="px-5 py-4 font-medium text-gray-900">
                      {batch.batch_number}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {batch.medicine_id}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {formatDate(batch.expiry_date)}
                    </td>
                    <td className="px-5 py-4 text-gray-600">
                      {batch.quantity}
                    </td>
                    <td className="px-5 py-4">
                      <span className="rounded-full bg-red-100 px-3 py-1 text-xs font-semibold text-red-700">
                        {batch.status}
                      </span>
                    </td>
                  </tr>
                ))}
                {expiredBatches.length === 0 && (
                  <tr>
                    <td
                      colSpan={5}
                      className="px-5 py-8 text-center text-gray-500"
                    >
                      No quarantined batches found.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {!loading && activeTab === "expiry-report" && (
        <div className="rounded-xl border border-gray-200 bg-white p-6 shadow-sm">
          {!expiryReport ? (
            <p className="text-center text-gray-500">
              No expiry report is available yet.
            </p>
          ) : (
            <div className="space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-gray-900">
                  Medicine Expiry Report
                </h2>
                <p className="mt-1 text-sm text-gray-500">
                  Report date: {formatDate(expiryReport.report_date)}
                </p>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-xs font-medium text-gray-500">
                    Report date
                  </p>
                  <p className="mt-1 font-semibold text-gray-900">
                    {formatDate(expiryReport.report_date)}
                  </p>
                </div>
                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-xs font-medium text-gray-500">
                    Reported batches
                  </p>
                  <p className="mt-1 text-xl font-semibold text-gray-900">
                    {expiryReport.batches?.length ?? 0}
                  </p>
                </div>
                <div className="rounded-lg bg-gray-50 p-4">
                  <p className="text-xs font-medium text-gray-500">
                    Total reported quantity
                  </p>
                  <p className="mt-1 text-xl font-semibold text-gray-900">
                    {(expiryReport.batches ?? [])
                      .reduce(
                        (total, batch) => total + (Number(batch.quantity) || 0),
                        0,
                      )
                      .toLocaleString()}
                  </p>
                </div>
              </div>

              <div className="overflow-x-auto rounded-lg border border-gray-200">
                <table className="w-full min-w-[760px] text-left text-sm">
                  <thead className="bg-gray-50 text-gray-600">
                    <tr>
                      <th className="px-4 py-3">Batch Number</th>
                      <th className="px-4 py-3">Medicine</th>
                      <th className="px-4 py-3">Batch ID</th>
                      <th className="px-4 py-3">Expiry Date</th>
                      <th className="px-4 py-3">Quantity</th>
                      <th className="px-4 py-3">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100">
                    {(expiryReport.batches ?? []).map((batch, index) => (
                      <tr
                        key={
                          batch.batch_id ??
                          `${batch.medicine_id ?? "batch"}-${index}`
                        }
                      >
                        <td className="px-4 py-3 font-medium text-gray-900">
                          {String(batch.batch_number ?? "—")}
                        </td>
                        <td className="px-4 py-3 text-gray-600">
                          {String(
                            batch.medicine_name ?? batch.medicine_id ?? "—",
                          )}
                        </td>
                        <td className="px-4 py-3 text-gray-600">
                          {String(batch.batch_id ?? "—")}
                        </td>
                        <td className="px-4 py-3 text-gray-600">
                          {formatDate(
                            typeof batch.expiry_date === "string"
                              ? batch.expiry_date
                              : undefined,
                          )}
                        </td>
                        <td className="px-4 py-3 text-gray-600">
                          {typeof batch.quantity === "number"
                            ? batch.quantity
                            : "—"}
                        </td>
                        <td className="px-4 py-3 text-gray-600">
                          {String(batch.status ?? "—")}
                        </td>
                      </tr>
                    ))}
                    {(expiryReport.batches ?? []).length === 0 && (
                      <tr>
                        <td
                          colSpan={6}
                          className="px-4 py-8 text-center text-gray-500"
                        >
                          This report contains no batch entries.
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
